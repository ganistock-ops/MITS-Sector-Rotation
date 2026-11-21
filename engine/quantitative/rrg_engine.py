"""
MITS 360° - Quantitative RRG (Relative Rotation Graph) Engine (Modules 2 & 3)
Calculates RS-Ratio, RS-Momentum, Historical Trails, Heading Vectors,
and Four-Quadrant Rotation Classifications benchmarked against NIFTY 500.

Mathematical Specification:
1. Raw Relative Strength: RS(t) = (Sector_Price(t) / Benchmark_Price(t)) * 100
2. Normalized RS-Ratio:
   RS-Ratio(t) = 100 + [ (RS(t) - EMA_n(RS)(t)) / StdDev_n(RS)(t) ] * ScaleFactor
3. Normalized RS-Momentum:
   RS-Momentum(t) = 100 + [ (RS-Ratio(t) - EMA_m(RS-Ratio)(t)) / StdDev_m(RS-Ratio)(t) ] * ScaleFactor
4. Parameters: n = 10 periods, m = 10 periods, ScaleFactor = 1.25.
5. Heading Angle: theta = atan2(Delta_y, Delta_x) in degrees [0, 360).
"""

import math
import logging
from typing import Dict, List, Any, Tuple
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


class RRGEngine:
    """Calculates Relative Rotation Graph coordinates, trails, and quadrant classifications."""

    def __init__(self, ratio_period: int = 10, momentum_period: int = 10, scale_factor: float = 1.25):
        self.ratio_period = ratio_period
        self.momentum_period = momentum_period
        self.scale_factor = scale_factor

    def compute_rrg_series(self, rs_series: pd.Series) -> pd.DataFrame:
        """
        Computes rolling RS-Ratio and RS-Momentum series from raw Relative Strength.
        Avoids lookahead bias by using strictly causal rolling and exponential smoothing.
        """
        df = pd.DataFrame({"rs": rs_series})

        # 1. EMA and Rolling Standard Deviation of Raw RS
        ema_rs = df['rs'].ewm(span=self.ratio_period, adjust=False).mean()
        std_rs = df['rs'].rolling(window=self.ratio_period, min_periods=3).std().bfill()
        std_rs = std_rs.replace(0, np.nan).fillna(0.001)

        # 2. RS-Ratio calculation
        z_ratio = (df['rs'] - ema_rs) / std_rs
        df['rs_ratio'] = 100.0 + (z_ratio * self.scale_factor)

        # 3. EMA and Rolling Standard Deviation of RS-Ratio
        ema_ratio = df['rs_ratio'].ewm(span=self.momentum_period, adjust=False).mean()
        std_ratio = df['rs_ratio'].rolling(window=self.momentum_period, min_periods=3).std().bfill()
        std_ratio = std_ratio.replace(0, np.nan).fillna(0.001)

        # 4. RS-Momentum calculation
        z_momentum = (df['rs_ratio'] - ema_ratio) / std_ratio
        df['rs_momentum'] = 100.0 + (z_momentum * self.scale_factor)

        return df

    @staticmethod
    def classify_quadrant(rs_ratio: float, rs_momentum: float) -> str:
        """Classifies a coordinate into one of the four RRG quadrants."""
        if rs_ratio >= 100.0:
            return "LEADING" if rs_momentum >= 100.0 else "WEAKENING"
        else:
            return "IMPROVING" if rs_momentum >= 100.0 else "LAGGING"

    @staticmethod
    def calculate_heading_and_velocity(delta_x: float, delta_y: float) -> Tuple[int, str]:
        """
        Calculates direction angle in degrees [0, 360) and qualitative velocity category.
        Standard trigonometry:
        0° = East (RS expanding, Momentum flat)
        90° = North (RS flat, Momentum accelerating)
        180° = West (RS contracting, Momentum flat)
        270° = South (RS flat, Momentum decelerating)
        """
        rad = math.atan2(delta_y, delta_x)
        deg = math.degrees(rad)
        heading = int(round((deg + 360.0) % 360.0))

        vel = math.sqrt(delta_x**2 + delta_y**2)
        if vel >= 1.2:
            velocity_str = "Very High"
        elif vel >= 0.7:
            velocity_str = "High"
        elif vel >= 0.3:
            velocity_str = "Moderate"
        else:
            velocity_str = "Low"

        return heading, velocity_str

    def calculate_sector_rrg(self, sector_symbol: str, rs_series: pd.Series, dates: List[str]) -> Dict[str, Any]:
        """
        Computes complete RRG metrics for a single sector:
        - Current RS-Ratio & RS-Momentum
        - 1-Week changes
        - Heading & Velocity
        - 5-point weekly historical trail (T-4, T-3, T-2, T-1, T-0)
        - Quadrant classification & persistence
        """
        rrg_df = self.compute_rrg_series(rs_series)
        n_sessions = len(rrg_df)

        curr_ratio = float(round(rrg_df['rs_ratio'].iloc[-1], 2))
        curr_momentum = float(round(rrg_df['rs_momentum'].iloc[-1], 2))
        quadrant = self.classify_quadrant(curr_ratio, curr_momentum)

        # 1-Week (5-session) changes
        if n_sessions >= 6:
            prev_week_ratio = float(round(rrg_df['rs_ratio'].iloc[-6], 2))
            prev_week_mom = float(round(rrg_df['rs_momentum'].iloc[-6], 2))
            delta_ratio_1w = round(curr_ratio - prev_week_ratio, 2)
            delta_mom_1w = round(curr_momentum - prev_week_mom, 2)
        else:
            prev_week_ratio = curr_ratio
            prev_week_mom = curr_momentum
            delta_ratio_1w = 0.0
            delta_mom_1w = 0.0

        # Vector between T-1 and T-0
        heading, velocity = self.calculate_heading_and_velocity(delta_ratio_1w, delta_mom_1w)

        # Historical Trail: 5 weekly points (T-4, T-3, T-2, T-1, T-0)
        trail = []
        indices_step = [20, 15, 10, 5, 0]  # Sessions back from latest: 20 is oldest (T-4), 0 is latest (T-0)
        for i, step in enumerate(indices_step):
            idx = n_sessions - 1 - step
            if idx >= 0:
                t_date = dates[idx]
                r_val = float(round(rrg_df['rs_ratio'].iloc[idx], 2))
                m_val = float(round(rrg_df['rs_momentum'].iloc[idx], 2))
            else:
                t_date = dates[0]
                r_val = float(round(rrg_df['rs_ratio'].iloc[0], 2))
                m_val = float(round(rrg_df['rs_momentum'].iloc[0], 2))

            trail.append({
                "week": f"T-{4 - i}",
                "date": t_date,
                "rs_ratio": r_val,
                "rs_momentum": m_val
            })

        # Calculate weeks/sessions in current quadrant
        quadrant_history = [
            self.classify_quadrant(rrg_df['rs_ratio'].iloc[k], rrg_df['rs_momentum'].iloc[k])
            for k in range(n_sessions)
        ]
        consecutive_sessions = 0
        for q in reversed(quadrant_history):
            if q == quadrant:
                consecutive_sessions += 1
            else:
                break
        weeks_in_quadrant = max(1, int(round(consecutive_sessions / 5.0)))

        return {
            "sector_symbol": sector_symbol,
            "quadrant": quadrant,
            "current_rs_ratio": curr_ratio,
            "current_rs_momentum": curr_momentum,
            "change_rs_ratio_1w": delta_ratio_1w,
            "change_rs_momentum_1w": delta_mom_1w,
            "rotation_heading": heading,
            "rotation_velocity": velocity,
            "weeks_in_quadrant": weeks_in_quadrant,
            "consecutive_sessions_in_quadrant": consecutive_sessions,
            "historical_trail": trail
        }
