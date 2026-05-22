"""CLI."""
from __future__ import annotations
import asyncio
import json
from pathlib import Path
import typer
from rich.console import Console
from rich.table import Table
from .pipeline import run as pipeline_run

app = typer.Typer(help="BillSlayer — cloud cost FinOps agent")
console = Console()


def _print_report(report) -> None:
    console.print(f"\n[bold cyan]Total monthly:[/] {report.currency} {report.total_monthly:,.0f}")
    console.print(f"[bold cyan]Estimated saving:[/] {report.currency} {report.estimated_saving:,.0f}/mo "
                  f"([green]{report.estimated_saving * 12:,.0f}/year[/])\n")

    if report.by_service:
        t = Table(title="Top spend by service", show_header=True, header_style="bold magenta")
        t.add_column("service")
        t.add_column("region")
        t.add_column(f"{report.currency}/mo", justify="right")
        for b in report.by_service[:8]:
            t.add_row(b.service or "(unknown)", b.region or "-", f"{b.monthly_usd:,.0f}")
        console.print(t)

    if report.waste:
        t = Table(title="Waste findings", show_header=True, header_style="bold red")
        t.add_column("severity"); t.add_column("type"); t.add_column("id"); t.add_column("$/mo", justify="right"); t.add_column("reason")
        for w in report.waste:
            t.add_row(w.severity.value, w.resource_type, w.resource_id, f"{w.monthly_cost:,.0f}", w.reason)
        console.print(t)

    if report.opportunities:
        t = Table(title="Optimizations", show_header=True, header_style="bold green")
        t.add_column("title"); t.add_column("action"); t.add_column("$/mo", justify="right")
        for o in report.opportunities:
            t.add_row(o.title, o.action, f"{o.monthly_saving:,.0f}")
        console.print(t)

    if report.risks:
        t = Table(title="Risk review", show_header=True, header_style="bold yellow")
        t.add_column("risk"); t.add_column("title"); t.add_column("blockers")
        for r in report.risks:
            t.add_row(r.risk_level.value, r.optimization.title, "; ".join(r.blockers) or "-")
        console.print(t)

    if report.patches:
        console.print("\n[bold cyan]Terraform patches:[/]")
        for p in report.patches:
            console.print(f"  • {p.file_path} — {p.notes}")


@app.command()
def analyze(
    bill: Path = typer.Option(..., "--bill", "-b", help="Billing CSV (AWS CUR or simple)"),
    json_out: bool = typer.Option(False, "--json", help="Emit raw JSON"),
):
    """Cluster a billing CSV by service+region — no LLM calls."""
    report = asyncio.run(pipeline_run(bill))
    if json_out:
        console.print(json.dumps({
            "total_monthly": report.total_monthly,
            "by_service": [b.__dict__ for b in report.by_service],
        }, indent=2, default=str))
        return
    _print_report(report)


@app.command()
def audit(
    bill: Path = typer.Option(..., "--bill", "-b"),
    tf: Path = typer.Option(None, "--tf", help="Terraform repo root"),
    signals: Path = typer.Option(None, "--signals", help="JSON of utilization signals"),
):
    """Bill + Terraform repo → waste + optimizations + risk review."""
    report = asyncio.run(pipeline_run(bill, tf_root=tf, signals_path=signals))
    _print_report(report)


@app.command()
def optimize(
    bill: Path = typer.Option(..., "--bill", "-b"),
    tf: Path = typer.Option(..., "--tf", help="Terraform repo root"),
    signals: Path = typer.Option(None, "--signals"),
    output: Path = typer.Option("savings.md", "--output", "-o"),
):
    """Full pipeline → write Markdown report + Terraform patches."""
    report = asyncio.run(pipeline_run(bill, tf_root=tf, signals_path=signals))
    output.write_text(report.md())
    console.print(f"[green]wrote → {output}[/]")
    if report.patches:
        patch_path = output.with_suffix(".patch")
        body = "\n".join(p.diff for p in report.patches if p.diff and p.file_path != "(advisory)")
        if body.strip():
            patch_path.write_text(body)
            console.print(f"[green]wrote → {patch_path}[/] ({len([p for p in report.patches if p.file_path != '(advisory)'])} patches)")
    _print_report(report)


if __name__ == "__main__":
    app()
