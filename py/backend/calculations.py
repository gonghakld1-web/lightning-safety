"""낙뢰 발생 확률 계산 (순수 함수). 화면·데이터 로드 코드와 분리되어 있다.

변수와 단위
- D   : 평균 낙뢰 밀도 [회/km²/월]
- L   : 건물 세로 길이 [m]
- W   : 건물 가로 길이 [m]
- H   : 건물 높이 [m]
- A_D : 등가 수집 면적 [m²]
- t   : 분석 기간 [년]  (선택한 월을 t년 동안 반복)
- λ   : t년 동안의 평균 낙뢰 발생 횟수 [회]
- P   : 한 번 이상 낙뢰가 발생할 확률 (0~1)

건물 모양별 A_D (2026-12-03 학생 제안, 사용자 승인)
- 공통 원리: 건물 평면을 바깥쪽으로 3H만큼 넓힌 영역의 넓이
- 직사각형: A_D = L×W + 6H(L+W) + 9πH²  (위 원리의 정확한 식, 기존 그대로)
- 원형    : A_D = π(R + 3H)²             (정확한 식)
- ㄱ자·ㄷ자·직접 그린 모양: A_D = Polygon(외곽선 점).buffer(3H, quad_segs=64).area
             IEC 표준에 직접 수록된 공식이 아니라, 수집 면적의 기하학적 원리를 좌표로 구현한 계산법이다.
             둥근 모서리를 잘게 나눈 다각형으로 근사하므로 오차는 약 0.01% 수준이다.
"""
from __future__ import annotations

import math

from shapely.geometry import Polygon

from geometry import Footprint

M2_PER_KM2 = 1_000_000


def equivalent_area_m2(L: float, W: float, H: float) -> float:
    """A_D = L×W + 6H(L+W) + 9πH²  [m²]"""
    _positive(L=L, W=W, H=H)
    return L * W + 6 * H * (L + W) + 9 * math.pi * H**2


def equivalent_area_circle_m2(R: float, H: float) -> float:
    """원형 건물: A_D = π(R + 3H)²  [m²]"""
    _positive(R=R, H=H)
    return math.pi * (R + 3 * H) ** 2


def equivalent_area_polygon_m2(points: list[tuple[float, float]], H: float) -> float:
    """다각형 건물(ㄱ자·ㄷ자): 평면을 3H만큼 넓힌 넓이. shapely buffer, quad_segs=64."""
    _positive(H=H)
    return Polygon(points).buffer(3 * H, quad_segs=64).area


def equivalent_area_for(fp: Footprint, H: float) -> tuple[float, str]:
    """모양에 맞는 A_D [m²]와 사용한 방법 이름("rect" | "circle" | "buffer")."""
    if fp.kind == "rect":
        return equivalent_area_m2(L=fp.depth, W=fp.width, H=H), "rect"
    if fp.kind == "circle":
        return equivalent_area_circle_m2(fp.radius, H), "circle"
    return equivalent_area_polygon_m2(fp.outline(), H), "buffer"  # ㄱ자·ㄷ자·직접 그린 모양


def expected_strikes(D: float, A_D_m2: float, t: float) -> float:
    """λ = D × (A_D / 1,000,000) × t.  m² → km² 변환을 여기서 한 번만 적용한다."""
    if D < 0:
        raise ValueError("D는 0 이상이어야 합니다.")
    _positive(A_D_m2=A_D_m2, t=t)
    return D * (A_D_m2 / M2_PER_KM2) * t


def probability_at_least_one(lam: float) -> float:
    """P(X≥1) = 1 − e^(−λ).  λ가 아주 작을 때의 수치 손실을 막기 위해 expm1을 쓴다."""
    if lam < 0:
        raise ValueError("λ는 0 이상이어야 합니다.")
    return -math.expm1(-lam)


def analyze(D: float, L: float, W: float, H: float, t: float) -> dict:
    """중간 계산값과 최종 확률을 모두 반환한다."""
    A_D = equivalent_area_m2(L, W, H)
    lam = expected_strikes(D, A_D, t)
    p = probability_at_least_one(lam)
    return {
        "inputs": {"D_per_km2_month": D, "L_m": L, "W_m": W, "H_m": H, "t_years": t},
        "A_D_m2": A_D,
        "A_D_km2": A_D / M2_PER_KM2,
        "lambda": lam,
        "probability": p,
        "probability_percent": p * 100,
    }


def analyze_footprint(D: float, fp: Footprint, H: float, t: float) -> dict:
    """모양이 있는 건물의 중간 계산값과 최종 확률. 직사각형이면 analyze()와 같은 값."""
    A_D, method = equivalent_area_for(fp, H)
    lam = expected_strikes(D, A_D, t)
    p = probability_at_least_one(lam)
    inputs = {"D_per_km2_month": D, "H_m": H, "t_years": t, "L_m": fp.depth, "W_m": fp.width}
    return {
        "inputs": inputs,
        "A_D_method": method,
        "A_D_m2": A_D,
        "A_D_km2": A_D / M2_PER_KM2,
        "lambda": lam,
        "probability": p,
        "probability_percent": p * 100,
    }


def _positive(**kw: float) -> None:
    for k, v in kw.items():
        if not (v > 0) or math.isnan(v) or math.isinf(v):
            raise ValueError(f"{k}는 0보다 큰 유한한 수여야 합니다. (입력값: {v})")
