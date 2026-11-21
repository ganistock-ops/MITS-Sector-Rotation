"""
MITS 360° - Quantitative Sector Breadth Engine (Module 4)
Calculates institutional market breadth metrics for each sector:
- Percentage of constituents above 20 DMA (Short-term trend)
- Percentage of constituents above 50 DMA (Medium-term health - None if <50 sessions)
- Percentage of constituents above 200 DMA (Structural trend - None if <200 sessions)
- Advance / Decline Ratio
- Positive vs Negative stock counts
- Sector Participation Score (0 to 100)

Rule: Denominators strictly exclude non-trading or unavailable constituents.
"""

import logging
from typing import Dict, List, Any, Optional
import pandas as pd
import numpy as np

from engine.db import get_connection

logger = logging.getLogger(__name__)


class SectorBreadthEngine:
    """Calculates constituent-level moving average breadth and advance/decline diagnostics."""

    def __init__(self):
        pass

    def calculate_all_sector_breadth(self) -> Dict[str, Dict[str, Any]]:
        """
        Loads all stock OHLCV data and sector mapping from SQLite,
        and computes breadth metrics for each sector.
        """
        conn = get_connection()

        # 1. Load active constituents per sector
        map_query = """
            SELECT m.sector_id, m.symbol
            FROM stock_sector_map m
            JOIN stocks_universe u ON m.symbol = u.symbol
            WHERE u.is_nifty500 = 1;
        """
        map_df = pd.read_sql_query(map_query, conn)

        # 2. Load daily close prices for all stocks
        ohlcv_query = """
            SELECT symbol, trade_date, close, prev_close
            FROM daily_ohlcv
            ORDER BY trade_date ASC;
        """
        ohlcv_df = pd.read_sql_query(ohlcv_query, conn)
        conn.close()

        if ohlcv_df.empty or map_df.empty:
            logger.warning("Missing data for sector breadth calculations.")
            return {}

        ohlcv_df['trade_date'] = pd.to_datetime(ohlcv_df['trade_date'])
        dates_sorted = sorted(ohlcv_df['trade_date'].unique())
        total_sessions = len(dates_sorted)
        latest_date = dates_sorted[-1]

        logger.info(f"Computing breadth across {total_sessions} sessions on latest date {latest_date.strftime('%Y-%m-%d')}...")

        # Filter latest date records for A/D ratio
        latest_records = ohlcv_df[ohlcv_df['trade_date'] == latest_date].set_index('symbol')

        # Compute 20 DMA for each stock
        # Pivot closing prices: trade_date index, symbol columns (forward-filled for feed resilience)
        close_pivot = ohlcv_df.pivot(index='trade_date', columns='symbol', values='close').sort_index().ffill()
        latest_close = close_pivot.iloc[-1]
        prev_close_series = close_pivot.iloc[-2] if total_sessions >= 2 else latest_close

        sma_20 = close_pivot.rolling(window=20, min_periods=20).mean()
        latest_sma_20 = sma_20.iloc[-1]

        # 50 DMA and 200 DMA availability check
        can_compute_50dma = total_sessions >= 50
        can_compute_200dma = total_sessions >= 200

        latest_sma_50 = close_pivot.rolling(window=50, min_periods=50).mean().iloc[-1] if can_compute_50dma else None
        latest_sma_200 = close_pivot.rolling(window=200, min_periods=200).mean().iloc[-1] if can_compute_200dma else None

        results = {}
        sectors = map_df['sector_id'].unique()

        for sec_id in sectors:
            constituents = map_df[map_df['sector_id'] == sec_id]['symbol'].tolist()

            valid_stocks = [s for s in constituents if s in close_pivot.columns and pd.notna(latest_close.get(s))]
            denom = len(valid_stocks)

            if denom == 0:
                results[sec_id] = {
                    "sector_id": sec_id,
                    "total_constituents": len(constituents),
                    "valid_constituents": 0,
                    "pct_above_20dma": 0.0,
                    "pct_above_50dma": None,
                    "pct_above_200dma": None,
                    "advance_decline_ratio": "0:0",
                    "advances": 0,
                    "declines": 0,
                    "unchanged": 0,
                    "participation_score": 0.0
                }
                continue

            # 20 DMA check
            above_20_count = 0
            above_20_denom = 0
            for s in valid_stocks:
                if s in latest_sma_20.index and pd.notna(latest_sma_20[s]):
                    above_20_denom += 1
                    if latest_close[s] > latest_sma_20[s]:
                        above_20_count += 1

            pct_above_20 = round((above_20_count / max(1, above_20_denom)) * 100.0, 1) if above_20_denom > 0 else 0.0

            # 50 DMA check (Strictly None if sessions < 50; exclude stocks without 50 sessions)
            if can_compute_50dma and latest_sma_50 is not None:
                valid_50 = [s for s in valid_stocks if s in latest_sma_50.index and pd.notna(latest_sma_50[s])]
                denom_50 = len(valid_50)
                if denom_50 > 0:
                    above_50_count = sum(1 for s in valid_50 if latest_close[s] > latest_sma_50[s])
                    pct_above_50 = round((above_50_count / denom_50) * 100.0, 1)
                else:
                    pct_above_50 = 0.0
            else:
                pct_above_50 = None

            # 200 DMA check (Strictly None if sessions < 200; exclude stocks without 200 sessions)
            if can_compute_200dma and latest_sma_200 is not None:
                valid_200 = [s for s in valid_stocks if s in latest_sma_200.index and pd.notna(latest_sma_200[s])]
                denom_200 = len(valid_200)
                if denom_200 > 0:
                    above_200_count = sum(1 for s in valid_200 if latest_close[s] > latest_sma_200[s])
                    pct_above_200 = round((above_200_count / denom_200) * 100.0, 1)
                else:
                    pct_above_200 = 0.0
            else:
                pct_above_200 = None

            # Advance / Decline counts
            advances = 0
            declines = 0
            unchanged = 0
            for s in valid_stocks:
                c = latest_close[s]
                pc = prev_close_series.get(s, c)
                if pd.notna(c) and pd.notna(pc):
                    if c > pc:
                        advances += 1
                    elif c < pc:
                        declines += 1
                    else:
                        unchanged += 1

            ad_str = f"{advances}:{declines}"

            # Sector Participation Score:
            # 50% weight to 20-DMA breadth, 50% weight to positive stock ratio
            pos_ratio = (advances / max(1, advances + declines)) * 100.0
            participation = round((0.50 * pct_above_20) + (0.50 * pos_ratio), 1)

            results[sec_id] = {
                "sector_id": sec_id,
                "total_constituents": len(constituents),
                "valid_constituents": denom,
                "pct_above_20dma": pct_above_20,
                "pct_above_50dma": pct_above_50,
                "pct_above_200dma": pct_above_200,
                "advance_decline_ratio": ad_str,
                "advances": advances,
                "declines": declines,
                "unchanged": unchanged,
                "participation_score": participation
            }

        return results
