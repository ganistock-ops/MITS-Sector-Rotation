"""
MITS 360° - Ephemeral Data Downloader & Parquet Caching Engine
Part of the Lightweight Ephemeral Working-Data Architecture:
- Batched Yahoo Finance download for Nifty 500 historical OHLCV (~2 years).
- Retains exactly the latest 260 verified trading sessions.
- Downloads official NSE EOD Bhavcopy to synchronize settled closing prices and delivery metrics.
- Assembles official NSE Sectoral Indices and NIFTY 500 benchmark history (260 sessions).
- Stores ephemeral data in temporary Parquet cache (stocks_ohlcv.parquet, indices_ohlcv.parquet).
- Completely eliminates the need to upload a permanent 120MB+ SQLite database to GitHub.
"""

import os
import time
import logging
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import List, Dict, Tuple, Any, Optional
import pandas as pd
import numpy as np
import yfinance as yf

from engine.config import DATA_DIR, UNIVERSE_DIR, PROCESSED_SECTORS_DIR
from engine.bhavcopy_downloader import BhavcopyDownloader
from engine.index_downloader import IndexDownloader

logger = logging.getLogger(__name__)

CACHE_DIR = DATA_DIR / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

STOCKS_PARQUET_PATH = CACHE_DIR / "stocks_ohlcv.parquet"
INDICES_PARQUET_PATH = CACHE_DIR / "indices_ohlcv.parquet"
BHAVCOPY_CSV_PATH = CACHE_DIR / "latest_bhavcopy.csv"


