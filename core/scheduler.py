"""Scheduler stub for speed limit rule handling."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Any


@dataclass
class SpeedLimitRule:
    """Represent one scheduled speed limit rule period."""

    enabled: bool
    from_time: time
    to_time: time
    speed_bps: float


class Scheduler:
    """Stub scheduler that stores speed limit settings for future phases."""

    def __init__(self) -> None:
        """Initialize scheduler state with defaults and no active rules."""
        self.global_limit_enabled = False
        self.global_speed_bps = 0.0
        self.scheduled_limit_enabled = False
        self.rule: SpeedLimitRule | None = None

    def apply_settings(self, settings: dict[str, Any]) -> None:
        """Apply speed-related settings into in-memory scheduler state."""
        self.global_limit_enabled = self._to_bool(settings.get("speed_limit_enabled", "0"))
        self.global_speed_bps = self._to_float(settings.get("speed_limit_bps", "0"))
        self.scheduled_limit_enabled = self._to_bool(settings.get("scheduled_limit_enabled", "0"))

    def get_current_speed_limit_bps(self) -> float | None:
        """Return active speed limit in bytes/sec or None when unlimited."""
        if self.global_limit_enabled and self.global_speed_bps > 0:
            return self.global_speed_bps
        return None

    def _to_bool(self, value: Any) -> bool:
        """Convert scalar value to normalized boolean."""
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    def _to_float(self, value: Any) -> float:
        """Convert scalar value to float with safe fallback."""
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0


# END OF FILE
