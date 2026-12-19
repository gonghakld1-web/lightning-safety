"""10단계 최종 검증 (학생 결정 2026-12-02: 손계산 대조, CSV 대조, 경계값, 여러 화면 크기 + 예시 건물).

원칙
- "기대값"은 앱 코드를 거치지 않고 따로 계산한다: 손계산 식을 숫자로 직접 쓰거나, 원본 CSV를 csv 모듈로 직접 읽는다.
- "앱 값"은 앱이 실제로 쓰는 함수(계산·데이터 처리·입력 검사)에서 받는다.
- 화면 크기 검증은 서버에서 자동으로 할 수 없어 화면의 체크리스트로 사람이 확인한다(여기에는 없음).
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict

from pydantic import ValidationError

import calculations as calc
import comparison as cmp
import data_processing as dp
import protection as prot
from geometry import make_footprint

# 10단계 예시 건물 (학생 실측 2026-12-04): 미림여고 여고 교사(A동), ㄱ자형, 관악구
EXAMPLE = {
    "name": "미림여고 여고 교사 (A동)",
    "gu": "관악구",
    "month": 8,  # 관악구에서 낙뢰 밀도가 가장 높은 달 (10년간 211회)
    "years": 10,  # 데이터 기간과 같은 10년
    "shape": {"kind": "L", "width": 62.4, "depth": 91.1, "a": 10.9, "b": 10.8},
    "height": 14.8,
}


def _check(group, name, detail, expected, actual, unit="", tol=1e-8, rel=True):
    # 기본 허용 오차: 상대 1e-8 (부동소수점 반올림 수준). 근사 계산(buffer)은 항목별로 1e-4
    if isinstance(expected, bool) or isinstance(expected, str):
        ok = expected == actual
    else:
        diff = abs(actual - expected)
        ok = diff <= (tol * max(1.0, abs(expected)) if rel else tol)
    return {"group": group, "name": name, "detail": detail, "expected": expected, "actual": actual, "unit": unit, "pass": bool(ok)}


def _accepts(model, **data) -> bool:
    try:
        model(**data)
        return True
    except ValidationError:
        return False


def _raises(fn, *a, **k) -> bool:
    try:
        fn(*a, **k)
        return False
    except ValueError:
        return True


def hand_checks() -> list[dict]:
    G = "손계산 대조"
    out = []
    D = 112 / (39.5 * 10)  # 강남구 8월: 10년간 112회, 면적 39.5 km²
    out.append(_check(G, "평균 낙뢰 밀도 D (강남구 8월)", "D = 112 ÷ (39.5 × 10)", D,
                      dp.mean_density(dp.load_district_data(), "강남구", 8)["density_per_km2_month"], "회/km²/월"))
    A = 30 * 20 + 6 * 15 * (30 + 20) + 9 * math.pi * 15**2
    out.append(_check(G, "A_D 직사각형 30×20, H 15", "A_D = 600 + 6×15×50 + 9π×225", A,
                      calc.equivalent_area_m2(L=20, W=30, H=15), "m²"))
    lam = D * A / 1e6 * 10
    out.append(_check(G, "확률 P (강남구 8월, 10년, 30×20×15)", "P = 1 − e^(−D × A_D/10⁶ × 10)", (1 - math.exp(-lam)) * 100,
                      calc.analyze(D, 20, 30, 15, 10)["probability_percent"], "%"))
    out.append(_check(G, "A_D 원형 R 15, H 17", "A_D = π × (15 + 3×17)²", math.pi * 66**2,
                      calc.equivalent_area_for(make_footprint("circle", radius=15), 17)[0], "m²"))
    r = 3.0
    out.append(_check(G, "A_D ㄱ자 40×40 (a 15, b 15), H 1", "넓이 975 + 둘레 160×3 + (5π/4 − 1)×3²",
                      975 + 160 * r + (5 * math.pi / 4 - 1) * r * r,
                      calc.equivalent_area_for(make_footprint("L", width=40, depth=40, a=15, b=15), 1)[0], "m²", tol=1e-4))
    out.append(_check(G, "A_D ㄷ자 40×30 (a 10, b 10, c 12), H 1", "넓이 920 + 둘레 196×3 + (6π/4 − 2)×3²",
                      920 + 196 * r + (6 * math.pi / 4 - 2) * r * r,
                      calc.equivalent_area_for(make_footprint("U", width=40, depth=30, a=10, b=10, c=12), 1)[0], "m²", tol=1e-4))
    out.append(_check(G, "A_D 직사각형: 기존 공식 = buffer 방법", "같은 원리(3H만큼 넓힌 넓이)인지 확인, 0.01% 이내",
                      A, calc.equivalent_area_polygon_m2([(0, 0), (30, 0), (30, 20), (0, 20)], 15), "m²", tol=1e-4))
    out.append(_check(G, "보호 반경 r (III등급 R 45, h 5)", "r = √(5 × (2×45 − 5)) = √425", math.sqrt(425),
                      prot.protection_radius_m(45, 5), "m"))
    out.append(_check(G, "보호 반경 r (h ≥ R: I등급 R 20, h 30)", "구가 수뢰부 옆면에 닿으므로 r = R", 20.0,
                      prot.protection_radius_m(20, 30), "m"))
    rr = math.sqrt(89)
    rect = make_footprint("rect", width=30, depth=20)
    out.append(_check(G, "보호 면적: 지붕 가운데, r = √89", "원 전체 = π × 89", math.pi * 89,
                      prot.protected_area_m2(rect, 15, 10, rr), "m²"))
    out.append(_check(G, "보호 면적: 지붕 모서리, r = √89", "1/4원 = π × 89 ÷ 4", math.pi * 89 / 4,
                      prot.protected_area_m2(rect, 0, 0, rr), "m²"))
    lens = 2 * 225 * math.acos(0.5) - 0.5 * 15 * math.sqrt(675)
    out.append(_check(G, "보호 면적: 원형 지붕(R 15) 가장자리, r = 15", "두 원의 겹친 넓이 = 2R²·(π/3) − (√3/2)R²", lens,
                      prot.protected_area_m2(make_footprint("circle", radius=15), 15, 0, 15), "m²"))
    out.append(_check(G, "기간 비교의 100년 값 = 단일 분석 100년", "같은 함수를 조건만 바꿔 쓰는지 확인",
                      calc.analyze(D, 20, 30, 15, 100)["probability_percent"],
                      cmp.by_period(D, rect, 15, 10)["series"][99]["probability_percent"], "%"))
    # 모양 편집기(직접 그린 모양)가 같은 모양의 기존 계산과 같은 값을 내는지
    sq = make_footprint("poly", edges=_lines([(0, 0), (30, 0), (30, 20), (0, 20)]))
    out.append(_check(G, "직접 그린 직사각형 30×20의 A_D (H 15)", "직사각형 공식과 대조, 0.01% 이내", A,
                      calc.equivalent_area_for(sq, 15)[0], "m²", tol=1e-4))
    lp = make_footprint("poly", edges=_lines([(0, 0), (40, 0), (40, 40), (25, 40), (25, 15), (0, 15)]))
    lk = make_footprint("L", width=40, depth=40, a=15, b=15)
    out.append(_check(G, "직접 그린 ㄱ자의 보호 면적 (모서리 (40, 0), r 30)", "ㄱ자형(직사각형 분해 정확식)과 대조",
                      prot.protected_area_m2(lk, 40, 0, 30), prot.protected_area_m2(lp, 40, 0, 30), "m²", tol=1e-5))
    return out


def _lines(pts):
    return [[list(pts[i]), list(pts[(i + 1) % len(pts)])] for i in range(len(pts))]


def csv_checks() -> list[dict]:
    G = "CSV 대조"
    out = []
    # 원본 CSV를 pandas 없이 csv 모듈로 직접 읽는다
    with open(dp.DISTRICT_CSV, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    raw_total = sum(int(r[dp.COL_COUNT]) for r in rows)
    raw_year = defaultdict(int)
    raw_ym = defaultdict(int)
    for r in rows:
        raw_year[int(r[dp.COL_YEAR])] += int(r[dp.COL_COUNT])
        raw_ym[(int(r[dp.COL_YEAR]), int(r[dp.COL_MONTH]))] += int(r[dp.COL_COUNT])
    raw_gwanak_aug = sum(int(r[dp.COL_COUNT]) for r in rows if r[dp.COL_GU] == "관악구" and r[dp.COL_MONTH] == "8")
    raw_gwanak_area = next(float(r[dp.COL_AREA]) for r in rows if r[dp.COL_GU] == "관악구" and r[dp.COL_AREA])
    with open(dp.SEOUL_CSV, encoding="utf-8-sig", newline="") as f:
        seoul = [(int(r[0]), int(r[1]), int(r[2])) for r in list(csv.reader(f))[1:] if r and r[0]]

    df = dp.load_district_data()
    out.append(_check(G, "행 수", "자치구 25 × 10년 × 12개월", 3000, len(df), "행"))
    out.append(_check(G, "10년 전체 낙뢰 횟수", "원본 CSV 합계 vs 앱 집계", raw_total, int(df["count"].sum()), "회"))
    app_year = {d["year"]: d["count"] for d in dp.yearly_counts(df)}
    out.append(_check(G, "연도별 횟수 10개 연도", "원본과 다른 연도 수", 0,
                      sum(app_year[y] != c for y, c in raw_year.items()), "개", rel=False))
    out.append(_check(G, "자치구 합계 = 서울시 월별 CSV (120개월)", "두 CSV가 다른 달 수", 0,
                      sum(raw_ym[(y, m)] != c for y, m, c in seoul) + abs(len(seoul) - 120), "개", rel=False))
    out.append(_check(G, "관악구 8월 10년 합계", "원본 CSV 합계 vs 앱", raw_gwanak_aug,
                      dp.mean_density(df, "관악구", 8)["total_count_10y"], "회"))
    out.append(_check(G, "관악구 면적 (2016년 행)", "원본 CSV vs 앱", raw_gwanak_area,
                      dp.mean_density(df, "관악구", 8)["area_km2"], "km²"))
    return out


def boundary_checks() -> list[dict]:
    from service import AnalyzeRequest, ProtectionRequest, ShapeIn  # 앱의 실제 입력 검사

    G = "경계값"
    out = []
    a = dict(gu="관악구", month=8, height_m=10, width_m=10, depth_m=10)
    out.append(_check(G, "분석 기간 1년·100년 허용", "t = 1, 100", True,
                      _accepts(AnalyzeRequest, years=1, **a) and _accepts(AnalyzeRequest, years=100, **a)))
    out.append(_check(G, "분석 기간 0년·101년 거부", "t = 0, 101", True,
                      not _accepts(AnalyzeRequest, years=0, **a) and not _accepts(AnalyzeRequest, years=101, **a)))
    out.append(_check(G, "건물 크기 1,000 m 허용, 1,000.01 m 거부", "가로", True,
                      _accepts(AnalyzeRequest, years=10, **{**a, "width_m": 1000})
                      and not _accepts(AnalyzeRequest, years=10, **{**a, "width_m": 1000.01})))
    p = dict(height_m=10, grade="III", rod_x_m=1, rod_y_m=1, shape=dict(kind="rect", width_m=10, depth_m=10))
    out.append(_check(G, "수뢰부 높이 0.1 m·60 m 허용", "h = 0.1, 60", True,
                      _accepts(ProtectionRequest, rod_height_m=0.1, **p) and _accepts(ProtectionRequest, rod_height_m=60, **p)))
    out.append(_check(G, "수뢰부 높이 0.05 m·61 m 거부", "h = 0.05, 61", True,
                      not _accepts(ProtectionRequest, rod_height_m=0.05, **p) and not _accepts(ProtectionRequest, rod_height_m=61, **p)))
    out.append(_check(G, "보호등급 V 거부", "등급은 I~IV만", True, not _accepts(ProtectionRequest, rod_height_m=5, **{**p, "grade": "V"})))
    rect = make_footprint("rect", width=30, depth=20)
    out.append(_check(G, "수뢰부: 지붕 모서리 (0, 0)·(30, 20) 허용", "외곽선 포함", True,
                      not _raises(prot.analyze_footprint, rect, 15, "III", 5, 0, 0)
                      and not _raises(prot.analyze_footprint, rect, 15, "III", 5, 30, 20)))
    out.append(_check(G, "수뢰부: 지붕 밖 (30.01, 10) 거부", "", True, _raises(prot.analyze_footprint, rect, 15, "III", 5, 30.01, 10)))
    L = make_footprint("L", width=40, depth=40, a=15, b=15)
    out.append(_check(G, "ㄱ자: 빈 곳 (10, 30) 거부, 안쪽 경계선 (25, 30) 허용", "", True,
                      _raises(prot.analyze_footprint, L, 15, "III", 5, 10, 30)
                      and not _raises(prot.analyze_footprint, L, 15, "III", 5, 25, 30)))
    out.append(_check(G, "ㄱ자: a = 전체 가로 거부, ㄷ자: a + b = 전체 세로 거부", "모양이 성립하지 않음", True,
                      _raises(make_footprint, "L", width=40, depth=40, a=40, b=10)
                      and _raises(make_footprint, "U", width=40, depth=30, a=15, b=15, c=10)))
    out.append(_check(G, "ShapeIn: 반지름 0 거부", "", True, not _accepts(ShapeIn, kind="circle", radius_m=0)))
    out.append(_check(G, "직접 그린 모양: 변끼리 교차하면 거부", "나비 모양", True,
                      _raises(make_footprint, "poly", edges=_lines([(0, 0), (10, 10), (10, 0), (0, 10)]))))
    out.append(_check(G, "비교 지점 4개 이상 거부", "최대 3개", True,
                      _raises(cmp.by_position, rect, 15, "III", 5, 15, 10, [(1, 1)] * 4)))
    zero = dp.mean_density(dp.load_district_data(), "관악구", 3)  # 관악구 3월: 10년간 0회
    out.append(_check(G, "낙뢰 0회인 달 (관악구 3월) → 확률 0%", "오류 없이 0", 0.0,
                      calc.analyze(zero["density_per_km2_month"], 20, 30, 15, 10)["probability_percent"], "%", rel=False))
    tiny = 1e-12
    out.append(_check(G, "아주 작은 λ에서 P ≈ λ", "λ = 10⁻¹² (expm1로 정밀도 유지)", tiny, calc.probability_at_least_one(tiny), "", tol=1e-9))
    return out


def example_building() -> dict:
    """미림여고 A동: 실측 ㄱ자형으로 계산하고, 직사각형으로 단순화했을 때와 비교한다."""
    e = EXAMPLE
    df = dp.load_district_data()
    s = e["shape"]
    fp = make_footprint("L", width=s["width"], depth=s["depth"], a=s["a"], b=s["b"])
    dens = dp.mean_density(df, e["gu"], e["month"])
    main_res = calc.analyze_footprint(dens["density_per_km2_month"], fp, e["height"], e["years"])
    box = make_footprint("rect", width=s["width"], depth=s["depth"])
    box_res = calc.analyze_footprint(dens["density_per_km2_month"], box, e["height"], e["years"])
    months = []
    for m in range(1, 13):
        d = dp.mean_density(df, e["gu"], m)
        r = calc.analyze_footprint(d["density_per_km2_month"], fp, e["height"], e["years"])
        months.append({"month": m, "total_count_10y": d["total_count_10y"], "D": d["density_per_km2_month"],
                       "probability_percent": r["probability_percent"]})
    # 수뢰부 위치 비교 (예시 조건: III등급, 수뢰부 높이 5 m, 선택 위치 = 꺾인 부분 중앙)
    bend = (s["width"] - s["a"] / 2, s["b"] / 2)
    positions = cmp.by_position(fp, e["height"], "III", 5, *bend)
    return {
        "info": e,
        "footprint": fp.to_dict(),
        "density": dens,
        "result": main_res,
        "as_rectangle": {"A_D_m2": box_res["A_D_m2"], "probability_percent": box_res["probability_percent"]},
        "by_month": months,
        "positions": {"grade": "III", "rod_height_m": 5, "rows": positions},
    }


def run_all() -> dict:
    checks = hand_checks() + csv_checks() + boundary_checks()
    return {
        "checks": checks,
        "passed": sum(c["pass"] for c in checks),
        "total": len(checks),
        "example": example_building(),
    }
