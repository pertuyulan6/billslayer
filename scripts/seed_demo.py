"""Seed a fake AWS billing CSV + matching Terraform repo + utilization signals.

Usage:
    python -m billslayer.scripts.seed_demo --out ./demo
"""
from __future__ import annotations
import argparse
import json
import os
import textwrap
from pathlib import Path
import csv
import random


def write_bill(p: Path, n_lines: int = 800) -> None:
    rng = random.Random(42)
    services = [
        ("Amazon Elastic Compute Cloud - Compute", 6200, "us-east-1"),
        ("Amazon Relational Database Service",      2800, "us-east-1"),
        ("Amazon Virtual Private Cloud - NatGateway", 1900, "us-east-1"),
        ("Amazon Simple Storage Service",            1100, "us-east-1"),
        ("Amazon Elastic Block Store",                450, "us-east-1"),
        ("AWS Data Transfer",                         800, "us-east-1"),
        ("Amazon CloudWatch",                         300, "us-east-1"),
        ("AWS Lambda",                                160, "us-east-1"),
    ]
    rows = []
    for svc, monthly_total, region in services:
        # split monthly_total into n_lines/len(services) random rows
        per_service = max(1, n_lines // len(services))
        remaining = float(monthly_total)
        for i in range(per_service):
            cost = round(rng.uniform(0.5, 2.0) * (remaining / max(1, per_service - i)), 4)
            cost = min(cost, remaining)
            remaining -= cost
            rows.append({
                "lineItem/UsageStartDate": f"2026-04-{rng.randint(1,28):02d}",
                "product/ProductName": svc,
                "product/region": region,
                "lineItem/UsageType": f"BoxUsage:{svc[:8]}",
                "lineItem/UnblendedCost": f"{cost:.4f}",
                "lineItem/UsageAccountId": "123456789012",
                "resourceTags/user:Environment": rng.choice(["prod", "dev", "staging"]),
            })
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def write_tf(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "ec2.tf").write_text(textwrap.dedent('''
        resource "aws_instance" "api_server" {
          ami           = "ami-0123456789abcdef0"
          instance_type = "m5.2xlarge"
          tags = {
            Name        = "api-server"
            Environment = "prod"
          }
        }

        resource "aws_instance" "batch_worker_a" {
          ami           = "ami-0123456789abcdef0"
          instance_type = "m5.2xlarge"
          tags = {
            Name        = "batch-worker-a"
            Environment = "dev"
          }
        }

        resource "aws_instance" "batch_worker_b" {
          ami           = "ami-0123456789abcdef0"
          instance_type = "m5.xlarge"
          tags = {
            Name        = "batch-worker-b"
            Environment = "dev"
          }
        }
    ''').lstrip())
    (root / "rds.tf").write_text(textwrap.dedent('''
        resource "aws_db_instance" "analytics" {
          identifier        = "analytics"
          instance_class    = "db.r5.4xlarge"
          allocated_storage = 200
          engine            = "postgres"
          tags = {
            Environment = "staging"
          }
        }
    ''').lstrip())
    (root / "networking.tf").write_text(textwrap.dedent('''
        resource "aws_nat_gateway" "primary" {
          allocation_id = "eipalloc-abc"
          subnet_id     = "subnet-abc"
        }
    ''').lstrip())


def write_signals(p: Path) -> None:
    payload = {
        "idle_ec2": [
            {"id": "i-aaaaaaaa", "region": "us-east-1", "monthly_cost": 230.0,
             "avg_cpu": 3.1, "window_days": 14},
            {"id": "i-bbbbbbbb", "region": "us-east-1", "monthly_cost": 230.0,
             "avg_cpu": 4.2, "window_days": 14},
        ],
        "over_provisioned_rds": [
            {"id": "analytics", "region": "us-east-1", "monthly_cost": 920.0,
             "p95_cpu": 28.0, "class": "db.r5.4xlarge"},
        ],
        "unattached_ebs": [
            {"id": "vol-1111", "region": "us-east-1", "monthly_cost": 12.0, "detached_days": 65},
            {"id": "vol-2222", "region": "us-east-1", "monthly_cost": 8.0, "detached_days": 90},
        ],
        "old_snapshots": [
            {"id": "snap-aaa", "region": "us-east-1", "monthly_cost": 6.0, "age_days": 180},
        ],
    }
    p.write_text(json.dumps(payload, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./demo")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    write_bill(out / "bill_apr.csv")
    write_tf(out / "infra")
    write_signals(out / "signals.json")

    print(f"seeded {out}/")
    for f in sorted(out.rglob("*")):
        if f.is_file():
            print(f"  {f.relative_to(out)} ({os.path.getsize(f)} bytes)")


if __name__ == "__main__":
    main()
