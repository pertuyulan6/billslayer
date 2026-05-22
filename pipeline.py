"""Pipeline — chain CostAnalyzer → WasteDetector → OptimizationPlanner →
IaCMigrator → RiskValidator into a FinOpsReport.
"""
from __future__ import annotations
import logging
from pathlib import Path
from .core.llm import LLMClient
from .core.billing import parse_aws_cur
from .core.terraform import scan_repo
from .core.types import FinOpsReport
from .core.config import settings
from .agents.cost_analyzer import CostAnalyzer
from .agents.waste_detector import WasteDetector
from .agents.optimization_planner import OptimizationPlanner
from .agents.iac_migrator import IaCMigrator
from .agents.risk_validator import RiskValidator

log = logging.getLogger("billslayer")


async def run(
    bill_csv: str | Path,
    *,
    tf_root: str | Path | None = None,
    signals_path: str | Path | None = None,
) -> FinOpsReport:
    df = parse_aws_cur(bill_csv)
    resources = scan_repo(tf_root) if tf_root else []
    log.info(f"loaded bill={len(df)} lines, tf_resources={len(resources)}")

    llm = LLMClient()
    try:
        analyzer = CostAnalyzer()
        detector = WasteDetector()
        planner = OptimizationPlanner(llm)
        migrator = IaCMigrator()
        risk = RiskValidator(llm)

        total, buckets = analyzer.analyze(df)
        waste = detector.detect(df, signals_path=signals_path)
        opts = await planner.plan(waste)
        patches = migrator.migrate(opts, resources)
        risks = await risk.validate(opts, resources)

        # Saving estimate: sum of opts NOT blocked by HIGH risk
        blocked = {id(r.optimization) for r in risks if r.risk_level.value == "HIGH"}
        saving = sum(o.monthly_saving for o in opts if id(o) not in blocked)
        return FinOpsReport(
            total_monthly=total,
            by_service=buckets,
            waste=waste,
            opportunities=opts,
            patches=patches,
            risks=risks,
            estimated_saving=saving,
            currency=settings.cost_currency,
        )
    finally:
        await llm.aclose()
