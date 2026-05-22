"""Billing CSV / API parser — supports AWS CUR, GCP billing export, raw Cost Explorer."""
from __future__ import annotations
import pandas as pd
from pathlib import Path
from .types import CostBucket


# Common AWS CUR columns (any of these resolves to the standard one)
AWS_COL_MAP = {
    "service": ["product/ProductName", "lineItem/ProductCode", "service",
                "Service", "ProductName"],
    "cost":    ["lineItem/UnblendedCost", "cost", "Cost", "UnblendedCost",
                "TotalCost", "amortized_cost"],
    "region":  ["product/region", "region", "Region", "lineItem/UsageType"],
    "usage":   ["lineItem/UsageType", "usage_type", "UsageType"],
    "account": ["lineItem/UsageAccountId", "account_id", "AccountId"],
    "tag":     ["resourceTags/user:Environment", "tags.Environment",
                "Environment", "env"],
    "date":    ["lineItem/UsageStartDate", "date", "Date", "UsageStart"],
}


def _pick(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def parse_aws_cur(csv_path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path, low_memory=False)
    out = pd.DataFrame()
    for std_col, candidates in AWS_COL_MAP.items():
        c = _pick(df, candidates)
        if c is None:
            out[std_col] = "" if std_col != "cost" else 0.0
        else:
            out[std_col] = df[c]
    out["cost"] = pd.to_numeric(out["cost"], errors="coerce").fillna(0.0)
    out["service"] = out["service"].astype(str).fillna("")
    out["region"] = out["region"].astype(str).fillna("")
    return out


def cluster_by_service(df: pd.DataFrame) -> list[CostBucket]:
    if df.empty:
        return []
    g = df.groupby(["service", "region"], dropna=False).agg(
        monthly_usd=("cost", "sum"),
        line_count=("cost", "count"),
    ).reset_index()
    g = g.sort_values("monthly_usd", ascending=False)
    out = []
    for _, row in g.iterrows():
        out.append(CostBucket(
            service=str(row["service"]),
            region=str(row["region"]),
            monthly_usd=float(row["monthly_usd"]),
            daily_usd=float(row["monthly_usd"]) / 30.0,
            line_count=int(row["line_count"]),
        ))
    return out


def total(df: pd.DataFrame) -> float:
    return float(df["cost"].sum()) if not df.empty else 0.0
