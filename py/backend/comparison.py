"""9단계 조건별 비교. 새 계산식은 없고 calculations.py, protection.py의 함수를 조건만 바꿔 반복 호출한다.

비교 항목 (학생 결정 2026-12-02)
- 분석 기간 t: 1~100년 전체(선 그래프)와 대표값 1·5·10·20·30·50·100년(표). 사용자가 고른 t도 표에 포함
- 보호등급 I~IV: 수뢰부 위치·높이는 사용자가 고른 값 그대로
- 수뢰부 위치: 모양별 기준점(rod_positions) + 사용자가 고른 위치
  직사각형: 가운데(W/2, L/2), 가로변 중앙(W/2, 0), 세로변 중앙(0, L/2), 모서리(0, 0)
           (지붕이 직사각형이라 어느 쪽을 골라도 결과가 같으므로 원점 쪽을 쓴다)
  ㄱ자    : 꺾인 부분 중앙(W−a/2, b/2), 가로 팔 중앙((W−a)/2, b/2), 세로 팔 중앙(W−a/2, (b+D)/2), 가로 팔 끝 모서리(0, 0)
  ㄷ자    : 왼쪽 벽 중앙(c/2, D/2), 위 날개 중앙((c+W)/2, a/2), 아래 날개 중앙((c+W)/2, D−b/2), 위 날개 끝 모서리(W, 0)
  원형    : 가운데(R, R), 반지름 중간(R, R/2), 가장자리(R, 0)
  직접 그린 모양: 지붕 안의 중심점(무게중심, 지붕 밖·가장자리 근처면 가장자리에서 가장 먼 점), 가장 긴 변의 중앙,
                 가장 뾰족한 꼭짓점 (geometry.poly_reference_points)
  (ㄷ자는 전체 가운데가 빈 곳이라 쓰지 않는다)
- 사용자가 평면도에서 직접 찍은 비교 지점 최대 3개를 더할 수 있다 (2026-12-04)
"""
from __future__ import annotations

import calculations as calc
import protection as prot
from geometry import Footprint, make_footprint, poly_reference_points

PERIOD_TABLE_YEARS = [1, 5, 10, 20, 30, 50, 100]
GRADES = ["I", "II", "III", "IV"]


def by_period(D: float, fp: Footprint, H: float, t_selected: int, t_max: int = 100) -> dict:
    """t = 1…t_max 년의 λ, P. A_D는 t와 무관하므로 한 번만 계산한다."""
    A_D, method = calc.equivalent_area_for(fp, H)
    rows = []
    for t in range(1, t_max + 1):
        lam = calc.expected_strikes(D, A_D, t)
        p = calc.probability_at_least_one(lam)
        rows.append({"t_years": t, "lambda": lam, "probability_percent": p * 100})
    table_years = sorted(set(PERIOD_TABLE_YEARS) | {t_selected})
    return {
        "A_D_m2": A_D,
        "A_D_method": method,
        "series": rows,
        "table": [rows[t - 1] for t in table_years if 1 <= t <= t_max],
        "t_selected": t_selected,
    }


def _summary(res: dict) -> dict:
    return {
        "R_m": res["R_m"],
        "r_m": res["r_m"],
        "protected_area_m2": res["protected_area_m2"],
        "protected_percent": res["protected_percent"],
        "corners_protected": sum(c["protected"] for c in res["corners"]),
        "corners_total": len(res["corners"]),
    }


def by_grade(fp: Footprint, H: float, h: float, x: float, y: float) -> list[dict]:
    return [{"grade": g, **_summary(prot.analyze_footprint(fp, H, g, h, x, y))} for g in GRADES]


def rod_positions(fp: Footprint, x: float, y: float, extra=None) -> list[dict]:
    """모양별 기준점 + 선택한 위치 + 사용자가 직접 찍은 비교 지점(최대 3개, 2026-12-04)."""
    W, D, p = fp.width, fp.depth, fp.params
    if fp.kind == "rect":
        pts = [("center", "가운데", W / 2, D / 2), ("edge_w", "가로변 중앙", W / 2, 0.0),
               ("edge_l", "세로변 중앙", 0.0, D / 2), ("corner", "모서리", 0.0, 0.0)]
    elif fp.kind == "L":
        a, b = p["a"], p["b"]
        pts = [("bend", "꺾인 부분 중앙", W - a / 2, b / 2), ("arm_w", "가로 팔 중앙", (W - a) / 2, b / 2),
               ("arm_l", "세로 팔 중앙", W - a / 2, (b + D) / 2), ("corner", "가로 팔 끝 모서리", 0.0, 0.0)]
    elif fp.kind == "U":
        a, b, c = p["a"], p["b"], p["c"]
        pts = [("wall", "왼쪽 벽 중앙", c / 2, D / 2), ("top", "위 날개 중앙", (c + W) / 2, a / 2),
               ("bottom", "아래 날개 중앙", (c + W) / 2, D - b / 2), ("corner", "위 날개 끝 모서리", W, 0.0)]
    elif fp.kind == "poly":
        pts = poly_reference_points(fp)
    else:
        R = fp.radius
        pts = [("center", "가운데", R, R), ("half", "반지름 중간", R, R / 2), ("edge", "가장자리", R, 0.0)]
    out = [{"key": k, "label": lab, "x": px, "y": py} for k, lab, px, py in pts]
    out.append({"key": "selected", "label": "선택한 위치", "x": x, "y": y})
    for k, (ex, ey) in enumerate(extra or []):
        out.append({"key": f"extra{k + 1}", "label": f"추가 지점 {k + 1}", "x": ex, "y": ey})
    return out


def by_position(fp: Footprint, H: float, grade: str, h: float, x: float, y: float, extra=None) -> list[dict]:
    if extra and len(extra) > 3:
        raise ValueError("비교 지점은 최대 3개까지 추가할 수 있습니다.")
    return [{**q, **_summary(prot.analyze_footprint(fp, H, grade, h, q["x"], q["y"]))} for q in rod_positions(fp, x, y, extra)]
