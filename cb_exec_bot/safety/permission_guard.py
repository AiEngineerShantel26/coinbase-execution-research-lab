from __future__ import annotations


def permission_for_route(*, instrument_type: str, direction: str, live: bool) -> tuple[bool, str]:
    if live:
        return False, "live_execution_requires_explicit_guard_approval"
    if direction.upper() == "SHORT" and instrument_type.upper() == "SPOT":
        return False, "spot_short_execution_forbidden"
    return True, ""
