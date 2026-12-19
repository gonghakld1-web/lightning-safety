"""피뢰시스템 보호범위 (회전구체법을 단순화한 계산, 순수 함수).

단순화 모델 (사용자 결정 2026-11-30, "지붕면 기준")
- 건물 지붕을 평평한 바닥면으로 보고, 지붕 위에 수직 돌침형 수뢰부 1개가 있다.
- 반경 R인 구(회전구체)가 지붕면과 수뢰부 끝에 동시에 닿도록 굴린다.
- 구가 닿지 못하는 곳(구의 아래쪽)이 보호범위이다.
- 지붕 밖(건물 가장자리 아래쪽, 지면)은 이 모델에서 다루지 않는다.
- 지붕 모양은 직사각형·ㄱ자·ㄷ자·원형(geometry.py). 보호 면적은 모두 정확한 식으로 구한다:
  직사각형·ㄱ자·ㄷ자는 겹치지 않는 직사각형들과 원의 겹친 넓이의 합, 원형은 두 원의 겹친 넓이(렌즈).
- 실제 피뢰 설계 기준을 대신하지 않는 단순화된 시뮬레이션이다.

변수와 단위
- R : 회전구체 반경 [m]  (보호등급으로 정함)
- h : 지붕면 기준 수뢰부 높이 [m]
- r : 지붕면에서의 보호 반경 [m]
      h < R  →  r = √(h(2R − h))
      h ≥ R  →  r = R  (구가 수뢰부 옆면에 닿으므로 더 높여도 지붕면 보호 반경은 늘지 않음)
- z(d) : 수뢰부에서 수평거리 d [m]인 곳의 보호 경계 높이(지붕면 기준) [m]
      z(d) = R − √(R² − (r − |d|)²)   (|d| ≤ r),  d = 0이면 min(h, R)
좌표는 지붕 평면도 규약을 따른다: 원점 = 지붕 왼쪽 위 모서리, x = 가로(W), y = 세로(L) [m].
"""
from __future__ import annotations

import math

from shapely.geometry import Point

from geometry import Footprint, make_footprint

# 보호등급별 회전구체 반경 [m]
SPHERE_RADIUS_M = {"I": 20.0, "II": 30.0, "III": 45.0, "IV": 60.0}


def sphere_radius_m(grade: str) -> float:
    if grade not in SPHERE_RADIUS_M:
        raise ValueError(f"보호등급은 I, II, III, IV 중 하나여야 합니다. (입력값: {grade})")
    return SPHERE_RADIUS_M[grade]


def protection_radius_m(R: float, h: float) -> float:
    """지붕면에서의 보호 반경 r [m]."""
    _positive(R=R, h=h)
    if h >= R:
        return R
    return math.sqrt(h * (2 * R - h))


def boundary_height_m(R: float, r: float, d: float) -> float:
    """수뢰부에서 수평거리 d인 곳의 보호 경계 높이 z(d) [m, 지붕면 기준]. |d| > r 이면 0."""
    a = abs(d)
    if a >= r:
        return 0.0
    return R - math.sqrt(R * R - (r - a) ** 2)


def boundary_profile(R: float, h: float, n: int = 41) -> list[dict]:
    """d = 0 … r 구간의 경계 곡선 점 (n개). 단면도·3D 그림에 쓴다."""
    r = protection_radius_m(R, h)
    pts = []
    for i in range(n):
        d = r * i / (n - 1)
        pts.append({"d": d, "z": boundary_height_m(R, r, d)})
    return pts


def circle_rect_area(cx: float, cy: float, r: float, W: float, L: float) -> float:
    """원(중심 (cx, cy), 반지름 r)과 직사각형 [0, W]×[0, L]이 겹치는 넓이 [m²]. 정확한 적분값.

    x에 대해 세로 겹침 길이  max(0, min(L, cy+s) − max(0, cy−s)),  s(x) = √(r² − (x−cx)²)
    를 적분한다. 구간을 s(x)가 경계(0, L)와 만나는 점에서 나누면 각 구간의 적분이
    상수 또는 ∫s dx 로만 이루어지고, ∫s dx = (u·s + r²·asin(u/r))/2 (u = x − cx) 이다.
    """
    if r <= 0:
        return 0.0
    x_lo = max(0.0, cx - r)
    x_hi = min(W, cx + r)
    if x_hi <= x_lo:
        return 0.0

    def S(u: float) -> float:  # ∫ √(r² − u²) du
        u = max(-r, min(r, u))
        return 0.5 * (u * math.sqrt(max(0.0, r * r - u * u)) + r * r * math.asin(u / r))

    # s(x) = |cy − 0| 또는 |L − cy| 가 되는 x (경계와 원이 만나는 점)
    cuts = {x_lo, x_hi}
    for k in (abs(cy), abs(L - cy)):
        if k < r:
            off = math.sqrt(r * r - k * k)
            for x in (cx - off, cx + off):
                if x_lo < x < x_hi:
                    cuts.add(x)
    xs = sorted(cuts)

    area = 0.0
    for a, b in zip(xs, xs[1:]):
        m = 0.5 * (a + b)
        s_m = math.sqrt(max(0.0, r * r - (m - cx) ** 2))
        top_is_circle = cy + s_m < L  # 위쪽 끝이 원이면 True, 직사각형 변(L)이면 False
        bot_is_circle = cy - s_m > 0
        if min(L, cy + s_m) <= max(0.0, cy - s_m):
            continue  # 이 구간은 겹치지 않음
        ua, ub = a - cx, b - cx
        integral_s = S(ub) - S(ua)
        top = integral_s + cy * (b - a) if top_is_circle else L * (b - a)
        bot = -integral_s + cy * (b - a) if bot_is_circle else 0.0
        area += top - bot
    return area


