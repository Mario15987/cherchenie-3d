"""Регрессия #2: знак диаметра в SVG и неизменность данных для других выводов."""
import xml.etree.ElementTree as ET

from cad import ops
from cad.dims import render
from cad.export2d import to_dxf, to_svg
from cad.model import Project, make_diadim, make_dim, make_line, make_text


def _sheet():
    p = Project(name="Шкив", designation="Ш-20.01")
    ops.set_canvas(p, "A4L")
    p.frame.update(scale="1:5", scale_fixed=True)
    for x, prefix in [(45, "Ø"), (105, "SØ"), (165, "R")]:
        p.drawing.append(make_line(x, 156, x + 4, 156))
        d = make_dim(x, 156, x + 4, 156, 12, "horizontal", prefix=prefix)
        d.update(k=5., tol="H7" if prefix == "Ø" else "")
        p.drawing.append(d)
    p.drawing.extend([dict(make_diadim(235, 152, 8), k=5.), make_text(45, 94, "Текст Ø и Ш")])
    return p


def _labels(svg):
    root = ET.fromstring(svg)
    return {"".join(node.itertext()): node for node in root.findall(".//{http://www.w3.org/2000/svg}text")}


def test_diameter_svg_sheet_fonts_and_scale():
    p = _sheet()
    labels = _labels(to_svg(p))
    assert {"⌀20H7", "S⌀20", "R20", "⌀80", "Шкив", "Ш-20.01", "Текст Ø и Ш", "1:5"} <= labels.keys()
    assert "Ø20H7" not in labels and "SØ20" not in labels
    for s in ("⌀20H7", "S⌀20", "⌀80"):
        fonts = labels[s].get("font-family").split(", ")
        assert fonts[0] == "GOST type A"
        assert fonts.index("Segoe UI Symbol") < fonts.index("sans-serif")
    for s in ("Шкив", "Ш-20.01", "Текст Ø и Ш", "R20"):
        assert labels[s].get("font-family") == "GOST type A, Arial, sans-serif"


def test_svg_sketch_preserves_custom_text_and_suffix():
    p = Project()
    p.entities = [
        make_dim(0, 0, 40, 0, prefix="Ø", suffix=" Ø"),
        make_dim(0, 0, 30, 0, prefix="2×Ø"),
        dict(make_dim(0, 0, 10, 0), text="Ø10 & Ш"),
        make_text(0, 40, "SØ20"),
        dict(make_diadim(0, 0, 8), text="Ø16"),
    ]
    labels = _labels(to_svg(p, p.entities, with_frame=False))
    assert set(labels) == {"⌀40 Ø", "2×Ø30", "Ø10 & Ш", "SØ20", "Ø16"}


def test_svg_does_not_change_project_screen_or_dxf():
    p = _sheet()
    before = p.snapshot()
    dxf = to_dxf(p)
    svg = to_svg(p)
    assert "⌀20H7" in svg and to_svg(p) == svg
    assert p.to_dict() == before
    assert [render(p.drawing[i]).texts[0][3] for i in (1, 3)] == ["Ø20H7", "SØ20"]
    assert to_dxf(p) == dxf
    assert rb"\U+00D820H7" in dxf and rb"S\U+00D820" in dxf and rb"\U+230080" in dxf
