"""LLM client — OpenAI-compatible chat with auto-fallback to MockLLM.

Pipeline calls llm.chat(system, user). If LLM_API_KEY is empty, MockLLM
returns deterministic stub responses keyed off the system prompt so the
whole pipeline runs zero-config.
"""
from __future__ import annotations
import json
import re
import httpx
from .config import settings


class MockLLM:
    """Deterministic fallback. Routes by `mode:` prefix in system prompt."""

    async def chat(self, system: str, user: str, *, max_tokens: int = 1500, temperature: float = 0.2) -> str:
        head = (system.split("\n", 1)[0] if system else "").lower()
        if "optimization-planner" in head:
            return self._mock_planner(user)
        if "risk-validator" in head:
            return self._mock_risk(user)
        if "iac-migrator" in head:
            return self._mock_iac(user)
        # default: empty plan
        return json.dumps({"items": []})

    async def aclose(self):
        pass

    @staticmethod
    def _mock_planner(user: str) -> str:
        items: list[dict] = []
        seen: set[str] = set()

        def add(item: dict) -> None:
            if item["title"] in seen:
                return
            seen.add(item["title"])
            items.append(item)

        text = user.lower()
        if "idle ec2" in text:
            add({
                "title": "Right-size idle EC2",
                "target_resource": "ec2",
                "action": "right-size",
                "monthly_saving": 1840.0,
                "details": "Drop idle instances to t3.medium (CPU<5% over 14d)",
            })
        if "rds" in text and ("over" in text or "p95" in text):
            add({
                "title": "Right-size over-provisioned RDS",
                "target_resource": "rds",
                "action": "right-size",
                "monthly_saving": 920.0,
                "details": "Move db.r5.4xlarge → db.r5.large (p95 CPU < 30%)",
            })
        if "nat" in text:
            add({
                "title": "Add VPC S3 Gateway Endpoint",
                "target_resource": "nat-gw",
                "action": "gateway-endpoint",
                "monthly_saving": 720.0,
                "details": "Eliminate $0.045/GB egress to public S3",
            })
        if "ebs" in text and "unattached" in text:
            add({
                "title": "Delete unattached EBS volumes",
                "target_resource": "ebs",
                "action": "terminate",
                "monthly_saving": 310.0,
                "details": "Volumes detached >30d",
            })
        if "snapshot" in text:
            add({
                "title": "Prune old EBS snapshots",
                "target_resource": "ebs-snapshot",
                "action": "terminate",
                "monthly_saving": 145.0,
                "details": "Snapshots > 90d, no AMI reference",
            })
        return json.dumps({"items": items})

    @staticmethod
    def _mock_risk(user: str) -> str:
        # heuristic: anything tagged 'prod' is HIGH, else LOW
        is_prod = "prod" in user.lower() and "tag" in user.lower()
        if is_prod:
            return json.dumps({
                "risk_level": "HIGH",
                "blockers": ["resource tagged 'prod' — manual review required"],
                "revert_plan": "terraform apply -target=<resource> with previous size",
            })
        return json.dumps({
            "risk_level": "LOW",
            "blockers": [],
            "revert_plan": "git revert <commit> && terraform apply",
        })

    @staticmethod
    def _mock_iac(user: str) -> str:
        # extract a resource name and produce a tiny diff
        m = re.search(r"resource\s+\"(\w+)\"\s+\"(\w+)\"", user)
        if not m:
            return ""
        kind, name = m.group(1), m.group(2)
        return (
            f"--- a/{kind}.tf\n"
            f"+++ b/{kind}.tf\n"
            f"@@\n"
            f"-  instance_class = \"db.r5.4xlarge\"\n"
            f"+  instance_class = \"db.r5.large\"\n"
        )


class LLMClient:
    def __init__(self):
        self.base_url = settings.llm_base_url.rstrip("/")
        self.api_key = settings.llm_api_key
        self.model = settings.llm_model
        self._mock = MockLLM() if not self.api_key else None
        self._client = httpx.AsyncClient(timeout=60.0) if self.api_key else None

    @property
    def is_mock(self) -> bool:
        return self._mock is not None

    async def chat(self, system: str, user: str, *, max_tokens: int = 1500, temperature: float = 0.2) -> str:
        if self._mock:
            return await self._mock.chat(system, user, max_tokens=max_tokens, temperature=temperature)
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        r = await self._client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()

    async def aclose(self):
        if self._client:
            await self._client.aclose()
