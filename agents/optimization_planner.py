"""OptimizationPlanner — turn waste findings into actionable Optimization items."""
from __future__ import annotations
import json
import re
from ..core.llm import LLMClient
from ..core.types import WasteFinding, Optimization


SYSTEM = (
    "optimization-planner\n"
    "You are a senior FinOps engineer. Given a list of waste findings, "
    "emit JSON {\"items\":[{\"title\":..., \"target_resource\":..., \"action\":..., "
    "\"monthly_saving\":..., \"details\":...}, ...]} "
    "with conservative saving estimates."
)


class OptimizationPlanner:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def plan(self, waste: list[WasteFinding]) -> list[Optimization]:
        if not waste:
            return []
        bullets = "\n".join(
            f"- [{w.severity.value}] {w.resource_type} {w.resource_id} "
            f"({w.region}) ${w.monthly_cost:.0f}/mo — {w.reason}"
            for w in waste
        )
        try:
            resp = await self.llm.chat(SYSTEM, f"Waste findings:\n{bullets}", max_tokens=900)
            data = self._parse(resp)
        except Exception:
            data = {"items": []}
        out = []
        for it in data.get("items", []):
            out.append(Optimization(
                title=str(it.get("title", "")),
                target_resource=str(it.get("target_resource", "")),
                action=str(it.get("action", "")),
                monthly_saving=float(it.get("monthly_saving", 0) or 0),
                upfront_cost=float(it.get("upfront_cost", 0) or 0),
                payback_months=float(it.get("payback_months", 0) or 0),
                details=str(it.get("details", "")),
            ))
        return out

    @staticmethod
    def _parse(text: str) -> dict:
        try:
            return json.loads(text)
        except Exception:
            pass
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return {"items": []}
        return {"items": []}
