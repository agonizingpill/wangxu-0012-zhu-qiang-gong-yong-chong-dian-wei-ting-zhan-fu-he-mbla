"""Translate post-charge model labels into whole, reviewable idle minutes."""
from domain.contracts import TICK_SECONDS

MIN_IDLE_RUN = 2


def assessment(intervals):
    # A low-power interval before the final active charge is a pause. A pair of
    # adjacent confident idle intervals after charging is the smallest fee evidence.
    charged = [idx for idx, interval in enumerate(intervals) if interval["state"] == "charging"]
    support = set()
    tail = intervals[charged[-1] + 1:] if charged else []
    run = []
    for interval in tail:
        if interval["state"] == "idle":
            run.append(interval["tick_at"])
            if len(run) >= MIN_IDLE_RUN:
                support.update(run)
        else:
            run.clear()
    return {
        "supported_idle_minutes": len(support) * (TICK_SECONDS // 60),
        "excluded_minutes": sum(row["state"] == "excluded" for row in intervals) * (TICK_SECONDS // 60),
        "uncertain_minutes": sum(row["state"] == "uncertain" for row in intervals) * (TICK_SECONDS // 60),
        "supported_idle_ticks": sorted(support),
    }
