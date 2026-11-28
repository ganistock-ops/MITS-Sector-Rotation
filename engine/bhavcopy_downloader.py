"""
MITS 360° - EOD Bhavcopy Downloader & Universal Parser
Downloads official daily NSE Bhavcopy files, supports current NSE UDiFF format,
enriches with delivery data, validates equity records, and avoids duplicate downloads.
"""

import os
import io
import csv
import zipfile
import hashlib
import logging
import time
from datetime import datetime, date, timedelta
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path
import pandas as pd
import requests

from engine.config import (
    URL_UDIFF_BHAVCOPY_TEMPLATE,
    URL_SEC_BHAVDATA_TEMPLATE,
    URL_TRADITIONAL_BHAVCOPY_TEMPLATE,
    DEFAULT_HEADERS,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
    RETRY_BACKOFF,
    RAW_BHAVCOPY_DIR,
    PROCESSED_STOCKS_DIR,
    LOGS_DIR
)
from engine.db import (
    get_connection,
    record_bhavcopy_download,
    upsert_daily_ohlcv,
    log_data_quality
)

logger = logging.getLogger(__name__)

# File logger for download audit
log_file = LOGS_DIR / "bhavcopy_downloads.log"
file_handler = logging.FileHandler(log_file, encoding="utf-8")
file_handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s"))
logger.addHandler(file_handler)


