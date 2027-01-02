"""Tabular XYZ columns, sparse Excel, input validation and source rows."""
from pathlib import Path
from zipfile import ZipFile
import csv
import json
import numpy as np

from bathyassist_qgis import xyz_table as table
from bathyassist_qgis.i18n import bi, tr
from bathyassist_qgis.import_tools import write_water
from test_dirs import test_dir


def fail(fn, word=""):
    try:
        fn()
    except ValueError as exc:
        assert word in str(exc), (word, exc)
    else:
        raise AssertionError("Accepted invalid table")


def texts(root):
    for name, separator, codec in [
        ("csv", ",", "utf-8-sig"), ("tsv", "\t", "cp932"),
        ("txt", ";", "utf-8"), ("xyz", "  ", "utf-8")
    ]:
        p = root / ("水深." + name)
        head = ["備考", "Y", "X", "深度", "備考"]
        rows = [head] + [
            ["a", "-.7", "1.2e2", str(i), "b"] for i in range(10)
        ]
        p.write_bytes(
            ("\r\n" + "".join(separator.join(row) + "\r\n"
                              for row in rows)).encode(codec)
        )
        src = p.read_bytes()
        assert table.sheets(p) == []
        assert table.preview(p) == (head, rows[1:6])
        result, indices, meta = table.read(p, [2, 1, 3])
        assert result.shape == (10, 3) and result.dtype == np.float64
        assert list(indices) == list(range(3, 13))
        assert np.allclose(result[-1], [120, -0.7, 9])
        assert meta["columns"] == [2, 1, 3]
        assert meta["labels"] == ["X", "Y", "深度"]
        assert meta["rows"] == 10
        json.dumps(meta, allow_nan=False)
        assert p.read_bytes() == src

    p = root / "noheader.csv"
    with p.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["a,b\n4", 2, 3, 4])
        writer.writerow(["=1+1", 5, 6, 7])
    labels, rows = table.preview(p, header=False)
    assert labels == ["1", "2", "3", "4"]
    values, numbers, meta = table.read(p, (3, 1, 2), header=False)
    assert values.tolist() == [[4, 2, 3], [7, 5, 6]]
    assert numbers.tolist() == [1, 3]
    assert meta["labels"] == ["4", "2", "3"]
    fail(lambda: table.read(p, (1, 2, 3)), bi("先頭行", "first XYZ row"))
    fail(lambda: table.read(p, (1, 2, 3), cancel=lambda: True), tr("中断"))
    fail(lambda: table.read(p, (1, 2, 3), delimiter="*"))
    for cols in [(1, 2, 2), (1, -1, 2), (1, 2), (False, 2, 1), (1, 2, 9)]:
        fail(lambda: table.read(p, cols))
    p.write_bytes(b"")
    fail(lambda: table.preview(p))
    for value in ["", "NaN", "inf", "1e309", "0x1", "1_2", "=4", '"1,5"']:
        p.write_text("X,Y,Z\n\n4,5," + value + "\n", encoding="utf-8")
        fail(lambda: table.read(p, (2, 1, 0)), bi("3行目", "row 3"))
    for v in ["2,3", '2,3,"broken']:
        p.write_text("X,Y,Z\n" + v, encoding="utf-8")
        fail(lambda: table.read(p, (2, 1, 0)), bi("2行目", "row 2"))
    p.write_text("1;2;3\n" * 5000)
    count = iter([False, False, False, True])
    fail(lambda: table.read(p, (0, 1, 2), header=False,
                            cancel=lambda: next(count)), tr("中断"))


def excel(root):
    p = root / "測点.xlsx"
    write_water(p, [[46000, .5, 1, 2]])
    fail(lambda: table.read(p, (0, 1, 2)), bi("2行目", "row 2"))
    with ZipFile(p) as z:
        data = {file: z.read(file).decode() for file in z.namelist()}
    data["xl/workbook.xml"] = data["xl/workbook.xml"].replace(
        "</sheets>", '<sheet name="測点" sheetId="2" r:id="rId5"/></sheets>'
    )
    rel = "xl/_rels/workbook.xml.rels"
    data[rel] = data[rel].replace(
        "</Relationships>",
        '<Relationship Id="rId5" Target="/xl/worksheets/points.xml"/>'
        "</Relationships>",
    )
    name = "xl/worksheets/points.xml"
    strings = "xl/sharedStrings.xml"
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    data[strings] = f"<sst {ns}><si><t>X</t></si></sst>"
    fragment = f"""<worksheet {ns}>
        <sheetData><row r="3">
        <c r="B3" t="s"><v>0</v></c>
        <c r="D3" t="inlineStr"><is><t>Y</t></is></c>
        <c r="AB3" t="inlineStr"><is><r><t>高</t></r><r><t>さ</t></r></is></c>
        </row>
        <row r="4"/>
        <row r="7"><c r="A7"><f>1+1</f><v>2</v></c>
        <c r="B7"><v>151.25</v></c><c r="D7"><v>-21</v></c>
        <c r="AB7"><v>3</v></c></row>
        </sheetData></worksheet>"""
    data[name] = fragment

    def save(**override):
        with ZipFile(p, "w") as z:
            for path, body in dict(data, **override).items():
                z.writestr(path, body)

    save()
    assert table.sheets(p) == ["Water", "測点"]
    labels, sample = table.preview(p, sheet="測点")
    assert len(labels) == 28 and labels[-1] == "高さ"
    assert sample[0][0] == "=…" and sample[0][2] == ""
    assert sample[0][3] == "-21" and sample[0][27] == "3"
    cols = [1, 3, 27]

    def run():
        return table.read(p, cols, "測点")

    values, numbers, meta = run()
    assert values.tolist() == [[151.25, -21, 3]]
    assert numbers.tolist() == [7] and meta["sheet"] == "測点"
    assert meta["labels"] == ["X", "Y", "高さ"]
    fail(lambda: table.read(p, [0, 1, 3], "測点"), bi("7行目", "row 7"))
    fail(lambda: table.read(p, [1, 2, 3], "測点"), bi("7行目", "row 7"))
    fail(lambda: table.read(p, cols, "不存在"))
    for value in [
        '<c r="D7"><f>2+2</f><v>4</v></c>', '<c r="D7" t="b"><v>1</v></c>',
        '<c r="D7"><v/></c>', '<c r="D6"/>', '<c r="B7"/>',
    ]:
        save(**{name: fragment.replace('<c r="D7"><v>-21</v></c>', value)})
        fail(run, bi("7行目", "row 7"))
    save(**{name: "<!DOCTYPE worksheet>" + fragment})
    fail(run)
    save(**{rel: data[rel].replace('Id="rId5"', 'Id="rId5" '
                                   'TargetMode="External"')})
    fail(run)
    p.write_bytes(b"Not Excel")
    fail(run)


if __name__ == "__main__":
    with test_dir() as directory:
        texts(Path(directory))
        excel(Path(directory))
    print("PASS table25")
