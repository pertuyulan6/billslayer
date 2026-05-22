"""Smoke tests."""
from __future__ import annotations
import asyncio
import json
import textwrap
from pathlib import Path
import pandas as pd
from billslayer.agents.cost_analyzer import CostAnalyzer
from billslayer.agents.waste_detector import WasteDetector
from billslayer.agents.optimization_planner import OptimizationPlanner
from billslayer.agents.iac_migrator import IaCMigrator
from billslayer.agents.risk_validator import RiskValidator
from billslayer.core.llm import LLMClient, MockLLM
from billslayer.core.terraform import scan_repo, replace_attr
from billslayer.core.types import (
    WasteFinding, Severity, Optimization, FinOpsReport, CostBucket
)


def _make_df():
    return pd.DataFrame([
        {"service": "Amazon EC2 Compute", "region": "us-east-1",
         "cost": 100.0, "usage": "BoxUsage", "account": "1", "tag": "prod", "date": "2026-04-01"},
        {"service": "Amazon NatGateway", "region": "us-east-1",
         "cost": 800.0, "usage": "NatGateway-Bytes", "account": "1", "tag": "prod", "date": "2026-04-02"},
    ])


def test_cost_analyzer():
    a = CostAnalyzer()
    total, buckets = a.analyze(_make_df())
    assert total == 900.0
    assert buckets[0].monthly_usd == 800.0


def test_waste_detector_nat_heuristic(tmp_path):
    d = WasteDetector()
    out = d.detect(_make_df())
    assert any(w.resource_type == "nat-gw" for w in out)


def test_waste_detector_signals(tmp_path):
    sig = tmp_path / "sig.json"
    sig.write_text(json.dumps({
        "idle_ec2": [{"id": "i-1", "region": "us-east-1", "monthly_cost": 100.0, "avg_cpu": 2.0, "window_days": 14}],
        "unattached_ebs": [{"id": "vol-1", "region": "us-east-1", "monthly_cost": 5.0, "detached_days": 60}],
    }))
    out = WasteDetector().detect(pd.DataFrame(columns=["service", "region", "cost"]), signals_path=sig)
    kinds = {w.resource_type for w in out}
    assert "ec2" in kinds and "ebs" in kinds


def test_terraform_scan(tmp_path):
    (tmp_path / "ec2.tf").write_text(textwrap.dedent('''
        resource "aws_instance" "web" {
          instance_type = "m5.large"
        }
    '''))
    rs = scan_repo(tmp_path)
    assert any(r.kind == "aws_instance" and r.name == "web" for r in rs)


def test_terraform_replace_attr(tmp_path):
    f = tmp_path / "rds.tf"
    f.write_text(textwrap.dedent('''
        resource "aws_db_instance" "analytics" {
          instance_class = "db.r5.4xlarge"
          allocated_storage = 200
        }
    ''').lstrip())
    diff = replace_attr(f, "analytics", "instance_class", "db.r5.large")
    assert "db.r5.large" in diff
    assert "db.r5.4xlarge" in diff


def test_planner_with_mock_llm():
    llm = LLMClient()
    assert llm.is_mock, "expected mock fallback when LLM_API_KEY empty"
    waste = [
        WasteFinding(resource_type="ec2", resource_id="i-1", region="us-east-1",
                     monthly_cost=200, reason="idle EC2 — avg CPU 3%"),
        WasteFinding(resource_type="rds", resource_id="r-1", region="us-east-1",
                     monthly_cost=900, reason="over-provisioned RDS"),
    ]
    opts = asyncio.run(OptimizationPlanner(llm).plan(waste))
    titles = [o.title for o in opts]
    assert any("EC2" in t for t in titles)
    assert any("RDS" in t for t in titles)
    asyncio.run(llm.aclose())


def test_iac_migrator_right_size(tmp_path):
    f = tmp_path / "rds.tf"
    f.write_text(textwrap.dedent('''
        resource "aws_db_instance" "analytics" {
          instance_class = "db.r5.4xlarge"
        }
    ''').lstrip())
    rs = scan_repo(tmp_path)
    opt = Optimization(title="Right-size RDS", target_resource="rds",
                       action="right-size", monthly_saving=900)
    patches = IaCMigrator().migrate([opt], rs)
    assert patches and "db.r5.large" in patches[0].diff


def test_risk_validator_prod_blocks():
    llm = LLMClient()  # mock
    from billslayer.core.terraform import TFResource
    res = [TFResource(kind="aws_instance", name="api", file_path="x.tf",
                      body={"tags": {"Environment": "prod"}})]
    opt = Optimization(title="Right-size api", target_resource="ec2",
                       action="right-size", monthly_saving=300)
    risks = asyncio.run(RiskValidator(llm).validate([opt], res))
    assert risks and risks[0].risk_level.value == "HIGH"
    assert any("prod" in b.lower() for b in risks[0].blockers)
    asyncio.run(llm.aclose())


def test_finops_report_md():
    r = FinOpsReport(
        total_monthly=1000, estimated_saving=300,
        by_service=[CostBucket(service="EC2", region="us-east-1", monthly_usd=600)],
        waste=[WasteFinding(resource_type="ec2", resource_id="i-1", region="us-east-1",
                            monthly_cost=200, reason="idle", severity=Severity.HIGH)],
        opportunities=[Optimization(title="Right-size", target_resource="ec2",
                                    action="right-size", monthly_saving=200)],
        patches=[],
        risks=[],
    )
    md = r.md()
    assert "BillSlayer" in md and "EC2" in md and "Right-size" in md
