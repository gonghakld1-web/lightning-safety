"""건물 평면(지붕) 모양. 2026-12-03 학생 요청으로 직사각형·ㄱ자·ㄷ자·원형 4종을 지원한다.

좌표 규약 (HANDOFF 6절과 같음): 1 단위 = 1 m, 원점 = 평면을 감싸는 직사각형의 왼쪽 위 모서리,
x = 가로 방향(오른쪽), y = 세로 방향(아래쪽). width = 전체 가로, depth = 전체 세로.

모양 정의 (사용자 결정 2026-12-03)
- rect  직사각형: 가로 width × 세로 depth
- L     ㄱ자: 전체 width × depth. 위쪽 가로 팔의 두께 b, 오른쪽 세로 팔의 두께 a
        꼭짓점 (0,0) (W,0) (W,D) (W−a,D) (W−a,b) (0,b)
- U     ㄷ자(글자처럼 오른쪽이 트임): 전체 width × depth. 위 벽 두께 a, 아래 벽 두께 b, 왼쪽 벽 폭 c
        꼭짓점 (0,0) (W,0) (W,a) (c,a) (c,D−b) (W,D−b) (W,D) (0,D)
- circle 원형: 반지름 R, 중심 (R, R), width = depth = 2R
- poly  직접 그린 모양 (2026-12-04, 모양 편집기): 변 목록 edges. 각 변은 꼭짓점 i에서 i+1까지의 꺾은선
        (직선은 점 2개, 원호·자유 곡선은 화면에서 잘게 나눈 여러 점). 꼭짓점 = 각 변의 첫 점.
        감싸는 직사각형의 왼쪽 위가 (0, 0)이 되도록 옮겨서 쓴다. 자기 자신과 교차하면 안 된다.

ㄱ자·ㄷ자는 겹치지 않는 직사각형으로 나눠 두어(rects) 넓이·보호 면적을 정확히 계산한다.
2차(모양 편집기)에서는 이 파일에 임의 다각형을 추가한다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cached_property

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polylabel

KINDS = ("rect", "L", "U", "circle", "poly")
KIND_NAMES = {"rect": "직사각형", "L": "ㄱ자형", "U": "ㄷ자형", "circle": "원형", "poly": "직접 그린 모양"}
MAX_POINTS = 5000
EPS = 1e-9


@dataclass(frozen=True)
class Footprint:
    kind: str
    width: float  # 전체 가로 (m)
    depth: float  # 전체 세로 (m)
    params: dict = field(default_factory=dict)  # 입력값 (a, b, c, radius 등)
    rects: tuple = ()  # 겹치지 않는 직사각형 (x0, y0, x1, y1). 원형은 비어 있음
    radius: float | None = None  # 원형 반지름
    edges: tuple = ()  # poly: 변마다 꺾은선 ((x, y), ...). 다음 변의 첫 점이 이 변의 끝점

    @cached_property
    def polygon(self) -> Polygon:
        """평면 외곽선 다각형 (원형 제외)."""
        return Polygon(self.outline())

    def outline(self) -> list[tuple[float, float]]:
        """그리기·계산용 외곽선 점 (닫는 점 제외). 원형은 []."""
        if self.kind == "poly":
            return [pt for e in self.edges for pt in e[:-1]] if all(len(e) >= 2 for e in self.edges) else []
        return self.vertices()

    @property
    def center(self) -> tuple[float, float]:
        return (self.width / 2, self.depth / 2)

    def area(self) -> float:
        if self.kind == "circle":
            return math.pi * self.radius**2
        if self.kind == "poly":
            return self.polygon.area
        return sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in self.rects)

    def vertices(self) -> list[tuple[float, float]]:
        W, D, p = self.width, self.depth, self.params
        if self.kind == "rect":
            return [(0, 0), (W, 0), (W, D), (0, D)]
        if self.kind == "L":
            a, b = p["a"], p["b"]
            return [(0, 0), (W, 0), (W, D), (W - a, D), (W - a, b), (0, b)]
        if self.kind == "U":
            a, b, c = p["a"], p["b"], p["c"]
            return [(0, 0), (W, 0), (W, a), (c, a), (c, D - b), (W, D - b), (W, D), (0, D)]
        if self.kind == "poly":
            return [tuple(e[0]) for e in self.edges]
        return []  # 원형은 꼭짓점 없음

    def perimeter(self) -> float:
        if self.kind == "circle":
            return 2 * math.pi * self.radius
        if self.kind == "poly":
            return self.polygon.length
        v = self.vertices()
        return sum(math.dist(v[i], v[(i + 1) % len(v)]) for i in range(len(v)))

    def contains(self, x: float, y: float) -> bool:
        """지붕 안쪽(경계 포함)이면 True."""
        if self.kind == "circle":
            cx, cy = self.center
            return math.hypot(x - cx, y - cy) <= self.radius + EPS
        if self.kind == "poly":
            return self.polygon.distance(Point(x, y)) <= 1e-7
        return any(x0 - EPS <= x <= x1 + EPS and y0 - EPS <= y <= y1 + EPS for x0, y0, x1, y1 in self.rects)

    def section(self, axis: str, at: float) -> list[tuple[float, float]]:
        """수직 단면에서 건물이 있는 구간.
        axis="x": 직선 y = at 위에서 x 구간들, axis="y": 직선 x = at 위에서 y 구간들."""
        if self.kind == "circle":
            cx, cy = self.center
            d = abs(at - (cy if axis == "x" else cx))
            if d > self.radius + EPS:
                return []
            h = math.sqrt(max(0.0, self.radius**2 - d * d))
            c = cx if axis == "x" else cy
            return [(c - h, c + h)]
        if self.kind == "poly":
            big = 10 * (self.width + self.depth + 1)
            line = LineString([(-big, at), (big, at)] if axis == "x" else [(at, -big), (at, big)])
            inter = self.polygon.intersection(line)
            parts = getattr(inter, "geoms", [inter])
            k = 0 if axis == "x" else 1
            segs = [tuple(sorted((g.coords[0][k], g.coords[-1][k]))) for g in parts if g.geom_type == "LineString" and g.length > EPS]
        else:
            segs = []
        for x0, y0, x1, y1 in self.rects:
            if axis == "x" and y0 - EPS <= at <= y1 + EPS:
                segs.append((x0, x1))
            if axis == "y" and x0 - EPS <= at <= x1 + EPS:
                segs.append((y0, y1))
        segs.sort()
        merged: list[list[float]] = []
        for s, e in segs:  # 맞닿은 구간은 하나로 합친다
            if merged and s <= merged[-1][1] + EPS:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        return [(s, e) for s, e in merged]

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "kind_name": KIND_NAMES[self.kind],
            "width_m": self.width,
            "depth_m": self.depth,
            "params": self.params,
            "radius_m": self.radius,
            "vertices": [list(v) for v in self.vertices()],
            "rects": [list(r) for r in self.rects],
            "outline": [list(p) for p in self.outline()],
            "area_m2": self.area(),
            "perimeter_m": self.perimeter(),
        }


def poly_reference_points(fp: Footprint) -> list[tuple[str, str, float, float]]:
    """직접 그린 모양의 위치 비교 자동 기준점 3곳 (사용자 결정 2026-12-04)
    - 지붕 안의 중심점: 지붕의 무게중심. 단, 무게중심이 지붕 밖이거나 가장자리에 너무 가까우면
      (가장자리까지 거리가 "가장자리에서 가장 먼 점"의 절반 미만) 가장자리에서 가장 먼 점(polylabel)을 쓴다.
      직사각형처럼 가장 먼 점이 여러 개인 모양에서 shapely 버전마다 다른 점을 고르는 문제를 막는다 (2026-12-04 수정)
    - 가장 긴 변의 중앙: 꼭짓점 사이 변(원호·곡선은 경로 길이) 중 가장 긴 변의 경로 중간점
    - 가장 뾰족한 꼭짓점: 안쪽 각이 가장 작은 꼭짓점"""
    poly = fp.polygon
    far = polylabel(poly, tolerance=0.01)
    cen = poly.centroid
    far_d = poly.exterior.distance(far)
    inner = cen if poly.contains(cen) and poly.exterior.distance(cen) >= 0.5 * far_d else far
    # 가장 긴 변
    lens = [LineString(e).length for e in fp.edges]
    i = max(range(len(lens)), key=lambda k: lens[k])
    mid = LineString(fp.edges[i]).interpolate(0.5, normalized=True)
    # 꼭짓점의 안쪽 각: 들어오는 변의 마지막 방향과 나가는 변의 첫 방향으로 계산
    sign = 1 if _signed_area(fp.outline()) > 0 else -1
    best, best_ang = None, 10.0
    n = len(fp.edges)
    for k in range(n):
        prev, cur = fp.edges[k - 1], fp.edges[k]
        p0, p1, p2 = prev[-2], cur[0], cur[1]
        a1 = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        a2 = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        turn = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi  # 꺾인 각 (−π, π]
        interior = math.pi - sign * turn
        if interior < best_ang - 1e-9:
            best, best_ang = cur[0], interior
    return [
        ("inner", "지붕 안의 중심점", inner.x, inner.y),
        ("longest", "가장 긴 변의 중앙", mid.x, mid.y),
        ("sharp", f"가장 뾰족한 꼭짓점({math.degrees(best_ang):.0f}°)", best[0], best[1]),
    ]


def _signed_area(pts) -> float:
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))


def make_poly(edges) -> Footprint:
    """편집기로 그린 모양. 감싸는 직사각형 왼쪽 위를 (0, 0)으로 옮기고 유효성을 검사한다."""
    if not edges or len(edges) < 3:
        raise ValueError("직접 그린 모양: 꼭짓점이 3개 이상 필요합니다.")
    pts = [p for e in edges for p in e]
    if len(pts) > MAX_POINTS:
        raise ValueError(f"직접 그린 모양: 점이 너무 많습니다 ({len(pts)}개, 최대 {MAX_POINTS}개).")
    if any(len(e) < 2 for e in edges):
        raise ValueError("직접 그린 모양: 각 변에는 점이 2개 이상 필요합니다.")
    for k, e in enumerate(edges):  # 변 끝점 = 다음 변 첫 점
        nxt = edges[(k + 1) % len(edges)][0]
        if math.dist(e[-1], nxt) > 1e-6:
            raise ValueError(f"직접 그린 모양: {k + 1}번째 변의 끝점이 다음 변의 시작점과 이어지지 않습니다.")
    minx = min(p[0] for p in pts)
    miny = min(p[1] for p in pts)
    E = tuple(tuple((float(x) - minx, float(y) - miny) for x, y in e) for e in edges)
    W = max(p[0] for e in E for p in e)
    D = max(p[1] for e in E for p in e)
    if W <= 0 or D <= 0 or W > 1000 or D > 1000:
        raise ValueError("직접 그린 모양: 전체 가로·세로는 0보다 크고 1,000 m 이하여야 합니다.")
    fp = Footprint("poly", W, D, {"n_vertices": len(E)}, (), None, E)
    poly = fp.polygon
    if not poly.is_valid or not poly.exterior.is_simple:
        raise ValueError("직접 그린 모양: 변끼리 교차하거나 겹칩니다. 모양을 고쳐 주세요.")
    if poly.area <= 1e-6:
        raise ValueError("직접 그린 모양: 넓이가 0입니다.")
    return fp


def _pos(**kw: float | None) -> None:
    for k, v in kw.items():
        if v is None or not (v > 0) or math.isinf(v) or math.isnan(v):
            raise ValueError(f"{k}는 0보다 큰 수여야 합니다. (입력값: {v})")


def make_footprint(kind: str, width=None, depth=None, radius=None, a=None, b=None, c=None, edges=None) -> Footprint:
    """입력값을 검사해 Footprint를 만든다. 모양이 성립하지 않으면 ValueError."""
    if kind == "poly":
        return make_poly(edges)
    if kind == "rect":
        _pos(가로=width, 세로=depth)
        return Footprint("rect", width, depth, {}, ((0.0, 0.0, width, depth),))
    if kind == "circle":
        _pos(반지름=radius)
        return Footprint("circle", 2 * radius, 2 * radius, {"radius": radius}, (), radius)
    if kind == "L":
        _pos(가로=width, 세로=depth, a=a, b=b)
        if a >= width:
            raise ValueError(f"ㄱ자: 세로 팔 두께 a({a} m)는 전체 가로({width} m)보다 작아야 합니다.")
        if b >= depth:
            raise ValueError(f"ㄱ자: 가로 팔 두께 b({b} m)는 전체 세로({depth} m)보다 작아야 합니다.")
        rects = ((0.0, 0.0, width, b), (width - a, b, width, depth))
        return Footprint("L", width, depth, {"a": a, "b": b}, rects)
    if kind == "U":
        _pos(가로=width, 세로=depth, a=a, b=b, c=c)
        if a + b >= depth:
            raise ValueError(f"ㄷ자: 위 벽 a({a} m) + 아래 벽 b({b} m)는 전체 세로({depth} m)보다 작아야 합니다.")
        if c >= width:
            raise ValueError(f"ㄷ자: 왼쪽 벽 폭 c({c} m)는 전체 가로({width} m)보다 작아야 합니다.")
        rects = ((0.0, 0.0, width, a), (0.0, depth - b, width, depth), (0.0, a, c, depth - b))
        return Footprint("U", width, depth, {"a": a, "b": b, "c": c}, rects)
    raise ValueError(f"건물 모양은 {', '.join(KINDS)} 중 하나여야 합니다. (입력값: {kind})")
