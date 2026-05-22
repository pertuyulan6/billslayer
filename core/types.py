"""Common types."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    HIGH = "HIGH"
    MED = "MED"
    LOW = "LOW"
    INFO = "INFO"


@dataclass
class CostBucket:
    service: str
    region: str
    account: str = ""
    tag: str = ""
    monthly_usd: float = 0.0
    daily_usd: float = 0.0
    line_count: int = 0


@dataclass
class WasteFinding:
    resource_type: str  # ec2, rds, ebs, s3, nat-gw, etc
    resource_id: str
    region: str
    monthly_cost: float
    reason: str
    severity: Severity = Severity.MED
    evidence: dict = field(default_factory=dict)


@dataclass
class Optimization:
    title: str
    target_resource: str
    action: str  # right-size, terminate, switch-to-spot, ri-buy, gateway-endpoint
    monthly_saving: float
    upfront_cost: float = 0.0
    payback_months: float = 0.0
    details: str = ""


@dataclass
class TerraformPatch:
    file_path: str
    diff: str
    notes: str = ""


@dataclass
class RiskAssessment:
    optimization: Optimization
    risk_level: Severity
    blockers: list[str] = field(default_factory=list)
    revert_plan: str = ""


@dataclass
class FinOpsReport:
    total_monthly: float
    by_service: list[CostBucket]
    waste: list[WasteFinding]
    opportunities: list[Optimization]
    patches: list[TerraformPatch]
    risks: list[RiskAssessment]
    estimated_saving: float
    currency: str = "USD"

    def md(self) -> str:
        lines = [
            "# BillSlayer FinOps Report",
            "",
            f"**Total monthly:** {self.currency} {self.total_monthly:,.0f}",
            f"**Estimated saving:** {self.currency} {self.estimated_saving:,.0f}/mo",
            f"**Annualized:** {self.currency} {self.estimated_saving * 12:,.0f}/year",
            "",
            "## Top spend",
        ]
        for b in self.by_service[:8]:
            lines.append(f"- {b.service}: {self.currency} {b.monthly_usd:,.0f}/mo")
        lines += ["", "## Waste findings"]
        for w in self.waste:
            lines.append(
                f"- [{w.severity.value}] {w.resource_type} `{w.resource_id}` "
                f"({w.region}): {self.currency} {w.monthly_cost:,.0f}/mo — {w.reason}"
            )
        lines += ["", "## Optimizations"]
        for o in self.opportunities:
            payback = f", payback {o.payback_months:.1f}mo" if o.payback_months else ""
            lines.append(
                f"- **{o.title}** → save {self.currency} {o.monthly_saving:,.0f}/mo{payback}"
            )
            if o.details:
                lines.append(f"  - {o.details}")
        if self.risks:
            lines += ["", "## Risk review"]
            for r in self.risks:
                lines.append(f"- [{r.risk_level.value}] {r.optimization.title}")
                for b in r.blockers:
                    lines.append(f"  - blocker: {b}")
                if r.revert_plan:
                    lines.append(f"  - revert: `{r.revert_plan}`")
        if self.patches:
            lines += ["", "## Terraform changes"]
            for p in self.patches:
                lines.append(f"- `{p.file_path}` ({p.notes})")
        return "\n".join(lines)
