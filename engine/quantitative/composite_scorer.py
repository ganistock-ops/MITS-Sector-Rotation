"""
MITS 360° - Quantitative Sector Composite Scorer & Transition Classifier (Modules 5 & 6)
Classifies sector rotation quadrants, detects quadrant transitions,
and computes a transparent, weighted Composite Sector Strength Score (0 to 100).

Scoring Model Specification:
1. Relative Strength Score (35% weight):
   Normalized from RS-Ratio centered at 100.
   Score_RS = clamp((RS-Ratio - 95.0) * 10.0, 0, 100)
2. Relative Momentum Score (25% weight):
   Normalized from RS-Momentum centered at 100.
   Score_Mom = clamp((RS-Momentum - 95.0) * 10.0, 0, 100)
3. Market Breadth Score (25% weight):
   Directly from Sector Participation Score (0 to 100)
   (50% % > 20 DMA + 50% % positive stocks)
4. Performance Consistency Score (15% weight):
   Evaluates 1-Week and 1-Month Alpha against NIFTY 500.
   Score_Perf = clamp(50.0 + (2.5 * Alpha_1W) + (1.5 * Alpha_1M), 0, 100)

Composite Score = 0.35 * Score_RS + 0.25 * Score_Mom + 0.25 * Score_Breadth + 0.15 * Score_Perf
"""

import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)

# Transparent component weights
WEIGHT_RS = 0.35
WEIGHT_MOMENTUM = 0.25
WEIGHT_BREADTH = 0.25
WEIGHT_CONSISTENCY = 0.15


class CompositeScorer:
    """Calculates individual factor scores and weighted composite sector strength."""

    def __init__(self):
        pass

    @staticmethod
    def clamp(val: float, min_val: float = 0.0, max_val: float = 100.0) -> float:
        """Clamps a floating point value between min_val and max_val."""
        return max(min_val, min(max_val, val))

    def calculate_composite_score(
        self,
        rs_ratio: float,
        rs_momentum: float,
        breadth_participation: float,
        alpha_1w: Optional[float],
        alpha_1m: Optional[float]
    ) -> Dict[str, float]:
        """
        Computes the 4 factor scores and the consolidated composite score (0 to 100).
        """
        # 1. Relative Strength Score (0 to 100)
        # RS-Ratio 95 -> 0, 100 -> 50, 105 -> 100
        rs_score = round(self.clamp((rs_ratio - 95.0) * 10.0), 1)

        # 2. Relative Momentum Score (0 to 100)
        # RS-Momentum 95 -> 0, 100 -> 50, 105 -> 100
        mom_score = round(self.clamp((rs_momentum - 95.0) * 10.0), 1)

        # 3. Market Breadth Score (0 to 100)
        breadth_score = round(self.clamp(breadth_participation), 1)

        # 4. Performance Consistency Score (0 to 100)
        a_1w = alpha_1w if alpha_1w is not None else 0.0
        a_1m = alpha_1m if alpha_1m is not None else 0.0
        perf_score = round(self.clamp(50.0 + (2.5 * a_1w) + (1.5 * a_1m)), 1)

        # 5. Composite Weighted Score
        composite = round(
            (WEIGHT_RS * rs_score) +
            (WEIGHT_MOMENTUM * mom_score) +
            (WEIGHT_BREADTH * breadth_score) +
            (WEIGHT_CONSISTENCY * perf_score),
            1
        )

        return {
            "composite_score": composite,
            "rs_component_score": rs_score,
            "momentum_component_score": mom_score,
            "breadth_component_score": breadth_score,
            "performance_consistency_score": perf_score
        }

    @staticmethod
    def detect_transition(current_quadrant: str, historical_trail: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Compares the latest quadrant (T-0) with the prior week (T-1) to detect rotation transitions.
        """
        if len(historical_trail) < 2:
            return {
                "has_transitioned": False,
                "previous_quadrant": current_quadrant,
                "transition_signal": "STEADY_REGIME",
                "transition_description": f"Consolidating in {current_quadrant} quadrant"
            }

        prev_point = historical_trail[-2]  # T-1 point
        prev_ratio = prev_point["rs_ratio"]
        prev_mom = prev_point["rs_momentum"]

        if prev_ratio >= 100.0:
            prev_quadrant = "LEADING" if prev_mom >= 100.0 else "WEAKENING"
        else:
            prev_quadrant = "IMPROVING" if prev_mom >= 100.0 else "LAGGING"

        has_transitioned = (current_quadrant != prev_quadrant)

        if has_transitioned:
            sig = f"{prev_quadrant}_TO_{current_quadrant}"
            desc = f"Active quadrant rotation from {prev_quadrant} to {current_quadrant}"
        else:
            sig = f"{current_quadrant}_CONTINUATION"
            desc = f"Sustained trend continuation inside {current_quadrant} quadrant"

        return {
            "has_transitioned": has_transitioned,
            "previous_quadrant": prev_quadrant,
            "transition_signal": sig,
            "transition_description": desc
        }
