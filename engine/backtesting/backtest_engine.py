"""
MITS 360° - Quantitative Historical Rotation Backtesting Engine (Task 3 & 4)
Performs strictly causal, point-in-time backtesting across all historical trading sessions:
1. Slices index data up to session T (no lookahead bias).
2. Calculates RS-Ratio, RS-Momentum, Quadrants, Transitions, and Composite Scores at T.
3. Evaluates forward relative performance against NIFTY 500 over:
   - 5 sessions  (~1 week forward)
   - 10 sessions (~2 weeks forward)
   - 20 sessions (~1 month forward)
   - 60 sessions (~3 months / 1 quarter forward)
4. Computes:
   - Quadrant-wise average forward returns & alphas
   - Outperformance / Win rates vs NIFTY 500
   - Transition probability matrix & post-transition forward returns
   - Signal persistence & duration streaks
   - False transition / whipsaw frequencies
   - Composite score performance across quintile ranges
"""

import math
import logging
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import pandas as pd
import numpy as np

from engine.db import get_connection
from engine.quantitative.rrg_engine import RRGEngine

logger = logging.getLogger(__name__)

BENCHMARK_SYMBOL = "NIFTY 500"
FORWARD_HORIZONS = [5, 10, 20, 60]


class RotationBacktestEngine:
    """Simulates point-in-time sector rotation strategies and generates statistical performance audits."""

    def __init__(self, warm_up_sessions: int = 20):
        self.warm_up_sessions = warm_up_sessions
        self.rrg_engine = RRGEngine(ratio_period=10, momentum_period=10, scale_factor=1.25)

    def load_historical_data(self) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Loads all daily index closing prices from SQLite.
        Returns:
            pivot_close: DataFrame (index: trade_date, columns: index_symbol)
            df: raw DataFrame with volume/turnover
        """
        conn = get_connection()
        query = """
            SELECT index_symbol, trade_date, close, volume, turnover_cr, pe, pb
            FROM daily_indices_ohlcv
            ORDER BY trade_date ASC, index_symbol ASC;
        """
        df = pd.read_sql_query(query, conn)
        conn.close()

        if df.empty:
            raise ValueError("No historical index data available in daily_indices_ohlcv.")

        df['trade_date'] = pd.to_datetime(df['trade_date'])
        pivot_close = df.pivot(index='trade_date', columns='index_symbol', values='close').sort_index()
        return pivot_close, df

    def run_backtest(self) -> Dict[str, Any]:
        """
        Executes point-in-time walk-forward simulation across all historical sessions.
        """
        logger.info("=== Running MITS 360° Historical Rotation Backtest ===")
        start_time = datetime.utcnow()

        pivot_close, raw_df = self.load_historical_data()
        dates_sorted = pivot_close.index.tolist()
        total_sessions = len(dates_sorted)

        logger.info(f"Loaded {total_sessions} historical sessions across {len(pivot_close.columns)} indices.")

        if BENCHMARK_SYMBOL not in pivot_close.columns:
            raise ValueError(f"Benchmark '{BENCHMARK_SYMBOL}' not found in pivot data.")

        if total_sessions <= self.warm_up_sessions:
            raise ValueError(f"Insufficient historical data: {total_sessions} sessions <= warm-up {self.warm_up_sessions}.")

        benchmark_series = pivot_close[BENCHMARK_SYMBOL]
        sector_columns = [c for c in pivot_close.columns if c not in [BENCHMARK_SYMBOL, "NIFTY 50"]]

        # Pre-compute RRG series for each sector across the full span
        # Note: Because the RRG uses strictly causal rolling EWMA / rolling StdDev,
        # rrg_df.iloc[t] depends strictly on prices at t' <= t.
        sector_rrg_dfs = {}
        for sec in sector_columns:
            rs_series = (pivot_close[sec] / benchmark_series) * 100.0
            rrg_df = self.rrg_engine.compute_rrg_series(rs_series)
            sector_rrg_dfs[sec] = rrg_df

        # Collection of all historical observation points
        observations = []

        # Iterate through each trading session t from warm_up_sessions to total_sessions - 1
        for t in range(self.warm_up_sessions, total_sessions):
            curr_date = dates_sorted[t].strftime("%Y-%m-%d")

            for sec in sector_columns:
                rrg_df = sector_rrg_dfs[sec]
                ratio_t = float(round(rrg_df['rs_ratio'].iloc[t], 2))
                mom_t = float(round(rrg_df['rs_momentum'].iloc[t], 2))
                quad_t = self.rrg_engine.classify_quadrant(ratio_t, mom_t)

                # Previous session quadrant (t-1)
                prev_ratio = float(rrg_df['rs_ratio'].iloc[t - 1])
                prev_mom = float(rrg_df['rs_momentum'].iloc[t - 1])
                prev_quad = self.rrg_engine.classify_quadrant(prev_ratio, prev_mom)

                is_transition = (quad_t != prev_quad)
                transition_type = f"{prev_quad}_TO_{quad_t}" if is_transition else "NO_TRANSITION"

                # Check if this transition was a whipsaw (reversed back within <= 3 sessions)
                is_whipsaw = False
                if is_transition and (t + 3 < total_sessions):
                    future_quads = [
                        self.rrg_engine.classify_quadrant(float(rrg_df['rs_ratio'].iloc[t + k]), float(rrg_df['rs_momentum'].iloc[t + k]))
                        for k in [1, 2, 3]
                    ]
                    if prev_quad in future_quads:
                        is_whipsaw = True

                # Calculate Composite Score proxy at time t
                # RS component + Momentum component
                rs_comp = max(0.0, min(100.0, (ratio_t - 95.0) * 10.0))
                mom_comp = max(0.0, min(100.0, (mom_t - 95.0) * 10.0))
                # 5-session rolling alpha proxy
                if t >= 5:
                    sec_5d = ((pivot_close[sec].iloc[t] - pivot_close[sec].iloc[t - 5]) / pivot_close[sec].iloc[t - 5]) * 100.0
                    bench_5d = ((benchmark_series.iloc[t] - benchmark_series.iloc[t - 5]) / benchmark_series.iloc[t - 5]) * 100.0
                    alpha_5d_hist = sec_5d - bench_5d
                else:
                    alpha_5d_hist = 0.0
                perf_comp = max(0.0, min(100.0, 50.0 + (3.0 * alpha_5d_hist)))
                comp_score = round((0.45 * rs_comp) + (0.35 * mom_comp) + (0.20 * perf_comp), 1)

                obs = {
                    "session_idx": t,
                    "trade_date": curr_date,
                    "sector": sec,
                    "rs_ratio": ratio_t,
                    "rs_momentum": mom_t,
                    "quadrant": quad_t,
                    "prev_quadrant": prev_quad,
                    "is_transition": is_transition,
                    "transition_type": transition_type,
                    "is_whipsaw": is_whipsaw,
                    "composite_score": comp_score,
                    "forward_returns": {},
                    "forward_alphas": {},
                    "outperformance": {}
                }

                # Forward Performance across horizons
                curr_sec_px = pivot_close[sec].iloc[t]
                curr_bench_px = benchmark_series.iloc[t]

                for h in FORWARD_HORIZONS:
                    if t + h < total_sessions:
                        fwd_sec_px = pivot_close[sec].iloc[t + h]
                        fwd_bench_px = benchmark_series.iloc[t + h]

                        sec_fwd_ret = float(((fwd_sec_px - curr_sec_px) / curr_sec_px) * 100.0)
                        bench_fwd_ret = float(((fwd_bench_px - curr_bench_px) / curr_bench_px) * 100.0)
                        alpha = float(sec_fwd_ret - bench_fwd_ret)

                        obs["forward_returns"][f"{h}d"] = round(sec_fwd_ret, 2)
                        obs["forward_alphas"][f"{h}d"] = round(alpha, 2)
                        obs["outperformance"][f"{h}d"] = (alpha > 0.0)
                    else:
                        obs["forward_returns"][f"{h}d"] = None
                        obs["forward_alphas"][f"{h}d"] = None
                        obs["outperformance"][f"{h}d"] = None

                observations.append(obs)

        obs_df = pd.DataFrame(observations)
        logger.info(f"Generated {len(obs_df)} observation events across historical walk-forward.")

        # Analytics Compilation
        quadrant_stats = self.compute_quadrant_statistics(obs_df)
        transition_stats = self.compute_transition_statistics(obs_df)
        persistence_stats = self.compute_persistence_statistics(sector_rrg_dfs, dates_sorted)
        whipsaw_stats = self.compute_whipsaw_statistics(obs_df)
        score_stats = self.compute_composite_score_statistics(obs_df)

        duration = (datetime.utcnow() - start_time).total_seconds()
        logger.info(f"=== Backtest Simulation Completed in {duration:.2f}s ===")

        return {
            "metadata": {
                "system": "MITS 360° Historical Rotation Backtest Engine",
                "benchmark": BENCHMARK_SYMBOL,
                "total_sessions_analyzed": total_sessions,
                "warm_up_sessions": self.warm_up_sessions,
                "start_date": dates_sorted[self.warm_up_sessions].strftime("%Y-%m-%d"),
                "end_date": dates_sorted[-1].strftime("%Y-%m-%d"),
                "total_observations": len(obs_df),
                "sectors_tracked": len(sector_columns),
                "execution_time_seconds": round(duration, 2),
                "computed_at": datetime.utcnow().isoformat()
            },
            "quadrant_performance": quadrant_stats,
            "transition_performance": transition_stats,
            "signal_persistence": persistence_stats,
            "whipsaw_metrics": whipsaw_stats,
            "composite_score_quintiles": score_stats,
            "observations_sample": observations[-20:]  # Recent sample
        }

    def compute_quadrant_statistics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculates mean forward returns, alphas, and win rates by quadrant."""
        quadrants = ["LEADING", "IMPROVING", "WEAKENING", "LAGGING"]
        results = {}

        for q in quadrants:
            q_df = df[df["quadrant"] == q]
            sample_count = len(q_df)

            stats = {"sample_count": sample_count, "horizons": {}}

            for h in FORWARD_HORIZONS:
                h_key = f"{h}d"
                valid_alphas = [row["forward_alphas"][h_key] for _, row in q_df.iterrows() if row["forward_alphas"][h_key] is not None]
                valid_returns = [row["forward_returns"][h_key] for _, row in q_df.iterrows() if row["forward_returns"][h_key] is not None]

                if valid_alphas:
                    mean_ret = round(float(np.mean(valid_returns)), 2)
                    mean_alpha = round(float(np.mean(valid_alphas)), 2)
                    std_alpha = round(float(np.std(valid_alphas)), 2)
                    win_count = sum(1 for a in valid_alphas if a > 0.0)
                    win_rate = round((win_count / len(valid_alphas)) * 100.0, 1)
                    sharpe = round(mean_alpha / max(0.01, std_alpha), 2)
                    min_alpha = round(float(np.min(valid_alphas)), 2)
                    max_alpha = round(float(np.max(valid_alphas)), 2)

                    stats["horizons"][h_key] = {
                        "evaluable_samples": len(valid_alphas),
                        "mean_forward_return": mean_ret,
                        "mean_forward_alpha": mean_alpha,
                        "outperformance_rate_pct": win_rate,
                        "underperformance_rate_pct": round(100.0 - win_rate, 1),
                        "std_alpha": std_alpha,
                        "information_ratio": sharpe,
                        "min_alpha": min_alpha,
                        "max_alpha": max_alpha
                    }
                else:
                    stats["horizons"][h_key] = {
                        "evaluable_samples": 0,
                        "mean_forward_return": None,
                        "mean_forward_alpha": None,
                        "outperformance_rate_pct": None,
                        "underperformance_rate_pct": None,
                        "information_ratio": None
                    }

            results[q] = stats

        return results

    def compute_transition_statistics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculates Markov transition matrix and forward performance following specific transition triggers."""
        transitions_df = df[df["is_transition"] == True]

        transition_counts = {}
        trigger_performance = {}

        key_triggers = [
            "LAGGING_TO_IMPROVING",
            "IMPROVING_TO_LEADING",
            "LEADING_TO_WEAKENING",
            "WEAKENING_TO_LAGGING"
        ]

        for _, row in transitions_df.iterrows():
            t_type = row["transition_type"]
            transition_counts[t_type] = transition_counts.get(t_type, 0) + 1

        for trig in key_triggers:
            trig_df = transitions_df[transitions_df["transition_type"] == trig]
            sample_count = len(trig_df)

            trig_stats = {"sample_count": sample_count, "horizons": {}}
            for h in FORWARD_HORIZONS:
                h_key = f"{h}d"
                alphas = [r["forward_alphas"][h_key] for _, r in trig_df.iterrows() if r["forward_alphas"][h_key] is not None]
                if alphas:
                    trig_stats["horizons"][h_key] = {
                        "evaluable_samples": len(alphas),
                        "mean_alpha": round(float(np.mean(alphas)), 2),
                        "win_rate_pct": round((sum(1 for a in alphas if a > 0) / len(alphas)) * 100.0, 1)
                    }
                else:
                    trig_stats["horizons"][h_key] = {"evaluable_samples": 0, "mean_alpha": None, "win_rate_pct": None}

            trigger_performance[trig] = trig_stats

        # 4x4 Markov Transition Matrix (probability of moving to next quadrant)
        quadrants = ["LEADING", "IMPROVING", "WEAKENING", "LAGGING"]
        matrix = {q1: {q2: 0 for q2 in quadrants} for q1 in quadrants}

        for _, row in transitions_df.iterrows():
            q_from = row["prev_quadrant"]
            q_to = row["quadrant"]
            if q_from in matrix and q_to in matrix[q_from]:
                matrix[q_from][q_to] += 1

        matrix_pct = {}
        for q_from, targets in matrix.items():
            total = sum(targets.values())
            matrix_pct[q_from] = {
                q_to: round((count / max(1, total)) * 100.0, 1) if total > 0 else 0.0
                for q_to, count in targets.items()
            }

        return {
            "total_transitions_detected": len(transitions_df),
            "transition_counts": transition_counts,
            "transition_probability_matrix_pct": matrix_pct,
            "key_trigger_forward_performance": trigger_performance
        }

    def compute_persistence_statistics(self, sector_rrg_dfs: Dict[str, pd.DataFrame], dates: List[Any]) -> Dict[str, Any]:
        """Calculates streak length / duration spent inside each quadrant before rotating out."""
        quadrant_streaks = {"LEADING": [], "IMPROVING": [], "WEAKENING": [], "LAGGING": []}

        for sec, rrg_df in sector_rrg_dfs.items():
            current_quad = None
            current_len = 0

            for t in range(len(rrg_df)):
                r = float(rrg_df['rs_ratio'].iloc[t])
                m = float(rrg_df['rs_momentum'].iloc[t])
                q = self.rrg_engine.classify_quadrant(r, m)

                if q == current_quad:
                    current_len += 1
                else:
                    if current_quad and current_len > 0:
                        quadrant_streaks[current_quad].append(current_len)
                    current_quad = q
                    current_len = 1

            if current_quad and current_len > 0:
                quadrant_streaks[current_quad].append(current_len)

        persistence = {}
        for q, streaks in quadrant_streaks.items():
            if streaks:
                persistence[q] = {
                    "total_streaks": len(streaks),
                    "mean_duration_sessions": round(float(np.mean(streaks)), 1),
                    "mean_duration_weeks": round(float(np.mean(streaks)) / 5.0, 1),
                    "median_duration_sessions": int(np.median(streaks)),
                    "max_duration_sessions": int(np.max(streaks))
                }
            else:
                persistence[q] = {
                    "total_streaks": 0,
                    "mean_duration_sessions": 0.0,
                    "mean_duration_weeks": 0.0,
                    "median_duration_sessions": 0,
                    "max_duration_sessions": 0
                }

        return persistence

    def compute_whipsaw_statistics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculates frequency of false transitions (reversing within <= 3 sessions)."""
        transitions = df[df["is_transition"] == True]
        total_transitions = len(transitions)
        whipsaw_transitions = len(transitions[transitions["is_whipsaw"] == True])

        whipsaw_rate = round((whipsaw_transitions / max(1, total_transitions)) * 100.0, 1)

        # Whipsaw rate by quadrant
        by_quadrant = {}
        for q in ["LEADING", "IMPROVING", "WEAKENING", "LAGGING"]:
            q_trans = transitions[transitions["quadrant"] == q]
            q_whipsaw = len(q_trans[q_trans["is_whipsaw"] == True])
            q_total = len(q_trans)
            by_quadrant[q] = {
                "total_entries": q_total,
                "whipsaw_entries": q_whipsaw,
                "whipsaw_rate_pct": round((q_whipsaw / max(1, q_total)) * 100.0, 1) if q_total > 0 else 0.0
            }

        return {
            "total_transitions": total_transitions,
            "total_whipsaws": whipsaw_transitions,
            "overall_whipsaw_rate_pct": whipsaw_rate,
            "whipsaw_by_quadrant": by_quadrant
        }

    def compute_composite_score_statistics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Evaluates forward performance by Composite Strength Score quintiles."""
        ranges = [
            ("TIER_1_STRONG_LEADER", 70.0, 100.0),
            ("TIER_2_MODERATE_LEADER", 60.0, 69.9),
            ("TIER_3_NEUTRAL_CORE", 50.0, 59.9),
            ("TIER_4_UNDERPERFORMER", 40.0, 49.9),
            ("TIER_5_EXTREME_LAGGARD", 0.0, 39.9)
        ]

        tier_results = {}
        for name, min_s, max_s in ranges:
            tier_df = df[(df["composite_score"] >= min_s) & (df["composite_score"] <= max_s)]
            sample_count = len(tier_df)

            t_stats = {
                "score_range": f"{min_s} - {max_s}",
                "sample_count": sample_count,
                "horizons": {}
            }

            for h in FORWARD_HORIZONS:
                h_key = f"{h}d"
                alphas = [r["forward_alphas"][h_key] for _, r in tier_df.iterrows() if r["forward_alphas"][h_key] is not None]
                returns = [r["forward_returns"][h_key] for _, r in tier_df.iterrows() if r["forward_returns"][h_key] is not None]

                if alphas:
                    t_stats["horizons"][h_key] = {
                        "evaluable_samples": len(alphas),
                        "mean_return": round(float(np.mean(returns)), 2),
                        "mean_alpha": round(float(np.mean(alphas)), 2),
                        "win_rate_pct": round((sum(1 for a in alphas if a > 0) / len(alphas)) * 100.0, 1)
                    }
                else:
                    t_stats["horizons"][h_key] = {
                        "evaluable_samples": 0,
                        "mean_return": None,
                        "mean_alpha": None,
                        "win_rate_pct": None
                    }

            tier_results[name] = t_stats

        return tier_results
