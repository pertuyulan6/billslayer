"""FastAPI server."""
from __future__ import annotations
import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from .core.config import settings
from .pipeline import run as pipeline_run

logging.basicConfig(level=settings.log_level)
app = FastAPI(title="BillSlayer", version="0.1.0")


class AuditReq(BaseModel):
    bill_csv: str
    tf_root: str | None = None
    signals_path: str | None = None


@app.get("/health")
async def health():
    return {"status": "ok", "llm_mock": True if not settings.llm_api_key else False}


@app.post("/audit")
async def audit(req: AuditReq):
    try:
        report = await pipeline_run(req.bill_csv, tf_root=req.tf_root,
                                    signals_path=req.signals_path)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))
    return {
        "currency": report.currency,
        "total_monthly": report.total_monthly,
        "estimated_saving": report.estimated_saving,
        "by_service": [b.__dict__ for b in report.by_service[:20]],
        "waste": [
            {**w.__dict__, "severity": w.severity.value} for w in report.waste
        ],
        "opportunities": [o.__dict__ for o in report.opportunities],
        "risks": [
            {
                "title": r.optimization.title,
                "risk_level": r.risk_level.value,
                "blockers": r.blockers,
                "revert_plan": r.revert_plan,
            }
            for r in report.risks
        ],
        "patches": [p.__dict__ for p in report.patches],
        "report_md": report.md(),
    }
