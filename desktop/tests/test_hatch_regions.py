"""Штриховка по щелчку, примеры 1–4 из обращения #3."""
import copy
import math
import xml.etree.ElementTree as ET

import pytest

from cad import edit2d
from cad.export2d import to_dxf, to_svg
from cad.model import Project, make_arc, make_circle, make_hatch, make_line


def rectangle(x, y, w, h):
    corners = [(x, y), (x+w, y), (x+w, y+h), (x, y+h), (x, y)]
    return [make_line(*a, *b) for a, b in zip(corners, corners[1:])]


def check_box(entities, click, box):
    original = copy.deepcopy(entities)
    boundary = edit2d.hatch_region(entities, click)
    assert entities == original
    assert len(boundary) == 1
    x0, y0, x1, y1 = box
    assert edit2d.polygon_area(boundary[0]) == pytest.approx((x1-x0)*(y1-y0))
    strokes = edit2d.hatch_segments(make_hatch(boundary))
    assert strokes
    for ax, ay, bx, by in strokes:
        for x, y in ((ax, ay), (bx, by)):
            assert x0 - 1e-8 <= x <= x1 + 1e-8
            assert y0 - 1e-8 <= y <= y1 + 1e-8


def test_1_whole_rectangle():
    check_box(rectangle(0, 0, 60, 50), (10, 10), (0, 0, 60, 50))


@pytest.mark.parametrize("bottom", [0, 25])
def test_2_unsplit_sides_with_partition(bottom):
    lines = rectangle(0, 0, 60, 50) + [make_line(0, 25, 60, 25)]
    check_box(lines, (10, bottom+10), (0, bottom, 60, bottom+25))


def test_3_short_rectangle():
    check_box(rectangle(0, 25, 60, 25), (30, 30), (0, 25, 60, 50))


@pytest.mark.parametrize("bottom_edges", [1, 3, 4])
def test_4_attached_lines_or_second_rectangle(bottom_edges):
    # Один свободный конец, общая сторона или две совпадающие стороны.
    extra = [make_line(0, 25, 0, 0), make_line(0, 0, 60, 0),
             make_line(60, 0, 60, 25), make_line(60, 25, 0, 25)]
    lines = rectangle(0, 25, 60, 25) + extra[:bottom_edges]
    check_box(lines, (30, 30), (0, 25, 60, 50))
    if bottom_edges == 1:
        with pytest.raises(ValueError):
            edit2d.hatch_region(lines, (30, 10))
    else:
        check_box(lines, (30, 10), (0, 0, 60, 25))


def test_crossing_overhang_and_partial_overlap():
    lines = rectangle(0, 0, 60, 50) + [
        make_line(30, -10, 30, 55), make_line(0, 25, 65, 25),
        make_line(43, 25, 13, 25), make_line(45, 50, 45, 38)]
    for x in (0, 30):
        for y in (0, 25):
            check_box(lines[::-1], (x+5, y+5), (x, y, x+30, y+25))


def test_nested_hole_and_partition():
    lines = rectangle(0, 0, 60, 50) + rectangle(10, 10, 40, 30)
    lines += [make_line(30, 10, 30, 40), make_circle(20, 25, 4)]
    outer, hole = edit2d.hatch_region(lines, (5, 5))
    assert edit2d.polygon_area(outer) == 3000
    assert edit2d.polygon_area(hole) == 1200
    left, circle = edit2d.hatch_region(lines, (12, 12))
    assert edit2d.polygon_area(left) == 600
    assert edit2d.polygon_area(circle) == pytest.approx(math.pi*16, rel=.003)
    check_box(lines, (40, 25), (30, 10, 50, 40))


def test_partial_divider_and_axis_leave_one_face():
    lines = rectangle(0, 0, 60, 50) + [make_line(0, 25, 59, 25), make_line(30, 0, 30, 50, "axis")]
    check_box(lines, (40, 35), (0, 0, 60, 50))


