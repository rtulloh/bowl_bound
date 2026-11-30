"""Bounded return-fumble locations for generated kick/return columns."""

from __future__ import annotations

from bowl_bound.models import RETURN_FUMBLE_BACKWARD_LIMIT

RETURN_FUMBLE_LOCATION_POLICY = "return-fumble-backward-bounded-v1"


def bound_return_fumble_location(yards: int) -> int:
    """Clamp a backward return-fumble location to the documented plausible bound.

    A provided value beyond ``RETURN_FUMBLE_BACKWARD_LIMIT`` is an internally
    inconsistent provider aggregate (two exist in 1,844 reviewed games: a 3-yard
    punt scored as a -54 net return and a 13-yard kickoff scored as -32), not a
    real spot. It is clamped so the engine cannot resolve a spurious end-zone
    safety; the loader rejects such values unless an explicit migration flag is used.
    """
    if type(yards) is not int:
        raise TypeError("return-fumble location must be an integer")
    return max(-RETURN_FUMBLE_BACKWARD_LIMIT, yards)
