"""Регрессии на примере вала. Расстояния проверяем в системе координат бумаги."""
import copy
import math

import pytest

from cad import dims, eskd, params, selection
from cad.export2d import to_dxf, to_svg
from cad.model import History, Project, make_dim, make_line


def shaft():
    vertices = [(0, -18), (2, -20), (400, -20), (400, -10), (554, -10),
                (554, 10), (400, 10), (400, 20), (2, 20), (0, 18), (0, -18)]
    lines = [make_line(*a, *b) for a, b in zip(vertices, vertices[1:])]
    lines += [make_line(0, -4, 104, -4, "hidden"), make_line(104, -4, 104, 4, "hidden"),
              make_line(104, 4, 0, 4, "hidden")]
    # Раньше в 1:5 получали -4/5 - 33 == -20/5 - 29.8.
    return lines + [
        make_dim(0, 18, 554, 10, 12, "horizontal"),
        make_dim(400, -20, 0, -18, -29.8, "horizontal"),
        make_dim(0, -4, 104, -4, -33, "horizontal"),
        make_dim(2, 20, 2, -20, -19, "vertical", prefix="Ø"),
        make_dim(554, -10, 554, 10, 10, "vertical", prefix="Ø"),
        make_dim(0, 4, 0, -4, -10, "vertical", prefix="Ø"),
        make_dim(0, -18, 2, -20, -12, "horizontal", prefix="R", suffix="*")]


def check_shaft(batch, scale):
    by_size = {round(dims.linear_value(e)): e for e in batch if e["type"] == "dim"}
    assert set(by_size) == {554, 400, 104, 40, 20, 8, 2}
    for size, e in by_size.items():
        assert dims.linear_value(e) == pytest.approx(size)
        dr = dims.render(e)
        a, b = [tri[0] for tri in dr.arrows]
        assert math.dist(a, b) == pytest.approx(size * scale)
        assert dr.texts[0][2] == 3.5
        assert dr.texts[0][3] == {40: "Ø40", 20: "Ø20", 8: "Ø8", 2: "R2*"}.get(size, str(size))
        for tri in dr.arrows:
            mid = tuple((x+y)/2 for x, y in zip(tri[1], tri[2]))
            assert math.dist(mid, tri[0]) == pytest.approx(3)
    x0, y0, x1, y1 = selection.bounds([e for e in batch if e["type"] == "line"])
    def tip(n):
        return dims.render(by_size[n]).arrows[0][0]
    gaps = [y0 - tip(n)[1] for n in (2, 104, 400)]
    left = [x0 - tip(n)[0] for n in (8, 40)]
    for stack in (gaps, left, [tip(20)[0] - x1], [tip(554)[1] - y1]):
        assert 10 - 1e-8 <= stack[0] <= 14 + 1e-8
        for near, far in zip(stack, stack[1:]):
            assert 7 - 1e-8 <= far - near <= 10 + 1e-8
    assert by_size[104]["off"] != by_size[400]["off"]


@pytest.mark.parametrize("scale", [1, .5, .2, 2])
def test_shaft_paste(scale):
    src = shaft()
    original = copy.deepcopy(src)
    batch = selection.paste([], src, at=(22, 65), sheet_scale=scale)
    assert src == original
    check_shaft(batch, scale)
    assert selection.bounds(batch)[:2] == pytest.approx((22, 65))


def test_rescale_and_view_isolation():
    p = Project()
    for where in ((0, 0), (600, 300)):
        selection.paste(p.drawing, shaft(), at=where, sheet_scale=1.)
    for label in ("1:5", "1:2", "2:1", "1:1"):
        eskd.set_sheet_scale(p, label)
        for group in {e["dim_view"] for e in p.drawing}:
            check_shaft([e for e in p.drawing if e["dim_view"] == group], eskd.scale_factor(label))


@pytest.mark.parametrize("length,scale", [(2, 1), (2, .2), (8, .2), (20, .2)])
@pytest.mark.parametrize("angle", [0, 90, 30, 180, -90])
def test_small_text_and_arrows_outside(length, scale, angle):
    r = math.radians(angle)
    e = make_dim(0, 0, length*math.cos(r), length*math.sin(r), -10, prefix="Ø", suffix=" H7")
    [out] = selection.paste([], [e], sheet_scale=scale)
    dr = dims.render(out)
    u, _ = dims.linear_axes(out)
    a, b = [tri[0] for tri in dr.arrows]
    assert dims.dot(dr.arrows[0][1], u) < dims.dot(a, u)
    assert dims.dot(dr.arrows[1][1], u) > dims.dot(b, u)
    corners = dims.text_box(*dr.texts[0])
    for ext in dr.segs[:2]:
        assert min(dims.dot(pt, u) for pt in corners) > max(dims.dot(ext[:2], u), dims.dot(ext[2:], u))
    assert dr.texts[0][3] == f"Ø{length} H7"


