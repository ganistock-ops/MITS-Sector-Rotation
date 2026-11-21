"""
MITS 360° - NSE 500 Universe Engine
Downloads, extracts, deduplicates, validates, and tracks constituent additions/removals
for the Nifty 500 universe from official NSE index publications.
"""

import os
import json
import logging
import requests
import pandas as pd
from typing import Dict, List, Set, Any, Optional
from datetime import datetime
from pathlib import Path

from engine.config import (
    URL_NIFTY500_CSV,
    URL_NIFTY500_BACKUP,
    DEFAULT_HEADERS,
    REQUEST_TIMEOUT,
    UNIVERSE_DIR
)
from engine.db import get_connection, upsert_stocks
from engine.sector_mapper import SectorMapper

logger = logging.getLogger(__name__)


class UniverseEngine:
    """Manages the official Nifty 500 constituent universe and changes."""

    def __init__(self):
        self.sector_mapper = SectorMapper()
        self.current_universe: List[Dict[str, Any]] = []

    def download_nifty500_list(self) -> pd.DataFrame:
        """
        Downloads official Nifty 500 constituent CSV file.
        Tries primary NSE archives URL, then fallback niftyindices URL.
        """
        urls = [URL_NIFTY500_CSV, URL_NIFTY500_BACKUP]
        df = None

        for url in urls:
            try:
                logger.info(f"Downloading Nifty 500 constituent list from {url}...")
                resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=REQUEST_TIMEOUT)
                if resp.status_code == 200:
                    # Parse CSV from response content
                    import io
                    df = pd.read_csv(io.StringIO(resp.text))
                    logger.info(f"Successfully downloaded {len(df)} records from {url}")
                    break
                else:
                    logger.warning(f"Download returned status {resp.status_code} from {url}")
            except Exception as e:
                logger.warning(f"Error fetching from {url}: {e}")

        if df is None or df.empty:
            # Check if a previously cached universe CSV exists locally
            cached_path = UNIVERSE_DIR / "nifty500_universe_latest.csv"
            if cached_path.exists():
                logger.info(f"Loading local cached universe from {cached_path}")
                df = pd.read_csv(cached_path)
            else:
                raise RuntimeError("Failed to obtain Nifty 500 constituent list from official sources.")

        return df

    def process_and_validate_universe(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Cleans, standardizes, deduplicates, and validates Nifty 500 constituents.
        Detects additions and removals against previous state.
        """
        # Standardize column headers
        col_map = {}
        for c in df.columns:
            clean_c = c.strip().lower()
            if "symbol" in clean_c:
                col_map[c] = "symbol"
            elif "company" in clean_c:
                col_map[c] = "company_name"
            elif "industry" in clean_c:
                col_map[c] = "industry"
            elif "series" in clean_c:
                col_map[c] = "series"
            elif "isin" in clean_c:
                col_map[c] = "isin"

        df = df.rename(columns=col_map)

        required_cols = ["symbol", "company_name", "industry"]
        for rc in required_cols:
            if rc not in df.columns:
                raise ValueError(f"Required column '{rc}' missing in Nifty 500 CSV. Columns present: {df.columns.tolist()}")

        # Clean string columns and deduplicate
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
        df["company_name"] = df["company_name"].astype(str).str.strip()
        df["industry"] = df["industry"].astype(str).str.strip()
        if "series" in df.columns:
            df["series"] = df["series"].astype(str).str.strip().str.upper()
        else:
            df["series"] = "EQ"
        if "isin" in df.columns:
            df["isin"] = df["isin"].astype(str).str.strip().str.upper()
        else:
            df["isin"] = ""

        # Remove invalid or blank symbols
        df = df[df["symbol"].str.len() > 0]

        # Deduplication check
        initial_count = len(df)
        df = df.drop_duplicates(subset=["symbol"], keep="first")
        dedup_count = len(df)
        if dedup_count < initial_count:
            logger.warning(f"Deduplicated {initial_count - dedup_count} duplicate symbols from Nifty 500.")

        # Validate constituent count
        # Nifty 500 is officially 500 constituents (occasionally 501 during dual-class share transitions)
        if dedup_count < 490 or dedup_count > 510:
            logger.warning(f"Unexpected Nifty 500 constituent count: {dedup_count} (expected ~500)")

        # Detect Changes against previous snapshot
        current_symbols: Set[str] = set(df["symbol"].tolist())
        previous_symbols: Set[str] = set()

        prev_csv_path = UNIVERSE_DIR / "nifty500_universe_latest.csv"
        if prev_csv_path.exists():
            try:
                prev_df = pd.read_csv(prev_csv_path)
                if "symbol" in prev_df.columns:
                    previous_symbols = set(prev_df["symbol"].astype(str).str.strip().str.upper().tolist())
            except Exception as e:
                logger.warning(f"Could not read previous universe for change comparison: {e}")

        added_symbols = list(current_symbols - previous_symbols) if previous_symbols else []
        removed_symbols = list(previous_symbols - current_symbols) if previous_symbols else []

        # Convert DataFrame to records list
        now_str = datetime.utcnow().isoformat()
        records = []
        for _, row in df.iterrows():
            rec = {
                "symbol": row["symbol"],
                "company_name": row["company_name"],
                "industry": row["industry"],
                "series": row.get("series", "EQ"),
                "isin": row.get("isin", ""),
                "is_nifty500": 1,
                "status": "ACTIVE",
                "date_added": now_str,
                "last_updated": now_str
            }
            records.append(rec)

        self.current_universe = records

        # Run Sector Mapping Engine on these records (maps and upserts stocks to SQLite)
        mapping_result = self.sector_mapper.build_and_save_mappings(records)

        # Mark removed symbols in database if any
        if removed_symbols:
            conn = get_connection()
            conn.execute(f"""
                UPDATE stocks_universe
                SET is_nifty500 = 0, status = 'REMOVED', date_removed = ?
                WHERE symbol IN ({','.join(['?']*len(removed_symbols))});
            """, [now_str] + removed_symbols)
            conn.commit()
            conn.close()

        # Save Universe Files
        # 1. Latest CSV snapshot
        df_out = pd.DataFrame(records)
        df_out.to_csv(UNIVERSE_DIR / "nifty500_universe_latest.csv", index=False)

        # 2. Latest JSON snapshot
        with open(UNIVERSE_DIR / "nifty500_universe_latest.json", "w", encoding="utf-8") as f:
            json.dump({
                "metadata": {
                    "total_constituents": len(records),
                    "deduplicated_count": dedup_count,
                    "updated_at": now_str,
                    "added_count": len(added_symbols),
                    "removed_count": len(removed_symbols),
                    "verified_sector_count": mapping_result["verified_count"],
                    "unmapped_sector_count": mapping_result["unmapped_count"]
                },
                "added_constituents": added_symbols,
                "removed_constituents": removed_symbols,
                "constituents": records
            }, f, indent=2)

        # 3. Log additions and removals
        if added_symbols or removed_symbols:
            changes_path = UNIVERSE_DIR / "universe_changes.json"
            history = []
            if changes_path.exists():
                try:
                    with open(changes_path, "r", encoding="utf-8") as f:
                        history = json.load(f)
                except Exception:
                    pass
            history.append({
                "timestamp": now_str,
                "added": added_symbols,
                "removed": removed_symbols,
                "total_count": len(records)
            })
            with open(changes_path, "w", encoding="utf-8") as f:
                json.dump(history, f, indent=2)

        return {
            "total_constituents": len(records),
            "added_count": len(added_symbols),
            "removed_count": len(removed_symbols),
            "added_symbols": added_symbols,
            "removed_symbols": removed_symbols,
            "mapping_stats": mapping_result
        }

    def run(self) -> Dict[str, Any]:
        """Executes the full universe collection, cleaning, mapping and storage pipeline."""
        df_raw = self.download_nifty500_list()
        result = self.process_and_validate_universe(df_raw)
        logger.info(f"Universe Engine completed: {result['total_constituents']} stocks processed and validated.")
        return result
