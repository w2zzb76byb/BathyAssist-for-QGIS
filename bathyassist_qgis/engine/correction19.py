#!/usr/bin/env python3
"""測深時刻変換・音速補正・水位補正。XLSXの読み込みにはQGISのQtまたはdefusedxmlを使用。

depth_map_data.csv の列順は latitude,longitude,depth_m,temp_c,unix_ms。
水位Excelは以下の2形式を自動判別して読み込む:
  1) 標準形式: 先頭シート、A=日付、B=時刻、C=水位、D=標高(任意)、E=備考
     - A列の日付省略＋深夜0時跨ぎに対応
     - Excel ISO日付セル (t="d") に対応
  2) 企業形式: 先頭シート、C=日時(1セル)、D=標高(EL.m)、E=備考(任意)
     - ヘッダー行数が異なるシートでもデータ開始行を動的検出
複数の測深CSVを指定した場合、共通の基準水位（既定は初回調査開始時の水位）で一括補正し、
個別フォルダおよび全調査統合CSV（重複座標集約・調査間差分CSV含む）を出力する。
オプションで水温による音速補正およびタイムゾーン指定（JST固定解除）に対応。
"""

from __future__ import annotations

if __package__:
    from ..i18n import tr as _t
    from .safe_xlsx import Workbook, sheet_location
else:
    from safe_xlsx import Workbook, sheet_location

    def _t(text):
        return text  # stand-alone legacy CLI


import argparse
import bisect
import collections
import csv
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import sys
import tempfile
import zipfile

EPOCH = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
EXCEL_EPOCH = dt.datetime(1899, 12, 30)
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
VERSION = "3.1.19"

OUTPUT_FILENAMES = (
    "depth_corrected_all.csv",
    "qgis_depth_points.csv",
    "water_level_observations.csv",
    "qgis_unique_xy_median.csv",
    "processing_summary.json",
    "workbook_inputs.json",
    "depth_map_data_annotated.csv",
    "combined_qgis_depth_points.csv",
    "combined_depth_annotated.csv",
    "combined_qgis_unique_xy_median.csv",
    "combined_survey_diff.csv",
)

TIMEZONE_ALIASES = {
    "JST": "+09:00",
    "UTC": "+00:00",
    "GMT": "+00:00",
    "Z": "+00:00",
    "EST": "-05:00",
    "EDT": "-04:00",
    "CST": "-06:00",
    "CDT": "-05:00",
    "MST": "-07:00",
    "MDT": "-06:00",
    "PST": "-08:00",
    "PDT": "-07:00",
    "CET": "+01:00",
    "CEST": "+02:00",
    "ICT": "+07:00",
    "SGT": "+08:00",
    "KST": "+09:00",
    "AEST": "+10:00",
    "NZST": "+12:00",
}


def parse_timezone(spec: str) -> tuple[dt.timezone, str, str]:
    """タイムゾーン指定文字列を解析し、(tzinfo, 正規化ラベル, CSV時刻列名) を返す。

    受付例: 'JST', 'UTC', '+09:00', '-05:00', '+05:30', 'UTC+09:00', 'UTC+9',
            'UTC+09:00 (JST / 日本標準時)' 等。
    """
    if spec is None or not str(spec).strip():
        spec = "+09:00"
    raw = str(spec).strip()
    zone_code = raw.split("(", 1)[0].strip().upper()
    is_kst_alias = zone_code == "KST" or bool(
        re.search(r"\bKST\b", raw.upper())
    )
    if zone_code in TIMEZONE_ALIASES:
        zone_code = TIMEZONE_ALIASES[zone_code]
    if zone_code.startswith("UTC"):
        rest = zone_code[3:].strip()
        zone_code = "+00:00" if not rest else rest
    elif zone_code.startswith("GMT"):
        rest = zone_code[3:].strip()
        zone_code = "+00:00" if not rest else rest

    # コロンなしの3桁表記（例: +123）は +1:23 と誤解釈されるため拒否する。
    # 許可: +9, +09, +09:00, +0900, -5, -05:30
    if re.fullmatch(r"[+-]\d{3}", zone_code):
        raise ValueError(
            _t(
                "タイムゾーンの形式が不正です（指定値: {0}）。"
                "コロンなしの場合は +0900 のように4桁で指定してください。"
            ).format(repr(spec))
        )
    m = re.fullmatch(r"([+-])(\d{1,2})(?::?(\d{2}))?", zone_code)
    if not m:
        raise ValueError(
            _t(
                "タイムゾーンの形式が不正です（指定値: {0}）。JST、UTC、"
                "または +09:00 / -05:00 / UTC+08:00"
                " の形式で指定してください。"
            ).format(repr(spec))
        )
    sign = 1 if m.group(1) == "+" else -1
    hours = int(m.group(2))
    minutes = int(m.group(3) or "0")
    if minutes >= 60 or hours > 14 or (hours == 14 and minutes > 0):
        raise ValueError(
            _t(
                "タイムゾーンのオフセット範囲外です（-12:00 ～ +14:00）: {0}"
            ).format(repr(spec))
        )
    total_minutes = sign * (hours * 60 + minutes)
    if total_minutes < -12 * 60 or total_minutes > 14 * 60:
        raise ValueError(
            _t(
                "タイムゾーンのオフセット範囲外です（-12:00 ～ +14:00）: {0}"
            ).format(repr(spec))
        )

    tz = dt.timezone(dt.timedelta(minutes=total_minutes))
    sign_str = "+" if total_minutes >= 0 else "-"
    abs_min = abs(total_minutes)
    hh, mm = divmod(abs_min, 60)
    label = f"UTC{sign_str}{hh:02d}:{mm:02d}"
    if is_kst_alias and total_minutes == 9 * 60:
        time_col = "time_kst"
    elif total_minutes == 9 * 60:
        time_col = "time_jst"
    elif total_minutes == 0:
        time_col = "time_utc"
    else:
        time_col = "time_local"
    return tz, label, time_col


def iso_local(ms: int, tz: dt.timezone) -> str:
    return (
        (EPOCH + dt.timedelta(milliseconds=int(ms)))
        .astimezone(tz)
        .isoformat(timespec="milliseconds")
    )


def format_time_range(
    start_ms: int, end_ms: int, tz: dt.timezone, tz_label: str
) -> str:
    start_dt = (
        EPOCH + dt.timedelta(milliseconds=int(start_ms))
    ).astimezone(tz)
    end_dt = (EPOCH + dt.timedelta(milliseconds=int(end_ms))).astimezone(tz)
    start_str = start_dt.strftime("%Y-%m-%d %H:%M:%S")
    if start_dt.date() == end_dt.date():
        end_str = end_dt.strftime("%H:%M:%S")
    else:
        end_str = end_dt.strftime("%Y-%m-%d %H:%M:%S")
    return f"{start_str} ～ {end_str}" + (
        f" ({tz_label})" if tz_label else ""
    )


def format_duration(seconds: float) -> str:
    total_sec = max(0, int(round(seconds)))
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}時間{minutes}分{secs}秒"
    if minutes > 0:
        return f"{minutes}分{secs}秒"
    return f"{secs}秒"


def _feature_info(
    time_col: str, tz_label: str, sound_on: bool, sound_info: dict
) -> dict:
    """新機能（JST以外のタイムゾーン・音速補正）を使ったときだけ、summaryの末尾へ追記する情報。"""
    info = {}
    if time_col != "time_jst":
        info.update(timezone=tz_label, time_column=time_col)
    if sound_on:
        info.update(sound_info)
    return info


def _finalize_summary(
    summary: dict,
    time_col: str,
    tz_label: str,
    sound_on: bool,
    sound_info: dict,
) -> dict:
    """既存キーの名前・順序は旧版のまま（時刻キーの接尾辞だけ jst/utc/local に追従）、追加情報は末尾へ。"""
    suffix = time_col[len("time_"):]
    out = {}
    for key, value in summary.items():
        if key.endswith("_local") and key[: -len("_local")] in (
            "raw_start",
            "raw_end",
            "gps_start",
            "gps_end",
            "water_start",
            "water_end",
        ):
            key = f'{key[:-len("_local")]}_{suffix}'
        out[key] = value
    out.update(_feature_info(time_col, tz_label, sound_on, sound_info))
    return out


def calculate_sound_speed_mps(
    temp_c: float, salinity_psu: float = 0.0, depth_m: float = 0.0
) -> float:
    """水温・塩分・水深から水中音速 (m/s) を算出する。

    純水成分に Marczak (1997) 5次多項式、塩分成分に UNESCO / Chen & Millero (1977)
    の常圧項、浅海域の水圧項に経路平均水深 (depth_m / 2) × 0.0163 m/s/m を用いる。
    """
    t = float(temp_c)
    s = float(salinity_psu)
    raw_depth = float(depth_m)
    if not math.isfinite(t) or not -2.0 <= t <= 45.0:
        raise ValueError(
            _t("水温は有限値かつ -2.0 ～ 45.0 ℃である必要があります。")
        )
    if not math.isfinite(s) or not 0.0 <= s <= 45.0:
        raise ValueError(
            _t("塩分は有限値かつ 0 ～ 45 PSUである必要があります。")
        )
    if not math.isfinite(raw_depth) or raw_depth < 0.0:
        raise ValueError(_t("水深は有限の0以上である必要があります。"))
    d = raw_depth
    c0 = (
        1402.385
        + 5.038813 * t
        - 5.799136e-2 * (t**2)
        + 3.287156e-4 * (t**3)
        - 1.398845e-6 * (t**4)
        + 2.787860e-9 * (t**5)
    )
    if s > 0.0:
        a = (
            1.389
            - 1.262e-2 * t
            + 7.164e-5 * (t**2)
            + 2.006e-6 * (t**3)
            - 3.21e-8 * (t**4)
        )
        b = -1.922e-2 - 4.42e-5 * t
        d_sal = 1.727e-3
        c_sal = a * s + b * (s**1.5) + d_sal * (s**2)
    else:
        c_sal = 0.0
    c_depth = 0.0163 * (d * 0.5)
    return c0 + c_sal + c_depth


def _is_missing_marker(value) -> bool:
    """帳票で使われる欠測記号・OOXMLエラーセルの変換表現を判定する。"""
    if _missing(value):
        return True
    if not isinstance(value, str):
        return False
    text = value.strip()
    normalized = text.casefold()
    if normalized in {
        "欠測",
        "欠損",
        "欠",
        "不明",
        "未測",
        "-",
        "--",
        "---",
        "n/a",
        "na",
        "#n/a",
        "#value!",
        "#ref!",
        "#div/0!",
        "#name?",
        "#num!",
        "#null!",
    }:
        return True
    if normalized.startswith(("excelセル型=e, 値=", "excelセル型=b, 値=")):
        return True
    return False


