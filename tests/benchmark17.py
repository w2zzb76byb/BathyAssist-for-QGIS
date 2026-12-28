"""Paired synthetic trials of the shipped detector, planner and profile engine.

Run from Source with QGIS Python. No field data, GUI, remote services or
settings.
python tests/benchmark17.py NEW_FOLDER --reps 30 --workers 3
"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

from test_dirs import prepare_source

with prepare_source(__file__):
    import numpy as np
    from bathyassist_qgis.engine import core, surface
    from bathyassist_qgis.plan import Plan, Rule, fit

ORIGIN = [10.0, -150.0]
SEED = 170026
X = np.linspace(-8.0, 8.0, 321)
ARMS = {
    "legacy": (False, Plan()),
    "parallel": (True, Plan()),
    **{
        f"auto{w}": (True, Plan(spacing=Rule("auto", percent=w)))
        for w in (25, 50, 75, 100)
    },
    "known25": (True, Plan(spacing=Rule("manual", 25))),
    "all_auto": (True, Plan(Rule("auto"), Rule("auto"), Rule("auto"))),
    "fixed": (True, Plan(*[Rule("manual", t) for t in (25, 16, 2)])),
    "narrow": (True, Plan(Rule("auto"), band=Rule("manual", 0.50))),
}


def skill(ref, est):
    """1:1 prediction R², not squared correlation. Constants are undefined."""
    r = ref - np.mean(ref)
    s = est - np.mean(est)
    err = est - ref
    rr = r @ r
    ss = s @ s
    return {
        "r": (r @ s) / np.sqrt(rr * ss) if min(rr, ss) > 1e-18 else np.nan,
        "R2": 1 - err @ err / rr if rr > 1e-18 else np.nan,
        "rmse_mm": 1000 * np.sqrt(np.mean(err**2)),
        "mae_mm": 1000 * np.mean(abs(err)),
        "bias_mm": 1000 * np.mean(err),
    }


def bed(x, y, delta):
    return 97.3 + 0.016 * x * x - 0.013 * y + delta


def survey(rep, day, sigma, missing, stations, case):
    # Same tracks, standard normal deviates and deletion draws for every arm.
    rng = np.random.default_rng([SEED, rep, day])
    data = []
    for y in stations:
        a = np.radians(rng.uniform(-3.0, 3.0))
        shift = rng.uniform(-0.75, 0.75)
        extent = rng.uniform(7.5, 9.0)
        along = np.linspace(-extent, extent, 39)
        t = np.r_[along, along[::-1]]
        side = np.repeat([0.22, -0.22], len(along)) + 0.05 * np.cos(t)
        px = t * np.cos(a) - side * np.sin(a)
        py = y + shift + t * np.sin(a) + side * np.cos(a)
        z = bed(px, py, 0.05 if day and case == "rise" else 0.0)
        en = np.c_[px, py] + rng.normal(size=(len(t), 2)) * sigma
        if case == "bias":
            en[:, 1] += 1.0
        ll = surface.geographic(en, ORIGIN)
        ll[rng.random(len(t)) < missing] = np.nan
        data.append(np.c_[ll, 100 - z, np.full(len(t), 20.0), t, z])
    data = np.vstack(data)
    data[:, 4] = 946684800000 + 86400000 * day + np.arange(len(data)) * 1000
    date = f"2000-01-0{day + 1}"
    return core.Survey(
        "",
        date,
        date,
        "synthetic",
        data,
        np.arange(1, len(data) + 1),
        dict(time_usable=True, time_reversals=0, reference_m=100.0),
        datum="SYNTH-100",
    )


def candidates(surveys, stations):
    rows = []
    for s in surveys:
        lines, _ = core.detect_sections(s, ORIGIN, core.Settings())
        centers = np.array(
            [np.mean([line.a[1], line.b[1]]) for line in lines]
        )
        if len(lines) != 3 or np.max(abs(centers - stations)) > 6:
            raise ValueError("count or association")
        for line in lines:
            rows.append(
                dict(
                    id=s.date + "/" + line.id,
                    date=s.date,
                    group=line.id,
                    ab=[line.a, line.b],
                    p95_cross_m=line.diagnostics["p95_cross_m"],
                )
            )
    return rows


def measure(rows, surveys, stations, case):
    rows = sorted(rows, key=lambda r: r["group"])
    width = rows[0]["half_m"] or 3.0
    settings = core.Settings(band_half_m=width)
    errs, lateral, used, coverage, areas, signed, response = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    valid_z = []
    for row, y0 in zip(rows, stations):
        sec = core.Section(row["group"], *row["ab"])
        u = sec.direction
        if abs(u[0]) < 0.9:
            raise ValueError("orientation")
        s = (X - sec.a[0]) / u[0]
        y = sec.a[1] + s * u[1]
        errs.extend(y - y0)
        profs = [
            core.make_profile(obs, sec, ORIGIN, settings) for obs in surveys
        ]
        change = core.sediment_change(*profs)
        if change["status"] != "computed":
            raise ValueError("no common support")
        coverage.append(change["coverage_fraction"])
        delta = 0.05 if case == "rise" else 0.0
        net = change["net_area_m2"]
        areas.append(abs(net - delta * change["covered_length_m"]))
        signed.append(net)
        response.append((change["mean_change_m"] - delta) * 1000)
        for j, p in enumerate(profs):
            z = p.evaluate(s)
            z[(s < 0) | (s > sec.length)] = np.nan
            valid_z.append((bed(X, y, j * delta), z))
            used.append(len(p.raw_rows))
            lateral.append(p.metadata["cross_distance_rms_m"])
    metrics = dict(
        axis_rmse_m=np.sqrt(np.mean(np.square(errs))),
        half_m=width,
        point_rms_m=np.mean(lateral),
        used=np.mean(used),
        support_pct=100 * np.mean(coverage),
        net_m2=np.mean(signed),
        abs_net_error_m2=np.mean(areas),
        delta_bias_mm=np.mean(response),
        delta_mae_mm=np.mean(np.abs(response)),
    )
    return metrics, np.array(valid_z)


def trial(spec):
    case, sigma, missing, rep = spec
    stations = np.array([25.0, 2.0 if case == "uneven" else 0.0, -25.0])
    surveys = [
        survey(rep, day, sigma, missing, stations, case) for day in range(2)
    ]
    base = dict(
        case=case,
        sigma_m=sigma,
        missing_pct=round(missing * 100),
        rep=rep,
        lost=sum(int(np.isnan(s.data[:, 0]).sum()) for s in surveys),
    )
    try:
        records = candidates(surveys, stations)
    except ValueError:
        return [dict(base, arm=k, status="detect") for k in ARMS]
    out = {}
    values = {}
    for name, (parallel, cfg) in ARMS.items():
        row = out[name] = dict(base, arm=name, status="plan")
        try:
            plan = fit(records, cfg, parallel=parallel)
        except ValueError:
            continue
        row["status"] = "profile"
        try:
            metrics, values[name] = measure(plan, surveys, stations, case)
        except ValueError:
            continue
        row.update(metrics)
        row["status"] = "ok"
    # Separate each arm's own common support from a strict all-arm comparison.
    for name, z in values.items():
        pairs = []
        for k in (0, 2, 4):
            mask = np.isfinite(z[k:k+2, 1]).all(0)
            if mask.sum() < 3:
                break
            pairs.extend(
                skill(ref[mask], est[mask]) for ref, est in z[k:k+2]
            )
        if len(pairs) == 6:
            out[name].update(
                {k: np.mean([m[k] for m in pairs]) for k in pairs[0]}
            )
        else:
            out[name]["status"] = "sparse"
    if all(r["status"] == "ok" for r in out.values()):
        mask = np.isfinite(np.array(list(values.values()))[:, :, 1]).all(0)
        for i in (0, 2, 4):
            mask[i:i+2] = mask[i] & mask[i + 1]
        if min(mask.sum(1)) >= 3:
            for name, z in values.items():
                metrics = [
                    skill(ref[g], est[g]) for (ref, est), g in zip(z, mask)
                ]
                out[name].update(
                    {
                        "paired_" + k: np.mean([m[k] for m in metrics])
                        for k in metrics[0]
                    }
                )
                out[name]["paired_grid_pct"] = 100 * mask.mean()
                for key in (
                    "axis_rmse_m",
                    "abs_net_error_m2",
                    "support_pct",
                    "delta_mae_mm",
                ):
                    out[name]["paired_" + key] = out[name][key]
    return list(out.values())


def write(folder, name, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (folder / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)


def summarize(rows, group):
    answer = []
    for key in dict.fromkeys(tuple(r[k] for k in group) for r in rows):
        sample = [r for r in rows if tuple(r[k] for k in group) == key]
        ref = dict(zip(group, key))
        counts = Counter(r["status"] for r in sample)
        ref.update(
            attempts=len(sample),
            **{
                k: counts[k]
                for k in ["ok", "detect", "plan", "profile", "sparse"]
            },
        )
        ref["paired_n"] = sum("paired_R2" in r for r in sample)
        for metric in (
            "axis_rmse_m point_rms_m half_m used support_pct net_m2 "
            "abs_net_error_m2 delta_bias_mm delta_mae_mm r R2 rmse_mm "
            "mae_mm bias_mm paired_r paired_R2 paired_rmse_mm paired_mae_mm "
            "paired_bias_mm paired_grid_pct paired_axis_rmse_m "
            "paired_abs_net_error_m2 paired_support_pct paired_delta_mae_mm"
        ).split():
            vals = [
                r[metric]
                for r in sample
                if r["status"] == "ok" and metric in r
            ]
            if vals:
                ref[metric] = np.mean(vals)
                if metric in ("axis_rmse_m", "rmse_mm", "abs_net_error_m2"):
                    ref[metric + "_p95"] = np.quantile(vals, 0.95)
        answer.append(ref)
    return answer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    root = args.folder
    root.mkdir(exist_ok=False)
    assert 1 <= args.reps <= 10000 and 1 <= args.workers <= 16
    cases = [
        ("flat_change", sig, miss)
        for sig in (0.0, 0.20, 0.50)
        for miss in (0.0, 0.2, 0.4)
    ]
    cases.extend((c, 0.2, 0.2) for c in ("uneven", "bias", "rise"))
    jobs = [(*c, rep) for c in cases for rep in range(args.reps)]
    with ProcessPoolExecutor(args.workers) as pool:
        data = [r for rec in pool.map(trial, jobs) for r in rec]
    assert len(data) == len(jobs) * len(ARMS)
    write(root, "trials.csv", data)
    write(
        root,
        "scenarios.csv",
        summarize(data, ("case", "sigma_m", "missing_pct", "arm")),
    )
    write(root, "summary.csv", summarize(data, ("case", "arm")))
    (root / "settings.json").write_text(
        json.dumps(
            dict(
                seed=SEED,
                reps=args.reps,
                python=sys.version,
                numpy=np.__version__,
                arms=list(ARMS),
                cases=cases,
            ),
            indent=2,
        ),
        encoding="utf8",
    )
    print(len(data), Counter(r["status"] for r in data))


if __name__ == "__main__":
    main()
