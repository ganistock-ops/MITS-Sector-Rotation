"""
MITS 360° - Quantitative Relative Strength Engine (Module 1)
Calculates multi-horizon returns, relative performance against Nifty 500 benchmark,
and normalized relative strength time-series across all available trading sessions.

Rule: Missing historical horizons (e.g. 3M, 6M, 1Y when trading sessions < required)
strictly return None (displayed as 'NOT AVAILABLE'), never zero or fabricated values.
"""

import logging
from typing import Dict, List, Any, Optional
import pandas as pd
import numpy as np

from engine.db import get_connection

logger = logging.getLogger(__name__)

# Horizon definitions (in trading sessions)
HORIZONS = {
    "1D": 1,
    "1W": 5,
    "1M": 21,
    "3M": 63,
    "6M": 125,
    "1Y": 250
}


class RelativeStrengthEngine:
    """Calculates relative strength and multi-horizon performance against NIFTY 500."""

    def __init__(self, benchmark_symbol: str = "NIFTY 500"):
        self.benchmark_symbol = benchmark_symbol

    def load_index_series(self) -> pd.DataFrame:
        """
        Loads all index closing prices and metadata from daily_indices_ohlcv
        ordered chronologically by trade_date.
        """
        conn = get_connection()
        query = """
            SELECT index_symbol, index_name, trade_date, open, high, low, close,
                   points_change, change_pct, volume, turnover_cr, pe, pb, div_yield
            FROM daily_indices_ohlcv
            ORDER BY trade_date ASC, index_symbol ASC;
        """
        df = pd.read_sql_query(query, conn)
        conn.close()

        if df.empty:
            logger.warning("No index records found in daily_indices_ohlcv.")
            return df

        df['trade_date'] = pd.to_datetime(df['trade_date'])
        return df

    def calculate_relative_strength(self) -> Dict[str, Any]:
        """
        Calculates:
        1. Benchmark multi-horizon returns (1D, 1W, 1M, 3M, 6M, 1Y).
        2. Sector multi-horizon returns and alphas against Nifty 500.
        3. Raw Relative Strength time series (Sector Close / Benchmark Close * 100).
        """
        df = self.load_index_series()
        if df.empty:
            return {"error": "No index data available"}

        # Pivot close prices: trade_date index, index_symbol columns
        pivot_close = df.pivot(index='trade_date', columns='index_symbol', values='close').sort_index()
        dates_sorted = pivot_close.index.tolist()
        total_sessions = len(dates_sorted)

        logger.info(f"Loaded {total_sessions} trading sessions for {len(pivot_close.columns)} indices.")

        if self.benchmark_symbol not in pivot_close.columns:
            raise ValueError(f"Benchmark symbol '{self.benchmark_symbol}' not found in database.")

        benchmark_series = pivot_close[self.benchmark_symbol]

        # 1. Benchmark multi-horizon returns
        benchmark_returns = {}
        for h_name, h_sessions in HORIZONS.items():
            req_sessions = h_sessions
            if total_sessions > req_sessions:
                curr_val = benchmark_series.iloc[-1]
                prev_val = benchmark_series.iloc[-(req_sessions + 1)]
                ret = float(((curr_val - prev_val) / prev_val) * 100.0)
                benchmark_returns[h_name] = round(ret, 2)
            else:
                # Strictly return None for horizons lacking required verified sessions (e.g. 250 for 1Y)
                benchmark_returns[h_name] = None

        # 2. Sector Returns, Alphas, and RS Series
        sector_results = {}
        for col in pivot_close.columns:
            if col == self.benchmark_symbol or col == "NIFTY 50":
                continue

            sec_series = pivot_close[col]

            # Multi-horizon returns & alphas
            perf = {}
            alphas = {}
            for h_name, h_sessions in HORIZONS.items():
                req_sessions = h_sessions
                if total_sessions > req_sessions:
                    c_val = sec_series.iloc[-1]
                    p_val = sec_series.iloc[-(req_sessions + 1)]
                    r = float(((c_val - p_val) / p_val) * 100.0)
                    perf[h_name] = round(r, 2)
                    if benchmark_returns[h_name] is not None:
                        alphas[h_name] = round(r - benchmark_returns[h_name], 2)
                    else:
                        alphas[h_name] = None
                else:
                    # Strict None for insufficient sessions
                    perf[h_name] = None
                    alphas[h_name] = None

            # Raw Relative Strength Time Series: (Sector / Benchmark) * 100
            rs_series = (sec_series / benchmark_series) * 100.0

            # Store in result
            sector_results[col] = {
                "index_symbol": col,
                "latest_close": float(sec_series.iloc[-1]),
                "prev_close": float(sec_series.iloc[-2]) if total_sessions > 1 else float(sec_series.iloc[-1]),
                "performance": perf,
                "alpha": alphas,
                "rs_series": rs_series,
                "available_sessions": total_sessions
            }

        return {
            "benchmark_symbol": self.benchmark_symbol,
            "total_sessions": total_sessions,
            "latest_trade_date": dates_sorted[-1].strftime("%Y-%m-%d"),
            "benchmark_returns": benchmark_returns,
            "sectors": sector_results,
            "dates": [d.strftime("%Y-%m-%d") for d in dates_sorted],
            "pivot_close": pivot_close
        }
