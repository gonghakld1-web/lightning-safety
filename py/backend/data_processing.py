"""CSV 로드·검증·집계. 계산식(확률)은 calculations.py에 있다.

단위 규칙
- 낙뢰 발생 횟수: 회 (자치구·월별 정수)
- 자치구 면적: km² (CSV에는 2016년 행에만 있으며 전 기간에 동일하게 적용 — 사용자 확인 사항)
- 밀도 D: 회/km²/월
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DISTRICT_CSV = DATA_DIR / "lightning_by_district_2016-2025.csv"
SEOUL_CSV = DATA_DIR / "lightning_seoul_monthly_2016-2025.csv"

# CSV 원본 열 이름 (위치가 아니라 이름으로 접근한다)
COL_YEAR, COL_MONTH, COL_GU = "연도", "월", "자치구"
COL_COUNT = "낙뢰 발생 횟수(회)"
COL_AREA = "자치구 면적(km², 2016년 계산용)"

EXPECTED_YEARS = list(range(2016, 2026))  # 10년
N_YEARS = len(EXPECTED_YEARS)


class DataFormatError(ValueError):
    """CSV 형식이 예상과 다를 때 발생. 임의 데이터로 대체하지 않는다."""


def load_district_data(path: Path = DISTRICT_CSV) -> pd.DataFrame:
    """자치구별 월별 낙뢰 데이터를 읽고 검증한 뒤
    열 [year, month, gu, count, area_km2]를 가진 DataFrame을 반환한다."""
    if not Path(path).exists():
        raise DataFormatError(f"CSV 파일이 없습니다: {path}")
    raw = pd.read_csv(path, encoding="utf-8-sig")
    need = [COL_YEAR, COL_MONTH, COL_GU, COL_COUNT, COL_AREA]
    missing = [c for c in need if c not in raw.columns]
    if missing:
        raise DataFormatError(f"필요한 열이 없습니다: {missing}. 실제 열: {list(raw.columns)}")

    df = raw[need].copy()
    df.columns = ["year", "month", "gu", "count", "area_km2"]

    # 면적은 2016년 행에만 있다 → 자치구별 면적표를 만들어 전 기간에 적용
    area = (
        df.dropna(subset=["area_km2"]).drop_duplicates("gu").set_index("gu")["area_km2"]
    )
    if df.dropna(subset=["area_km2"]).groupby("gu")["area_km2"].nunique().gt(1).any():
        raise DataFormatError("같은 자치구에 서로 다른 면적 값이 있습니다.")
    df["area_km2"] = df["gu"].map(area)

    _validate(df)
    return df


def _validate(df: pd.DataFrame) -> None:
    if df[["year", "month", "gu", "count", "area_km2"]].isna().any().any():
        raise DataFormatError("결측치가 있습니다.")
    if df.duplicated(["year", "month", "gu"]).any():
        raise DataFormatError("(연도, 월, 자치구) 중복이 있습니다.")
    if (df["count"] < 0).any():
        raise DataFormatError("낙뢰 발생 횟수에 음수가 있습니다.")
    if (df["area_km2"] <= 0).any():
        raise DataFormatError("자치구 면적이 0 이하입니다.")
    if sorted(df["year"].unique()) != EXPECTED_YEARS:
        raise DataFormatError(f"연도 범위가 {EXPECTED_YEARS[0]}~{EXPECTED_YEARS[-1]}이 아닙니다.")
    if sorted(df["month"].unique()) != list(range(1, 13)):
        raise DataFormatError("월 값이 1~12가 아닙니다.")
    n_gu = df["gu"].nunique()
    if len(df) != N_YEARS * 12 * n_gu:
        raise DataFormatError("자치구·연도·월 조합이 완전하지 않습니다.")


def load_seoul_monthly(path: Path = SEOUL_CSV) -> pd.DataFrame:
    """서울시 전체 월별 CSV. 열 [year, month, count]. 자치구 합계 검증용."""
    raw = pd.read_csv(path, encoding="utf-8-sig")
    df = raw.iloc[:, :3].copy()
    df.columns = ["year", "month", "count"]
    return df


def districts(df: pd.DataFrame) -> list[dict]:
    """자치구 목록과 면적(km²)."""
    t = df.drop_duplicates("gu")[["gu", "area_km2"]].sort_values("gu")
    return [{"gu": r.gu, "area_km2": float(r.area_km2)} for r in t.itertuples()]


def mean_density(df: pd.DataFrame, gu: str, month: int) -> dict:
    """D = 해당 자치구·월의 10년간 낙뢰 발생 횟수 ÷ (자치구 면적 × 10)  [회/km²/월].
    반올림된 CSV의 '면적당' 열은 쓰지 않고 횟수와 면적에서 직접 계산한다."""
    if month not in range(1, 13):
        raise ValueError("월은 1~12여야 합니다.")
    sub = df[(df["gu"] == gu) & (df["month"] == month)]
    if sub.empty:
        raise ValueError(f"자치구를 찾을 수 없습니다: {gu}")
    total = int(sub["count"].sum())
    area = float(sub["area_km2"].iloc[0])
    n_years = int(sub["year"].nunique())
    return {
        "gu": gu,
        "month": month,
        "total_count_10y": total,
        "n_years": n_years,
        "area_km2": area,
        "density_per_km2_month": total / (area * n_years),
    }


def yearly_counts(df: pd.DataFrame) -> list[dict]:
    """연도별 서울시 낙뢰 발생 횟수(회)."""
    s = df.groupby("year")["count"].sum()
    return [{"year": int(y), "count": int(c)} for y, c in s.items()]


def monthly_mean_density_seoul(df: pd.DataFrame) -> list[dict]:
    """월별 평균 낙뢰 밀도 [회/km²/월] = 월별 10년 합계 ÷ (서울 전체 면적 × 10)."""
    total_area = float(df.drop_duplicates("gu")["area_km2"].sum())
    s = df.groupby("month")["count"].sum()
    return [
        {"month": int(m), "total_count_10y": int(c), "density_per_km2_month": c / (total_area * N_YEARS)}
        for m, c in s.items()
    ]


def district_totals(df: pd.DataFrame) -> list[dict]:
    """자치구별 10년 누적 낙뢰 발생 횟수(회)."""
    s = df.groupby("gu")["count"].sum().sort_values(ascending=False)
    return [{"gu": g, "count": int(c)} for g, c in s.items()]


def heatmap_matrix(df: pd.DataFrame) -> dict:
    """자치구×월 평균 밀도 [회/km²/월] 히트맵용 행렬."""
    area = df.drop_duplicates("gu").set_index("gu")["area_km2"]
    tot = df.pivot_table(index="gu", columns="month", values="count", aggfunc="sum")
    dens = tot.div(area, axis=0) / N_YEARS
    return {
        "gu": list(dens.index),
        "months": list(range(1, 13)),
        "z": dens.round(6).values.tolist(),
    }