def _missing(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _is_finite_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _number(value, row: int, label: str) -> float:
    if _missing(value):
        raise ValueError(
            _t(
                "水位データ {0} 行: {1}が欠損しています。補間せず停止しました。"
            ).format(row, label)
        )
    if not _is_finite_number(value):
        raise ValueError(
            _t(
                "水位データ {0} 行:"
                " {1}は有限の数値セルで入力してください（値={2}）。"
                "企業形式Excelの表の前後にある集計行・注記数値は、"
                "測定表から分けてください。"
            ).format(row, label, repr(value))
        )
    return float(value)


def _parse_iso_excel_date(
    text: str, tz: dt.timezone, cell_label: str = "Excelセル"
) -> float:
    """Excel ISO日付セル (t="d") の文字列をExcel 1900日付シリアル値へ変換する。"""
    s = (text or "").strip()
    if not s:
        raise ValueError(_t("空のISO日付セルです"))
    if (
        "T" not in s
        and " " not in s
        and ":" in s
        and not re.match(r"^\d{4}-\d{2}-\d{2}", s)
    ):
        norm_time = s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s
        t_obj = dt.time.fromisoformat(norm_time)
        if t_obj.tzinfo is not None:
            raise ValueError(
                _t(
                    "{0}の単独時刻にUTCオフセットが付いています。"
                    "日付跨ぎを安全に扱うため、"
                    "日付と結合した日時文字列を入力するか、"
                    "タイムゾーンなしの時刻を使用してください。"
                ).format(cell_label)
            )
        return (
            t_obj.hour * 3600
            + t_obj.minute * 60
            + t_obj.second
            + t_obj.microsecond / 1e6
        ) / 86400.0
    if "T" not in s and " " not in s:
        d_obj = dt.date.fromisoformat(s)
        return float((d_obj - EXCEL_EPOCH.date()).days)
    norm = s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s
    dt_obj = dt.datetime.fromisoformat(norm)
    if dt_obj.tzinfo is not None:
        dt_obj = dt_obj.astimezone(tz).replace(tzinfo=None)
    return (dt_obj - EXCEL_EPOCH).total_seconds() / 86400.0


def _split_cell_address(address: str) -> tuple[str, int]:
    col = address.rstrip("0123456789")
    row = int(address[len(col):])
    return col, row


def _parse_datetime_text(value: str) -> dt.datetime:
    """Excel企業帳票に貼り付けられた日時文字列を解析する。"""
    text = (
        value.strip()
        .replace("年", "/")
        .replace("月", "/")
        .replace("日", " ")
    )
    text = re.sub(r"\s+", " ", text).strip()
    for fmt in (
        "%Y/%m/%d %H:%M:%S.%f",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d",
        "%Y-%m-%d",
    ):
        try:
            return dt.datetime.strptime(text, fmt)
        except ValueError:
            pass
    try:
        norm = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        return dt.datetime.fromisoformat(norm)
    except ValueError as exc:
        raise ValueError(_t("日時形式を認識できません")) from exc


def _is_combined_datetime_value(value) -> bool:
    """企業形式C列の日時候補。日付のみの文字列・数値は観測日時にしない。"""
    if _is_finite_number(value):
        return value >= 25569
    if not isinstance(value, str) or not value.strip():
        return False
    text = value.strip()
    # 和文「2026年5月1日9:00」、ISO「...T09:00」、通常の空白区切りを許可。
    if not re.search(r"(?:T|\s|日)\d{1,2}:\d{2}", text, re.IGNORECASE):
        return False
    try:
        _parse_datetime_text(text)
        return True
    except ValueError:
        return False


def _read_combined_datetime_water(
    cells: dict,
    tz: dt.timezone,
    time_col: str,
    integer_datetime_rows: set[int] | None = None,
    merging=False,
) -> list[dict]:
    """企業形式（C列=日時1セル、D列=標高EL.m）を読み込む。

    観測ブロック内と直近の境界行を検査する。B列は帳票によって地点名等の
    属性列として使われるため、境界判定には使用しない。
    """
    all_cd_rows = sorted({
        _split_cell_address(a)[1]
        for a, v in cells.items()
        if _split_cell_address(a)[0] in ("C", "D") and not _missing(v)
    })
    if not all_cd_rows:
        raise ValueError(
            _t(
                "水位データがありません。C列=日時、"
                "D列=水位（EL.m）を確認してください。"
            )
        )

    def parse_candidate(value, row=None):
        if _is_finite_number(value):
            if value < 25569 or (
                float(value).is_integer()
                and integer_datetime_rows is not None
                and row not in integer_datetime_rows
            ):
                return None
            try:
                return EXCEL_EPOCH + dt.timedelta(days=float(value))
            except (OverflowError, ValueError):
                return None
        if isinstance(value, str) and _is_combined_datetime_value(value):
            try:
                return _parse_datetime_text(value.strip())
            except ValueError:
                return None
        return None

    # 連続する日時＋数値水位の行を観測候補とする。
    data_rows = [
        r
        for r in all_cd_rows
        if parse_candidate(cells.get(f"C{r}"), r) is not None
        and _is_finite_number(cells.get(f"D{r}"))
    ]
    if not data_rows:
        raise ValueError(
            _t(
                "水位データがありません。C列に日時、"
                "D列に水位（EL.m）の数値が入力されているか確認してください。"
            )
        )

    first_row, last_row = data_rows[0], data_rows[-1]
    inspect_rows = set(range(first_row, last_row + 1))

    def is_boundary_observation(row):
        c_val, d_val = cells.get(f"C{row}"), cells.get(f"D{row}")
        # 日時が欠けていても、D列が数値または明示欠測なら観測行の可能性がある。
        if parse_candidate(c_val, row) is None:
            return _is_missing_marker(c_val) and (
                _is_finite_number(d_val) or _is_missing_marker(d_val)
            )
        # 日付のみの整数シリアル＋D空欄は帳票日付ヘッダー/フッターとして扱う。
        # 時刻付き（小数部あり）の日時＋D欠測は欠測観測として検査する。
        if (
            _is_finite_number(c_val)
            and float(c_val).is_integer()
            and _missing(d_val)
            and (
                integer_datetime_rows is None
                or row not in integer_datetime_rows
            )
        ):
            return False
        # 日時があり、D列が数値・明示欠測・Boolean/Excelエラーなら検査対象。
        return _is_finite_number(d_val) or _is_missing_marker(d_val)

    # 前後は隣接行を走査。空行・非欠測文字列のD列・日時/水位と無関係な行で停止。
    row = first_row - 1
    while row >= 1:
        if all(_missing(cells.get(f"{col}{row}")) for col in "CDE"):
            break
        d_val = cells.get(f"D{row}")
        if (
            isinstance(d_val, str)
            and d_val.strip()
            and not _is_missing_marker(d_val)
        ):
            break
        if not is_boundary_observation(row):
            break
        inspect_rows.add(row)
        row -= 1

    row = last_row + 1
    max_row = max(all_cd_rows)
    while row <= max_row:
        if all(_missing(cells.get(f"{col}{row}")) for col in "CDE"):
            break
        d_val = cells.get(f"D{row}")
        if (
            isinstance(d_val, str)
            and d_val.strip()
            and not _is_missing_marker(d_val)
        ):
            break
        if not is_boundary_observation(row):
            break
        inspect_rows.add(row)
        row += 1

    # 整数シリアルの00:00観測は、実際のXLSXではセルの日時表示書式で識別する。
    # 書式情報がない直接呼び出しでは従来どおり整数シリアルを候補として扱う。

    for row in sorted(inspect_rows):
        c_val, el_val = cells.get(f"C{row}"), cells.get(f"D{row}")
        parsed = parse_candidate(c_val, row)
        if parsed is None:
            raise ValueError(
                _t(
                    "水位データ {0} 行: 日時C列が欠損・不正です（値={1}）。"
                ).format(row, repr(c_val))
            )
        if _missing(el_val) or not _is_finite_number(el_val):
            raise ValueError(
                _t(
                    "水位データ {0} 行:"
                    " 日時があるのに水位（標高D列）が欠損・非数値です（値={1}）。"
                ).format(row, repr(el_val))
            )

    output = []
    for row in range(first_row, last_row + 1):
        dt_val, el_val = cells.get(f"C{row}"), cells.get(f"D{row}")
        parsed_dt = parse_candidate(dt_val, row)
        if parsed_dt is None:
            raise ValueError(
                _t(
                    "水位データ {0} 行: C列の日時が不正または範囲外です（値={1}）。"
                ).format(row, repr(dt_val))
            )
        if _missing(el_val) or not _is_finite_number(el_val):
            raise ValueError(
                _t(
                    "水位データ {0} 行:"
                    " 日時があるのに水位（標高D列）が欠損・非数値です（値={1}）。"
                ).format(row, repr(el_val))
            )
        try:
            if parsed_dt.tzinfo is not None:
                parsed_dt = parsed_dt.astimezone(tz).replace(tzinfo=None)
            dt_serial = (parsed_dt - EXCEL_EPOCH).total_seconds() / 86400.0
            unix_ms = round(
                (parsed_dt.replace(tzinfo=tz) - EPOCH).total_seconds()
                * 1000
            )
        except (OverflowError, ValueError) as exc:
            raise ValueError(
                _t(
                    "水位データ {0} 行: 日時が扱える範囲を超えています。"
                ).format(row)
            ) from exc
        date_serial = math.floor(dt_serial)
        output.append({
            "source_excel_row": row,
            "date_excel": float(date_serial),
            "time_excel": dt_serial - date_serial,
            "time_unix_ms": unix_ms,
            time_col: iso_local(unix_ms, tz),
            "upstream_level_m": None,
            "water_level_el_m": float(el_val),
            "note": cells.get(f"E{row}", ""),
        })
    output.sort(key=lambda r: r["time_unix_ms"])
    times = [r["time_unix_ms"] for r in output]
    if not merging and (
        len(times) < 2 or any(b <= a for a, b in zip(times, times[1:]))
    ):
        raise ValueError(
            _t(
                "水位データの時刻は少なくとも2点必要で、重複は使用できません"
            )
        )
    return output


def _detect_water_sheet_mode(
    cells: dict, integer_datetime_rows: set[int] | None = None
) -> str:
    """セル内容から標準形式・企業形式を判別する。日付の継続行も考慮する。"""
    rows = sorted({_split_cell_address(a)[1] for a in cells})
    standard_rows = []
    combined_rows = []
    standard_date_seen = False
    for r in rows:
        a, b, c, d = (cells.get(f"{col}{r}") for col in "ABCD")
        if _is_finite_number(a) and a >= 25569 and float(a).is_integer():
            standard_date_seen = True
        elif not _missing(a) and not _is_finite_number(a):
            # A列に地点名・行番号文字列等がある企業形式では日付継続とみなさない。
            standard_date_seen = False

        # 標準形式: A=Excel日付（省略行は直前の日付を継承）、
        # B=Excel時刻、C=水位。Cは標高値の場合に100mを超えることもあるため、
        # 値の大きさだけで標準形式から除外しない。企業形式は通常A/Bの日付時刻対を持たない。
        if (
            standard_date_seen
            and _is_finite_number(b)
            and 0 <= b < 1
            and _is_finite_number(c)
        ):
            standard_rows.append(r)

        # 企業形式: C=Excel日時シリアル、D=標高等の数値。
        # 水位値（通常数m〜数十m）を日時と誤認しないよう日付シリアル相当を要求。
        combined_datetime = _is_combined_datetime_value(c)
        if (
            _is_finite_number(c)
            and float(c).is_integer()
            and integer_datetime_rows is not None
            and r not in integer_datetime_rows
        ):
            combined_datetime = False
        if combined_datetime and _is_finite_number(d):
            combined_rows.append(r)

    if standard_rows and len(standard_rows) >= len(combined_rows):
        return "standard"
    if combined_rows:
        return "combined"
    return "standard"


def read_water_xlsx(
    path: Path,
    tz: dt.timezone = dt.timezone(dt.timedelta(hours=9)),
    time_col: str = "time_jst",
    *, preview_sheet=None, merging=False,
) -> list[dict]:
    """全観測行を検査した後にモードを決定。標準形式・企業形式・ISO日付セルに対応。"""
    with zipfile.ZipFile(path) as z:
        workbook = Workbook(z)
        book = workbook.read("xl/workbook.xml")
        properties = book.find("s:workbookPr", NS)
        if properties is not None and properties.get("date1904") in (
            "1",
            "true",
        ):
            raise ValueError(
                _t(
                    "このExcelは1904日付システムです。"
                    "1900日付システムのテンプレートに日時を転記してください。"
                )
            )
        first = book.find("s:sheets/s:sheet", NS)
        if preview_sheet is not None:
            sheets = list(book.findall("s:sheets/s:sheet", NS))
            if not 0 <= preview_sheet < len(sheets):
                raise ValueError(_t("水位Excelにシートがありません。"))
            first = sheets[preview_sheet]
        if first is None:
            raise ValueError(_t("水位Excelにシートがありません。"))
        relationship = first.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/"
            "relationships}id"
        )
        rels = workbook.read("xl/_rels/workbook.xml.rels")
        sheet_path = sheet_location(rels, relationship)
        # Excelの表示形式から日時セルのスタイルを抽出。整数シリアルの00:00と
        # 日付だけのヘッダー/フッターを区別するために使用する。
        # numFmtIdは書式番号、セルのs属性はcellXfs内のインデックス。
        # 両者を混同せず、組み込み/カスタム書式の双方を対応付ける。
        time_format_ids = set(range(18, 23)) | {45, 46, 47}
        datetime_style_ids = set()
        if "xl/styles.xml" in z.namelist():
            styles_root = workbook.read("xl/styles.xml")
            numfmts = styles_root.find("s:numFmts", NS)
            if numfmts is not None:
                for fmt in numfmts.findall("s:numFmt", NS):
                    code = fmt.get("formatCode", "").lower()
                    # 引用文字、エスケープ、間隔、繰返し、色/条件/ロケールを除く。
                    # 経過時間の [h] / [m] / [s] は時刻情報として保持する。
                    cleaned = re.sub(r'"[^"]*"|\\.|_.|\*.', "", code)
                    cleaned = re.sub(
                        r"\[([^\]]*)\]",
                        lambda m: (
                            m.group(1)
                            if re.fullmatch(r"h+|m+|s+", m.group(1))
                            else ""
                        ),
                        cleaned,
                    )
                    if (
                        re.search(r"[hs]", cleaned)
                        or "am/pm" in cleaned
                        or "a/p" in cleaned
                    ):
                        try:
                            time_format_ids.add(int(fmt.get("numFmtId")))
                        except (TypeError, ValueError):
                            pass
            cell_xfs = styles_root.find("s:cellXfs", NS)
            if cell_xfs is not None:
                for idx, xf in enumerate(cell_xfs.findall("s:xf", NS)):
                    try:
                        format_id = int(xf.get("numFmtId", "0"))
                    except ValueError as exc:
                        raise ValueError(
                            _t(
                                "水位Excel: cellXfsの書式番号が不正です（スタイル {0}）。"
                            ).format(idx)
                        ) from exc
                    if format_id in time_format_ids:
                        datetime_style_ids.add(idx)
        datetime_style_rows = set()
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in workbook.read("xl/sharedStrings.xml"):
                parts = list(si.findall("s:t", NS)) + list(
                    si.findall("s:r/s:t", NS)
                )
                shared.append("".join(t.text or "" for t in parts))
        root = workbook.read(sheet_path)
        cells = {}
        for c in root.findall("s:sheetData/s:row/s:c", NS):
            address = c.get("r")
            if preview_sheet is not None:
                if not re.fullmatch(r"[A-Z][1-9][0-9]{0,6}", address or ""):
                    continue
                if address in cells:
                    raise ValueError(
                        _t(
                            "水位ExcelのXMLが不正です。DTD・外部参照を含まないXLSXで保存し直してください。"
                        )
                    )
            elif not address or address.rstrip("0123456789") not in (
                "A",
                "B",
                "C",
                "D",
                "E",
            ):
                continue
            v = c.find("s:v", NS)
            formula = c.find("s:f", NS)
            if (
                formula is not None
                and (v is None or v.text is None)
                and c.get("t") != "str"
            ):
                raise ValueError(
                    _t(
                        "水位Excel {0}: 数式の計算済み値がありません。"
                        "Excelで再計算して保存してください。"
                    ).format(address)
                )
            cell_type = c.get("t")
            if address.startswith("C"):
                style_text = c.get("s", "0")
                if not re.fullmatch(r"[0-9]+", style_text):
                    raise ValueError(
                        _t(
                            "水位Excel {0}: スタイル番号が不正です（値={1}）。"
                        ).format(address, repr(style_text))
                    )
                style_id = int(style_text)
                if style_id in datetime_style_ids:
                    datetime_style_rows.add(_split_cell_address(address)[1])
                # ISO日時セルは表示形式によらず、日時文字列そのものに時刻がある。
                if (
                    cell_type == "d"
                    and v is not None
                    and v.text
                    and re.search(r"[T ]\d{2}:\d{2}", v.text)
                ):
                    datetime_style_rows.add(_split_cell_address(address)[1])
            if cell_type == "s":
                if v is None or v.text is None:
                    raise ValueError(
                        _t(
                            "水位Excel {0}: 共有文字列の参照値が空です。"
                        ).format(address)
                    )
                try:
                    shared_index = int(v.text)
                    if shared_index < 0 or shared_index >= len(shared):
                        raise ValueError(
                            _t("共有文字列インデックスが範囲外です")
                        )
                    value = shared[shared_index]
                except (ValueError, IndexError) as exc:
                    raise ValueError(
                        _t(
                            "水位Excel {0}: 共有文字列インデックスが不正です。"
                        ).format(address)
                    ) from exc
            elif cell_type == "inlineStr":
                parts = list(c.findall("s:is/s:t", NS)) + list(
                    c.findall("s:is/s:r/s:t", NS)
                )
                value = "".join(t.text or "" for t in parts)
            elif cell_type == "str":
                value = "" if v is None else (v.text or "")
            elif cell_type == "d" and v is not None and v.text is not None:
                try:
                    value = _parse_iso_excel_date(
                        v.text,
                        tz,
                        (
                            "標準形式B列"
                            if address.startswith("B")
                            else (
                                "企業形式C列"
                                if address.startswith("C")
                                else f"{address}セル"
                            )
                        ),
                    )
                except ValueError as exc:
                    raise ValueError(
                        _t(
                            "水位Excel {0}:"
                            " ISO日付セルの解析に失敗しました（値={1}）。"
                            "詳細: {2}"
                        ).format(address, repr(v.text), exc)
                    ) from exc
            elif cell_type in ("e", "b"):
                value = (
                    f"Excelセル型={cell_type},"
                    f' 値={v.text if v is not None else ""}'
                )
            elif v is not None and v.text is not None:
                try:
                    value = float(v.text)
                except ValueError:
                    value = v.text
            else:
                continue
            cells[address] = value

    if preview_sheet is not None:
        return [s.get("name") for s in sheets], cells
    if _detect_water_sheet_mode(cells, datetime_style_rows) == "combined":
        return _read_combined_datetime_water(
            cells, tz, time_col, datetime_style_rows, merging
        )

    # B=時刻(0以上1未満)、C=水位の組を全行から探し、ヘッダー行数を自動判定する。
    candidate_rows = sorted({
        _split_cell_address(a)[1]
        for a, v in cells.items()
        if _split_cell_address(a)[0] in ("A", "B", "C") and not _missing(v)
    })
    data_rows = []
    date_seen = False
    for r in candidate_rows:
        a, b, c = cells.get(f"A{r}"), cells.get(f"B{r}"), cells.get(f"C{r}")
        if _is_finite_number(a) and a >= 25569 and float(a).is_integer():
            date_seen = True
        elif not _missing(a) and not _is_finite_number(a):
            date_seen = False
        if (
            date_seen
            and _is_finite_number(b)
            and 0 <= b < 1
            and _is_finite_number(c)
        ):
            data_rows.append(r)
    if not data_rows:
        raise ValueError(
            _t(
                "標準形式の水位データを検出できません。"
                "有効な観測行がありません。A=日付、B=時刻、"
                "C=水位の列配置を確認してください。"
            )
        )

    # 有効データ群の内部と、その直後に連続する日付省略行を検査する。
    # フッターの集計値（例: B=0.2, C='最大上昇幅'）は、C列が明確な
    # 欠測値ではない文字列なら表外注記として検査を打ち切る。
    last_data_anchor = data_rows[-1]
    explicit_date_rows = set()
    # 先頭有効行より前も含め、日付＋時刻の観測行形状を持つ行を検査する。
    # 日付だけの帳票ヘッダー（B列が見出し等）は除外する。
    for rr in candidate_rows:
        av, bv, cv = (
            cells.get(f"A{rr}"),
            cells.get(f"B{rr}"),
            cells.get(f"C{rr}"),
        )
        date_anchor = (
            _is_finite_number(av) and av >= 25569 and float(av).is_integer()
        )
        time_valid = _is_finite_number(bv) and 0 <= bv < 1
        time_missing = _missing(bv)
        time_explicit_missing = (not _missing(bv)) and _is_missing_marker(
            bv
        )
        level_numeric = _is_finite_number(cv)
        level_missing = _is_missing_marker(cv)
        # B/C両方空欄の日付ヘッダーは除外する。一方、時刻が有効なら
        # C空欄も欠測観測として検出する。Cの作成者名等は欠測記号ではないため除外。
        observation_shape = (
            (time_valid and (level_numeric or level_missing))
            or (time_missing and level_numeric)
            or (time_explicit_missing and (level_numeric or level_missing))
        )
        if date_anchor and observation_shape:
            explicit_date_rows.add(rr)
    for rr in explicit_date_rows:
        bv, cv = cells.get(f"B{rr}"), cells.get(f"C{rr}")
        if (
            not _is_finite_number(bv)
            or not 0 <= bv < 1
            or not _is_finite_number(cv)
        ):
            raise ValueError(
                _t(
                    "水位データ {0} 行:"
                    " 日付A列があるのに時刻B列または水位C列が欠損・非数値です。"
                    "(B={1}, C={2})"
                ).format(rr, repr(bv), repr(cv))
            )

    # 有効データ最終行の直後を走査。完全空行・A列の文字列見出し・
    # C列の集計文字列で終了し、日付省略行の末尾欠測だけを捕捉する。
    rr = last_data_anchor + 1
    while True:
        av, bv, cv = (
            cells.get(f"A{rr}"),
            cells.get(f"B{rr}"),
            cells.get(f"C{rr}"),
        )
        if all(_missing(cells.get(f"{col}{rr}")) for col in "ABCDE"):
            break
        if isinstance(av, str) and av.strip():
            break
        # 日付だけの表外行、またはD/Eの通常注記だけの行は観測とみなさない。
        # 欠測記号や標高数値が残る行はこの除外条件に入れない。
        if (
            _missing(bv)
            and _missing(cv)
            and (
                _missing(av)
                or (
                    _is_finite_number(av)
                    and av >= 25569
                    and float(av).is_integer()
                )
            )
            and all(
                _missing(v)
                or (isinstance(v, str) and not _is_missing_marker(v))
                for v in (cells.get(f"D{rr}"), cells.get(f"E{rr}"))
            )
        ):
            break
        if _is_finite_number(av) and av >= 25569 and float(av).is_integer():
            if (
                not _is_finite_number(bv)
                or not 0 <= bv < 1
                or not _is_finite_number(cv)
            ):
                raise ValueError(
                    _t(
                        "水位データ {0} 行:"
                        " 日付A列があるのに時刻B列または水位C列が欠損・非数値です。"
                        "(B={1}, C={2})"
                    ).format(rr, repr(bv), repr(cv))
                )
            rr += 1
            continue
        if _missing(av):
            if _is_finite_number(bv) and 0 <= bv < 1:
                if _is_finite_number(cv):
                    rr += 1
                    continue
                if _is_missing_marker(cv):
                    raise ValueError(
                        _t(
                            "水位データ {0} 行:"
                            " 日付省略行の時刻B列があるのに水位C列が欠損しています。"
                            "(B={1}, C={2})"
                        ).format(rr, repr(bv), repr(cv))
                    )
                break
            if (
                _missing(bv) or _is_missing_marker(bv)
            ) and _is_finite_number(cv):
                raise ValueError(
                    _t(
                        "水位データ {0} 行:"
                        " 日付省略行に数値水位があるのに時刻B列が欠損しています。"
                        "(B={1}, C={2})"
                    ).format(rr, repr(bv), repr(cv))
                )
            if (
                _missing(bv) or _is_missing_marker(bv)
            ) and _is_missing_marker(cv):
                raise ValueError(
                    _t(
                        "水位データ {0} 行:"
                        " 日付省略行の時刻B列・水位C列が欠損しています。"
                        "(B={1}, C={2})"
                    ).format(rr, repr(bv), repr(cv))
                )
        # 観測行の形をしていない行に到達したらフッターとして終了。
        break

    first_data_row = data_rows[0]
    last_data_row = data_rows[-1]
    note_headers = {
        "備考",
        "備考欄",
        "注記",
        "メモ",
        "note",
        "notes",
        "remark",
        "remarks",
    }
    # 観測直前の列見出しを優先し、表より前の別欄の「備考」で標高列を消さない。
    header_rows = [
        r
        for r in range(1, first_data_row)
        if str(cells.get(f"B{r}", "")).strip().lower()
        in {"時刻", "時間", "time"}
        and (
            "水位" in str(cells.get(f"C{r}", ""))
            or str(cells.get(f"C{r}", "")).strip().lower()
            in {"level", "water level"}
        )
    ]
    if header_rows:
        notes_in_d = (
            str(cells.get(f"D{header_rows[-1]}", "")).strip().lower()
            in note_headers
        )
    else:
        # 明確な表見出しがない場合は従来の備考見出しに対応する。
        notes_in_d = any(
            str(cells.get(f"D{r}", "")).strip().lower() in note_headers
            for r in range(1, first_data_row)
        )
    level_col = None if notes_in_d else "D"

    output = []
    data_row_set = set(data_rows)
    date_serial = None
    prev_time_serial = None
    for row in range(first_data_row, last_data_row + 1):
        date_value = cells.get(f"A{row}")
        date_omitted = _missing(date_value)
        if not date_omitted:
            date_serial = _number(date_value, row, _t("日付A列"))
            if date_serial < 25569 or date_serial != int(date_serial):
                raise ValueError(
                    _t(
                        "水位データ {0} 行: A列の日付が1970年以前、"
                        "または不正です。"
                        "Excel日付シリアル（25569以上）を確認してください。"
                    ).format(row)
                )
            prev_time_serial = None
        if row not in data_row_set:
            if all(_missing(cells.get(f"{col}{row}")) for col in "ABC"):
                raise ValueError(
                    _t(
                        "水位データ {0} 行:"
                        " 観測データ範囲内に空行があります。"
                        "欠損を補間せず停止しました。"
                    ).format(row)
                )
            raise ValueError(
                _t(
                    "水位データ {0} 行: 観測データ範囲内に不完全な行があります。"
                ).format(row)
            )
        if date_serial is None:
            raise ValueError(
                _t(
                    "水位データ {0} 行: 日付A列が欠損しています。"
                    "先頭の観測日に日付を入力してください。"
                ).format(row)
            )
        time_serial = _number(cells.get(f"B{row}"), row, _t("時刻B列"))
        if not 0 <= time_serial < 1:
            raise ValueError(
                _t(
                    "水位データ {0} 行:"
                    " 時刻B列には00:00以上24:00未満のExcelの時刻を入力してください。"
                ).format(row)
            )

        # 日付A列省略時の深夜0時跨ぎを自動判定（12時間以上の巻き戻りを日付繰り上げとする）
        if (
            date_omitted
            and prev_time_serial is not None
            and time_serial < prev_time_serial
        ):
            if (prev_time_serial - time_serial) >= 0.5:
                date_serial += 1.0
            else:
                raise ValueError(
                    _t(
                        "水位データ {0} 行:"
                        " 日付A列が空欄のまま時刻B列が前行より逆転しています（12時間以上空く場合や判定できない日付跨ぎは、"
                        "A列に日付を明示してください）。"
                    ).format(row)
                )
        prev_time_serial = time_serial

        upstream = _number(cells.get(f"C{row}"), row, _t("水位C列"))
        el_value = cells.get(f"D{row}") if level_col else None
        level = (
            None
            if _missing(el_value)
            else _number(el_value, row, _t("標高D列"))
        )
        try:
            if merging:
                # Preserve sub-second distinctions across sheet layouts.
                naive = EXCEL_EPOCH + dt.timedelta(
                    days=date_serial,
                    milliseconds=round(time_serial * 86400000),
                )
            else:
                naive = EXCEL_EPOCH + dt.timedelta(
                    seconds=round((date_serial + time_serial) * 86400)
                )
        except (OverflowError, ValueError) as exc:
            raise ValueError(
                _t(
                    "水位データ {0} 行: 日付または時刻が扱える範囲を超えています。"
                ).format(row)
            ) from exc
        unix_ms = round(
            (naive.replace(tzinfo=tz) - EPOCH).total_seconds() * 1000
        )
        rec = {
            "source_excel_row": row,
            "date_excel": date_serial,
            "time_excel": time_serial,
            "time_unix_ms": unix_ms,
            time_col: iso_local(unix_ms, tz),
            "upstream_level_m": upstream,
            "water_level_el_m": level,
            "note": cells.get(f'{"D" if notes_in_d else "E"}{row}', ""),
        }
        output.append(rec)

    missing_el = [
        r["source_excel_row"]
        for r in output
        if r["water_level_el_m"] is None
    ]
    if missing_el and len(missing_el) != len(output):
        shown = ", ".join(map(str, missing_el[:10]))
        raise ValueError(
            _t(
                "標高D列が一部だけ欠損しています（Excel行: {0}）。"
                "標高を補完するか、標高列を全観測で空欄にしてください。"
                "自動推定せず停止しました。"
            ).format(shown)
        )
    if not missing_el:
        site_datum_el_m = (
            output[0]["water_level_el_m"] - output[0]["upstream_level_m"]
        )
        for r in output[1:]:
            row_datum = r["water_level_el_m"] - r["upstream_level_m"]
            if abs(row_datum - site_datum_el_m) > 0.01:
                raise ValueError(
                    _t(
                        "水位データ {0} 行:"
                        " 水位基準点の標高が最初の有効行と不一致"
                        " (先頭={1}m, この行={2}m)。"
                        "列ずれ・単位・転記を確認してください。"
                        "丸め済み帳票を許容するため差の許容値は0.01mです。"
                    ).format(
                        r["source_excel_row"],
                        format(site_datum_el_m, ".6f"),
                        format(row_datum, ".6f"),
                    )
                )
    output.sort(key=lambda r: r["time_unix_ms"])
    times = [r["time_unix_ms"] for r in output]
    if not merging and (
        len(times) < 2 or any(b <= a for a, b in zip(times, times[1:]))
    ):
        raise ValueError(
            _t("水位時刻は少なくとも2点必要で、重複は使用できません")
        )
    return output


