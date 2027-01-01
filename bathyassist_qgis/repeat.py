"""Split a corrected survey into two explicit, non-overlapping local
windows."""

from dataclasses import replace
from datetime import datetime, timezone
from .clock_input import (
    checked_periods as periods, clock, TimeInputError,
)

import numpy as np

from .engine import core
from .engine.correction19 import parse_timezone
from .i18n import bi
from .survey_time import window

__all__ = ["clock", "TimeInputError", "periods", "split"]


def split(dataset, fields):
    path, (root, m, j) = dataset
    info = m["surveys"][j]
    zone = parse_timezone(m["zone"])[0]
    bounds = window(info)
    if (
        not bounds
        or bounds[0].utcoffset() != zone.utcoffset(None)
        or info.get("role") != "corrected_sounding"
    ):
        raise ValueError(
            bi(
                "時刻欠測のない同日分の補正済み測点を選んでください。",
                "Select a single corrected day with complete timestamps.",
            )
        )
    stamps = [
        datetime.fromisoformat(info["date"] + "T" + s).replace(tzinfo=zone)
        for s in periods(fields)
    ]
    if stamps[0] < bounds[0] or stamps[-1] > bounds[-1]:
        raise TimeInputError(
            bi(
                "調査の記録時間内で指定してください。",
                "Use times within the recorded survey.",
            )
        )
    survey = core.load_survey(path, "line", tz=zone)
    survey.allow_zero = m.get("allow_zero", False)
    t = survey.data[:, 4]
    if (
        not np.isfinite(t).all()
        or np.any(np.diff(t) < 0)
        or survey.sha256 != info["sha256"]
    ):
        raise ValueError(
            bi(
                "元ファイルの変更・時刻欠測・時刻逆転を確認してください。",
                "Check for changed source, missing or reversed times.",
            )
        )
    items, slices = [], []
    for start, end in (stamps[:2], stamps[2:]):
        lo = np.searchsorted(
            t, round(start.timestamp() * 1000), side="left"
        )
        hi = np.searchsorted(t, round(end.timestamp() * 1000), side="right")
        keep = slice(lo, hi)
        arr = survey.data[keep].copy()
        if len(arr) < 2 or arr[0, 4] >= arr[-1, 4]:
            raise TimeInputError(
                bi(
                    "各時間帯に異なる時刻が2つ以上必要です。",
                    "Each window needs at least two distinct timestamps.",
                )
            )
        distinct = 1 + int(np.count_nonzero(arr[1:, 4] != arr[:-1, 4]))
        quality = dict(
            survey.quality,
            rows=len(arr),
            unique_times=distinct,
            duplicate_times=len(arr) - distinct,
        )
        quality["time_usable"] = quality["unique_times"] >= max(
            2, 0.01 * len(arr)
        )
        sliced = replace(
            survey,
            data=arr,
            rows=survey.rows[keep].copy(),
            track_segments=survey.track_segments[keep].copy()
            if survey.track_segments is not None else None,
            quality=quality,
            raw_depth=survey.raw_depth[keep].copy()
            if survey.raw_depth is not None
            else None,
        )
        sliced.allow_zero = survey.allow_zero
        gps = core.coordinate_mask(sliced)
        quality.update(
            gps_rows=int(gps.sum()),
            invalid_coordinate_rows=int((~gps).sum()),
            unique_xy=len(np.unique(arr[gps, :2], axis=0)),
        )
        for col, key in enumerate(
            ("latitude_step_deg", "longitude_step_deg")
        ):
            dif = np.diff(np.unique(arr[gps, col]))
            quality[key] = float(dif.min()) if len(dif) else None
        quality.pop("malformed_coordinate_rows", None)
        good = np.isfinite(arr[:, 5])
        usable = int(np.count_nonzero(good & gps))
        if usable < 2:
            raise ValueError(
                bi(
                    "時間帯内の有効な測点が不足しています。",
                    "Insufficient valid points in a window.",
                )
            )
        actual = [
            datetime.fromtimestamp(float(v) / 1000, zone).isoformat()
            for v in (arr[0, 4], arr[-1, 4])
        ]
        summary = {
            k: info[k]
            for k in ("role", "date", "sha256", "refs")
            if k in info
        }
        summary.update(
            local=actual,
            success=int(good.sum()),
            usable=usable,
            utc=[
                datetime.fromisoformat(t)
                .astimezone(timezone.utc)
                .isoformat()
                for t in actual
            ],
            missing_time=0,
            total=len(arr),
            missing_bed=int((~good).sum()),
            rows=len(arr),
        )
        items.append((path, (root, dict(m, surveys=[summary]), 0)))
        slices.append(sliced)
    return items, slices
