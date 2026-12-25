"""Čistá 2D geometrie (pouze ``math``): úsečky, oblouky a uzavřené kontury.

Oblouk je uložen jako střed + poloměr + počáteční úhel + *znaménkový* rozmítnutý úhel
(``sweep`` > 0 = proti směru hodinových ručiček / G03, < 0 = po směru / G02).
Kružnice je oblouk s ``|sweep| == 2π`` (začátek = konec).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import List, Optional, Tuple

Point = Tuple[float, float]
TWO_PI = 2.0 * math.pi
EPS = 1e-9


def dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


@dataclass(frozen=True)
class Seg:
    p0: Point
    p1: Point
    c: Optional[Point] = None   # střed oblouku (None = úsečka)
    r: float = 0.0
    a0: float = 0.0             # úhel počátku [rad]
    sweep: float = 0.0          # znaménkový rozmítnutý úhel [rad]
    bridge: bool = field(default=False, compare=False)   # můstek: mezera v kresbě, která se nepálí

    # ----------------------------------------------------------------- konstruktory
    @staticmethod
    def line(p0: Point, p1: Point) -> "Seg":
        return Seg((float(p0[0]), float(p0[1])), (float(p1[0]), float(p1[1])))

    @staticmethod
    def arc(c: Point, r: float, a0: float, sweep: float) -> "Seg":
        p0 = (c[0] + r * math.cos(a0), c[1] + r * math.sin(a0))
        if abs(abs(sweep) - TWO_PI) < 1e-9:
            sweep = math.copysign(TWO_PI, sweep)
            p1 = p0
        else:
            a1 = a0 + sweep
            p1 = (c[0] + r * math.cos(a1), c[1] + r * math.sin(a1))
        return Seg(p0, p1, (float(c[0]), float(c[1])), float(r), float(a0), float(sweep))

    # ----------------------------------------------------------------- vlastnosti
    @property
    def is_arc(self) -> bool:
        return self.c is not None

    @property
    def center(self) -> Point:
        """Střed oblouku (jen pro oblouky; u úsečky je to programátorská chyba)."""
        assert self.c is not None, "úsečka nemá střed"
        return self.c

    @property
    def is_full_circle(self) -> bool:
        return self.is_arc and abs(abs(self.sweep) - TWO_PI) < 1e-9

    @property
    def ccw(self) -> bool:
        return self.sweep > 0

    @property
    def length(self) -> float:
        return self.r * abs(self.sweep) if self.is_arc else dist(self.p0, self.p1)

    def point_at(self, t: float) -> Point:
        if not self.is_arc:
            return (self.p0[0] + (self.p1[0] - self.p0[0]) * t, self.p0[1] + (self.p1[1] - self.p0[1]) * t)
        a = self.a0 + self.sweep * t
        cx, cy = self.center
        return (cx + self.r * math.cos(a), cy + self.r * math.sin(a))

    def tangent_at(self, t: float) -> Point:
        """Jednotkový vektor ve směru jízdy."""
        if not self.is_arc:
            d = dist(self.p0, self.p1)
            return ((self.p1[0] - self.p0[0]) / d, (self.p1[1] - self.p0[1]) / d)
        a = self.a0 + self.sweep * t
        s = 1.0 if self.sweep > 0 else -1.0
        return (-math.sin(a) * s, math.cos(a) * s)

    # ----------------------------------------------------------------- operace
    def reversed(self) -> "Seg":
        if not self.is_arc:
            return Seg(self.p1, self.p0, bridge=self.bridge)
        return Seg(self.p1, self.p0, self.c, self.r, self.a0 + self.sweep, -self.sweep, self.bridge)

    def translated(self, dx: float, dy: float) -> "Seg":
        c = None if self.c is None else (self.c[0] + dx, self.c[1] + dy)
        return replace(self, p0=(self.p0[0] + dx, self.p0[1] + dy), p1=(self.p1[0] + dx, self.p1[1] + dy), c=c)

    def rotated90(self) -> "Seg":
        """Otočení o 90° proti směru hodin kolem počátku: (x, y) -> (-y, x); smysl oblouku zůstává."""
        def r(p: Point) -> Point:
            return (-p[1], p[0])
        c = None if self.c is None else r(self.c)
        a0 = self.a0 + 0.5 * math.pi if self.c is not None else self.a0
        return replace(self, p0=r(self.p0), p1=r(self.p1), c=c, a0=a0)

    def split(self, t: float) -> Tuple["Seg", "Seg"]:
        """Rozdělí prvek v parametru t∈(0,1); koncové body zůstávají přesné."""
        m = self.point_at(t)
        if not self.is_arc:
            return Seg(self.p0, m, bridge=self.bridge), Seg(m, self.p1, bridge=self.bridge)
        s1 = self.sweep * t
        first = replace(Seg.arc(self.center, self.r, self.a0, s1), p0=self.p0)
        second = replace(Seg.arc(self.center, self.r, self.a0 + s1, self.sweep - s1), p1=self.p1)
        return first, second

    def sample(self, tol: float = 0.01) -> List[Point]:
        """Polyline včetně obou krajních bodů (chordální chyba ≤ tol)."""
        if not self.is_arc:
            return [self.p0, self.p1]
        if self.r <= tol:
            step = math.pi / 4
        else:
            step = 2.0 * math.acos(max(0.0, 1.0 - tol / self.r))
        n = int(min(720, max(2, math.ceil(abs(self.sweep) / max(step, 1e-4)))))
        pts = [self.point_at(k / n) for k in range(n + 1)]
        pts[0], pts[-1] = self.p0, self.p1
        return pts

    def area_term(self) -> float:
        """Příspěvek do ½∮(x dy − y dx) – součet přes uzavřenou konturu dá plochu se znaménkem."""
        if not self.is_arc:
            return 0.5 * (self.p0[0] * self.p1[1] - self.p1[0] * self.p0[1])
        cx, cy = self.center
        x0, y0 = self.p0
        x1, y1 = self.p1
        if self.is_full_circle:
            x1, y1 = x0, y0
        return 0.5 * (self.r * self.r * self.sweep + cx * (y1 - y0) - cy * (x1 - x0))


@dataclass
class Contour:
    """Uzavřená orientovaná kontura (řetěz prvků, konec každého = začátek dalšího)."""
    segs: List[Seg]
    id: int = -1

    # ----------------------------------------------------------------- vlastnosti
    @property
    def is_circle(self) -> bool:
        return len(self.segs) == 1 and self.segs[0].is_full_circle

    @property
    def length(self) -> float:
        return sum(s.length for s in self.segs)

    @property
    def start(self) -> Point:
        return self.segs[0].p0

    @property
    def has_bridges(self) -> bool:
        return any(s.bridge for s in self.segs)

    def signed_area(self) -> float:
        """> 0 = proti směru hodinových ručiček (CCW)."""
        return sum(s.area_term() for s in self.segs)

    def ring(self, tol: float = 0.01) -> List[Point]:
        """Uzavřený polygon (bez opakování prvního bodu)."""
        pts: List[Point] = []
        for s in self.segs:
            sp = s.sample(tol)
            pts.extend(sp[:-1])
        return pts

    def bounds(self, tol: float = 0.01) -> Tuple[float, float, float, float]:
        r = self.ring(tol)
        xs = [p[0] for p in r]
        ys = [p[1] for p in r]
        return min(xs), min(ys), max(xs), max(ys)

    # ----------------------------------------------------------------- úpravy
    def reversed(self) -> "Contour":
        return Contour([s.reversed() for s in reversed(self.segs)], self.id)

    def translated(self, dx: float, dy: float) -> "Contour":
        return Contour([s.translated(dx, dy) for s in self.segs], self.id)

    def rotated90(self) -> "Contour":
        return Contour([s.rotated90() for s in self.segs], self.id)

    def rotated(self, k: int, t: float) -> "Contour":
        """Kontura začínající v bodě t∈[0,1] prvku k (směr jízdy se nemění)."""
        segs = self.segs
        if self.is_circle:
            s = segs[0]
            return Contour([Seg.arc(s.center, s.r, s.a0 + s.sweep * t, s.sweep)], self.id)
        if t <= 1e-9:
            return Contour(segs[k:] + segs[:k], self.id)
        if t >= 1 - 1e-9:
            k2 = (k + 1) % len(segs)
            return Contour(segs[k2:] + segs[:k2], self.id)
        a, b = segs[k].split(t)
        return Contour([b] + segs[k + 1:] + segs[:k] + [a], self.id)

    def prefix(self, length: float) -> List[Seg]:
        """Prvních ``length`` mm kontury (pro přesah / overcut)."""
        out: List[Seg] = []
        remaining = length
        i = 0
        guard = 0
        while remaining > EPS and guard < 10 * len(self.segs) + 10:
            s = self.segs[i % len(self.segs)]
            if s.is_full_circle and remaining >= s.length:
                remaining = 0.0
                out.append(s)
                break
            if s.length <= remaining + EPS:
                out.append(s)
                remaining -= s.length
            else:
                out.append(s.split(remaining / s.length)[0])
                remaining = 0.0
            i += 1
            guard += 1
        return out


def path_length(points: List[Point]) -> float:
    return sum(dist(points[i], points[i + 1]) for i in range(len(points) - 1))