def test_full_width_controls_fit_and_manual_modes():
    e = make_dim(0, 0, 18, 0, 10)
    assert dims.render(e).texts[0][0] == 9
    e.update(prefix="SØ", tol="H7", suffix=" max")
    assert dims.render(e).texts[0][0] > 18
    e["text_placement"] = "inside"
    assert dims.render(e).texts[0][0] == 9
    e["text_placement"] = "outside_left"
    assert dims.render(e).texts[0][0] < 0
    e.update(kind="vertical", x2=0, y2=18, text_placement="outside_right")
    assert dims.render(e).texts[0][1] > 18
    e["text_placement"] = "leader"
    dr = dims.render(e)
    assert dr.texts[0][4] == 0 and dr.segs[-2][1] == dr.segs[-2][3]


def test_round_trip_history_and_exports(tmp_path):
    p = Project()
    old = make_dim(0, 0, 20, 0)
    for k in ("prefix", "suffix", "text_placement"):
        old.pop(k)
    p.entities.append(old)
    p = Project.from_dict(p.to_dict())
    assert p.entities[0]["text_placement"] == "auto" and p.entities[0]["prefix"] == ""
    history = History(p)
    history.push()
    selection.paste(p.drawing, shaft(), sheet_scale=.2)
    assert history.undo() and not p.drawing
    assert history.redo()
    file = tmp_path / "shaft.k3d"
    p.save(file)
    restored = Project.load(file)
    check_shaft(restored.drawing, .2)
    svg = to_svg(restored)
    dxf = to_dxf(restored).decode("cp1251")
    assert "⌀40" in svg and "R2*" in svg
    assert r"\U+00D840" in dxf and "R2*" in dxf


def test_reversed_aligned_parallel_and_disjoint():
    lines = [make_line(0, 0, 100, 0)]
    src = lines + [make_dim(40, 0, 0, 0, 10), make_dim(60, 0, 100, 0, -10),
                   make_dim(0, 0, 100, 0, -20, "horizontal")]
    _, a, b, c = selection.paste([], src, sheet_scale=.2)
    assert a["off"] == -b["off"] == 10
    assert c["off"] == -17


@pytest.mark.parametrize("layer", ["sketch", "drawing"])
def test_ui_drag_edit_and_undo(layer):
    from tests.env import APP, ERRORS
    from cad.dialogs import Ask
    from cad.mainwindow import MainWindow
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    ERRORS.clear()
    saved = Ask.AUTO, Ask.answers
    Ask.AUTO, Ask.answers = True, {}
    w = MainWindow()
    try:
        w.resize(1400, 900)
        w.show()
        w.work.setCurrentIndex(int(layer == "drawing"))
        w.set_tool("select")
        v = w.cur2d()
        ln = make_line(0, 0, 80, 0)
        v.target().append(ln)
        d = params.attach_dim(w.project, make_dim(0, 0, 80, 0, 10))
        v.target().append(d)
        w.refresh()
        v.fit_all()
        v.select([d["id"]])
        APP.processEvents()
        w.prop_spins["off"].setValue(12)
        prefix = w.prop_rows.fields["prefix"]
        prefix.setCurrentText("Ø")
        prefix.lineEdit().editingFinished.emit()
        APP.processEvents()
        assert dims.render(d).texts[0][3] == "Ø80"
        def drag(a, b):
            vp = v.viewport()
            QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, v.mapFromScene(QPointF(*a)))
            QTest.mouseMove(vp, v.mapFromScene(QPointF(*b)))
            QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, v.mapFromScene(QPointF(*b)))
            APP.processEvents()
        drag((40, 12), (48, 17))
        assert d["off"] == pytest.approx(17, abs=v.px()*2)
        assert d["x1"] == 0 and d["x2"] == 80 and d["refs"][0][0] == ln["id"]
        tx, ty = dims.text_center(dims.render(d))
        drag((tx, ty), (90, ty))
        assert d["text_placement"] == "outside_right"
        tx, ty = dims.text_center(dims.render(d))
        drag((tx, ty), (100, ty + 10))
        assert d["text_placement"] == "leader"
        w.undo()
        assert w.project.find(d["id"])["text_placement"] == "outside_right"
        w.redo()
        assert w.project.find(d["id"])["text_placement"] == "leader"
        assert not ERRORS
    finally:
        w.dirty = False
        w.close()
        Ask.AUTO, Ask.answers = saved


def test_auto_avoids_neighbour_and_respects_override():
    src = shaft()
    src[-1].update(prefix="", suffix="×45°")
    out = selection.paste([], src, sheet_scale=.2)
    chamfer = out[-1]
    dr = dims.render(chamfer)
    assert chamfer["text_placement"] == "auto"
    assert max(x for x, _ in dims.text_box(*dr.texts[0])) < dr.arrows[0][0][0]
    chamfer["text_placement"] = "outside_right"
    assert dims.render(chamfer).texts[0][0] > dr.arrows[1][0][0]


def test_manual_gap_survives_reload_copy_and_scale(tmp_path):
    p = Project()
    batch = selection.paste(p.drawing, shaft(), sheet_scale=1.)
    eskd.set_sheet_scale(p, "1:5")
    e = batch[-2]
    e.update(manual_offset=True, off=-13.25)
    file = tmp_path / "manual.k3d"
    p.save(file)
    p = Project.load(file)
    assert p.find(e["id"])["off"] == -13.25
    clone = selection.paste([], p.drawing)
    assert clone[-2]["off"] == -13.25
    eskd.set_sheet_scale(p, "1:2")
    assert p.find(e["id"])["off"] == pytest.approx(-13.25)
