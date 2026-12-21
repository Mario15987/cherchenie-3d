"""Размеры и обозначения по ГОСТ 2.307 / 2.309: геометрия для экрана, DXF и SVG, текст с допуском, выбор щелчком.

render(e) -> Drawn: отрезки (тонкие линии), закрашенные стрелки, надписи. Один код для всех выводов.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

ARROW_L, ARROW_W = 3.0, 0.5   # стрелка: длина и полуширина, мм
TEXT_H = 3.5                  # высота размерного числа, мм
EXT = 2.0                     # выход выносной линии за размерную, мм


@dataclass
class Drawn:
    segs: list = field(default_factory=list)     # (x1, y1, x2, y2)
    arrows: list = field(default_factory=list)   # [(x, y) ×3] закрашенный треугольник
    texts: list = field(default_factory=list)    # (x, y, высота, текст, угол°, выравнивание)


def fmt_num(v: float) -> str:
    """Размерное число по ГОСТ: десятичная запятая, без лишних нулей."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


# Поле допуска по ГОСТ 25346 (ISO 286): основное отклонение и квалитет 01, 0…18. H — отверстие, h — вал.
_FIELD = r"(?i:zc|zb|za|cd|ef|fg|js|[a-hjkmnpr-vx-z])(?:01|1[0-8]|[0-9])"
TOL_RE = re.compile(rf"^\s*(±\s*[\d.,]+|[+-][\d.,]+\s*/?\s*[+-][\d.,]+|{_FIELD}(\s*/\s*{_FIELD})?)\s*$")


def check_tolerance(tol: str) -> str:
    """Допуск: «±0,1», «+0,2/-0,1», квалитет «H7» или посадка «H7/g6». Пустая строка — без допуска."""
    t = (tol or "").strip()
    if t and not TOL_RE.match(t):
        raise ValueError("допуск: ±0,1 · +0,2/-0,1 · H7 · H7/g6")
    return t.replace(".", ",")


def dim_text(e: dict, value: float, prefix: str = "") -> str:
    s = e.get("text") or prefix + fmt_num(value)
    tol = (e.get("tol") or "").replace(" ", "")
    if tol and not e.get("text"):
        s += f" ({tol})" if tol[0] in "+-" else tol
    return e.get("prefix", "") + s + e.get("suffix", "")


def _arrow(tip, toward):
    """Стрелка с остриём в tip, направленная от toward к tip."""
    dx, dy = tip[0] - toward[0], tip[1] - toward[1]
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    bx, by = tip[0] - ux * ARROW_L, tip[1] - uy * ARROW_L
    return [tip, (bx - uy * ARROW_W, by + ux * ARROW_W), (bx + uy * ARROW_W, by - ux * ARROW_W)]


def _upright(ang):
    """Угол надписи так, чтобы текст читался снизу или справа (ГОСТ 2.307)."""
    ang %= 360
    return ang - 180 if 90 < ang <= 270 else ang


def text_width(s: str, h: float = TEXT_H) -> float:
    # Ширина в мм листа, с запасом на наклон шрифта и широкие знаки.
    return h * (0.25 + sum(0.82 if c.isdigit() else 0.48 if c in " .,:" else
                           1.45 if c in "ШЩЖЮMW@" else 1.12 for c in s))


def linear_value(e) -> float:
    """Размерное число линейного размера; k — множитель натуральной величины (вид в масштабе 1:2 → k = 2)."""
    k = e.get("k", 1.0)
    if e["kind"] == "horizontal":
        return abs(e["x2"] - e["x1"]) * k
    if e["kind"] == "vertical":
        return abs(e["y2"] - e["y1"]) * k
    return math.hypot(e["x2"] - e["x1"], e["y2"] - e["y1"]) * k


PREFIXES = ("", "Ø", "R", "□", "SØ", "SR", "M")
GAP = 1.0


def dot(p, u):
    return p[0] * u[0] + p[1] * u[1]


def shift(p, u, distance):
    return p[0] + u[0] * distance, p[1] + u[1] * distance


def linear_axes(e):
    """u направлен вправо или вверх независимо от порядка точек. n задаёт знак off."""
    if e["kind"] == "horizontal":
        return (1., 0.), (0., 1.)
    if e["kind"] == "vertical":
        return (0., 1.), (1., 0.)
    dx, dy = e["x2"] - e["x1"], e["y2"] - e["y1"]
    length = math.hypot(dx, dy)
    if not length:
        return (1., 0.), (0., 1.)
    u = dx / length, dy / length
    n = -u[1], u[0]
    if dx < 0 or (dx == 0 and dy < 0):
        u = -u[0], -u[1]
    return u, n


def placements(e):
    vertical = abs(linear_axes(e)[0][0]) < 1e-8
    return [("auto", "Автоматически"), ("inside", "Внутри"),
            ("outside_left", "Снизу" if vertical else "Слева"),
            ("outside_right", "Сверху" if vertical else "Справа"), ("leader", "На полке")]


