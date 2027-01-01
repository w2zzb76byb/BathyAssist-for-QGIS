"""Check water weighting controls, independent confirmations and previews."""
from dataclasses import replace
from pathlib import Path

from water22 import DATUM, ZONE, app, bi, pack, test_dir, water_ui, wm
from weights22 import series


def editor(spec):
    d = water_ui.Editor(None, spec, DATUM, "")
    d.show()
    app.processEvents()
    assert not d.confirmed.isChecked() and not d.independent.isChecked()
    return d


def choose(d, key):
    d.weighted.setChecked(True)
    d.mode.setCurrentIndex(d.mode.findData(key))
    app.processEvents()
    auto = key in ("instrument", "estimate")
    assert d.mode.currentData() == key
    assert d.independent.isVisible() == auto
    assert d.grid.isColumnHidden(2) == (key != "relative")
    assert d.grid.isColumnHidden(3) == (key != "instrument")
    assert d.help.isVisible() and d.tolerance.isVisible()
    assert d.help.height() >= d.help.heightForWidth(d.help.width()) - 1
    assert not d.confirmed.isChecked() and not d.independent.isChecked()


def confirm(d):
    if d.independent.isVisible():
        d.independent.setChecked(True)
    d.confirmed.setChecked(True)
    d.apply()


def exercise(home):
    # Three orthogonal alternating errors over the same changing level.
    u = (.005, .010, .020)
    files = [series(home, f"観測{i}", [
        (j * 5, 11 + j / 1000 + (v if j & (1 << i) else -v))
        for j in range(32)
    ], el_only=True) for i, v in enumerate(u)]
    original = pack(*files)
    d = editor(original)
    assert not d.mode.isVisible() and not d.tolerance.isVisible()
    choose(d, "instrument")
    d.tolerance.setText("0.05")
    confirm(d)
    assert d.error.text() and not d.result_set
    for i, value in enumerate(u):
        d.grid.item(i, 3).setText(str(value))
    assert not d.independent.isChecked() and not d.confirmed.isChecked()
    d.confirmed.setChecked(True)
    d.apply()
    assert d.error.text() and not d.result_set
    confirm(d)
    spec = replace(original, mode="instrument", uncertainties_m=u,
                   independent=True, tolerance_m=.05)
    assert d.result_set == spec
    d.close()
    d = editor(spec)
    assert d.mode.currentData() == "instrument"
    assert [float(d.grid.item(i, 3).text()) for i in range(3)] == list(u)
    confirm(d)
    assert d.result_set == spec
    d.close()
    for key in ["instrument", "estimate", "equal"]:
        d = editor(original)
        choose(d, "relative")
        d.grid.item(0, 2).setText("9")
        d.tolerance.setText("0.05")
        choose(d, "instrument")
        for i, value in enumerate(u):
            d.grid.item(i, 3).setText(str(value))
        d.independent.setChecked(True)
        d.confirmed.setChecked(True)
        if key != "instrument":
            choose(d, key)
        confirm(d)
        result = replace(
            original, mode=key,
            uncertainties_m=u if key == "instrument" else (),
            independent=key != "equal", tolerance_m=.05,
        )
        assert d.result_set == result
        info = wm.load(result, ZONE).audit
        preview = water_ui.summary(info)
        title = water_ui.methods()[key]
        assert title in preview and title in water_ui.label(result)
        assert "32" in preview and "#3" in preview
        if key != "equal":
            assert bi("統合後の水位", "Merged water") in preview
        d.close()
        d = editor(result)
        assert d.mode.currentData() == key and d.weighted.isChecked()
        d.weighted.setChecked(False)
        assert not d.mode.isVisible() and not d.independent.isVisible()
        confirm(d)
        assert d.result_set == original
        d.close()

    # A co-located sensor with an offset must trigger a visible warning.
    ref = series(home, "offset1", [(t, 11) for t in range(7)], True)
    off = series(home, "offset2",
                 [(t, 11.02 if t else 11) for t in range(7)], True)
    flagged = replace(pack(ref, off), mode="instrument", tolerance_m=.03,
                      uncertainties_m=(.001, .002), independent=True)
    preview = water_ui.summary(wm.load(flagged, ZONE).audit)
    assert bi("注意", "Warning") in preview and "#1 − #2" in preview
    d = editor(flagged)
    choose(d, "estimate")
    confirm(d)
    assert d.error.text() and not d.result_set
    d.close()
    app.processEvents()


if __name__ == "__main__":
    with test_dir() as directory:
        exercise(Path(directory))
        print("PASS automatic water controls, switching and diagnostics")
