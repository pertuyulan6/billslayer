"""WasteDetector — find idle / over-provisioned / abandoned resources.

For real use, this would inspect CloudWatch metrics + EBS volume state via
boto3. For demo / offline use, we operate on a `signals.json` describing
fake utilization data, plus heuristics over the billing dataframe.
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
from ..core.types import WasteFinding, Severity


class WasteDetector:
    def detect(
        self,
        df: pd.DataFrame,
        *,
        signals_path: str | Path | None = None,
    ) -> list[WasteFinding]:
        out: list[WasteFinding] = []

        # 1. NAT GW heuristic — if a 'NatGateway' service line crosses $500/mo,
        #    flag for VPC Gateway Endpoint review.
        if not df.empty:
            nat = df[df["service"].str.contains("NatGateway|NAT Gateway", case=False, na=False)]
            nat_cost = float(nat["cost"].sum())
            if nat_cost > 500:
                out.append(WasteFinding(
                    resource_type="nat-gw", resource_id="nat-aggregate",
                    region=str(nat.iloc[0]["region"]) if len(nat) else "",
                    monthly_cost=nat_cost,
                    reason="NAT Gateway egress exceeds $500/mo — likely public-S3 traffic eligible for Gateway Endpoint",
                    severity=Severity.HIGH,
                ))

        # 2. Signals-driven findings (idle EC2, over-provisioned RDS, etc.)
        if signals_path:
            p = Path(signals_path)
            if p.exists():
                data = json.loads(p.read_text())
                for sig in data.get("idle_ec2", []):
                    out.append(WasteFinding(
                        resource_type="ec2",
                        resource_id=sig["id"],
                        region=sig.get("region", ""),
                        monthly_cost=float(sig.get("monthly_cost", 0)),
                        reason=f"idle EC2 — avg CPU {sig.get('avg_cpu', 0):.1f}% over {sig.get('window_days', 14)}d",
                        severity=Severity.HIGH,
                        evidence=sig,
                    ))
                for sig in data.get("over_provisioned_rds", []):
                    out.append(WasteFinding(
                        resource_type="rds",
                        resource_id=sig["id"],
                        region=sig.get("region", ""),
                        monthly_cost=float(sig.get("monthly_cost", 0)),
                        reason=f"over-provisioned RDS — p95 CPU {sig.get('p95_cpu', 0):.1f}% on {sig.get('class', '')}",
                        severity=Severity.MED,
                        evidence=sig,
                    ))
                for sig in data.get("unattached_ebs", []):
                    out.append(WasteFinding(
                        resource_type="ebs",
                        resource_id=sig["id"],
                        region=sig.get("region", ""),
                        monthly_cost=float(sig.get("monthly_cost", 0)),
                        reason=f"unattached EBS volume detached >{sig.get('detached_days', 30)}d",
                        severity=Severity.MED,
                        evidence=sig,
                    ))
                for sig in data.get("old_snapshots", []):
                    out.append(WasteFinding(
                        resource_type="ebs-snapshot",
                        resource_id=sig["id"],
                        region=sig.get("region", ""),
                        monthly_cost=float(sig.get("monthly_cost", 0)),
                        reason=f"snapshot age {sig.get('age_days', 0)}d, no AMI ref",
                        severity=Severity.LOW,
                        evidence=sig,
                    ))
        return out
