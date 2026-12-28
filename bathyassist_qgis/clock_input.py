"""Clock input for two non-overlapping recording periods."""

import re
from datetime import datetime
from .i18n import bi


_WIDTH = str.maketrans("０１２３４５６７８９：．", "0123456789:.")
_CLOCK = re.compile(r"([0-9]{2}):?([0-9]{2}):?([0-9]{2})(\.[0-9]{1,3})?")


def normalize_time(text):
    """Return HH:MM:SS with the original fractional precision."""
    if not isinstance(text, str):
        raise ValueError(bi("時刻を入力してください。", "Enter a time."))
    value = text.strip().translate(_WIDTH)
    if re.fullmatch(r"[0-9]:[0-9]{4}(?:\.[0-9]{1,3})?", value):
        value = "0" + value
    match = _CLOCK.fullmatch(value)
    if match is None:
        raise ValueError(
            bi(
                "時刻は6桁です。例 090113、09:0113、0901:13、09:01:13。小数秒は3桁までです。",
                "Use 6 digits, e.g. 090113, 09:0113, 0901:13 or 09:01:13. "
                "Up to 3 fractional digits are allowed.",
            )
        )
    hour, minute, second, fraction = match.groups(default="")
    if int(hour) > 23 or int(minute) > 59 or int(second) > 59:
        raise ValueError(
            bi(
                "時は0～23、分・秒は0～59で指定してください。",
                "Hours 00–23, minutes and seconds 00–59.",
            )
        )
    return f"{hour.zfill(2)}:{minute}:{second}{fraction}"


class TimeInputError(ValueError):
    """Fixed user-facing text. No paths, exception traces or input dumps."""


def clock(text):
    try:
        return normalize_time(text)
    except ValueError as error:
        raise TimeInputError(str(error)) from error


def checked_periods(fields):
    if len(fields) != 4:
        raise TimeInputError(
            bi(
                "開始と終了を各2つ指定してください。",
                "Enter two starts and two ends.",
            )
        )
    stamps = []
    for i, value in enumerate(fields):
        try:
            stamps.append(clock(value))
        except TimeInputError as error:
            name = ("A", "B")[i // 2] + bi(
                (" の開始", " の終了")[i % 2], (" start", " end")[i % 2]
            )
            raise TimeInputError(name + "　" + str(error)) from error
    # Compare at the recorder's millisecond precision (36 and 36.000 coincide).
    parts = [datetime.fromisoformat("2000-01-01T" + s) for s in stamps]
    for i, name in ((0, "A"), (2, "B")):
        if parts[i] >= parts[i + 1]:
            raise TimeInputError(
                bi(
                    "時間帯{0}の終了を開始時刻 {1} より後にしてください。",
                    "Window {0} must end after its start at {1}.",
                ).format(name, stamps[i])
            )
    if parts[1] >= parts[2]:
        reason = (
            bi("時間帯AとBが重複しています。", "Windows A and B overlap.")
            if parts[0] <= parts[3]
            else bi("時間帯BがAより前です。", "Window B precedes A.")
        )
        raise TimeInputError(
            reason
            + bi(
                "\n両端の測点を含むため、Bの開始を {0} より後にしてください。",
                "\nBoth endpoints count. Start B after {0}.",
            ).format(stamps[1])
        )
    return stamps


def support_message(used_a, used_b):
    """Only for repeat windows without shared support."""
    counts = (
        bi("採用測点", "Accepted points") + f"  A {used_a} / B {used_b}"
    )
    if not used_a or not used_b:
        advice = bi(
            "採用測点が0件の時間帯があります。対象測線と時間帯の組み合わせ、抽出半幅、除外条件を確認してください。",
            "A window has no accepted points. Check the selected section "
            "against both time windows, the half-width and exclusions.",
        )
    else:
        advice = bi(
            "両時間帯に採用点がありますが、共通の支持区間がありません。範囲と欠測区間を確認してください。",
            "Both windows have accepted points but no shared support. "
            "Check station ranges and gaps.",
        )
    return counts + "\n" + advice
