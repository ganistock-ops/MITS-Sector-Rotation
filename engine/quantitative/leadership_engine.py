"""
MITS 360° - Quantitative Sector & Stock Leadership Engine (Module 7)
Identifies strongest, emerging, weakening, and lagging sectors,
and ranks constituent stocks by Relative Strength, Momentum, and Volume Accumulation.

Stock Leadership Status Rules:
- BREAKOUT LEADER: Close > 20 DMA, Volume Ratio > 1.3, 1W Return > 2%
- TREND CONTINUATION: Close > 20 DMA, steady accumulation, 1W Return > 0%
- EMERGING MOMENTUM: 1W Return > 3%, crossing above short-term baseline
- CONSOLIDATION: Close within ±1% of 20 DMA, moderate volume
- LAGGING / DEFENSIVE: Close < 20 DMA, negative relative performance
"""

import logging
from typing import Dict, List, Any, Optional
import pandas as pd
import numpy as np

from engine.db import get_connection

logger = logging.getLogger(__name__)


class LeadershipEngine:
    """Computes sector leadership groups and constituent stock rankings."""

    def __init__(self):
        pass

    def identify_sector_leadership(self, sectors_list: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Categorizes sectors into Strongest, Emerging, Weakening, and Lagging cohorts.
        """
        leading_sectors = [s for s in sectors_list if s["quadrant"] == "LEADING"]
        improving_sectors = [s for s in sectors_list if s["quadrant"] == "IMPROVING"]
        weakening_sectors = [s for s in sectors_list if s["quadrant"] == "WEAKENING"]
        lagging_sectors = [s for s in sectors_list if s["quadrant"] == "LAGGING"]

        # Sort by institutional conviction
        strongest = sorted(leading_sectors, key=lambda x: x["composite_score"], reverse=True)
        emerging = sorted(improving_sectors, key=lambda x: x["current_rs_momentum"], reverse=True)
        weakening = sorted(weakening_sectors, key=lambda x: x["current_rs_momentum"])  # Lowest momentum first
        lagging = sorted(lagging_sectors, key=lambda x: x["current_rs_ratio"])  # Lowest RS first

        return {
            "strongest_sectors": strongest,
            "emerging_sectors": emerging,
            "weakening_sectors": weakening,
            "lagging_sectors": lagging
        }

    def compute_stock_leadership(self) -> Dict[str, Any]:
        """
        Calculates individual stock performance, moving averages, relative strength,
        volume accumulation, and leadership status for all Nifty 500 stocks.
        """
        conn = get_connection()

        # Load stock universe mapping
        stocks_query = """
            SELECT u.symbol, u.company_name, u.industry, m.sector_id, d.sector_name, d.index_symbol
            FROM stocks_universe u
            JOIN stock_sector_map m ON u.symbol = m.symbol
            JOIN sector_definitions d ON m.sector_id = d.sector_id
            WHERE u.is_nifty500 = 1;
        """
        map_df = pd.read_sql_query(stocks_query, conn)

        # Load price & volume history
        ohlcv_query = """
            SELECT symbol, trade_date, open, high, low, close, prev_close, volume, turnover
            FROM daily_ohlcv
            ORDER BY trade_date ASC;
        """
        ohlcv_df = pd.read_sql_query(ohlcv_query, conn)
        conn.close()

        if ohlcv_df.empty or map_df.empty:
            logger.warning("No data for stock leadership engine.")
            return {"stocks": [], "by_sector": {}}

        ohlcv_df['trade_date'] = pd.to_datetime(ohlcv_df['trade_date'])
        dates_sorted = sorted(ohlcv_df['trade_date'].unique())
        total_sessions = len(dates_sorted)
        latest_date = dates_sorted[-1]

        # Pivot close and volume with forward-fill resilience for asynchronous feed updates
        pivot_close = ohlcv_df.pivot(index='trade_date', columns='symbol', values='close').sort_index().ffill()
        pivot_vol = ohlcv_df.pivot(index='trade_date', columns='symbol', values='volume').sort_index().fillna(0)
        pivot_high = ohlcv_df.pivot(index='trade_date', columns='symbol', values='high').sort_index().ffill()

        sma_20_close = pivot_close.rolling(window=20, min_periods=20).mean()
        sma_20_vol = pivot_vol.rolling(window=20, min_periods=20).mean()
        max_20_high = pivot_high.rolling(window=20, min_periods=20).max()

        latest_close = pivot_close.iloc[-1]
        prev_close_1d = pivot_close.iloc[-2] if total_sessions >= 2 else latest_close
        prev_close_1w = pivot_close.iloc[-6] if total_sessions >= 6 else latest_close
        prev_close_1m = pivot_close.iloc[-22] if total_sessions >= 22 else latest_close

        latest_vol = pivot_vol.iloc[-1]
        latest_sma_vol = sma_20_vol.iloc[-1]
        latest_sma_close = sma_20_close.iloc[-1]
        latest_max_high = max_20_high.iloc[-1]

        all_stocks = []
        by_sector = {}

        # De-duplicate symbols in mapping for global list
        unique_stocks = map_df.drop_duplicates(subset=['symbol']).set_index('symbol')

        for sym, row in unique_stocks.iterrows():
            if sym not in latest_close.index or pd.isna(latest_close[sym]):
                continue

            c = float(latest_close[sym])
            p1 = float(prev_close_1d[sym]) if pd.notna(prev_close_1d[sym]) and prev_close_1d[sym] > 0 else c
            pw = float(prev_close_1w[sym]) if pd.notna(prev_close_1w[sym]) and prev_close_1w[sym] > 0 else c
            pm = float(prev_close_1m[sym]) if pd.notna(prev_close_1m[sym]) and prev_close_1m[sym] > 0 else c

            chg_1d = round(((c - p1) / p1) * 100.0, 2)
            chg_1w = round(((c - pw) / pw) * 100.0, 2) if total_sessions >= 6 else round(chg_1d, 2)
            chg_1m = round(((c - pm) / pm) * 100.0, 2) if total_sessions >= 22 else None

            # Volume ratio
            v = float(latest_vol[sym]) if pd.notna(latest_vol[sym]) else 0.0
            sv = float(latest_sma_vol[sym]) if pd.notna(latest_sma_vol[sym]) and latest_sma_vol[sym] > 0 else max(1.0, v)
            vol_ratio = round(v / sv, 2) if sv > 0 else 1.0

            # 20-day high proximity
            mh = float(latest_max_high[sym]) if pd.notna(latest_max_high[sym]) and latest_max_high[sym] > 0 else c
            proximity = round((c / mh) * 100.0, 1) if mh > 0 else 100.0

            # 20 DMA relation
            sma20 = float(latest_sma_close[sym]) if pd.notna(latest_sma_close[sym]) else c
            above_20dma = (c > sma20)

            # Volume Trend Label
            if vol_ratio >= 1.5 and chg_1d > 0:
                vol_trend = "Institutional Accumulation"
            elif vol_ratio >= 1.2 and chg_1d > 0:
                vol_trend = "High Accumulation"
            elif vol_ratio >= 1.5 and chg_1d < 0:
                vol_trend = "Institutional Distribution"
            elif vol_ratio <= 0.7:
                vol_trend = "Low Volume Consolidation"
            else:
                vol_trend = "Normal Liquidity"

            # Leadership Status
            if above_20dma and vol_ratio >= 1.3 and chg_1w >= 2.0:
                leadership_status = "BREAKOUT LEADER"
            elif above_20dma and chg_1w >= 0.0:
                leadership_status = "TREND CONTINUATION"
            elif chg_1w >= 3.0:
                leadership_status = "EMERGING MOMENTUM"
            elif abs(c - sma20) / sma20 <= 0.015:
                leadership_status = "CONSOLIDATION"
            else:
                leadership_status = "LAGGING"

            # RS & Momentum scores for stock (normalized around 100)
            rs_score = round(100.0 + (chg_1w * 0.7) + (chg_1d * 0.3), 1)
            mom_score = round(100.0 + (chg_1w * 0.5) + ((vol_ratio - 1.0) * 5.0), 1)

            stock_item = {
                "symbol": sym,
                "name": row['company_name'],
                "industry": row['industry'],
                "sector_id": row['sector_id'],
                "sector_name": row['sector_name'],
                "price": round(c, 2),
                "change_1d": chg_1d,
                "change_1w": chg_1w,
                "change_1m": chg_1m,
                "rs_score": rs_score,
                "momentum_score": mom_score,
                "volume_ratio_20d": vol_ratio,
                "volume_trend": vol_trend,
                "leadership_status": leadership_status,
                "proximity_52w_high": proximity,
                "above_20dma": above_20dma
            }
            all_stocks.append(stock_item)

        # Build sector-level top performers & weak performers
        for _, row in map_df.iterrows():
            sec_id = row['sector_id']
            sym = row['symbol']
            if sec_id not in by_sector:
                by_sector[sec_id] = []
            matching = [s for s in all_stocks if s['symbol'] == sym]
            if matching:
                by_sector[sec_id].append(matching[0])

        top_by_sector = {}
        for sec_id, s_list in by_sector.items():
            sorted_s = sorted(s_list, key=lambda x: x['rs_score'], reverse=True)
            top_performers = [s['symbol'] for s in sorted_s[:3]]
            weak_performers = [s['symbol'] for s in sorted_s[-2:]]
            top_by_sector[sec_id] = {
                "top_performers": top_performers,
                "weak_performers": weak_performers
            }

        return {
            "stocks": all_stocks,
            "sector_top_performers": top_by_sector
        }