def interpolate(
    t: int, times: list[int], levels: list[float], method="linear",
    blocked=(),
):
    """範囲外を外挿しない。観測区間の両端を含む。"""
    if t < times[0] or t > times[-1]:
        return None, None
    if t == times[-1]:
        return levels[-1], len(times) - 2
    j = min(bisect.bisect_right(times, t) - 1, len(times) - 2)
    if j in blocked and t != times[j]:
        return None, None
    if method == "previous":
        return levels[j], j
    weight = (t - times[j]) / (times[j + 1] - times[j])
    return levels[j] + weight * (levels[j + 1] - levels[j]), j


def write_csv(path: Path, records: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in records:
            formatted = {
                k: (
                    (0.0 if round(v, 9) == 0 else round(v, 9))
                    if isinstance(v, float)
                    and k not in [
                        "latitude",
                        "longitude",
                        "date_excel",
                        "time_excel",
                        "water_u_m",
                        "bed_water_u_m",
                        "depth_u_m",
                        "bed_u_m",
                    ]
                    else v
                )
                for k, v in row.items()
            }
            w.writerow(formatted)


def write_annotated_csv(
    path: Path,
    raw_tuples: list[tuple],
    allrows: list[dict],
    has_water: bool,
    time_col: str,
    sound_speed_enabled: bool = False,
    include_header: bool = True,
) -> None:
    """元データ5列をそのまま維持し、右端に時刻（および補正後水深）を追記して出力。"""
    headers = [
        "latitude",
        "longitude",
        "depth_m",
        "temp_c",
        "unix_ms",
        time_col,
    ]
    if sound_speed_enabled:
        headers.append("depth_sound_corrected_m")
    if has_water:
        headers.append("depth_corrected_m")
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if include_header:
            w.writerow(headers)
        for raw_row, res in zip(raw_tuples, allrows):
            out_row = list(raw_row) + [res[time_col]]
            if sound_speed_enabled:
                d_sc = res.get("depth_sound_corrected_m")
                out_row.append(
                    ""
                    if d_sc is None
                    else (0.0 if round(d_sc, 9) == 0 else round(d_sc, 9))
                )
            if has_water:
                d_corr = res["depth_ref_m"]
                out_row.append(
                    ""
                    if d_corr is None
                    else (
                        0.0 if round(d_corr, 9) == 0 else round(d_corr, 9)
                    )
                )
            w.writerow(out_row)


def build_display_source_names(raw_paths: list[Path]) -> dict[Path, str]:
    """複数CSVに同名ファイルが含まれる場合、親ディレクトリ名を含む一意ラベルを生成する。"""
    resolved = [p.resolve() for p in raw_paths]
    name_counts = collections.Counter(p.name for p in resolved)
    if all(c == 1 for c in name_counts.values()):
        return {p: p.name for p in resolved}

    labels: dict[Path, str] = {}
    try:
        common = Path(os.path.commonpath([str(p.parent) for p in resolved]))
    except ValueError:
        common = None

    for p in resolved:
        if common is not None:
            labels[p] = p.relative_to(common).as_posix()
        else:
            labels[p] = f"{p.parent.name}/{p.name}"

    if len(set(labels.values())) != len(resolved):
        for p in resolved:
            drive = p.anchor.rstrip(":/\\") or "root"
            labels[p] = f"{drive}/{p.parent.name}/{p.name}"
    if len(set(labels.values())) != len(resolved):
        # Preserve the legacy display suffix only for ambiguous CSV paths.
        def display_id(path):
            return hashlib.sha1(
                str(path).encode(), usedforsecurity=False
            ).hexdigest()[:8]

        labels = {p: f"{labels[p]} [{display_id(p)}]" for p in resolved}
    return labels


def _safe_subdir_name(idx: int, source_label: str) -> str:
    stem_label = (
        source_label[:-4]
        if source_label.lower().endswith(".csv")
        else source_label
    )
    safe_stem = "".join(
        ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in stem_label
    )
    safe_stem = re.sub(r"_+", "_", safe_stem).strip("_") or f"survey_{idx}"
    return f"{idx:02d}_{safe_stem}"


def _assert_no_symlink_path(path: Path) -> None:
    """出力先の既存パス要素にsymlinkがあれば、リンク先への書き込みを防ぐ。"""
    absolute = path.absolute()
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if (
            current.is_symlink()
            or getattr(current, "is_junction", lambda: False)()
        ):
            raise ValueError(
                _t(
                    "出力パスにシンボリックリンクが含まれています。"
                    "安全のため停止しました: {0}"
                ).format(current)
            )


def _is_link(path: Path) -> bool:
    return (
        path.is_symlink() or getattr(path, "is_junction", lambda: False)()
    )


class _OutputTransaction:
    (
        "Stage all outputs, then replace managed paths; restore on "
        "ordinary exceptions.\n\n    Not a crash/power-loss journal or a "
        "concurrent-writer lock. Unknown files and\n    directories are "
        "never recursively deleted from the destination.\n    "
    )

    def __init__(
        self, out_dir: Path, input_paths: list[Path], planned_subdirs=()
    ):
        self.out = out_dir.absolute()
        self.protected = {
            os.path.normcase(str(p.resolve())) for p in input_paths
        }
        self.planned = tuple(planned_subdirs)
        self.old = []
        self.stale = []
        self.removed_previous_outputs = []
        self.removed_stale_subdirs = []
        self.retain = False

    def _validate_dir(self, path):
        _assert_no_symlink_path(path)
        if path.exists() and not path.is_dir():
            raise ValueError(
                _t(
                    "出力フォルダが通常のディレクトリではありません: {0}"
                ).format(path)
            )

    def _inspect_files(self, directory, relative):
        self._validate_dir(directory)
        for name in OUTPUT_FILENAMES:
            path = directory / name
            if _is_link(path):
                raise ValueError(
                    _t(
                        "出力ファイルがシンボリックリンクです。安全のため停止しました: {0}"
                    ).format(path)
                )
            if path.exists():
                if not path.is_file():
                    raise ValueError(
                        _t(
                            "出力先に通常ファイル以外が存在します: {0}"
                        ).format(path)
                    )
                if os.path.normcase(str(path.resolve())) in self.protected:
                    raise ValueError(
                        _t(
                            "出力先が入力ファイルと重なっています: {0}"
                        ).format(path)
                    )
                self.old.append(relative / name)
                if relative == Path("."):
                    self.removed_previous_outputs.append(name)

    def _inspect_stale(self):
        # 前回サマリーだけを根拠に未知のフォルダを削除しない。
        # 個別サマリーも照合し、既知出力だけで構成された旧調査フォルダに限定。
        summary = self.out / "processing_summary.json"
        try:
            previous = json.loads(summary.read_text(encoding="utf-8"))
            files = (
                previous.get("files", [])
                if isinstance(previous, dict)
                else []
            )
            if not isinstance(files, list):
                return
        except (OSError, ValueError):
            return
        planned = {os.path.normcase(n) for n in self.planned}
        seen = set()
        for item in files:
            if not isinstance(item, dict):
                continue
            name = item.get("output_subdir")
            if not name and isinstance(item.get("output_directory"), str):
                candidate = Path(item["output_directory"])
                if candidate.is_absolute() and candidate.parent == self.out:
                    name = candidate.name
            if not isinstance(name, str) or not re.fullmatch(
                r"[0-9]{2,}_[\w-]+", name
            ):
                continue
            key = os.path.normcase(name)
            if key in planned or key in seen:
                continue
            seen.add(key)
            child = self.out / name
            if _is_link(child) or not child.is_dir():
                continue
            if any(
                os.path.normcase(str(child.resolve())) == x
                or os.path.normcase(str(child.resolve()))
                in [os.path.normcase(str(a)) for a in Path(x).parents]
                for x in self.protected
            ):
                continue
            entries = list(child.iterdir())
            if any(
                e.name not in OUTPUT_FILENAMES
                or _is_link(e)
                or not e.is_file()
                for e in entries
            ):
                continue
            try:
                sub = json.loads(
                    (child / "processing_summary.json").read_text(
                        encoding="utf-8"
                    )
                )
                if not isinstance(sub, dict) or not isinstance(
                    sub.get("output_directory"), str
                ):
                    continue
                if (
                    Path(sub["output_directory"]).resolve()
                    != child.resolve()
                ):
                    continue
            except (OSError, ValueError):
                continue
            self.stale.append(Path(name))
            self.removed_stale_subdirs.append(name)

    def __enter__(self):
        self._validate_dir(self.out)
        if self.out.is_dir():
            pending = sorted(self.out.glob(".depth_transaction_*"))
            if pending:
                raise ValueError(
                    _t(
                        "前回の一時出力領域が残っています。"
                        "バックアップの確認・復旧後に再実行してください: {0}"
                    ).format(pending[0])
                )
        self._inspect_files(self.out, Path("."))
        for name in self.planned:
            self._inspect_files(self.out / name, Path(name))
        self._inspect_stale()
        # 同じファイルシステム上に作業領域を置く。出力先が未作成なら既存祖先。
        parent = self.out
        while not parent.exists():
            parent = parent.parent
        self.work = Path(
            tempfile.mkdtemp(prefix=".depth_transaction_", dir=parent)
        )
        self.stage = self.work / "new"
        self.backup = self.work / "old"
        try:
            self.stage.mkdir()
            self.backup.mkdir()
        except BaseException:
            shutil.rmtree(self.work, ignore_errors=True)
            raise
        return self

    def commit(self):
        new = sorted(
            (
                f.relative_to(self.stage)
                for f in self.stage.rglob("*")
                if f.is_file()
            ),
            key=lambda x: (x == Path("processing_summary.json"), str(x)),
        )
        old = self.old + self.stale
        # 記録は変更前に作成。強制終了時の自動復旧は対象外。
        (self.work / "recovery_plan.json").write_text(
            json.dumps(
                {
                    "destination": str(self.out),
                    "old_paths": [str(x) for x in old],
                    "new_paths": [str(x) for x in new],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        moved, installed, created = [], [], []

        def ensure_directory(directory):
            if not directory.exists():
                ensure_directory(directory.parent)
                directory.mkdir()
                created.append(directory)
            else:
                self._validate_dir(directory)

        try:
            for rel in old:
                source = self.out / rel
                _assert_no_symlink_path(source)
                destination = self.backup / rel
                destination.parent.mkdir(parents=True, exist_ok=True)
                os.replace(source, destination)
                moved.append(rel)
            for rel in new:
                destination = self.out / rel
                ensure_directory(destination.parent)
                _assert_no_symlink_path(destination)
                if destination.exists():
                    raise FileExistsError(
                        _t("書き込み中に出力先が変化しました: {0}").format(
                            destination
                        )
                    )
                os.replace(self.stage / rel, destination)
                installed.append(rel)
        except BaseException as exc:
            errors = []
            for rel in reversed(installed):
                try:
                    (self.out / rel).unlink()
                except OSError as error:
                    errors.append(str(error))
            for rel in reversed(moved):
                try:
                    os.replace(self.backup / rel, self.out / rel)
                except OSError as error:
                    errors.append(str(error))
            for directory in reversed(created):
                try:
                    directory.rmdir()
                except OSError as error:
                    errors.append(str(error))
            if errors:
                self.retain = True
                raise RuntimeError(
                    _t(
                        "出力復旧が完了しませんでした。バックアップを保存: {0}\n"
                    ).format(self.work)
                    + "\n".join(errors)
                ) from exc
            raise

    def __exit__(self, exc_type, exc, tb):
        if not self.retain:
            try:
                shutil.rmtree(self.work)
            except OSError as error:
                print(
                    f"一時ファイルを削除できませんでした: {self.work}:"
                    f" {error}",
                    file=sys.stderr,
                )
        return False


def _cleanup_previous_outputs(
    out_dir: Path, input_paths: list[Path]
) -> list[str]:
    """既知の前回生成物だけを整理する。入力ファイルや未知のファイルは削除しない。"""
    removed = []
    _assert_no_symlink_path(out_dir)
    if not out_dir.is_dir():
        return removed
    protected = {p.resolve() for p in input_paths}
    for name in OUTPUT_FILENAMES:
        target = out_dir / name
        if (
            target.is_file()
            and not target.is_symlink()
            and target.resolve() not in protected
        ):
            target.unlink()
            removed.append(name)
    return removed


def _is_valid_xy(lat: float, lon: float) -> bool:
    if __package__:
        from .policy import zero
    else:
        from policy import zero

    return (
        lat is not None and lon is not None
        and (zero.get() or lat != 0 or lon != 0)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    )


def _valid_survey_start(parsed: list[tuple]) -> int:
    """GPS座標と正の水深が有効な測点の最小時刻。該当行がなければ全行で代替。"""
    valid_times = [
        item[6]
        for item in parsed
        if _is_valid_xy(item[1], item[2]) and item[3] > 0
    ]
    return (
        min(valid_times) if valid_times else min(item[6] for item in parsed)
    )


def _read_raw_csv(
    raw_path: Path,
    offset_ms: int,
    tz: dt.timezone,
    sound_speed_enabled: bool = False,
) -> tuple[list[tuple], list[tuple]]:
    if __package__:
        from .observations import read
    else:
        from observations import read
    return read(raw_path, offset_ms, tz, sound_speed_enabled)


def _make_coord_key_fn(points: list[dict], grid_m: float):
    """座標比較用のグルーピング関数と代表座標算出関数を返す。"""
    if grid_m <= 0.0 or not points:
        return lambda lat, lon: (lat, lon), lambda key, _rr: (
            key[0],
            key[1],
        )
    ref_lat = statistics.median([r["latitude"] for r in points])
    deg_lat = max(grid_m / 111320.0, 1e-12)
    deg_lon = max(
        grid_m / (111320.0 * max(math.cos(math.radians(ref_lat)), 1e-6)),
        1e-12,
    )

    def key_fn(lat: float, lon: float) -> tuple[int, int]:
        return (round(lat / deg_lat), round(lon / deg_lon))

    def center_fn(
        key: tuple[int, int], _rr: list[dict]
    ) -> tuple[float, float]:
        return (
            max(-90.0, min(90.0, round(key[0] * deg_lat, 8))),
            max(-180.0, min(180.0, round(key[1] * deg_lon, 8))),
        )

    return key_fn, center_fn


def _build_combined_aggregates(
    staged: list,
    has_elevation: bool,
    ref: float,
    time_col: str,
    compare_grid_m: float,
) -> tuple[list[dict], list[dict]]:
    """全調査を統合した重複座標集約CSVと、調査間の河床変動差分CSVのデータを作成する。"""
    all_gps = []
    for (
        idx,
        _rp,
        source_label,
        _raw_tuples,
        _parsed,
        _sub_dir,
        _sub_summary,
        _sub_all,
        sub_gps,
        *_rest,
    ) in staged:
        for row in sub_gps:
            r = dict(row)
            r["_survey_index"] = idx
            r["_source_file"] = source_label
            all_gps.append(r)

    if not all_gps:
        return [], []

    key_fn, center_fn = _make_coord_key_fn(all_gps, compare_grid_m)

    # 1) 全調査統合の重複座標集約 (combined_qgis_unique_xy_median.csv)
    combined_groups = collections.defaultdict(list)
    for row in all_gps:
        combined_groups[key_fn(row["latitude"], row["longitude"])].append(
            row
        )

    first_col = f"first_{time_col}"
    last_col = f"last_{time_col}"
    combined_unique = []
    for uid, (key, rr) in enumerate(combined_groups.items(), 1):
        lat_out, lon_out = center_fn(key, rr)
        dep = [r["depth_ref_m"] for r in rr]
        survey_ids = sorted({r["_survey_index"] for r in rr})
        rec = dict(
            point_id=uid,
            latitude=lat_out,
            longitude=lon_out,
            match_grid_m=compare_grid_m,
            n_surveys=len(survey_ids),
            survey_indices=";".join(str(i) for i in survey_ids),
            n_obs=len(rr),
            depth_ref_median_m=statistics.median(dep),
            depth_ref_min_m=min(dep),
            depth_ref_max_m=max(dep),
            depth_ref_range_m=max(dep) - min(dep),
            depth_ref_stdev_m=(
                statistics.stdev(dep) if len(dep) >= 2 else ""
            ),
            bed_el_median_m_provisional=(
                statistics.median([r["bed_el_m_provisional"] for r in rr])
                if has_elevation
                else None
            ),
            reference_el_m=ref if has_elevation else None,
        )
        if not has_elevation:
            rec["reference_level_m"] = ref
        rec[first_col] = min(r[time_col] for r in rr)
        rec[last_col] = max(r[time_col] for r in rr)
        rec["review_depth_flag"] = max(r["review_depth_flag"] for r in rr)
        combined_unique.append(rec)

    # 2) 調査間の差分算出 (combined_survey_diff.csv)
    per_survey_cells: dict[int, dict] = {}
    survey_labels: dict[int, str] = {}
    for (
        idx,
        _rp,
        source_label,
        _raw_tuples,
        _parsed,
        _sub_dir,
        _sub_summary,
        _sub_all,
        sub_gps,
        *_rest,
    ) in staged:
        survey_labels[idx] = source_label
        buckets = collections.defaultdict(list)
        for row in sub_gps:
            buckets[key_fn(row["latitude"], row["longitude"])].append(row)
        cell_stats = {}
        for key, rr in buckets.items():
            lat_out, lon_out = center_fn(key, rr)
            dep = [r["depth_ref_m"] for r in rr]
            cell_stats[key] = dict(
                latitude=lat_out,
                longitude=lon_out,
                n_obs=len(rr),
                depth_median=statistics.median(dep),
                bed_el_median=(
                    statistics.median(
                        [r["bed_el_m_provisional"] for r in rr]
                    )
                    if has_elevation
                    else None
                ),
                earliest_time=min(r[time_col] for r in rr),
            )
        per_survey_cells[idx] = cell_stats

    survey_indices = [item[0] for item in staged]
    pairs: list[tuple[int, int, str]] = []
    for a, b in zip(survey_indices, survey_indices[1:]):
        pairs.append((a, b, "consecutive"))
    if len(survey_indices) >= 3:
        first_idx = survey_indices[0]
        for b in survey_indices[2:]:
            pairs.append((first_idx, b, "vs_first"))

    diff_rows = []
    diff_id = 0
    for base_idx, target_idx, comp_type in pairs:
        base_map = per_survey_cells[base_idx]
        target_map = per_survey_cells[target_idx]
        for key in base_map:
            if key not in target_map:
                continue
            diff_id += 1
            b_cell = base_map[key]
            t_cell = target_map[key]
            depth_diff = t_cell["depth_median"] - b_cell["depth_median"]
            # 河床変化量: 正=堆積（浅くなった）、負=洗掘（深くなった）
            bed_change = b_cell["depth_median"] - t_cell["depth_median"]
            diff_rows.append(
                dict(
                    diff_id=diff_id,
                    comparison_pair=f"{base_idx:02d}_to_{target_idx:02d}",
                    comparison_type=comp_type,
                    base_survey_index=base_idx,
                    base_source_file=survey_labels[base_idx],
                    target_survey_index=target_idx,
                    target_source_file=survey_labels[target_idx],
                    latitude=b_cell["latitude"],
                    longitude=b_cell["longitude"],
                    match_grid_m=compare_grid_m,
                    base_n_obs=b_cell["n_obs"],
                    target_n_obs=t_cell["n_obs"],
                    base_depth_ref_median_m=b_cell["depth_median"],
                    target_depth_ref_median_m=t_cell["depth_median"],
                    depth_diff_m=depth_diff,
                    bed_change_m=bed_change,
                    base_bed_el_median_m=b_cell["bed_el_median"],
                    target_bed_el_median_m=t_cell["bed_el_median"],
                    base_time=b_cell["earliest_time"],
                    target_time=t_cell["earliest_time"],
                )
            )

    return combined_unique, diff_rows


def _process_single_dataset(
    raw_path: Path,
    source_label: str,
    raw_tuples: list[tuple],
    parsed: list[tuple],
    water: list[dict],
    times: list[int],
    levels: list[float],
    has_water: bool,
    has_elevation: bool,
    site_datum_el_m: float | None,
    ref: float | None,
    ref_source: str | None,
    args,
    tz: dt.timezone,
    tz_label: str,
    time_col: str,
    include_header: bool,
    out_dir: Path,
):
    """1つの測深CSVについて計算・集計を行い、(summary, allrows, gps, unique) を返す。

    計算・集計のみを行い、ファイル出力は _write_single_dataset_outputs に分離する。
    """
    xy_counts = collections.Counter()
    for _, lat, lon, _, _, _, _, _ in parsed:
        if _is_valid_xy(lat, lon):
            xy_counts[lat, lon] += 1

    sound_on = bool(args.sound_speed_correction)
    c_nom = float(args.nominal_sound_speed)
    salinity = float(args.salinity_psu)
    lower_water_col = f"lower_water_{time_col}"
    upper_water_col = f"upper_water_{time_col}"

    allrows = []
    source_map = getattr(args, "survey_sources", {}).get(raw_path.resolve())
    # Re-reading a sanitised merged CSV loses the original GPS reason.
    issues = (
        (r["coordinate_status"] for r in source_map.values()
         if r["coordinate_status"] != "ok")
        if source_map is not None else getattr(parsed, "reasons", {}).values()
    )
    water_levels_for_rows = []
    for n, lat, lon, depth, temp, timestamp, t, time_str in parsed:
        valid_xy = _is_valid_xy(lat, lon)
        valid_depth = depth > 0

        if sound_on and valid_depth:
            c_actual = calculate_sound_speed_mps(temp, salinity, depth)
            c_factor = c_actual / c_nom
            depth_acoustic = depth * c_factor
        elif sound_on:
            c_actual = None
            c_factor = None
            depth_acoustic = None
        else:
            c_actual = None
            c_factor = 1.0
            depth_acoustic = depth if valid_depth else None

        if has_water:
            h, j = interpolate(
                t, times, levels, args.water_method, args.blocked
            )
            corr = None if h is None else ref - h
            coverage = "in_range" if h is not None else "outside_range"
            if h is None and times[0] < t < times[-1]:
                coverage = "gap"
        else:
            h, j, corr = None, None, None
            coverage = "no_water_data"

        depth_ref = (
            depth_acoustic + args.depth_offset + corr
            if has_water
            and h is not None
            and valid_depth
            and depth_acoustic is not None
            else None
        )
        bed_el = (
            h - depth_acoustic - args.depth_offset
            if has_elevation
            and h is not None
            and valid_depth
            and depth_acoustic is not None
            else None
        )
        review_basis = (
            depth_acoustic
            if (sound_on and depth_acoustic is not None)
            else depth
        )

        result = {
            "source_row": n,
            "latitude": lat,
            "longitude": lon,
            "depth_raw_m": depth,
            "temperature_c": temp,
            "time_unix_ms": timestamp,
            "time_aligned_unix_ms": t,
            time_col: time_str,
            "gps_valid": int(valid_xy),
            "depth_valid": int(valid_depth),
        }
        if source_map is not None:
            info = source_map[n]
            result.update(
                survey_source_id=info["survey_source_id"],
                source_csv_row=info["source_csv_row"],
                track_segment_id=info["segment_id"],
                coordinate_status=info["coordinate_status"],
            )
        elif getattr(parsed, "reasons", {}):
            result["coordinate_status"] = parsed.reasons.get(n, "ok")
        if sound_on:
            result["sound_speed_mps"] = c_actual
            result["sound_speed_factor"] = c_factor
            result["depth_sound_corrected_m"] = (
                depth_acoustic if c_actual is not None else None
            )
        result.update({
            "water_coverage": coverage,
            "water_level_el_m": h if has_elevation else None,
            "reference_el_m": ref if has_elevation else None,
            "water_correction_m": corr,
            "depth_offset_m": args.depth_offset if has_water else 0.0,
            "depth_ref_m": depth_ref,
            "bed_el_m_provisional": bed_el,
            lower_water_col: water[j][time_col] if j is not None else "",
            upper_water_col: (
                water[j + 1][time_col] if j is not None else ""
            ),
            "interval_seconds": (
                (times[j + 1] - times[j]) / 1000 if j is not None else None
            ),
            "review_depth_flag": int(review_basis > args.review_depth),
        })
        if args.point_uncertainty:
            args.point_uncertainty.update(result, j)
        if any(
            isinstance(v, float) and not math.isfinite(v)
            for v in result.values()
        ):
            raise ValueError(
                _t(
                    "{0} {1} 行: 計算結果が数値の範囲を超えています。"
                    "水位・水深・設定値を確認してください。"
                ).format(source_label, n)
            )
        allrows.append(result)
        water_levels_for_rows.append(h)

    min_ms = min(r["time_aligned_unix_ms"] for r in allrows)
    max_ms = max(r["time_aligned_unix_ms"] for r in allrows)
    duration_seconds = (max_ms - min_ms) / 1000.0
    survey_range_text = format_time_range(
        min_ms, max_ms, tz, "" if time_col == "time_jst" else tz_label
    )
    survey_duration_text = format_duration(duration_seconds)

    for row, water_level in zip(allrows, water_levels_for_rows):
        row["same_xy_count"] = (
            xy_counts[row["latitude"], row["longitude"]]
            if row["gps_valid"]
            else 0
        )
        if has_water and not has_elevation:
            row["water_level_m"] = water_level
            row["reference_level_m"] = ref

    sound_valid_rows = [
        r for r in allrows if r.get("sound_speed_mps") is not None
    ]
    sound_summary = dict(
        sound_speed_correction=sound_on,
        nominal_sound_speed_mps=c_nom if sound_on else None,
        salinity_psu=salinity if sound_on else None,
        sound_speed_valid_rows=len(sound_valid_rows) if sound_on else 0,
        sound_speed_min_mps=(
            min(r["sound_speed_mps"] for r in sound_valid_rows)
            if sound_valid_rows
            else None
        ),
        sound_speed_max_mps=(
            max(r["sound_speed_mps"] for r in sound_valid_rows)
            if sound_valid_rows
            else None
        ),
        sound_speed_factor_min=(
            min(r["sound_speed_factor"] for r in sound_valid_rows)
            if sound_valid_rows
            else None
        ),
        sound_speed_factor_max=(
            max(r["sound_speed_factor"] for r in sound_valid_rows)
            if sound_valid_rows
            else None
        ),
        sound_speed_assumption=(
            "CSVの水温を全水柱で一様と仮定。水温成層・深度方向の温度分布は未考慮。"
            if sound_on
            else None
        ),
    )

    if not has_water:
        summary = dict(
            software_version=VERSION,
            has_water=False,
            annotated_header=include_header,
            processing_mode="time_only",
            has_elevation=False,
            source_file=source_label,
            survey_date=min(
                allrows, key=lambda r: r["time_aligned_unix_ms"]
            )[time_col][:10],
            raw_rows=len(allrows),
            gps_valid_rows=sum(r["gps_valid"] for r in allrows),
            missing_gps_rows=sum(not r["gps_valid"] for r in allrows),
            invalid_depth_rows=sum(not r["depth_valid"] for r in allrows),
            review_depth_rows=sum(r["review_depth_flag"] for r in allrows),
            raw_start_local=min(r[time_col] for r in allrows),
            raw_end_local=max(r[time_col] for r in allrows),
            survey_range_text=survey_range_text,
            survey_duration_seconds=duration_seconds,
            survey_duration_text=survey_duration_text,
            clock_offset_seconds=args.clock_offset_seconds,
            raw_sha256=hashlib.sha256(raw_path.read_bytes()).hexdigest(),
            output_directory=str(out_dir.resolve()),
        )
        summary = _finalize_summary(
            summary, time_col, tz_label, sound_on, sound_summary
        )
        summary["coordinate_issues"] = dict(
            collections.Counter(issues)
        )
        return summary, allrows, [], []

    gps = [
        r
        for r in allrows
        if r["gps_valid"]
        and r["depth_valid"]
        and r["water_coverage"] == "in_range"
    ]
    if not gps and not any(r["depth_ref_m"] is not None for r in allrows):
        raise ValueError(
            _t("{0}: 時刻・水深・座標が揃った測点がありません").format(
                source_label
            )
        )
    groups = collections.defaultdict(list)
    for row in gps:
        groups[row["latitude"], row["longitude"]].append(row)

    first_col = f"first_{time_col}"
    last_col = f"last_{time_col}"
    unique = []
    for uid, ((lat, lon), rr) in enumerate(groups.items(), 1):
        dep = [r["depth_ref_m"] for r in rr]
        u = dict(
            point_id=uid,
            latitude=lat,
            longitude=lon,
            depth_ref_m=statistics.median(dep),
            bed_el_m_provisional=(
                statistics.median([r["bed_el_m_provisional"] for r in rr])
                if has_elevation
                else None
            ),
            reference_el_m=ref if has_elevation else None,
            n_obs=len(rr),
            depth_ref_min_m=min(dep),
            depth_ref_max_m=max(dep),
            depth_ref_range_m=max(dep) - min(dep),
        )
        u[first_col] = min(r[time_col] for r in rr)
        u[last_col] = max(r[time_col] for r in rr)
        u["review_depth_flag"] = max(r["review_depth_flag"] for r in rr)
        u["source_rows"] = ";".join(str(r["source_row"]) for r in rr)
        if not has_elevation:
            u["reference_level_m"] = ref
        if any(
            isinstance(v, float) and not math.isfinite(v)
            for v in u.values()
        ):
            raise ValueError(
                _t(
                    "同一座標の集約結果が数値の範囲を超えています。"
                    "水位・水深・設定値を確認してください。"
                )
            )
        unique.append(u)

    result_level_key = (
        "water_level_el_m" if has_elevation else "water_level_m"
    )
    hg = [r[result_level_key] for r in gps]
    ha = [
        r[result_level_key]
        for r in allrows
        if r[result_level_key] is not None
    ]
    summary = dict(
        survey_date=min(allrows, key=lambda r: r["time_aligned_unix_ms"])[
            time_col
        ][:10],
        raw_rows=len(allrows),
        gps_valid_rows=sum(r["gps_valid"] for r in allrows),
        qgis_rows=len(gps),
        missing_gps_rows=sum(not r["gps_valid"] for r in allrows),
        unique_xy=len(unique),
        repeated_xy_groups=sum(len(rr) > 1 for rr in groups.values()),
        exact_duplicate_raw_rows=len(raw_tuples) - len(set(raw_tuples)),
        equal_adjacent_timestamps=sum(
            a["time_unix_ms"] == b["time_unix_ms"]
            for a, b in zip(allrows, allrows[1:])
        ),
        backward_adjacent_timestamps=sum(
            a["time_unix_ms"] > b["time_unix_ms"]
            for a, b in zip(allrows, allrows[1:])
        ),
        outside_water_range=sum(
            r["water_coverage"] == "outside_range" for r in allrows
        ),
        raw_start_local=min(r[time_col] for r in allrows),
        raw_end_local=max(r[time_col] for r in allrows),
        survey_range_text=survey_range_text,
        survey_duration_seconds=duration_seconds,
        survey_duration_text=survey_duration_text,
        gps_start_local=min((r[time_col] for r in gps), default=None),
        gps_end_local=max((r[time_col] for r in gps), default=None),
        water_start_local=water[0][time_col],
        water_end_local=water[-1][time_col],
        water_observations=len(water),
        survey_water_min_m=min(ha),
        survey_water_max_m=max(ha),
        gps_water_min_m=min(hg, default=None),
        gps_water_max_m=max(hg, default=None),
        correction_min_m=min(
            (r["water_correction_m"] for r in gps), default=None
        ),
        correction_max_m=max(
            (r["water_correction_m"] for r in gps), default=None
        ),
        reference_el_m=ref if has_elevation else None,
        site_datum_el_m=site_datum_el_m,
        depth_offset_m=args.depth_offset,
        clock_offset_seconds=args.clock_offset_seconds,
        review_depth_threshold_m=args.review_depth,
        review_gps_rows=[
            r["source_row"] for r in gps if r["review_depth_flag"]
        ],
        max_interval_s=max((b - a) / 1000 for a, b in zip(times, times[1:])),
        raw_sha256=hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        water_sha256=(
            args.water_audit["sha256"] if args.water_audit
            else hashlib.sha256(args.water.read_bytes()).hexdigest()
        ),
        spatial_assumption=(
            "水位変動が観測点と測深域で同じ。"
            "bed_el_m_provisionalは水面標高も同じと仮定。"
        ),
        water_method=args.water_method,
        interpolation=(
            "piecewise linear"
            if args.water_method == "linear"
            else "previous observation"
        )
        + "; no extrapolation",
        duplicate_policy="元行と重複を保持。unique_xy_medianのみ座標ごとの中央値。",
    )
    if args.point_uncertainty:
        summary["point_uncertainty"] = args.point_uncertainty.summary(allrows)
    if args.water_audit:
        summary["water_gap_rows"] = sum(
            r["water_coverage"] == "gap" for r in allrows
        )
        summary["water_max_interval_ms"] = (
            args.water_audit["max_interval_ms"]
        )
        summary["interpolation"] += "; open gaps excluded"
    if not has_elevation:
        summary["spatial_assumption"] = "水位変動が観測点と測深域で同じと仮定。標高がないため河床標高は算出しない。"
    summary.update(
        software_version=VERSION,
        has_water=True,
        annotated_header=include_header,
        source_file=source_label,
        processing_mode="elevation" if has_elevation else "relative",
        has_elevation=has_elevation,
        reference_level_m=ref,
        water_level_basis=(
            "EL.m" if has_elevation else "input_water_level_m"
        ),
        reference_source=ref_source,
        corrected_rows=sum(r["depth_ref_m"] is not None for r in allrows),
        correction_excluded_rows=sum(
            r["depth_ref_m"] is None for r in allrows
        ),
        invalid_depth_rows=sum(not r["depth_valid"] for r in allrows),
        review_depth_rows=sum(r["review_depth_flag"] for r in allrows),
        qgis_excluded_rows=len(allrows) - len(gps),
        output_directory=str(out_dir.resolve()),
    )
    summary = _finalize_summary(
        summary, time_col, tz_label, sound_on, sound_summary
    )
    summary["coordinate_issues"] = dict(
        collections.Counter(issues)
    )
    return summary, allrows, gps, unique


def _write_single_dataset_outputs(
    out_dir: Path,
    raw_tuples: list[tuple],
    summary: dict,
    allrows: list[dict],
    gps: list[dict],
    unique: list[dict],
    water: list[dict],
    has_water: bool,
    args,
    time_col: str,
    sound_on: bool,
    include_header: bool,
) -> None:
    """計算済みデータを再計算せずファイルへ書き出す。

    この関数は計算・検証を行わない。呼び出し前に全計算が成功していることが前提。
    """
    _assert_no_symlink_path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in OUTPUT_FILENAMES:
        if (out_dir / name).is_symlink():
            raise ValueError(
                _t(
                    "出力ファイルがシンボリックリンクです。安全のため停止しました: {0}"
                ).format(out_dir / name)
            )
    write_annotated_csv(
        out_dir / "depth_map_data_annotated.csv",
        raw_tuples,
        allrows,
        has_water,
        time_col=time_col,
        sound_speed_enabled=sound_on,
        include_header=include_header,
    )
    if has_water:
        fields = list(allrows[0]) if allrows else []
        write_csv(out_dir / "depth_corrected_all.csv", allrows, fields)
        write_csv(out_dir / "qgis_depth_points.csv", gps, fields)
        if water:
            write_csv(
                out_dir / "water_level_observations.csv",
                water,
                list(water[0]),
            )
        if unique:
            write_csv(
                out_dir / "qgis_unique_xy_median.csv",
                unique,
                list(unique[0]),
            )
    if args.workbook_inputs and has_water:
        (out_dir / "workbook_inputs.json").write_text(
            json.dumps(
                dict(summary=summary, water=water, gps=gps),
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )
    (out_dir / "processing_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )


def main(argv=None, *, merged=None, survey_sources=None, depth_u_m=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw",
        type=Path,
        nargs="+",
        required=True,
        help="測深CSV（複数指定時は初回調査開始時の水位で全ファイルを統一補正）",
    )
    p.add_argument(
        "--water",
        type=Path,
        required=False,
        default=None,
        help="水位Excel。省略時は時刻変換のみ実行",
    )
    p.add_argument("--out", type=Path, default=Path("corrected_output"))
    p.add_argument(
        "--water-method",
        choices=("linear", "previous"),
        default="linear",
        help="時刻間の水位：線形補間または直前の観測値",
    )
    p.add_argument(
        "--reference",
        type=float,
        default=None,
        help="基準値m。標高あり=EL、標高なし=水位基準。省略時は自動決定",
    )
    p.add_argument(
        "--depth-offset",
        type=float,
        default=0.0,
        help="水深への加算値m（喫水等）。既定0、未確認",
    )
    p.add_argument(
        "--clock-offset-seconds",
        type=float,
        default=0.0,
        help="ソナー時計に加える確認済み補正秒。既定0",
    )
    p.add_argument(
        "--review-depth",
        type=float,
        default=5.0,
        help="この水深を超える行を要確認と表示。削除しない",
    )
    p.add_argument(
        "--timezone",
        type=str,
        default="+09:00",
        help=(
            "水位Excelの時刻解釈・出力日時のタイムゾーン（例: JST, UTC,"
            " +09:00, -05:00）。既定 +09:00"
        ),
    )
    p.add_argument(
        "--sound-speed-correction",
        action="store_true",
        help="CSVの水温(temp_c)を用いた音速変化による水深補正を有効化する",
    )
    p.add_argument(
        "--nominal-sound-speed",
        type=float,
        default=1500.0,
        help="ソナー内部の基準音速(m/s)。音速補正ON時に使用。既定 1500.0",
    )
    p.add_argument(
        "--salinity-psu",
        type=float,
        default=0.0,
        help=(
            "塩分濃度(PSU/‰)。0=淡水, 15=汽水, 35=海水。"
            "音速補正ON時に使用。既定 0.0"
        ),
    )
    p.add_argument(
        "--compare-grid-m",
        type=float,
        default=0.0,
        help=(
            "複数調査の重複座標集約・差分比較時のグリッド幅(m)。"
            "0=完全一致。既定 0.0"
        ),
    )
    p.add_argument(
        "--workbook-inputs",
        action="store_true",
        help="Excel作成用の中間JSONも出力",
    )
    p.add_argument(
        "--no-annotated-header",
        action="store_true",
        help="追記CSV(depth_map_data_annotated.csv)のヘッダーを出力しない",
    )
    args = p.parse_args(argv)

    for v in [
        args.depth_offset,
        args.clock_offset_seconds,
        args.review_depth,
        args.nominal_sound_speed,
        args.salinity_psu,
        args.compare_grid_m,
    ]:
        if not math.isfinite(v):
            p.error(_t("設定値は有限の数値が必要です"))
    if args.nominal_sound_speed <= 0:
        raise ValueError(
            _t(
                "ソナー基準音速は正の数値で指定してください（通常"
                " 1400〜1600 m/s）。"
            )
        )
    if not (0.0 <= args.salinity_psu <= 45.0):
        raise ValueError(
            _t("塩分濃度は 0.0 〜 45.0 PSU の範囲で指定してください。")
        )
    if args.compare_grid_m < 0.0:
        raise ValueError(
            _t("比較グリッド幅は 0 以上の数値で指定してください。")
        )

    tz, tz_label, time_col = parse_timezone(args.timezone)
    if merged is not None and (
        args.water is not None or merged.audit["zone"] != args.timezone
    ):
        raise ValueError(_t("入力変更を検出"))
    has_water = args.water is not None or merged is not None
    args.blocked = merged.blocked if merged else frozenset()
    args.water_audit = merged.audit if merged else None
    args.point_uncertainty = None
    if depth_u_m is not None or (
        merged and merged.audit.get("weighting") in ("instrument", "estimate")
    ):
        from .water_uncertainty import PointUncertainty

        args.point_uncertainty = PointUncertainty(
            merged, args.water_method, depth_u_m
        )
    args.survey_sources = survey_sources or {}
    include_header = not args.no_annotated_header
    if not has_water:
        if args.depth_offset != 0.0:
            raise ValueError(
                _t(
                    "--water を省略した時刻変換モードでは --depth-offset"
                    " は適用できません。水位Excelを指定してください。"
                )
            )
        if args.reference is not None:
            raise ValueError(
                _t(
                    "--water を省略した時刻変換モードでは --reference"
                    " は使用できません。"
                )
            )
        if args.compare_grid_m > 0:
            raise ValueError(
                _t(
                    "--water を省略した時刻変換モードでは --compare-grid-m"
                    " は使用できません。"
                )
            )
    water: list[dict] = []
    times: list[int] = []
    has_elevation = False
    levels: list[float] = []
    site_datum_el_m = None

    if has_water:
        try:
            water = (
                merged.observations if merged else
                read_water_xlsx(args.water, tz=tz, time_col=time_col)
            )
        except (zipfile.BadZipFile, KeyError) as exc:
            raise ValueError(
                _t(
                    "水位Excelを読み取れません。有効な.xlsx形式か確認し、"
                    "Excelで保存し直してください。"
                )
            ) from exc
        times = [r["time_unix_ms"] for r in water]
        has_elevation = water[0]["water_level_el_m"] is not None
        water_level_key = (
            "water_level_el_m" if has_elevation else "upstream_level_m"
        )
        levels = [r[water_level_key] for r in water]
        if has_elevation:
            site_datum_el_m = next((
                r["water_level_el_m"] - r["upstream_level_m"]
                for r in water if r["upstream_level_m"] is not None
            ), None)

    if not math.isfinite(args.clock_offset_seconds * 1000):
        p.error(_t("時刻補正が扱える範囲を超えています"))
    offset_ms = round(args.clock_offset_seconds * 1000)

    raw_paths = list(args.raw)
    if len({r.resolve() for r in raw_paths}) != len(raw_paths):
        raise ValueError(
            _t("同じ測深CSVファイルが重複して指定されています。")
        )

    input_paths = [r.resolve() for r in raw_paths]
    if merged:
        input_paths.extend(path.resolve() for path in merged.paths)
    elif has_water:
        input_paths.append(args.water.resolve())
    if any(
        os.path.normcase(str((args.out / name).resolve()))
        in {os.path.normcase(str(x)) for x in input_paths}
        for name in OUTPUT_FILENAMES
    ):
        raise ValueError(
            _t(
                "出力先が入力ファイルと重なっています。"
                "別の出力フォルダを指定してください。"
            )
        )

    source_name_map = build_display_source_names(raw_paths)

    loaded_raws = []
    for rp in raw_paths:
        raw_tuples, parsed = _read_raw_csv(
            rp,
            offset_ms,
            tz=tz,
            sound_speed_enabled=bool(args.sound_speed_correction),
        )
        loaded_raws.append(
            (rp, source_name_map[rp.resolve()], raw_tuples, parsed)
        )

    is_multi = len(loaded_raws) > 1

    ref = None
    ref_source = None
    survey_ms = None
    observation_times = []
    if has_water:
        def supported(t):
            return interpolate(
                t, times, levels, args.water_method, args.blocked
            )[0] is not None

        if args.reference is not None:
            ref = args.reference
            ref_source = "manual"
        else:
            positioned = [
                parsed
                for _, _, _, parsed in loaded_raws
                if any(_is_valid_xy(r[1], r[2]) and r[3] > 0 for r in parsed)
            ]
            earliest_ms = (
                min(map(_valid_survey_start, positioned))
                if positioned
                else min(
                    (
                        r[6]
                        for *_, group in loaded_raws
                        for r in group
                        if r[3] > 0 and supported(r[6])
                    ),
                    default=times[0],
                )
            )  # parsed[6] は既に時刻補正済み
            survey_ms = earliest_ms
            h_first, _ = interpolate(
                earliest_ms, times, levels, args.water_method, args.blocked
            )
            if h_first is None:
                # 最初の有効測点が観測範囲外なら、範囲内に入った最初の測点時刻を採用する。
                aligned_candidates = sorted(
                    item[6]
                    for _, _, _, parsed in loaded_raws
                    for item in parsed
                    if _is_valid_xy(item[1], item[2])
                    and item[3] > 0
                    and supported(item[6])
                )
                if aligned_candidates:
                    survey_ms = aligned_candidates[0]
                    h_first, _ = interpolate(
                        survey_ms, times, levels, args.water_method,
                        args.blocked,
                    )
            if h_first is not None:
                ref = h_first
                ref_source = (
                    "first_survey_start"
                    if is_multi
                    else "first_survey_start_single"
                )
                if survey_ms != earliest_ms:
                    ref_source = "first_in_range_survey_point"
                idx = bisect.bisect_right(times, survey_ms) - 1
                observation_times = [times[idx]]
                if (
                    args.water_method == "linear"
                    and times[idx] != survey_ms
                ):
                    observation_times.append(times[idx + 1])
            else:
                survey_ms = None
                observation_times = [times[0]]
                ref = levels[0]
                ref_source = "first_observation_fallback"
        if not math.isfinite(ref):
            p.error(_t("基準水位は有限の数値が必要です"))

    reference_times = dict(
        reference_survey_time=(
            iso_local(survey_ms, tz) if survey_ms is not None else None
        ),
        reference_observation_times=[
            iso_local(ms, tz) for ms in observation_times
        ],
    )

    if not is_multi:
        rp, source_label, raw_tuples, parsed = loaded_raws[0]
        # 先にメモリ上で計算・検証し、成功後にのみ旧生成物を整理して書き出す。
        summary, allrows, gps, unique = _process_single_dataset(
            rp,
            source_label,
            raw_tuples,
            parsed,
            water,
            times,
            levels,
            has_water,
            has_elevation,
            site_datum_el_m,
            ref,
            ref_source,
            args,
            tz,
            tz_label,
            time_col,
            include_header,
            args.out,
        )
        summary.update(reference_times)
        with _OutputTransaction(args.out, input_paths) as tx:
            summary["removed_previous_outputs"] = (
                tx.removed_previous_outputs
            )
            summary["removed_stale_subdirs"] = tx.removed_stale_subdirs
            if args.compare_grid_m > 0:
                summary["compare_grid_warning"] = (
                    "単一CSVの qgis_unique_xy_median.csv では比較グリッド幅は適用されず、"
                    "座標の完全一致で集約します。"
                    "比較グリッドは複数調査の統合・差分比較にのみ適用されます。"
                )
            else:
                summary["compare_grid_warning"] = None
            _write_single_dataset_outputs(
                tx.stage,
                raw_tuples,
                summary,
                allrows,
                gps,
                unique,
                water,
                has_water,
                args,
                time_col,
                bool(args.sound_speed_correction),
                include_header,
            )
            summary_json = json.dumps(
                summary, ensure_ascii=False, indent=2, allow_nan=False
            )
            tx.commit()
        return summary_json
        return summary

    loaded_raws.sort(key=lambda x: _valid_survey_start(x[3]))
    # 個別サブフォルダの出力先と入力ファイルの衝突も事前に検査する。
    planned_outputs = []
    for idx, (_, source_label, _, _) in enumerate(loaded_raws, 1):
        sub_dir = args.out / _safe_subdir_name(idx, source_label)
        planned_outputs.extend(
            (sub_dir / name).resolve() for name in OUTPUT_FILENAMES
        )
    input_keys = {os.path.normcase(str(p)) for p in input_paths}
    collisions = sorted(
        str(p)
        for p in planned_outputs
        if os.path.normcase(str(p)) in input_keys
    )
    if collisions:
        raise ValueError(
            _t(
                "複数CSVの個別出力先が入力ファイルと重なっています。"
                "出力先を変更してください：\n"
            )
            + "\n".join(collisions)
        )
    staged = []
    for idx, (rp, source_label, raw_tuples, parsed) in enumerate(
        loaded_raws, 1
    ):
        sub_dir = args.out / _safe_subdir_name(idx, source_label)
        sub_summary, sub_all, sub_gps, sub_unique = _process_single_dataset(
            rp,
            source_label,
            raw_tuples,
            parsed,
            water,
            times,
            levels,
            has_water,
            has_elevation,
            site_datum_el_m,
            ref,
            ref_source,
            args,
            tz,
            tz_label,
            time_col,
            include_header,
            sub_dir,
        )
        sub_summary.update(reference_times)
        sub_summary["output_subdir"] = sub_dir.name
        staged.append((
            idx,
            rp,
            source_label,
            raw_tuples,
            parsed,
            sub_dir,
            sub_summary,
            sub_all,
            sub_gps,
            sub_unique,
        ))

    # 統合集計も旧出力の整理前に完了させ、計算失敗で既存成果物を失わない。
    combined_unique = []
    diff_rows = []
    if has_water:
        combined_unique, diff_rows = _build_combined_aggregates(
            staged, has_elevation, ref, time_col, float(args.compare_grid_m)
        )

    with _OutputTransaction(
        args.out, input_paths, [item[5].name for item in staged]
    ) as tx:
        combined_gps = []
        combined_annotated_rows = []
        file_summaries = []
        sound_on = bool(args.sound_speed_correction)

        for (
            idx,
            rp,
            source_label,
            raw_tuples,
            parsed,
            sub_dir,
            sub_summary,
            sub_all,
            sub_gps,
            sub_unique,
        ) in staged:
            _write_single_dataset_outputs(
                tx.stage / sub_dir.name,
                raw_tuples,
                sub_summary,
                sub_all,
                sub_gps,
                sub_unique,
                water,
                has_water,
                args,
                time_col,
                sound_on,
                include_header,
            )
            file_summaries.append(sub_summary)
            for row in sub_gps:
                rec = dict(
                    survey_index=idx, source_file=source_label, **row
                )
                combined_gps.append(rec)
            for raw_row, res in zip(raw_tuples, sub_all):
                ann = [idx, source_label] + list(raw_row) + [res[time_col]]
                if sound_on:
                    d_sc = res.get("depth_sound_corrected_m")
                    ann.append(
                        ""
                        if d_sc is None
                        else (
                            0.0 if round(d_sc, 9) == 0 else round(d_sc, 9)
                        )
                    )
                if has_water:
                    d_corr = res["depth_ref_m"]
                    ann.append(
                        ""
                        if d_corr is None
                        else (
                            0.0
                            if round(d_corr, 9) == 0
                            else round(d_corr, 9)
                        )
                    )
                combined_annotated_rows.append(ann)

        ann_headers = [
            "survey_index",
            "source_file",
            "latitude",
            "longitude",
            "depth_m",
            "temp_c",
            "unix_ms",
            time_col,
        ]
        if sound_on:
            ann_headers.append("depth_sound_corrected_m")
        if has_water:
            ann_headers.append("depth_corrected_m")
        with (tx.stage / "combined_depth_annotated.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            w = csv.writer(f)
            if include_header:
                w.writerow(ann_headers)
            w.writerows(combined_annotated_rows)

        all_min_ms = min(
            item[6] for _, _, _, parsed in loaded_raws for item in parsed
        )
        all_max_ms = max(
            item[6] for _, _, _, parsed in loaded_raws for item in parsed
        )
        total_span_seconds = (all_max_ms - all_min_ms) / 1000.0

        if has_water:
            if combined_gps:
                write_csv(
                    tx.stage / "combined_qgis_depth_points.csv",
                    combined_gps,
                    # Each survey has a fixed row schema. Include the
                    # combined identifiers even for mixed input schemas.
                    ["survey_index", "source_file"] + list(dict.fromkeys(
                        key for batch in staged for row in batch[8][:1]
                        for key in row
                    )),
                )
            if combined_unique:
                write_csv(
                    tx.stage / "combined_qgis_unique_xy_median.csv",
                    combined_unique,
                    list(combined_unique[0]),
                )
            diff_fields = [
                "diff_id",
                "comparison_pair",
                "comparison_type",
                "base_survey_index",
                "base_source_file",
                "target_survey_index",
                "target_source_file",
                "latitude",
                "longitude",
                "match_grid_m",
                "base_n_obs",
                "target_n_obs",
                "base_depth_ref_median_m",
                "target_depth_ref_median_m",
                "depth_diff_m",
                "bed_change_m",
                "base_bed_el_median_m",
                "target_bed_el_median_m",
                "base_time",
                "target_time",
            ]
            write_csv(
                tx.stage / "combined_survey_diff.csv",
                diff_rows,
                diff_fields,
            )

        # 旧版と同じキー・順序を維持し、新機能の情報はすべて末尾へ追記する。
        top_summary = dict(
            software_version=VERSION,
            is_multi_survey=True,
            file_count=len(file_summaries),
            has_water=has_water,
            annotated_header=include_header,
            processing_mode=(
                ("elevation" if has_elevation else "relative")
                if has_water
                else "time_only"
            ),
            has_elevation=has_elevation,
            reference_level_m=ref,
            reference_el_m=ref if has_elevation else None,
            site_datum_el_m=site_datum_el_m,
            reference_source=ref_source,
            raw_rows=sum(fs["raw_rows"] for fs in file_summaries),
            corrected_rows=sum(
                fs.get("corrected_rows", 0) for fs in file_summaries
            ),
            qgis_rows=sum(fs.get("qgis_rows", 0) for fs in file_summaries),
            missing_gps_rows=sum(
                fs["missing_gps_rows"] for fs in file_summaries
            ),
            outside_water_range=sum(
                fs.get("outside_water_range", 0) for fs in file_summaries
            ),
            review_depth_rows=sum(
                fs["review_depth_rows"] for fs in file_summaries
            ),
            survey_range_text=format_time_range(
                all_min_ms,
                all_max_ms,
                tz,
                "" if time_col == "time_jst" else tz_label,
            ),
            survey_duration_seconds=total_span_seconds,
            survey_duration_text=format_duration(total_span_seconds),
            files=file_summaries,
            output_directory=str(args.out.resolve()),
        )
        top_summary.update(
            gps_valid_rows=sum(
                fs["gps_valid_rows"] for fs in file_summaries
            ),
            compare_grid_m=float(args.compare_grid_m),
            combined_unique_xy=len(combined_unique),
            diff_matched_points=len(diff_rows),
            removed_stale_subdirs=tx.removed_stale_subdirs,
            removed_previous_outputs=tx.removed_previous_outputs,
            compare_grid_warning=(
                "比較グリッド幅が0mのため座標完全一致で比較しています。"
                "GPS測位誤差がある場合は --compare-grid-m 1.0"
                " などを検討してください。"
                if has_water and args.compare_grid_m == 0.0
                else None
            ),
        )
        top_summary.update(reference_times)
        if args.point_uncertainty:
            top_summary["point_uncertainty"] = args.point_uncertainty.model
        if merged:
            top_summary["water_gap_rows"] = sum(
                fs["water_gap_rows"] for fs in file_summaries
            )
        if has_water:
            top_summary["water_method"] = args.water_method
        top_summary.update(
            _feature_info(
                time_col,
                tz_label,
                sound_on,
                dict(
                    sound_speed_correction=True,
                    nominal_sound_speed_mps=float(args.nominal_sound_speed),
                    salinity_psu=float(args.salinity_psu),
                ),
            )
        )
        summary_json = json.dumps(
            top_summary, ensure_ascii=False, indent=2, allow_nan=False
        )
        (tx.stage / "processing_summary.json").write_text(
            summary_json, encoding="utf-8"
        )
        tx.commit()
    return summary_json
    return top_summary


if __name__ == "__main__":
    main()
