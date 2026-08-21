from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from .embargo import outside_embargo


@dataclass(frozen=True)
class WalkForwardFold:
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    embargo_end: datetime
    train_indices: tuple[int, ...]
    test_indices: tuple[int, ...]

    def to_dict(self) -> dict:
        return {
            "train_start": self.train_start.isoformat(),
            "train_end": self.train_end.isoformat(),
            "test_start": self.test_start.isoformat(),
            "test_end": self.test_end.isoformat(),
            "embargo_end": self.embargo_end.isoformat(),
            "train_indices": list(self.train_indices),
            "test_indices": list(self.test_indices),
        }


def build_purged_walkforward_folds(
    timestamps: Iterable[datetime],
    *,
    train_window: timedelta,
    test_window: timedelta,
    step: timedelta,
    embargo: timedelta,
) -> list[WalkForwardFold]:
    times = list(timestamps)
    if not times:
        return []
    start = min(times)
    end = max(times)
    folds: list[WalkForwardFold] = []
    train_start = start
    while train_start + train_window + test_window <= end + timedelta(seconds=1):
        train_end = train_start + train_window
        test_start = train_end
        test_end = test_start + test_window
        train_indices = tuple(
            idx
            for idx, ts in enumerate(times)
            if train_start <= ts < train_end and outside_embargo(ts, test_start, test_end, embargo)
        )
        test_indices = tuple(idx for idx, ts in enumerate(times) if test_start <= ts < test_end)
        folds.append(
            WalkForwardFold(
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                embargo_end=test_end + embargo,
                train_indices=train_indices,
                test_indices=test_indices,
            )
        )
        train_start += step
    return folds