def text_box(x, y, h, s, ang, align):
    w = text_width(s, h)
    left = {"center": -w / 2, "right": -w}.get(align, 0.)
    r = math.radians(ang)
    u = math.cos(r), math.sin(r)
    n = -u[1], u[0]
    return [shift(shift((x, y), u, a), n, b)
            for a, b in ((left, 0), (left+w, 0), (left+w, h), (left, h))]


def draw_linear(e):
    d = Drawn()
    u, n = linear_axes(e)
    up = -u[1], u[0]
    angle = math.degrees(math.atan2(u[1], u[0]))
    p, q = (e["x1"], e["y1"]), (e["x2"], e["y2"])
    pos = dot(p, n) + e.get("off", 8.)
    points = []
    for pt in (p, q):
        distance = pos - dot(pt, n)
        end = shift(pt, n, distance)
        points.append(end)
        start = shift(pt, n, math.copysign(min(GAP, abs(distance)), distance))
        d.segs.append((*start, *shift(end, n, math.copysign(EXT, distance))))
    a, b = sorted(points, key=lambda pt: dot(pt, u))
    span = math.dist(a, b)
    text = dim_text(e, linear_value(e))
    width = text_width(text)
    fits = span >= width + 2 * (GAP + ARROW_L)
    mode = e.get("text_placement", "auto")
    if mode == "auto":
        mode = "inside" if fits else e.get("auto_side", "outside_right")
    # На коротких размерах внешние стрелки имеют собственные продолжения.
    sign = 1 if fits else -1
    d.arrows = [_arrow(a, shift(a, u, sign)), _arrow(b, shift(b, u, -sign))]
    tail = 0 if fits else ARROW_L + GAP
    left, right = -tail, span + tail
    if mode == "leader":
        dx, dy = e.get("shelf", (width / 2 + 6, 6))
        if abs(u[0]) < 1e-8:
            base = b if dy >= 0 else a
        else:
            base = b if dx >= 0 else a
        if "shelf_end" in e:
            base = (a, b)[e["shelf_end"]]
        sx = 1 if dx >= 0 else -1
        center = (base[0] + sx * max(abs(dx), width / 2 + GAP), base[1] + dy)
        elbow = (center[0] - sx * (width / 2 + GAP), center[1])
        d.segs.extend([(*base, *elbow), (*elbow, center[0] + sx * (width / 2 + GAP), center[1])])
        d.texts.append((center[0], center[1] + GAP, TEXT_H, text, 0., "center"))
    else:
        extra = e.get("text_shift", 0.)
        if mode in ("outside_left", "outside_bottom"):
            t = left - GAP - width / 2 - max(0., extra)
            left = t - width / 2 - GAP
        elif mode in ("outside_right", "outside_top"):
            t = right + GAP + width / 2 + max(0., extra)
            right = t + width / 2 + GAP
        else:
            room = max(0., (span - width) / 2 - GAP)
            t = span / 2 + min(room, max(-room, extra))
        anchor = shift(shift(a, u, t), up, GAP)
        d.texts.append((*anchor, TEXT_H, text, angle, "center"))
    d.segs.append((*shift(a, u, left), *shift(a, u, right)))
    return d


def text_center(d):
    x, y, h, _, ang, _ = d.texts[0]
    r = math.radians(ang)
    return shift((x, y), (-math.sin(r), math.cos(r)), h / 2)


def drag_text(e, original, delta):
    """Перенос за центр надписи. Вдоль линии — продолжение, поперёк — полка."""
    d = draw_linear(original)
    a, b = [tri[0] for tri in d.arrows]
    u, _ = linear_axes(original)
    up = -u[1], u[0]
    center = text_center(d)
    cursor = center[0] + delta[0], center[1] + delta[1]
    t = dot(cursor, u) - dot(a, u)
    span = math.dist(a, b)
    w = text_width(d.texts[0][3])
    e.pop("shelf", None)
    e.pop("shelf_end", None)
    e.pop("text_shift", None)
    if abs(dot(cursor, up) - dot(a, up) - GAP - TEXT_H / 2) > 4:
        base = a if t < span / 2 else b
        e.update(text_placement="leader", shelf=[cursor[0] - base[0], cursor[1] - base[1] - GAP - TEXT_H / 2])
        e["shelf_end"] = 0 if base is a else 1
    elif span >= w + 2 * GAP and w / 2 <= t <= span - w / 2:
        e.update(text_placement="inside", text_shift=t - span / 2)
    else:
        tail = 0 if span >= w + 2 * (GAP + ARROW_L) else ARROW_L + GAP
        e.update(text_placement="outside_left" if t < span / 2 else "outside_right",
                 text_shift=max(0., max(-t, t - span) - tail - GAP - w / 2))


