"""Раскладка ярусов при переносе вида. Все интервалы относятся к бумаге, мм."""
from collections import defaultdict

from .dims import dot, draw_linear, linear_axes, text_box
from .geometry import tessellate_arc

CONTOUR_GAP = 10.
TIER_GAP = 7.


def _contour(entities, normal):
    """Границы проекции контура на нормаль, без осей и оформления."""
    values = []
    anchors = []
    for e in entities:
        kind = e["type"]
        if kind == "dim":
            anchors.extend(dot((e[x], e[y]), normal) for x, y in (("x1", "y1"), ("x2", "y2")))
        if e.get("style") in ("axis", "axis_thick", "fold"):
            continue
        if kind == "line":
            values.extend((dot((e["x1"], e["y1"]), normal), dot((e["x2"], e["y2"]), normal)))
        elif kind == "circle":
            center = dot((e["cx"], e["cy"]), normal)
            values.extend((center - e["r"], center + e["r"]))
        elif kind == "arc":
            values.extend(dot(p, normal) for p in tessellate_arc(e))
    return min(values or anchors), max(values or anchors)


def layout_offsets(entities, factor):
    """Вычислить новые off до изменения привязок. Исходный ярус задаёт координата
    линии, а не off: у двух размеров могут быть разные базы и встречные нормали.
    """
    views = defaultdict(list)
    for e in entities:
        if not e.get("gen"):
            views[e.get("dim_view")].append(e)
    for view in views.values():
        directions = defaultdict(list)
        for e in view:
            if e["type"] == "dim":
                u, _ = linear_axes(e)
                directions[tuple(round(x, 9) for x in u)].append(e)
        for dims in directions.values():
            u, _ = linear_axes(dims[0])
            normal = -u[1], u[0]
            lo, hi = _contour(view, normal)
            sides = defaultdict(list)
            for e in dims:
                p, q = (e["x1"], e["y1"]), (e["x2"], e["y2"])
                orientation = 1 if dot(linear_axes(e)[1], normal) > 0 else -1
                base = dot(p, normal)
                offset = orientation * e.get("off", 8.)
                line = base + offset
                side = 1 if line > hi else -1 if line < lo else (1 if offset >= 0 else -1)
                edge = hi if side > 0 else lo
                start, end = sorted((dot(p, u), dot(q, u)))
                sides[side].append(((line - edge) * side, start, end, e, (edge - base) * orientation))
                if e.get("text_placement") == "inside" and "text_shift" in e:
                    e["text_shift"] *= factor
            for side, rows in sides.items():
                placed = []
                for distance, start, end, e, to_edge in sorted(rows, key=lambda row: row[0]):
                    # Ограничиваем пустые поля при увеличении. Непересекающиеся
                    # участки цепочки могут остаться на одном ярусе.
                    gap = max(CONTOUR_GAP, min(14., distance * factor))
                    for a, b, prev, paper in placed:
                        if min(end, b) - max(start, a) > 1e-7:
                            gap = max(gap, paper + max(TIER_GAP, min(10., (distance - prev) * factor)))
                    if e.get("manual_offset"):
                        gap = distance
                    orientation = 1 if dot(linear_axes(e)[1], normal) > 0 else -1
                    e["off"] = to_edge * factor + side * orientation * gap
                    placed.append((start, end, distance, gap))

def avoid_extensions(entities):
    """После масштабирования пробуем другую сторону, если продолжение занято."""
    from .selection import _seg_hits_rect

    views = defaultdict(list)
    for e in entities:
        if e["type"] == "dim" and not e.get("gen"):
            e.pop("auto_side", None)
            views[e.get("dim_view")].append((e, draw_linear(e)))
    for group in views.values():
        for e, drawing in group:
            if e.get("text_placement", "auto") != "auto":
                continue
            u, _ = linear_axes(e)
            b = drawing.arrows[1][0]
            if dot(drawing.texts[0], u) <= dot(b, u):
                continue  # текст поместился внутри
            n = -u[1], u[0]

            def occupied(text):
                corners = text_box(*text)
                xs = [dot(p, u) for p in corners]
                ys = [dot(p, n) for p in corners]
                rect = min(xs) - .5, min(ys) - .5, max(xs) + .5, max(ys) + .5
                for other, dr in group:
                    if other is e:
                        continue
                    for segment in dr.segs[:2]:
                        p, q = segment[:2], segment[2:]
                        if _seg_hits_rect((dot(p, u), dot(p, n), dot(q, u), dot(q, n)), rect):
                            return True
                return False

            if occupied(drawing.texts[0]):
                alternate = draw_linear({**e, "auto_side": "outside_left"})
                if not occupied(alternate.texts[0]):
                    e["auto_side"] = "outside_left"