class EphemeralDataDownloader:
    """Manages ephemeral multi-source data ingestion, batching, synchronization, and Parquet caching."""

    def __init__(self, target_sessions: int = 260, batch_size: int = 50):
        self.target_sessions = target_sessions
        self.batch_size = batch_size
        self.bhavcopy_downloader = BhavcopyDownloader()
        self.index_downloader = IndexDownloader()

    def load_universe_symbols(self) -> List[str]:
        """Loads Nifty 500 active stock universe symbols."""
        universe_csv = UNIVERSE_DIR / "nifty500_universe_latest.csv"
        if universe_csv.exists():
            df = pd.read_csv(universe_csv)
            symbols = df["symbol"].dropna().str.strip().str.upper().tolist()
            return sorted(list(set(symbols)))
        else:
            raise FileNotFoundError(f"Universe file not found: {universe_csv}")

    def download_stocks_historical_ohlcv(self, symbols: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Downloads ~2 years of daily OHLCV data for all Nifty 500 stocks in batches of ~50.
        Reshapes into a unified DataFrame: [symbol, trade_date, open, high, low, close, prev_close, volume, turnover].
        Filters to retain the latest target_sessions (260 sessions).
        """
        if symbols is None:
            symbols = self.load_universe_symbols()

        total_symbols = len(symbols)
        logger.info(f"Downloading historical OHLCV for {total_symbols} Nifty 500 stocks in batches of {self.batch_size}...")
        start_time = time.time()

        # Batch symbols into chunks of batch_size
        batches = [symbols[i:i + self.batch_size] for i in range(0, total_symbols, self.batch_size)]
        all_records = []
        failed_symbols = []

        for b_idx, batch in enumerate(batches, 1):
            tickers = [f"{s}.NS" for s in batch]
            logger.info(f"Fetching Batch {b_idx}/{len(batches)} ({len(tickers)} symbols)...")
            try:
                # yfinance download with threads enabled
                df_batch = yf.download(
                    tickers=tickers,
                    period="2y",
                    interval="1d",
                    group_by="ticker",
                    auto_adjust=False,
                    threads=True,
                    progress=False
                )

                if df_batch is None or df_batch.empty:
                    logger.warning(f"Batch {b_idx} returned empty DataFrame.")
                    failed_symbols.extend(batch)
                    continue

                is_multi = isinstance(df_batch.columns, pd.MultiIndex)
                for sym in batch:
                    ticker = f"{sym}.NS"
                    try:
                        if not is_multi:
                            sub_df = df_batch.copy()
                        elif ticker in df_batch.columns.levels[0]:
                            sub_df = df_batch[ticker].dropna(how="all").copy()
                        else:
                            failed_symbols.append(sym)
                            continue

                        if sub_df.empty or len(sub_df) < 20:
                            failed_symbols.append(sym)
                            continue

                        # Standardize columns
                        sub_df = sub_df.reset_index()
                        date_col = "Date" if "Date" in sub_df.columns else sub_df.columns[0]
                        sub_df["trade_date"] = pd.to_datetime(sub_df[date_col]).dt.strftime("%Y-%m-%d")
                        sub_df["symbol"] = sym

                        # Sort chronologically
                        sub_df = sub_df.sort_values("trade_date").reset_index(drop=True)

                        # Fill prev_close
                        sub_df["prev_close"] = sub_df["Close"].shift(1)
                        if pd.isna(sub_df.loc[0, "prev_close"]):
                            sub_df.loc[0, "prev_close"] = sub_df.loc[0, "Open"]

                        sub_df["open"] = sub_df["Open"].astype(float)
                        sub_df["high"] = sub_df["High"].astype(float)
                        sub_df["low"] = sub_df["Low"].astype(float)
                        sub_df["close"] = sub_df["Close"].astype(float)
                        sub_df["volume"] = sub_df["Volume"].fillna(0).astype(int)
                        sub_df["turnover"] = (sub_df["close"] * sub_df["volume"]).round(2)
                        sub_df["num_trades"] = 0
                        sub_df["delivery_qty"] = 0
                        sub_df["delivery_pct"] = 0.0

                        clean_sub = sub_df[[
                            "symbol", "trade_date", "open", "high", "low", "close",
                            "prev_close", "volume", "turnover", "num_trades", "delivery_qty", "delivery_pct"
                        ]].dropna(subset=["close"])

                        all_records.append(clean_sub)
                    except Exception as e:
                        logger.warning(f"Error processing {sym}: {e}")
                        failed_symbols.append(sym)

            except Exception as e:
                logger.error(f"Error downloading batch {b_idx}: {e}")
                failed_symbols.extend(batch)

        if not all_records:
            raise RuntimeError("Failed to download historical stock data across all batches.")

        combined_df = pd.concat(all_records, ignore_index=True)
        elapsed = time.time() - start_time
        logger.info(f"Downloaded {len(combined_df)} records across {len(all_records)} symbols in {elapsed:.2f}s.")
        if failed_symbols:
            logger.info(f"Failed or delisted symbols ({len(failed_symbols)}): {failed_symbols}")

        # Note: Trimming to target_sessions is performed after intersecting with index dates
        all_dates = sorted(combined_df["trade_date"].unique())
        logger.info(f"Downloaded total of {len(all_dates)} historical trading sessions ({all_dates[0]} to {all_dates[-1]}).")
        return combined_df.sort_values(["trade_date", "symbol"]).reset_index(drop=True)

    def load_or_update_indices_history(self, target_dates: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Loads official historical sectoral indices and Nifty 500 benchmark data from
        data/processed/sectors/ CSV archives. Downloads missing recent dates if needed.
        Retains the latest target_sessions sessions.
        """
        logger.info("Loading official NSE Sectoral Indices & Benchmark history...")

        # 1. Identify missing recent dates between latest archive file and today (or target_dates)
        existing_files = sorted(PROCESSED_SECTORS_DIR.glob("daily_indices_*.csv"))
        latest_existing_dt = None
        if existing_files:
            try:
                last_dt_str = existing_files[-1].stem.replace("daily_indices_", "")
                latest_existing_dt = datetime.strptime(last_dt_str, "%Y%m%d").date()
            except Exception:
                latest_existing_dt = None

        if latest_existing_dt is None:
            latest_existing_dt = date.today() - timedelta(days=365)

        # Build candidate date set to verify
        dates_to_check = set()
        curr = latest_existing_dt + timedelta(days=1)
        today = date.today()
        while curr <= today:
            if curr.weekday() < 5:  # Monday through Friday
                dates_to_check.add(curr)
            curr += timedelta(days=1)

        if target_dates:
            for td_str in target_dates:
                try:
                    td = datetime.strptime(td_str, "%Y-%m-%d").date()
                    if td.weekday() < 5 and td >= latest_existing_dt:
                        dates_to_check.add(td)
                except Exception:
                    pass

        # Attempt download for any missing trading days
        for check_dt in sorted(list(dates_to_check)):
            csv_path = PROCESSED_SECTORS_DIR / f"daily_indices_{check_dt.strftime('%Y%m%d')}.csv"
            if not csv_path.exists():
                logger.info(f"Missing sector index file for {check_dt.strftime('%Y-%m-%d')}. Attempting official NSE download...")
                try:
                    res = self.index_downloader.download_and_process_date(check_dt)
                    if res:
                        logger.info(f"✓ Backfilled official index close data for {check_dt.strftime('%Y-%m-%d')} ({len(res)} indices).")
                    else:
                        logger.info(f"No index data for {check_dt.strftime('%Y-%m-%d')} (likely trading holiday or non-trading day).")
                except Exception as e:
                    logger.warning(f"Error checking index download for {check_dt}: {e}")

        # 2. Reload all processed sector files
        processed_files = sorted(PROCESSED_SECTORS_DIR.glob("daily_indices_*.csv"))
        if not processed_files:
            raise FileNotFoundError(f"No processed sector index files found in {PROCESSED_SECTORS_DIR}")

        dfs = []
        for pf in processed_files:
            try:
                d = pd.read_csv(pf)
                dfs.append(d)
            except Exception as e:
                logger.warning(f"Error reading {pf}: {e}")

        if not dfs:
            raise RuntimeError("Failed to load any processed sector index CSVs.")

        combined_idx = pd.concat(dfs, ignore_index=True)
        combined_idx["trade_date"] = combined_idx["trade_date"].astype(str)
        combined_idx = combined_idx.drop_duplicates(subset=["index_symbol", "trade_date"])

        all_idx_dates = sorted(combined_idx["trade_date"].unique())
        logger.info(f"Loaded {len(all_idx_dates)} trading sessions of official NSE index data ({all_idx_dates[0]} to {all_idx_dates[-1]}).")

        # Trim to target_sessions if needed
        if target_dates:
            target_set = set(target_dates)
            combined_idx = combined_idx[combined_idx["trade_date"].isin(target_set)].copy()
        elif len(all_idx_dates) > self.target_sessions:
            selected_dates = set(all_idx_dates[-self.target_sessions:])
            combined_idx = combined_idx[combined_idx["trade_date"].isin(selected_dates)].copy()

        return combined_idx.sort_values(["trade_date", "index_symbol"]).reset_index(drop=True)

    def synchronize_with_latest_bhavcopy(self, df_stocks: pd.DataFrame, target_date: Optional[date] = None) -> Tuple[pd.DataFrame, Optional[Dict[str, Any]]]:
        """
        Downloads latest official NSE EOD Bhavcopy (UDiFF / sec_bhavdata_full)
        and synchronizes official settled closing prices and delivery metrics.
        """
        logger.info("Synchronizing with official NSE EOD Bhavcopy for delivery & settled prices...")
        bhav_result = None
        try:
            # If target_date not specified, try today, then yesterday
            check_date = target_date or date.today()
            for _ in range(5):
                if check_date.weekday() >= 5:
                    check_date -= timedelta(days=1)
                    continue
                # Try downloading or loading from cache
                res = self.bhavcopy_downloader.download_and_process_date(check_date)
                if res and res.get("equity_records", 0) > 0:
                    bhav_result = res
                    break
                check_date -= timedelta(days=1)

            if bhav_result and "clean_records" in bhav_result and bhav_result["clean_records"]:
                bhav_df = pd.DataFrame(bhav_result["clean_records"])
                b_date = bhav_result["trade_date"]
                logger.info(f"Official NSE Bhavcopy available for {b_date} ({len(bhav_df)} records).")

                # Cache raw CSV
                bhav_df.to_csv(BHAVCOPY_CSV_PATH, index=False)

                universe_symbols = set(self.load_universe_symbols())
                bhav_universe = bhav_df[bhav_df["symbol"].isin(universe_symbols)].copy()

                # Cross-reference and update latest date records in df_stocks
                mask = df_stocks["trade_date"] == b_date
                if mask.any():
                    bhav_map = bhav_universe.set_index("symbol").to_dict("index")
                    for idx, row in df_stocks[mask].iterrows():
                        sym = row["symbol"]
                        if sym in bhav_map:
                            b_row = bhav_map[sym]
                            df_stocks.loc[idx, "open"] = b_row.get("open", row["open"])
                            df_stocks.loc[idx, "high"] = b_row.get("high", row["high"])
                            df_stocks.loc[idx, "low"] = b_row.get("low", row["low"])
                            df_stocks.loc[idx, "close"] = b_row.get("close", row["close"])
                            df_stocks.loc[idx, "prev_close"] = b_row.get("prev_close", row["prev_close"])
                            df_stocks.loc[idx, "volume"] = b_row.get("volume", row["volume"])
                            df_stocks.loc[idx, "turnover"] = b_row.get("turnover", row["turnover"])
                            df_stocks.loc[idx, "num_trades"] = b_row.get("num_trades", 0)
                            df_stocks.loc[idx, "delivery_qty"] = b_row.get("delivery_qty", 0)
                            df_stocks.loc[idx, "delivery_pct"] = b_row.get("delivery_pct", 0.0)

                    logger.info(f"Successfully synchronized {mask.sum()} stocks on {b_date} with official NSE Bhavcopy delivery metrics.")
                elif not bhav_universe.empty:
                    # Yahoo Finance is delayed for b_date; backfill latest day directly from official NSE Bhavcopy
                    logger.info(f"Date {b_date} not in Yahoo Finance stock data. Backfilling {len(bhav_universe)} official Bhavcopy equity records directly.")
                    cols = [
                        "symbol", "trade_date", "open", "high", "low", "close",
                        "prev_close", "volume", "turnover", "num_trades", "delivery_qty", "delivery_pct"
                    ]
                    clean_bhav = bhav_universe[[c for c in cols if c in bhav_universe.columns]].copy()
                    df_stocks = pd.concat([df_stocks, clean_bhav], ignore_index=True)
                    logger.info(f"Successfully backfilled {len(clean_bhav)} stocks on {b_date} using official NSE Bhavcopy.")
            else:
                logger.info("No new un-cached Bhavcopy found; utilizing existing validated OHLCV records.")

        except Exception as e:
            logger.warning(f"NSE Bhavcopy synchronization encountered an exception (continuing with Yahoo OHLCV): {e}")

        return df_stocks, bhav_result

    def save_parquet_cache(self, df_stocks: pd.DataFrame, df_indices: pd.DataFrame) -> Dict[str, Any]:
        """Saves stocks and indices OHLCV DataFrames into compact temporary Parquet files."""
        logger.info(f"Saving temporary Parquet cache to {CACHE_DIR}...")
        df_stocks.to_parquet(STOCKS_PARQUET_PATH, engine="pyarrow", compression="snappy", index=False)
        df_indices.to_parquet(INDICES_PARQUET_PATH, engine="pyarrow", compression="snappy", index=False)

        stocks_size = STOCKS_PARQUET_PATH.stat().st_size
        indices_size = INDICES_PARQUET_PATH.stat().st_size

        logger.info(f"Parquet cache created: stocks={stocks_size/1024/1024:.2f} MB, indices={indices_size/1024:.2f} KB.")
        return {
            "stocks_parquet_bytes": stocks_size,
            "indices_parquet_bytes": indices_size,
            "stocks_parquet_path": str(STOCKS_PARQUET_PATH),
            "indices_parquet_path": str(INDICES_PARQUET_PATH)
        }

    def run_ephemeral_ingestion(self) -> Dict[str, Any]:
        """
        Full orchestration of ephemeral data ingestion:
        1. Download batched Yahoo Finance historical OHLCV.
        2. Synchronize with latest NSE Bhavcopy delivery data.
        3. Load official NSE Sectoral Indices and Nifty 500 benchmark.
        4. Validate session date alignment.
        5. Persist to temporary Parquet cache.
        """
        logger.info("=== Starting Ephemeral Data Ingestion Pipeline ===")
        t0 = time.time()

        # Step 1: Stocks OHLCV
        df_stocks = self.download_stocks_historical_ohlcv()

        # Step 2: Bhavcopy Sync
        df_stocks, bhav_res = self.synchronize_with_latest_bhavcopy(df_stocks)

        # Step 3: Indices OHLCV (synchronized with available stock dates)
        stock_dates = sorted(df_stocks["trade_date"].unique().tolist())
        df_indices = self.load_or_update_indices_history(target_dates=stock_dates)

        # Step 4: Validate alignment & select latest target_sessions common trading dates
        idx_dates = sorted(df_indices["trade_date"].unique().tolist())
        common_dates = sorted(list(set(stock_dates).intersection(set(idx_dates))))

        logger.info(f"Session alignment: Stock sessions={len(stock_dates)}, Index sessions={len(idx_dates)}, Common={len(common_dates)}")

        if len(common_dates) > self.target_sessions:
            selected_dates = set(common_dates[-self.target_sessions:])
            logger.info(f"Selecting exactly latest {len(selected_dates)} common sessions ({min(selected_dates)} to {max(selected_dates)}).")
        else:
            selected_dates = set(common_dates)
            logger.info(f"Utilizing all {len(selected_dates)} available common sessions.")

        df_stocks = df_stocks[df_stocks["trade_date"].isin(selected_dates)].sort_values(["trade_date", "symbol"]).reset_index(drop=True)
        df_indices = df_indices[df_indices["trade_date"].isin(selected_dates)].sort_values(["trade_date", "index_symbol"]).reset_index(drop=True)
        final_dates = sorted(list(selected_dates))

        # Step 5: Save Parquet Cache
        cache_stats = self.save_parquet_cache(df_stocks, df_indices)

        duration = time.time() - t0
        return {
            "duration_seconds": round(duration, 2),
            "total_stocks": df_stocks["symbol"].nunique(),
            "stock_records": len(df_stocks),
            "total_indices": df_indices["index_symbol"].nunique(),
            "index_records": len(df_indices),
            "trading_sessions": len(final_dates),
            "date_range": [final_dates[0], final_dates[-1]],
            "cache_stats": cache_stats,
            "bhavcopy_status": bhav_res.get("status") if bhav_res else "NOT_UPDATED"
        }
