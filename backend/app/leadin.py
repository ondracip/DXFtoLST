"""Konstrukce nájezdu (lead-in) a výjezdu (lead-out) – čistá matematika bez shapely.

Konvence (shodná se vzorkem LST): kontura je programována s kompenzací ``T_LEFT``,
proto je odpad vždy *vlevo* od směru jízdy:
    díry (vnitřní kontury)  = CCW (G03) – odpad uvnitř díry,
    vnější kontury / ostrovy = CW (G02) – odpad vně.

Nájezd končí tečně v bodě S kontury (směr t):
    P --(pierce_len)--> P1 --(approach_len)--> A --oblouk R, úhel θ (G03)--> S
kde přímka míří kolmo k hraně (-n, n = levá normála) a oblouk se stáčí doleva do směru t.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import List, Optional

from .geometry import Point, Seg


@dataclass
class LeadIn:
    pierce: Point          # bod propalu P
    segs: List[Seg]        # [propalová přímka, přímka řezu, oblouk]
    pierce_len: float
    approach_len: float
    radius: float
    angle: float           # [rad]


@dataclass
class LeadOut:
    segs: List[Seg]        # přesah po kontuře (overcut)
    arc: Optional[Seg]     # volitelný tečný výjezdový oblouk
    end: Point             # konečný bod (po výjezdu)


def left_normal(t: Point) -> Point:
    return (-t[1], t[0])


def make_lead_in(S: Point, t: Point, pierce_len: float, approach_len: float, radius: float, angle: float) -> LeadIn:
    n = left_normal(t)
    C = (S[0] + radius * n[0], S[1] + radius * n[1])
    phi_s = math.atan2(-n[1], -n[0])            # směr C -> S
    phi_a = phi_s - angle
    A = (C[0] + radius * math.cos(phi_a), C[1] + radius * math.sin(phi_a))
    h = (-math.sin(phi_a), math.cos(phi_a))      # směr jízdy v bodě A
    P1 = (A[0] - approach_len * h[0], A[1] - approach_len * h[1])
    P = (P1[0] - pierce_len * h[0], P1[1] - pierce_len * h[1])
    arc = replace(Seg.arc(C, radius, phi_a, angle), p1=S)
    return LeadIn(
        pierce=P,
        segs=[Seg.line(P, P1), Seg.line(P1, A), arc],
        pierce_len=pierce_len,
        approach_len=approach_len,
        radius=radius,
        angle=angle,
    )


def make_exit_arc(Q: Point, h: Point, radius: float, angle: float) -> Seg:
    """Tečný oblouk doleva (do odpadu) ze bodu Q kontury se směrem jízdy h."""
    n = left_normal(h)
    C = (Q[0] + radius * n[0], Q[1] + radius * n[1])
    phi_q = math.atan2(-n[1], -n[0])
    return replace(Seg.arc(C, radius, phi_q, angle), p0=Q)


def lead_in_path_points(lead: LeadIn, trunc: float, step_deg: float = 5.0) -> List[Point]:
    """Polyline nájezdu bez posledních ``trunc`` mm oblouku (tam je dráha tečná ke kontuře)."""
    arc = lead.segs[2]
    trunc_ang = min(abs(arc.sweep) * 0.5, trunc / arc.r) if arc.r > 0 else 0.0
    sweep = arc.sweep - math.copysign(trunc_ang, arc.sweep)
    n = max(2, int(math.ceil(abs(sweep) / math.radians(step_deg))))
    pts = [lead.pierce, lead.segs[0].p1, lead.segs[1].p1]
    pts += [arc.point_at(k / n * (sweep / arc.sweep)) for k in range(1, n + 1)]
    return pts


def exit_arc_path_points(arc: Seg, trunc: float, step_deg: float = 5.0) -> List[Point]:
    """Polyline výjezdového oblouku bez prvních ``trunc`` mm (u kontury)."""
    trunc_ang = min(abs(arc.sweep) * 0.5, trunc / arc.r) if arc.r > 0 else 0.0
    t0 = trunc_ang / abs(arc.sweep)
    n = max(2, int(math.ceil(abs(arc.sweep) * (1 - t0) / math.radians(step_deg))))
    return [arc.point_at(t0 + (1 - t0) * k / n) for k in range(n + 1)]
