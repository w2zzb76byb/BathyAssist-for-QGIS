import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from bathyassist_qgis.clock_input import checked_periods, normalize_time
from bathyassist_qgis.section_share import export_zip


class ClockTests(unittest.TestCase):
    def test_whole_day(self):
        for t in range(86400):
            hour, rest = divmod(t, 3600)
            minute, second = divmod(rest, 60)
            expected = f"{hour:02}:{minute:02}:{second:02}"
            for first in ("", ":"):
                for last in ("", ":"):
                    raw = f"{hour:02}{first}{minute:02}{last}{second:02}"
                    self.assertEqual(normalize_time(raw), expected)

    def test_forms(self):
        self.assertEqual(
            normalize_time("９：０１１３．０５"), "09:01:13.05"
        )
        self.assertEqual(normalize_time("0911:13"), "09:11:13")
        for bad in (
            "090",
            "09::0113",
            "240000",
            "096000",
            "090060",
            "090113.1234",
            "01:02:03Z",
            "⑨0011",
            "09 0113",
        ):
            with self.assertRaises(ValueError):
                normalize_time(bad)

    def test_overlap(self):
        for t in ("090030", "090036", "09:00:36.000"):
            with self.assertRaises(ValueError):
                checked_periods(["090000", "09:00:36", t, "090113"])
        raw = ["090000", "09:00:36", "09:0037", "0901:13"]
        self.assertEqual(
            checked_periods(raw),
            [
                "09:00:00",
                "09:00:36",
                "09:00:37",
                "09:01:13",
            ],
        )


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "share.zip"
        self.config = dict(
            mode="propagated",
            u_a_m=0.003,
            u_b_m=0.004,
            k=1.96,
            rho=0,
            u_delta_m=0.005,
            threshold_m=0.0098,
            basis="PRIVATE",
        )
        self.rows = [
            dict(
                factor=f,
                threshold_m=f * 0.0098,
                common_m=1,
                within_m=1,
                deposit_m2=0,
                erosion_m2=0,
                net_m2=0,
            )
            for f in (0, 0.5, 1, 1.5, 2)
        ]
        self.data = {
            "origin": "PRIVATE",
            "context": {"name": "PRIVATE"},
            "minlod": {"settings": self.config},
            "sections": [
                {"section": {"id": "=PRIVATE"}, "minlod": self.rows}
            ],
        }

    def test_minimized(self):
        export_zip(self.out, self.data)
        with ZipFile(self.out) as bundle:
            self.assertIsNone(bundle.testzip())
            self.assertEqual(
                set(bundle.namelist()),
                {
                    "settings.json",
                    "summary.csv",
                    "README.txt",
                },
            )
            for item in bundle.infolist():
                self.assertNotIn(b"PRIVATE", bundle.read(item))
                self.assertFalse(item.extra or item.comment)
                self.assertEqual(item.date_time, (1980, 1, 1, 0, 0, 0))
        before = self.out.read_bytes()
        with self.assertRaises(FileExistsError):
            export_zip(self.out, self.data)
        self.assertEqual(before, self.out.read_bytes())

    def test_unfiltered_numpy_areas(self):
        import csv
        import numpy as np

        change = dict(
            status="computed",
            covered_length_m=np.float64(16.5),
            deposition_area_m2=np.float64(0.125),
            erosion_area_m2=np.float32(0.25),
            net_area_m2=np.float64(-0.125),
        )
        data = {"sections": [{"change": change}]}
        for bad in (True, np.bool_(True), "0.125", np.nan, np.inf):
            change["deposition_area_m2"] = bad
            with self.assertRaises(ValueError):
                export_zip(self.out, data)
            self.assertFalse(self.out.exists())
        change["deposition_area_m2"] = np.float64(0.125)
        export_zip(self.out, data)
        with ZipFile(self.out) as bundle:
            csv_text = bundle.read("summary.csv").decode("utf8")
            rows = list(csv.reader(csv_text.splitlines()))
            self.assertEqual(
                rows[1:],
                [["1", "", "", "16.5", "", "0.125", "0.25", "-0.125"]],
            )

    def test_invalid(self):
        for value in (1.1, -1.1, math.nan, math.inf, True, "0"):
            self.config["rho"] = value
            with self.assertRaises(ValueError):
                export_zip(self.out, self.data)
            self.assertFalse(self.out.exists())

    def test_full(self):
        opts = dict(mode="full", root=self.root, include_help=False)
        (self.root / "x.csv").write_bytes(b"x")
        (self.root / "private.csv").write_bytes(b"PRIVATE")
        for name in ("../x.csv", "/x.csv", "C:/x.csv", "x.zip"):
            with self.assertRaises(ValueError):
                export_zip(self.out, self.data, names=[name], **opts)
            self.assertFalse(self.out.exists())
        with self.assertRaises(InterruptedError):
            export_zip(
                self.out,
                self.data,
                names=["x.csv"],
                cancelled=lambda: True,
                **opts,
            )
        self.assertFalse(self.out.exists())
        export_zip(self.out, self.data, names=["x.csv"], **opts)
        with ZipFile(self.out) as bundle:
            self.assertEqual(bundle.namelist(), ["x.csv"])
            self.assertEqual(bundle.read("x.csv"), b"x")