def render(e: dict) -> Drawn:
    t = e["type"]
    d = Drawn()
    if t == "dim":
        return draw_linear(e)
    if t in ("diadim", "raddim"):
        cx, cy, r, ang = e["cx"], e["cy"], e["r"], math.radians(e.get("ang", 45))
        u = (math.cos(ang), math.sin(ang))
        text = dim_text(e, (2 * r if t == "diadim" else r) * e.get("k", 1.0), "⌀" if t == "diadim" else "R")
        far = (cx + u[0] * r, cy + u[1] * r)
        shelf = text_width(text) + 2
        end = (far[0] + u[0] * 4, far[1] + u[1] * 4)
        start = (cx - u[0] * r, cy - u[1] * r) if t == "diadim" else (cx, cy)
        d.segs.append((*start, *end))
        d.arrows.append(_arrow(far, (cx, cy)))
        if t == "diadim":
            d.arrows.append(_arrow(start, (cx, cy)))
        sx = 1 if u[0] >= 0 else -1
        d.segs.append((*end, end[0] + sx * shelf, end[1]))   # полка
        d.texts.append((end[0] + sx * shelf / 2, end[1] + 1.0, TEXT_H, text, 0.0, "center"))
    elif t == "angdim":
        cx, cy, rad = e["cx"], e["cy"], e.get("rad", 20)
        a1, a2 = e["a1"], e["a2"]
        sweep = (a2 - a1) % 360 or 360
        n = max(8, int(sweep / 4))
        pts = [(cx + rad * math.cos(math.radians(a1 + sweep * i / n)), cy + rad * math.sin(math.radians(a1 + sweep * i / n))) for i in range(n + 1)]
        d.segs += [(*pts[i], *pts[i + 1]) for i in range(n)]
        for ang, sgn in ((a1, 1), (a2, -1)):
            p = (cx + rad * math.cos(math.radians(ang)), cy + rad * math.sin(math.radians(ang)))
            tng = (-math.sin(math.radians(ang)) * sgn, math.cos(math.radians(ang)) * sgn)
            d.arrows.append(_arrow(p, (p[0] + tng[0] * ARROW_L, p[1] + tng[1] * ARROW_L)))
            d.segs.append((p[0], p[1], p[0] + math.cos(math.radians(ang)) * EXT, p[1] + math.sin(math.radians(ang)) * EXT))
        mid = math.radians(a1 + sweep / 2)
        tp = (cx + (rad + 2.5) * math.cos(mid), cy + (rad + 2.5) * math.sin(mid))
        value = sweep
        text = e.get("text") or (fmt_num(value) + "°" + (e.get("tol") or ""))
        d.texts.append((*tp, TEXT_H, text, _upright(math.degrees(mid) - 90), "center"))
    elif t == "leader":
        x1, y1, x2, y2 = e["x1"], e["y1"], e["x2"], e["y2"]
        sx = 1 if x2 >= x1 else -1
        shelf = text_width(e["text"]) + 2
        d.segs += [(x1, y1, x2, y2), (x2, y2, x2 + sx * shelf, y2)]
        d.arrows.append(_arrow((x1, y1), (x2, y2)))
        d.texts.append((x2 + sx * shelf / 2, y2 + 1.0, TEXT_H, e["text"], 0.0, "center"))
    elif t == "rough":
        # Знак по ГОСТ 2.309: «галочка» 60° высотой h, длинная сторона ~2h, полка над знаком.
        x, y, h = e["x"], e["y"], 5.0
        left = (x - h * math.tan(math.radians(30)), y + h)
        right = (x + 2 * h * math.tan(math.radians(30)), y + 2 * h)
        text = f"{e['param']} {e['value']}"
        shelf = text_width(text, 3.0) + 1
        d.segs += [(x, y, *left), (x, y, *right), (*right, right[0] + shelf, right[1])]
        d.texts.append((right[0] + shelf / 2, right[1] + 1.0, 3.0, text, 0.0, "center"))
    elif t == "text":
        d.texts.append((e["x"], e["y"], e["h"], e["text"], e.get("ang", 0.0), e.get("align", "left")))
    return d


def pick_distance(e: dict, x: float, y: float) -> float:
    """Расстояние до размера/обозначения для выбора щелчком: по его линиям и надписям."""
    if e["type"] == "hatch":
        from .edit2d import point_in_polygon

        b = e["boundary"]
        inside = point_in_polygon((x, y), b[0]) and not any(point_in_polygon((x, y), h) for h in b[1:])
        return 0.5 if inside else math.inf
    dr = render(e)
    best = math.inf
    for x1, y1, x2, y2 in dr.segs:
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
    for tx, ty, h, s, ang, align in dr.texts:
        # в систему надписи: поворот вокруг точки привязки, затем сдвиг к середине строки по выравниванию
        a = math.radians(-ang)
        lx = (x - tx) * math.cos(a) - (y - ty) * math.sin(a)
        ly = (x - tx) * math.sin(a) + (y - ty) * math.cos(a)
        w = text_width(s, h)
        lx -= {"left": w / 2, "right": -w / 2}.get(align, 0.0)
        best = min(best, max(abs(lx) - w / 2, abs(ly - h / 2) - h / 2, 0.0))
    return best