@pytest.mark.parametrize("curves", [
    [make_circle(0, 0, 30)],
    [make_arc(0, 0, 30, 17, 17)],
    [make_arc(0, 0, 30, 0, 180), make_arc(0, 0, 30, 180, 0)],
])
def test_oblique_diameter(curves):
    angle = math.radians(17)
    tip = 30*math.cos(angle), 30*math.sin(angle)
    lines = curves + [make_line(*tip, -tip[0], -tip[1], "thin")]
    upper, = edit2d.hatch_region(lines, (0, 10))
    assert edit2d.polygon_area(upper) == pytest.approx(math.pi*450, rel=.003)
    assert not edit2d.point_in_polygon((0, -10), upper)


def divided_rectangle(split):
    if split:
        # Два Т-стыка уже есть в чертеже, общая сторона встречается один раз.
        return rectangle(0, 0, 50, 60) + rectangle(50, 0, 50, 60)[:3]
    return rectangle(0, 0, 100, 60) + [make_line(50, 0, 50, 60)]


def test_rectangle_100x60_before_and_after_adding_tail():
    lines = rectangle(0, 0, 100, 60)
    check_box(lines, (25, 30), (0, 0, 100, 60))
    lines.append(make_line(0, 0, -15, -15))
    check_box(lines, (25, 30), (0, 0, 100, 60))


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("left", [0, 50])
def test_divider_at_50(split, left):
    check_box(divided_rectangle(split), (left+25, 30), (left, 0, left+50, 60))


def test_open_boundary_and_cross_do_not_make_a_face():
    lines = rectangle(0, 0, 100, 60)[:-1] + [make_line(0, 60, 0, 1)]
    with pytest.raises(ValueError):
        edit2d.hatch_region(lines, (25, 30))
    with pytest.raises(ValueError):
        edit2d.hatch_region([make_line(0, 30, 100, 30), make_line(50, 0, 50, 60)], (25, 20))


def test_overlapping_arcs_share_one_boundary():
    arcs = [make_arc(0, 0, 20, 0, 185), make_arc(0, 0, 20, 120, 360)]
    circle, = edit2d.hatch_region(arcs, (0, 0))
    assert edit2d.polygon_area(circle) == pytest.approx(math.pi*400, rel=.003)


def test_hole_and_island():
    lines = rectangle(0, 0, 100, 60) + rectangle(20, 10, 60, 40) + rectangle(40, 20, 20, 20)
    boundary = edit2d.hatch_region(lines, (10, 30))
    assert [edit2d.polygon_area(p) for p in boundary] == [6000, 2400]
    strokes = edit2d.hatch_segments(make_hatch(boundary, angle=0))
    assert strokes
    for ax, ay, bx, by in strokes:
        if 10 < ay < 50:
            assert max(ax, bx) <= 20 or min(ax, bx) >= 80
    check_box(lines, (50, 30), (40, 20, 60, 40))


@pytest.mark.parametrize("left", [0, 50])
def test_export_only_selected_half(left):
    project = Project()
    project.drawing = divided_rectangle(False)
    boundary = edit2d.hatch_region(project.drawing, (left+25, 30))
    project.drawing.append(make_hatch(boundary))

    # Пять исходных отрезков нарисованы основной линией, штрихи — тонкой.
    root = ET.fromstring(to_svg(project, bounds=(0, 0, 100, 60)))
    nodes = root.findall(".//{http://www.w3.org/2000/svg}line")
    assert len(nodes) > 5
    svg = [(float(n.get("x1")), 60-float(n.get("y1")), float(n.get("x2")), 60-float(n.get("y2")))
           for n in nodes[5:]]
    values = to_dxf(project).decode("cp1251").splitlines()
    dxf = []
    attrs = {}
    for code, value in zip(values[::2], values[1::2]):
        if code == "0":
            if attrs.get("0") == "LINE" and attrs.get("8") == "THIN":
                dxf.append(tuple(float(attrs[c]) for c in ("10", "20", "11", "21")))
            attrs = {}
        attrs[code] = value
    assert len(svg) == len(dxf) > 0
    for a, b in zip(svg, dxf):
        assert a == pytest.approx(b, abs=.00051)
        for x1, y1, x2, y2 in (a, b):
            assert left <= min(x1, x2) <= max(x1, x2) <= left+50
            assert 0 <= min(y1, y2) <= max(y1, y2) <= 60
