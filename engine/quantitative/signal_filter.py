"""
MITS 360° - Quantitative Signal Filtering & Persistence Engine (Phase 5 Preparation)
Implements institutional signal-quality evaluation:
1. Configurable Persistence Filter (Default: Minimum 2 consecutive trading sessions in a quadrant).
   - Prevents noisy 1-session whipsaws (~49.7% unconfirmed noise documented in Phase 4 backtest).
2. Heading Confirmation Engine (Positive heading: 0° to 90° - North-East vector acceleration).
   - Independent, decoupled confirmation condition that can be toggled without breaking alerts.
3. Strict Preservation of Raw Market Data:
   - Single-session quadrant classifications, raw angles, and RRG coordinates remain fully visible
     and unaltered across the terminal interface.
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class RotationSignalFilterConfig:
    """Configurable parameters for institutional tactical alerts and rotational signals."""
    min_persistence_sessions: int = 2        # Configurable: Default minimum consecutive sessions in quadrant
    enable_heading_confirmation: bool = False  # Configurable: Decoupled toggle for heading confirmation
    positive_heading_min: float = 0.0        # Degrees: North-East vector start
    positive_heading_max: float = 90.0       # Degrees: North-East vector end
    min_composite_score: float = 50.0        # Minimum score threshold for bullish tactical alerts


class RotationSignalFilter:
    """
    Evaluates signal quality, persistence, and directional heading for automated alerts.
    Preserves all raw quadrant classifications and RRG coordinates without alteration.
    """

    def __init__(self, config: Optional[RotationSignalFilterConfig] = None):
        self.config = config or RotationSignalFilterConfig()

    def update_config(self, **kwargs) -> None:
        """Dynamically update filter parameters."""
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
                logger.info(f"Updated RotationSignalFilterConfig: {key} = {value}")
            else:
                logger.warning(f"Unknown config key: {key}")

    def evaluate_sector_signal(self, sector: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluates a single sector against persistence and heading confirmation criteria.
        Returns detailed diagnostics while preserving raw sector data.
        """
        raw_quadrant = sector.get("quadrant", "UNKNOWN")
        consecutive_sessions = sector.get("consecutive_sessions_in_quadrant", 1)
        heading_angle = float(sector.get("rotation_heading", 0))
        composite_score = float(sector.get("composite_score", 50.0))

        # 1. Evaluate Persistence Filter
        persistence_met = (consecutive_sessions >= self.config.min_persistence_sessions)

        # 2. Evaluate Heading Confirmation (0° to 90°: Positive North-East vector)
        heading_is_positive = (self.config.positive_heading_min <= heading_angle <= self.config.positive_heading_max)

        # 3. Combined Confirmation Logic
        if self.config.enable_heading_confirmation:
            # When heading confirmation is active, both persistence AND positive heading are required
            is_confirmed = persistence_met and heading_is_positive
            confirmation_type = "PERSISTENCE_AND_HEADING_CONFIRMED"
        else:
            # Decoupled default: Only persistence is mandatory; heading is informative
            is_confirmed = persistence_met
            confirmation_type = "PERSISTENCE_CONFIRMED" if persistence_met else "UNCONFIRMED_EARLY"

        # 4. Formulate Institutional Conviction & Signal Label
        if is_confirmed and heading_is_positive:
            conviction_rating = "HIGH CONVICTION - CONFIRMED"
            quality_badge = f"CONFIRMED ({consecutive_sessions}d Streak + Positive Vector)"
        elif is_confirmed:
            conviction_rating = "MODERATE CONVICTION - CONFIRMED"
            quality_badge = f"CONFIRMED ({consecutive_sessions}d Streak)"
        elif consecutive_sessions == 1:
            conviction_rating = "EARLY PROVISIONAL"
            quality_badge = "EARLY SIGNAL (1d - Pending Streak Confirmation)"
        else:
            conviction_rating = "LOW CONVICTION"
            quality_badge = f"UNCONFIRMED ({consecutive_sessions}d)"

        heading_indicator = {
            "angle": heading_angle,
            "is_positive": heading_is_positive,
            "direction_label": "North-East (Accelerating Alpha & Momentum)" if heading_is_positive else f"Rotational ({heading_angle}°)",
            "confirmation_enabled": self.config.enable_heading_confirmation,
            "confirmed": heading_is_positive if self.config.enable_heading_confirmation else True
        }

        return {
            "symbol": sector.get("symbol", ""),
            "raw_quadrant": raw_quadrant,
            "consecutive_sessions": consecutive_sessions,
            "persistence_threshold": self.config.min_persistence_sessions,
            "persistence_met": persistence_met,
            "heading": heading_indicator,
            "is_confirmed": is_confirmed,
            "confirmation_type": confirmation_type,
            "conviction_rating": conviction_rating,
            "quality_badge": quality_badge
        }

    def filter_alert_candidates(
        self,
        sectors: List[Dict[str, Any]],
        target_quadrants: Optional[List[str]] = None,
        require_confirmation: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Filters and ranks sectors for automated research alerts.
        """
        candidates = []
        for s in sectors:
            if target_quadrants and s.get("quadrant") not in target_quadrants:
                continue

            eval_res = self.evaluate_sector_signal(s)
            if require_confirmation and not eval_res["is_confirmed"]:
                continue

            s_copy = dict(s)
            s_copy["signal_evaluation"] = eval_res
            candidates.append(s_copy)

        return candidates
