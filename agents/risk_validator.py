"""RiskValidator — score each Optimization for blast radius / prod-tag risk."""
from __future__ import annotations
import json
import re
from ..core.llm import LLMClient
from ..core.terraform import TFResource
from ..core.types import Optimization, RiskAssessment, Severity


SYSTEM = (
    "risk-validator\n"
    "You are an SRE reviewing cost optimizations. Decide risk_level "
    "(HIGH/MED/LOW), list blockers, and give a one-line revert_plan. "
    "Reply with JSON: {\"risk_level\":..., \"blockers\":[...], \"revert_plan\":...}."
)


TARGET_TO_TF_KIND = {
    "ec2": "aws_instance",
    "rds": "aws_db_instance",
    "ebs": "aws_ebs_volume",
    "ebs-snapshot": "aws_ebs_snapshot",
    "nat-gw": "aws_nat_gateway",
    "s3": "aws_s3_bucket",
    "lambda": "aws_lambda_function",
}


def _is_prod(r: TFResource) -> bool:
    body = r.body or {}
    # Try common tag shapes: tags = { Environment = "prod" }, tags.Name = "prod-..."
    blob = json.dumps(body, default=str).lower()
    return "prod" in blob or "production" in blob


class RiskValidator:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def validate(
        self,
        opts: list[Optimization],
        resources: list[TFResource],
    ) -> list[RiskAssessment]:
        out: list[RiskAssessment] = []
        for opt in opts:
            tf_kind = TARGET_TO_TF_KIND.get(opt.target_resource, opt.target_resource)
            related = [r for r in resources if r.kind == tf_kind]
            tags_block = ""
            if related:
                prod_hits = [r.address for r in related if _is_prod(r)]
                if prod_hits:
                    tags_block = "tag=prod on " + ", ".join(prod_hits[:3])
            user = (
                f"Optimization: {opt.title}\nAction: {opt.action}\n"
                f"Target: {opt.target_resource}\nResources matched: {len(related)}\n"
                f"{tags_block}"
            )
            try:
                resp = await self.llm.chat(SYSTEM, user, max_tokens=300)
                data = self._parse(resp)
            except Exception:
                data = {}
            level_str = str(data.get("risk_level", "MED")).upper()
            level = Severity[level_str] if level_str in Severity.__members__ else Severity.MED
            out.append(RiskAssessment(
                optimization=opt,
                risk_level=level,
                blockers=list(data.get("blockers", []) or []),
                revert_plan=str(data.get("revert_plan", "")),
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
                return {}
        return {}
