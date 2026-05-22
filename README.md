# BillSlayer — Cloud Cost FinOps Agent

Multi-agent cost optimizer untuk AWS/GCP. Connect billing → 5 agent: **CostAnalyzer**, **WasteDetector**, **OptimizationPlanner**, **IaCMigrator**, **RiskValidator**. Output: Terraform PR + estimasi saving $X/bulan.

## Why

Cloud bill bengkak. Manual audit makan minggu. Existing tool (Cloudability, Vantage) kasih dashboard tapi ngga ngeluarin Terraform diff. BillSlayer ngerjain end-to-end: dari CSV billing sampe PR siap merge.

## Flow

```
Billing CSV / API + Terraform repo
       │
       ▼
  CostAnalyzer       (cluster spend per service+region+tag)
       │
       ▼
  WasteDetector      (idle EC2, over-provisioned RDS, unused EBS,
                      expensive egress, abandoned snapshot, NAT GW spike)
       │
       ▼
  OptimizationPlanner (right-size, RI/SP buy, spot conversion, S3 IA)
       │
       ▼
  IaCMigrator        (gen Terraform diff against actual repo)
       │
       ▼
  RiskValidator      (cek dependency: prod vs dev, blast radius,
                      revert plan)
       │
       ▼
  PR + Saving Report ($X/mo, payback in N days)
```

## Stack

- Python 3.12 + FastAPI + Typer
- pandas (cost analytics) + boto3 / google-cloud-billing
- python-hcl2 + lark (Terraform parser)
- LLM: MiMo / Claude / GPT (configurable)
- Tests: pytest

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Analyze AWS bill
python -m billslayer analyze --bill ./bill_oct.csv --provider aws

# Audit Terraform repo against bill
python -m billslayer audit --bill ./bill_oct.csv --tf ./infra

# Generate optimization PR
python -m billslayer optimize --bill ./bill_oct.csv --tf ./infra --output ./savings.md
```

## Demo output

```
$ billslayer audit --bill bill_oct.csv --tf infra/

→ CostAnalyzer:
   Total: $14,250 / month
   Top: EC2 ($6.2K) · RDS ($2.8K) · NAT GW ($1.9K) · S3 ($1.1K)
→ WasteDetector:
   • 8 idle EC2 (avg CPU < 5% over 14d): $1,840/mo
   • 2 over-provisioned RDS (db.r5.4xlarge, p95 < 30%): $920/mo
   • NAT GW egress to public S3: switch to Gateway Endpoint = $720/mo
   • 47 unattached EBS volumes: $310/mo
   • 12 EBS snapshots > 90d: $145/mo
→ OptimizationPlanner:
   • Right-size 8 EC2 to t3.medium (70% saving)
   • Right-size RDS to db.r5.large (60% saving)
   • Add VPC S3 Gateway Endpoint (1 LOC Terraform)
   • Buy 1y Compute Savings Plan covering steady baseline = 21% off
→ IaCMigrator:
   patched files: terraform/ec2.tf, terraform/rds.tf, terraform/networking.tf
   diff: +47 / -23 lines
→ RiskValidator:
   ⚠ EC2 i-abc tagged 'prod' — flagged for manual review
   ✅ Other 7 EC2 are dev/staging — safe to right-size
   ✅ Revert plan: terraform apply -var=size=large

📊 Estimated saving: $3,935 / month ($47K / year)
   Payback: instant (no upfront)
   PR drafted at: ./infra/savings.patch
```

## Layout

```
billslayer/
├── agents/
│   ├── cost_analyzer.py
│   ├── waste_detector.py
│   ├── optimization_planner.py
│   ├── iac_migrator.py
│   └── risk_validator.py
├── core/
│   ├── llm.py
│   ├── billing.py        # AWS CUR / GCP billing CSV parser
│   ├── terraform.py      # HCL parser + diff generator
│   └── types.py
├── pipeline.py
├── server.py
├── cli.py
└── tests/
```

## Config

`.env`:
```
LLM_PROVIDER=mimo
LLM_API_KEY=...
LLM_BASE_URL=https://api.xiaomimimo.com/v1
LLM_MODEL=mimo-large

AWS_REGION=us-east-1
COST_CURRENCY=USD
```

## License

MIT
