"""
MITS 360° - Sector Index EOD Downloader & Benchmark Parser
Downloads official daily closing values, P/E ratios, and volumes for NIFTY 500
and all 16 Sectoral Indices from official NSE index archives (ind_close_all_ddMMyyyy.csv).
"""

import io
import logging
import requests
import pandas as pd
from datetime import datetime, date
from typing import Dict, List, Any, Optional

from engine.config import (
    DEFAULT_HEADERS,
    REQUEST_TIMEOUT,
    PROCESSED_SECTORS_DIR
)
from engine.db import get_connection, upsert_daily_indices_ohlcv

logger = logging.getLogger(__name__)

# Official Index Name to System Symbol Mapping
INDEX_NAME_MAPPINGS = {
    "Nifty 500": ("NIFTY 500", "BENCHMARK_BROAD"),
    "Nifty 50": ("NIFTY 50", "BENCHMARK_LARGECAP"),
    "Nifty Auto": ("NIFTY AUTO", "SECTOR"),
    "Nifty Bank": ("NIFTY BANK", "SECTOR"),
    "Nifty Financial Services": ("NIFTY FIN SERVICE", "SECTOR"),
    "Nifty FMCG": ("NIFTY FMCG", "SECTOR"),
    "Nifty IT": ("NIFTY IT", "SECTOR"),
    "Nifty Media": ("NIFTY MEDIA", "SECTOR"),
    "Nifty Metal": ("NIFTY METAL", "SECTOR"),
    "Nifty Pharma": ("NIFTY PHARMA", "SECTOR"),
    "Nifty Healthcare": ("NIFTY HEALTHCARE", "SECTOR"),
    "Nifty Healthcare Index": ("NIFTY HEALTHCARE", "SECTOR"),
    "Nifty Realty": ("NIFTY REALTY", "SECTOR"),
    "Nifty Energy": ("NIFTY ENERGY", "SECTOR"),
    "Nifty Infrastructure": ("NIFTY INFRA", "SECTOR"),
    "Nifty Infra": ("NIFTY INFRA", "SECTOR"),
    "Nifty Commodities": ("NIFTY COMMODITIES", "SECTOR"),
    "Nifty Consumer Durables": ("NIFTY CONSUMER DURABLES", "SECTOR"),
    "Nifty PSU Bank": ("NIFTY PSU BANK", "SECTOR"),
    "Nifty Private Bank": ("NIFTY PVT BANK", "SECTOR"),
    "Nifty Oil & Gas": ("NIFTY OIL & GAS", "SECTOR"),
    "Nifty Oil and Gas": ("NIFTY OIL & GAS", "SECTOR")
}


class IndexDownloader:
    """Downloads official daily index closing values from NSE."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def is_date_already_downloaded(self, target_date: date) -> bool:
        """Checks if index closing data for target_date is already stored in CSV or SQLite."""
        csv_path = PROCESSED_SECTORS_DIR / f"daily_indices_{target_date.strftime('%Y%m%d')}.csv"
        if csv_path.exists() and csv_path.stat().st_size > 500:
            return True
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM daily_indices_ohlcv WHERE trade_date = ?;", (target_date.strftime("%Y-%m-%d"),))
            cnt = cursor.fetchone()[0]
            conn.close()
            return cnt >= 15
        except Exception:
            return False

    def download_and_process_date(self, target_date: date) -> Optional[List[Dict[str, Any]]]:
        """
        Downloads ind_close_all_{ddMMyyyy}.csv for target_date,
        extracts Nifty 500 and all 16 sector indices, and stores them in SQLite and CSV.
        """
        if target_date.weekday() >= 5:
            return None

        ddMMyyyy = target_date.strftime("%d%m%Y")
        urls = [
            f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{ddMMyyyy}.csv",
            f"https://archives.nseindia.com/content/indices/ind_close_all_{ddMMyyyy}.csv",
            f"https://www.niftyindices.com/content/indices/ind_close_all_{ddMMyyyy}.csv"
        ]

        csv_content = None
        for url in urls:
            try:
                resp = self.session.get(url, timeout=REQUEST_TIMEOUT)
                if resp.status_code == 200 and len(resp.content) > 500:
                    text = resp.text.strip()
                    # Skip HTML error pages (e.g. 404 disguised as 200 by niftyindices.com)
                    if text.startswith("<!DOCTYPE") or text.startswith("<html") or "Index Name" not in text:
                        continue
                    csv_content = text
                    logger.debug(f"Downloaded ind_close_all from {url}")
                    break
            except Exception as e:
                logger.debug(f"Could not fetch {url}: {e}")

        if not csv_content:
            logger.warning(f"No official Index Close data found for {target_date.strftime('%Y-%m-%d')}")
            return None

        try:
            df = pd.read_csv(io.StringIO(csv_content))
            df.columns = [c.strip() for c in df.columns]

            name_col = None
            for c in df.columns:
                if "index" in c.lower() and "name" in c.lower():
                    name_col = c
                    break

            if not name_col:
                raise ValueError("Index Name column not found in ind_close_all CSV")

            date_str = target_date.strftime("%Y-%m-%d")
            now_str = datetime.utcnow().isoformat()
            records = []

            for _, row in df.iterrows():
                raw_name = str(row[name_col]).strip()
                matched_symbol = None

                for target_name, (sys_symbol, _) in INDEX_NAME_MAPPINGS.items():
                    if raw_name.lower() == target_name.lower():
                        matched_symbol = sys_symbol
                        break

                if not matched_symbol:
                    continue

                def safe_float(val, default=0.0):
                    try:
                        v = str(val).strip().replace(",", "")
                        if v in ["-", "", "nan", "None"]:
                            return default
                        return float(v)
                    except Exception:
                        return default

                def safe_int(val, default=0):
                    try:
                        v = str(val).strip().replace(",", "")
                        if v in ["-", "", "nan", "None"]:
                            return default
                        return int(float(v))
                    except Exception:
                        return default

                rec = {
                    "index_symbol": matched_symbol,
                    "index_name": raw_name,
                    "trade_date": date_str,
                    "open": safe_float(row.get("Open Index Value")),
                    "high": safe_float(row.get("High Index Value")),
                    "low": safe_float(row.get("Low Index Value")),
                    "close": safe_float(row.get("Closing Index Value")),
                    "points_change": safe_float(row.get("Points Change")),
                    "change_pct": safe_float(row.get("Change(%)")),
                    "volume": safe_int(row.get("Volume")),
                    "turnover_cr": safe_float(row.get("Turnover (Rs. Cr.)")),
                    "pe": safe_float(row.get("P/E")),
                    "pb": safe_float(row.get("P/B")),
                    "div_yield": safe_float(row.get("Div Yield")),
                    "created_at": now_str
                }
                records.append(rec)

            if records:
                try:
                    upsert_daily_indices_ohlcv(records)
                except Exception as e:
                    logger.debug(f"DB upsert skipped (in-memory mode or uninitialized db): {e}")

                # Save processed snapshot
                out_path = PROCESSED_SECTORS_DIR / f"daily_indices_{target_date.strftime('%Y%m%d')}.csv"
                pd.DataFrame(records).to_csv(out_path, index=False)

                logger.info(f"Successfully processed {len(records)} official index closing prices for {date_str}.")
                return records

        except Exception as e:
            logger.error(f"Error parsing ind_close_all for {target_date}: {e}")

        return None
