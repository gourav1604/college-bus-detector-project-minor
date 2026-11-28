from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Optional, Tuple


ZoneType = Literal["INSIDE", "OUTSIDE", "DEADBAND"]
DirectionType = Literal["ENTRY", "EXIT"]


@dataclass(frozen=True)
class VirtualLineConfig:
    """Calibrated virtual gate line in normalized [0, 1] image coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float
    inside_ref_x: float
    inside_ref_y: float
    hysteresis_margin: float = 0.025

    def __post_init__(self) -> None:
        length = math.hypot(self.x2 - self.x1, self.y2 - self.y1)
        if length < 1e-4:
            raise ValueError("Virtual line endpoints cannot be identical.")
        # Ensure inside_ref is not strictly collinear with the virtual line
        raw_ref = self._raw_signed_distance(self.inside_ref_x, self.inside_ref_y)
        if abs(raw_ref) < 1e-4:
            raise ValueError("Inside-campus reference point cannot lie directly on the virtual line.")

    def _raw_signed_distance(self, px: float, py: float) -> float:
        dx = self.x2 - self.x1
        dy = self.y2 - self.y1
        length = math.hypot(dx, dy)
        # 2D cross product / length gives perpendicular signed distance
        return ((px - self.x1) * dy - (py - self.y1) * dx) / length

    @property
    def _inside_sign(self) -> float:
        raw_ref = self._raw_signed_distance(self.inside_ref_x, self.inside_ref_y)
        return 1.0 if raw_ref > 0 else -1.0

    def signed_distance(self, px: float, py: float) -> float:
        """Return signed perpendicular distance where INSIDE > 0 and OUTSIDE < 0."""
        return self._raw_signed_distance(px, py) * self._inside_sign

    def classify_zone(self, px: float, py: float) -> ZoneType:
        """Classify point into INSIDE, OUTSIDE, or DEADBAND using hysteresis margin."""
        dist = self.signed_distance(px, py)
        if dist >= self.hysteresis_margin:
            return "INSIDE"
        if dist <= -self.hysteresis_margin:
            return "OUTSIDE"
        return "DEADBAND"

    def segment_passes_near_line(
        self,
        p_prev: Tuple[float, float],
        p_curr: Tuple[float, float],
        endpoint_padding: float = 0.08,
    ) -> bool:
        """Check that the transition between p_prev and p_curr crosses within the gate span."""
        d1 = self.signed_distance(p_prev[0], p_prev[1])
        d2 = self.signed_distance(p_curr[0], p_curr[1])
        if d1 == d2:
            return False
        # Linear interpolation factor where track crosses the line (signed_distance == 0)
        alpha = -d1 / (d2 - d1)
        ix = p_prev[0] + alpha * (p_curr[0] - p_prev[0])
        iy = p_prev[1] + alpha * (p_curr[1] - p_prev[1])

        dx = self.x2 - self.x1
        dy = self.y2 - self.y1
        len_sq = dx * dx + dy * dy
        proj = ((ix - self.x1) * dx + (iy - self.y1) * dy) / len_sq
        return -endpoint_padding <= proj <= (1.0 + endpoint_padding)


def determine_crossing_direction(
    prev_stable_zone: Optional[ZoneType],
    current_zone: ZoneType,
    prev_point: Optional[Tuple[float, float]],
    curr_point: Tuple[float, float],
    line: VirtualLineConfig,
) -> Optional[DirectionType]:
    """Determine ENTRY (OUTSIDE->INSIDE) or EXIT (INSIDE->OUTSIDE) when hysteresis is cleared."""
    if prev_stable_zone is None or current_zone == "DEADBAND":
        return None
    if prev_stable_zone == current_zone:
        return None
    if prev_point is not None and not line.segment_passes_near_line(prev_point, curr_point):
        return None

    if prev_stable_zone == "OUTSIDE" and current_zone == "INSIDE":
        return "ENTRY"
    if prev_stable_zone == "INSIDE" and current_zone == "OUTSIDE":
        return "EXIT"
    return None