def circle_circle_area(x1: float, y1: float, r1: float, x2: float, y2: float, r2: float) -> float:
    """두 원이 겹치는 넓이 [m²] (렌즈 넓이, 정확한 식)."""
    d = math.hypot(x2 - x1, y2 - y1)
    if r1 <= 0 or r2 <= 0 or d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return math.pi * min(r1, r2) ** 2
    a1 = r1 * r1 * math.acos((d * d + r1 * r1 - r2 * r2) / (2 * d * r1))
    a2 = r2 * r2 * math.acos((d * d + r2 * r2 - r1 * r1) / (2 * d * r2))
    k = 0.5 * math.sqrt((-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2))
    return a1 + a2 - k


def protected_area_m2(fp: Footprint, x: float, y: float, r: float) -> float:
    """반경 r 원(중심 = 수뢰부)과 지붕 평면이 겹치는 넓이 [m²]."""
    if fp.kind == "circle":
        cx, cy = fp.center
        return circle_circle_area(x, y, r, cx, cy, fp.radius)
    if fp.kind == "poly":
        # 직접 그린 모양: 원을 1,024각형으로 근사해 다각형과 겹친 넓이 (상대 오차 약 0.0006%)
        return fp.polygon.intersection(Point(x, y).buffer(r, quad_segs=256)).area
    # 겹치지 않는 직사각형마다 원과 겹친 넓이를 구해 더한다
    return sum(circle_rect_area(x - x0, y - y0, r, x1 - x0, y1 - y0) for x0, y0, x1, y1 in fp.rects)


RECT_CORNER_NAMES = ["왼쪽 위", "오른쪽 위", "오른쪽 아래", "왼쪽 아래"]


def analyze_footprint(fp: Footprint, H: float, grade: str, h: float, x: float, y: float) -> dict:
    """보호범위 계산 결과. x, y는 지붕 평면도 좌표 [m]이며 지붕 안(경계 포함)이어야 한다."""
    _positive(H=H, h=h)
    if not fp.contains(x, y):
        raise ValueError(f"수뢰부 위치 ({x}, {y})가 지붕 밖입니다.")
    R = sphere_radius_m(grade)
    r = protection_radius_m(R, h)
    roof = fp.area()
    prot = min(roof, protected_area_m2(fp, x, y, r))
    corners = []
    for k, (cx, cy) in enumerate(fp.vertices()):
        dist = math.hypot(cx - x, cy - y)
        name = RECT_CORNER_NAMES[k] if fp.kind == "rect" else f"꼭짓점 ({cx:g}, {cy:g})"
        corners.append({"name": name, "x": cx, "y": cy, "distance_m": dist, "protected": dist <= r})
    return {
        "inputs": {"W_m": fp.width, "L_m": fp.depth, "H_m": H, "grade": grade, "h_m": h, "rod_x_m": x, "rod_y_m": y},
        "footprint": fp.to_dict(),
        "R_m": R,
        "r_m": r,
        "rod_reaches_sphere": h >= R,
        "tip_height_m": H + h,
        "roof_area_m2": roof,
        "protected_area_m2": prot,
        "protected_ratio": prot / roof,
        "protected_percent": prot / roof * 100,
        "corners": corners,
        "profile": boundary_profile(R, h),
        # 수뢰부를 지나는 수직 단면에서 건물이 있는 구간 (x: 가로 방향 단면, y: 세로 방향 단면)
        "sections": {"x": fp.section("x", y), "y": fp.section("y", x)},
    }


def analyze(W: float, L: float, H: float, grade: str, h: float, x: float, y: float) -> dict:
    """직사각형 지붕(가로 W × 세로 L)의 보호범위. analyze_footprint의 직사각형 전용 형태."""
    _positive(W=W, L=L)
    if not (0 <= x <= W and 0 <= y <= L):
        raise ValueError(f"수뢰부 위치 ({x}, {y})가 지붕(가로 {W} m × 세로 {L} m) 밖입니다.")
    return analyze_footprint(make_footprint("rect", width=W, depth=L), H, grade, h, x, y)


def _positive(**kw: float) -> None:
    for k, v in kw.items():
        if not (v > 0) or math.isnan(v) or math.isinf(v):
            raise ValueError(f"{k}는 0보다 큰 유한한 수여야 합니다. (입력값: {v})")
