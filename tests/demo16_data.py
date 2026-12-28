"""Produce the small, synthetic, two-day plan example. No field data."""

import csv
from pathlib import Path

import numpy as np
from bathyassist_qgis.engine.surface import geographic


def generate(folder):
    u = np.array([0.8, 0.6])
    n = np.array([-0.6, 0.8])
    for day, (shift, angle) in enumerate(
        [
            ([0.8, -0.7, 0.1], [-3, 1, 2]),
            ([0.2, -0.3, 0.5], [1, 3, -2]),
        ]
    ):
        rows = []
        for j, length in enumerate([15.0, 17.0, 18.0]):
            phi = np.deg2rad(angle[j])
            e = np.cos(phi) * u + np.sin(phi) * n
            k = np.array([-e[1], e[0]])
            for direction in [1, -1]:
                for s in direction * np.linspace(
                    -length / 2, length / 2, 37
                ):
                    p = (
                        (25 * (1 - j) + shift[j]) * n
                        + e * s
                        + k * (0.22 * direction + 0.05 * np.cos(s))
                    )
                    lat, lon = geographic(p[None, :], [10.0, -150.0])[0]
                    depth = 2.7 - 0.016 * (p @ u) ** 2 + 0.013 * (p @ n)
                    tick = 946684800000 + day * 86400000 + len(rows) * 1000
                    rows.append(
                        [
                            f"{lat:.12f}",
                            f"{lon:.12f}",
                            f"{depth:.6f}",
                            20,
                            tick,
                        ]
                    )
        with (folder / f"plan_day{day + 1}.csv").open(
            "w", newline="", encoding="ascii"
        ) as f:
            csv.writer(f, lineterminator="\n").writerows(rows)


if __name__ == "__main__":
    generate(Path("bathyassist_qgis/demo"))
