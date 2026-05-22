"""CostAnalyzer — cluster a billing dataframe into per-service buckets."""
from __future__ import annotations
import pandas as pd
from ..core.billing import cluster_by_service, total
from ..core.types import CostBucket


class CostAnalyzer:
    def analyze(self, df: pd.DataFrame) -> tuple[float, list[CostBucket]]:
        return total(df), cluster_by_service(df)
