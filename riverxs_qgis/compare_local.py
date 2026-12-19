"""Compare only authorized local results. Never transmits files or
identifiers."""

from .i18n import tr as _t
from pathlib import Path
import json
import csv
import math
from itertools import zip_longest


def locate(directory, ending):
    choices = list(Path(directory).glob("*" + ending))
    if len(choices) != 1:
        raise ValueError(
            _t("対象ファイルが1つある数値フォルダを指定してください。")
        )
    return choices[0]


def compare(left, right):
    a, b = [
        json.loads(
            locate(p, "metadata.json").read_text(encoding="utf-8-sig")
        )
        for p in (left, right)
    ]

    def facts(m):
        return {
            **{
                k: m.get(k)
                for k in [
                    "origin",
                    "outer",
                    "holes",
                    "settings",
                    "datum",
                    "reference_m",
                ]
            },
            "inputs": [i.get("sha256") for i in m["inputs"]],
            "zero": m.get("allow_zero", False),
            "inside": m.get("inside_only", False),
            "edge_policy": m.get("edge_policy", "as_drawn"),
            "contact_m": m.get("boundary_contact_m", 0.0),
            "area_rule": (
                m.get("boundary_audit", {}).get(
                    "rule", "cell_center_full_area"
                )
            ),
        }

    x, y = facts(a), facts(b)
    result = {
        "different_conditions": [k for k in x if x[k] != y[k]],
        "rows": 0,
        "support_changes": 0,
        "finite_changes": 0,
        "max_abs_m": 0.0,
        "sign_changes": 0,
        "over_1e-9": 0,
    }
    if not all(x["inputs"] + y["inputs"]):
        result["different_conditions"].append("unverified source")
    if not a.get("datum") or not b.get("datum"):
        result["different_conditions"].append("unverified datum")
    with (
        locate(left, "grid.csv").open(encoding="utf-8-sig") as f,
        locate(right, "grid.csv").open(encoding="utf-8-sig") as g,
    ):
        for u, v in zip_longest(csv.DictReader(f), csv.DictReader(g)):
            if (
                not u
                or not v
                or any(
                    float(u[k]) != float(v[k])
                    for k in (
                        "id",
                        "east_m",
                        "north_m",
                        "cell_m2",
                        "latitude",
                        "longitude",
                    )
                )
            ):
                raise ValueError(
                    _t(
                        "格子位置・順序・面積が異なります。共通原点で再作成してください。"
                    )
                )
            result["rows"] += 1
            result["support_changes"] += int(u["support"] != v["support"])
            for k in ("before_m", "after_m", "delta_m"):
                if bool(u[k]) != bool(v[k]):
                    result["finite_changes"] += 1
                elif u[k]:
                    val, other = float(u[k]), float(v[k])
                    diff = abs(val - other)
                    if not math.isfinite(diff):
                        raise ValueError(_t("非有限値"))
                    result["max_abs_m"] = max(result["max_abs_m"], diff)
                    result["over_1e-9"] += int(diff > 1e-9)
                    if k == "delta_m":
                        result["sign_changes"] += int(val * other < 0)
    if not result["rows"]:
        raise ValueError(_t("格子が空です。"))
    for k in ("common_m2", "deposit_m3", "erosion_m3", "net_m3"):
        v1, v2 = a["selected_summary"][k], b["selected_summary"][k]
        result[k] = v2 - v1 if None not in (v1, v2) else None
    return result