class BhavcopyDownloader:
    """Manages robust downloading, parsing, and storing of daily NSE Bhavcopy files."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def is_date_already_downloaded(self, target_date: date) -> bool:
        """Checks if a given trading date has already been successfully stored in CSV or database."""
        csv_path = PROCESSED_STOCKS_DIR / f"daily_bhavcopy_{target_date.strftime('%Y%m%d')}.csv"
        if csv_path.exists() and csv_path.stat().st_size > 1000:
            return True
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM bhavcopy_downloads WHERE trade_date = ? AND status = 'SUCCESS'",
                           (target_date.strftime("%Y-%m-%d"),))
            row = cursor.fetchone()
            conn.close()
            return row is not None
        except Exception:
            return False

    def download_url_with_retry(self, url: str) -> Optional[bytes]:
        """Downloads binary content from a URL with exponential backoff retries."""
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = self.session.get(url, timeout=REQUEST_TIMEOUT)
                if resp.status_code == 200 and len(resp.content) > 1000:
                    return resp.content
                elif resp.status_code == 404:
                    logger.debug(f"File not found (404) at {url}")
                    return None
                else:
                    logger.warning(f"Attempt {attempt}: Status {resp.status_code} for {url}")
            except Exception as e:
                logger.warning(f"Attempt {attempt} connection error for {url}: {e}")

            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF * attempt)

        return None

    def fetch_delivery_data(self, target_date: date) -> Optional[pd.DataFrame]:
        """
        Attempts to fetch security-wise delivery data from sec_bhavdata_full_{ddMMyyyy}.csv.
        Returns DataFrame with columns ['SYMBOL', 'DELIV_QTY', 'DELIV_PER'].
        """
        ddMMyyyy = target_date.strftime("%d%m%Y")
        url = URL_SEC_BHAVDATA_TEMPLATE.format(ddMMyyyy=ddMMyyyy)
        content = self.download_url_with_retry(url)

        if not content:
            return None

        try:
            df = pd.read_csv(io.StringIO(content.decode("utf-8", errors="ignore")))
            df.columns = [c.strip().upper() for c in df.columns]

            if "SYMBOL" in df.columns and "DELIV_QTY" in df.columns:
                df["SYMBOL"] = df["SYMBOL"].astype(str).str.strip().str.upper()
                df["DELIV_QTY"] = pd.to_numeric(df["DELIV_QTY"].astype(str).str.replace("-", "0"), errors="coerce").fillna(0)
                if "DELIV_PER" in df.columns:
                    df["DELIV_PER"] = pd.to_numeric(df["DELIV_PER"].astype(str).str.replace("-", "0"), errors="coerce").fillna(0)
                else:
                    df["DELIV_PER"] = 0.0

                return df[["SYMBOL", "DELIV_QTY", "DELIV_PER"]].drop_duplicates(subset=["SYMBOL"])
        except Exception as e:
            logger.warning(f"Could not parse delivery data for {target_date}: {e}")

        return None

    def parse_udiff_bhavcopy(self, csv_content: str, target_date: date,
                             delivery_df: Optional[pd.DataFrame] = None) -> Tuple[List[Dict[str, Any]], int]:
        """
        Parses official NSE UDiFF Bhavcopy CSV (BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv).
        Returns: (parsed_records_list, total_raw_count)
        """
        df = pd.read_csv(io.StringIO(csv_content))
        total_raw = len(df)
        df.columns = [c.strip() for c in df.columns]

        # Field validation for UDiFF standard
        required_fields = ["TradDt", "TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol"]
        for rf in required_fields:
            if rf not in df.columns:
                raise ValueError(f"UDiFF Bhavcopy missing essential column: '{rf}'")

        # Filter equity series: EQ, BE, SM (ignore bonds/rights/derivative series)
        eq_series = {"EQ", "BE", "SM"}
        df = df[df["SctySrs"].astype(str).str.strip().isin(eq_series)]

        # Merge with delivery dataframe if available
        if delivery_df is not None and not delivery_df.empty:
            df["TckrSymb_clean"] = df["TckrSymb"].astype(str).str.strip().str.upper()
            df = df.merge(delivery_df, left_on="TckrSymb_clean", right_on="SYMBOL", how="left")

        date_str = target_date.strftime("%Y-%m-%d")
        now_str = datetime.utcnow().isoformat()
        records = []

        for _, row in df.iterrows():
            sym = str(row["TckrSymb"]).strip().upper()
            if not sym or sym == "NAN":
                continue

            try:
                opn = float(row["OpnPric"])
                hgh = float(row["HghPric"])
                low = float(row["LwPric"])
                cls = float(row["ClsPric"])
                prev_cls = float(row.get("PrvsClsgPric", 0.0)) if pd.notna(row.get("PrvsClsgPric")) else cls
                vol = int(float(row.get("TtlTradgVol", 0)))
                turnover = float(row.get("TtlTrfVal", 0.0)) if pd.notna(row.get("TtlTrfVal")) else 0.0
                num_trades = int(float(row.get("TtlNbOfTxsExctd", 0))) if pd.notna(row.get("TtlNbOfTxsExctd")) else 0

                deliv_qty = int(row.get("DELIV_QTY", 0)) if pd.notna(row.get("DELIV_QTY")) else None
                deliv_pct = float(row.get("DELIV_PER", 0.0)) if pd.notna(row.get("DELIV_PER")) else None

                # OHLC Sanity Check: Open, High, Low, Close must be positive
                if opn <= 0 or hgh <= 0 or low <= 0 or cls <= 0:
                    continue

                rec = {
                    "symbol": sym,
                    "trade_date": date_str,
                    "series": str(row.get("SctySrs", "EQ")).strip(),
                    "open": round(opn, 2),
                    "high": round(hgh, 2),
                    "low": round(low, 2),
                    "close": round(cls, 2),
                    "prev_close": round(prev_cls, 2),
                    "volume": vol,
                    "turnover": round(turnover, 2),
                    "num_trades": num_trades,
                    "delivery_qty": deliv_qty,
                    "delivery_pct": deliv_pct,
                    "data_format": "UDIFF",
                    "created_at": now_str
                }
                records.append(rec)
            except (ValueError, TypeError) as err:
                continue

        return records, total_raw

    def parse_classic_bhavcopy(self, csv_content: str, target_date: date,
                               delivery_df: Optional[pd.DataFrame] = None) -> Tuple[List[Dict[str, Any]], int]:
        """
        Parses classic / historical NSE Bhavcopy (cmDDMMMYYYYbhav.csv).
        Returns: (parsed_records_list, total_raw_count)
        """
        df = pd.read_csv(io.StringIO(csv_content))
        total_raw = len(df)
        df.columns = [c.strip().upper() for c in df.columns]

        # Filter equity series
        if "SERIES" in df.columns:
            df = df[df["SERIES"].isin(["EQ", "BE", "SM"])]

        if delivery_df is not None and not delivery_df.empty:
            df["SYMBOL_clean"] = df["SYMBOL"].astype(str).str.strip().str.upper()
            df = df.merge(delivery_df, left_on="SYMBOL_clean", right_on="SYMBOL", how="left")

        date_str = target_date.strftime("%Y-%m-%d")
        now_str = datetime.utcnow().isoformat()
        records = []

        for _, row in df.iterrows():
            sym = str(row.get("SYMBOL", "")).strip().upper()
            if not sym or sym == "NAN":
                continue

            try:
                opn = float(row.get("OPEN", 0))
                hgh = float(row.get("HIGH", 0))
                low = float(row.get("LOW", 0))
                cls = float(row.get("CLOSE", 0))
                prev_cls = float(row.get("PREVCLOSE", cls))
                vol = int(float(row.get("TOTTRDQTY", 0)))
                turnover = float(row.get("TOTTRDVAL", 0.0))
                num_trades = int(float(row.get("TOTALTRADES", 0))) if pd.notna(row.get("TOTALTRADES")) else 0

                deliv_qty = int(row.get("DELIV_QTY", 0)) if pd.notna(row.get("DELIV_QTY")) else None
                deliv_pct = float(row.get("DELIV_PER", 0.0)) if pd.notna(row.get("DELIV_PER")) else None

                if opn <= 0 or hgh <= 0 or low <= 0 or cls <= 0:
                    continue

                rec = {
                    "symbol": sym,
                    "trade_date": date_str,
                    "series": str(row.get("SERIES", "EQ")).strip(),
                    "open": round(opn, 2),
                    "high": round(hgh, 2),
                    "low": round(low, 2),
                    "close": round(cls, 2),
                    "prev_close": round(prev_cls, 2),
                    "volume": vol,
                    "turnover": round(turnover, 2),
                    "num_trades": num_trades,
                    "delivery_qty": deliv_qty,
                    "delivery_pct": deliv_pct,
                    "data_format": "CLASSIC",
                    "created_at": now_str
                }
                records.append(rec)
            except Exception:
                continue

        return records, total_raw

    def download_and_process_date(self, target_date: date, force: bool = False) -> Optional[Dict[str, Any]]:
        """
        Executes full download, parsing, validation and database storage for a specific date.
        """
        # Skip weekends
        if target_date.weekday() >= 5:
            logger.info(f"Skipping weekend: {target_date} ({target_date.strftime('%A')})")
            return None

        date_str = target_date.strftime("%Y-%m-%d")

        # Check if already processed
        if not force and self.is_date_already_downloaded(target_date):
            daily_csv_path = PROCESSED_STOCKS_DIR / f"daily_bhavcopy_{target_date.strftime('%Y%m%d')}.csv"
            clean_records = []
            if daily_csv_path.exists():
                try:
                    clean_records = pd.read_csv(daily_csv_path).to_dict("records")
                except Exception as e:
                    logger.debug(f"Could not read cached bhavcopy CSV {daily_csv_path}: {e}")
            logger.info(f"Date {date_str} already processed. Loaded {len(clean_records)} cached equity records.")
            return {
                "trade_date": date_str,
                "status": "ALREADY_EXISTS",
                "equity_records": len(clean_records),
                "clean_records": clean_records
            }

        logger.info(f"Downloading EOD Bhavcopy for {date_str}...")

        # Optional delivery data fetch
        delivery_df = self.fetch_delivery_data(target_date)

        # 1. Try UDiFF Bhavcopy (Current Standard)
        udiff_str = target_date.strftime("%Y%m%d")
        udiff_url = URL_UDIFF_BHAVCOPY_TEMPLATE.format(date_str=udiff_str)
        zip_bytes = self.download_url_with_retry(udiff_url)

        records = []
        total_raw = 0
        file_format = "UDIFF"
        saved_file_name = f"BhavCopy_NSE_CM_0_0_0_{udiff_str}_F_0000.csv.zip"
        raw_zip_path = RAW_BHAVCOPY_DIR / saved_file_name

        if zip_bytes:
            with open(raw_zip_path, "wb") as f:
                f.write(zip_bytes)
            checksum = hashlib.sha256(zip_bytes).hexdigest()

            # Extract CSV from ZIP
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
                csv_names = [n for n in z.namelist() if n.endswith(".csv")]
                if not csv_names:
                    raise ValueError(f"No CSV found in UDiFF zip for {date_str}")
                with z.open(csv_names[0]) as csv_file:
                    csv_text = csv_file.read().decode("utf-8", errors="ignore")
                    records, total_raw = self.parse_udiff_bhavcopy(csv_text, target_date, delivery_df)
        else:
            # 2. Fallback to Traditional Bhavcopy
            year = target_date.strftime("%Y")
            month_str = target_date.strftime("%b").upper()
            ddMMMyyyy = target_date.strftime("%d%b%Y").upper()
            trad_url = URL_TRADITIONAL_BHAVCOPY_TEMPLATE.format(year=year, month_str=month_str, ddMMMyyyy=ddMMMyyyy)
            zip_bytes = self.download_url_with_retry(trad_url)

            if zip_bytes:
                file_format = "CLASSIC"
                saved_file_name = f"cm{ddMMMyyyy}bhav.csv.zip"
                raw_zip_path = RAW_BHAVCOPY_DIR / saved_file_name
                with open(raw_zip_path, "wb") as f:
                    f.write(zip_bytes)
                checksum = hashlib.sha256(zip_bytes).hexdigest()

                with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
                    csv_names = [n for n in z.namelist() if n.endswith(".csv")]
                    with z.open(csv_names[0]) as csv_file:
                        csv_text = csv_file.read().decode("utf-8", errors="ignore")
                        records, total_raw = self.parse_classic_bhavcopy(csv_text, target_date, delivery_df)
            else:
                logger.warning(f"No Bhavcopy available for {date_str} (Market holiday or file not published yet).")
                return None

        if not records:
            logger.warning(f"No valid equity records parsed for {date_str}")
            return None

        # Store in SQLite database (safe if ephemeral table not yet initialized)
        inserted_count = 0
        try:
            inserted_count = upsert_daily_ohlcv(records)
        except Exception as e:
            logger.debug(f"DB upsert_daily_ohlcv skipped (ephemeral/uninitialized DB): {e}")

        # Record download audit (safe if ephemeral table not yet initialized)
        try:
            record_bhavcopy_download(
                trade_date=date_str,
                file_name=saved_file_name,
                file_format=file_format,
                record_count=total_raw,
                eq_record_count=len(records),
                file_size=len(zip_bytes),
                status="SUCCESS",
                checksum=checksum
            )
        except Exception as e:
            logger.debug(f"DB record_bhavcopy_download skipped (ephemeral/uninitialized DB): {e}")

        # Save processed daily CSV snapshot
        daily_csv_path = PROCESSED_STOCKS_DIR / f"daily_bhavcopy_{target_date.strftime('%Y%m%d')}.csv"
        pd.DataFrame(records).to_csv(daily_csv_path, index=False)

        logger.info(f"Successfully processed {date_str}: {len(records)} equity records stored (Format: {file_format}).")
        return {
            "trade_date": date_str,
            "format": file_format,
            "total_raw": total_raw,
            "equity_records": len(records),
            "stored_count": inserted_count,
            "checksum": checksum,
            "clean_records": records
        }
