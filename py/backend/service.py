"""요청 검사와 처리 (FastAPI 없이 호출 가능). 2026-12-19 앱(Pyodide) 지원을 위해 main.py에서 분리.

- PC: main.py(FastAPI)가 이 함수들을 그대로 부른다.
- 휴대폰·태블릿 앱: 브라우저 안 Python(Pyodide)에서 browser_engine.py가 이 함수들을 부른다.
계산은 여전히 calculations.py·protection.py 등 한 곳에만 있다.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

import calculations as calc
import comparison as cmp
import data_processing as dp
import protection as prot
from geometry import make_footprint


class ServiceError(Exception):
    """처리 중 오류. status는 HTTP 상태 코드와 같은 뜻(404 없음, 422 입력 오류, 500 데이터 오류)."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


@lru_cache(maxsize=1)
def get_data():
    """CSV는 서버가 처음 요청을 받을 때 한 번만 읽는다. 형식 오류면 예외가 그대로 전달된다."""
    return dp.load_district_data()


def _df():
    try:
        return get_data()
    except dp.DataFormatError as e:
        raise ServiceError(500, f"CSV 오류: {e}")


class ShapeIn(BaseModel):
    """건물 평면 모양 (geometry.py). 모양별로 필요한 값만 보낸다."""
    kind: Literal["rect", "L", "U", "circle", "poly"] = Field(description="직사각형·ㄱ자·ㄷ자·원형·직접 그린 모양")
    width_m: float | None = Field(default=None, gt=0, le=1000, description="전체 가로(m)")
    depth_m: float | None = Field(default=None, gt=0, le=1000, description="전체 세로(m)")
    radius_m: float | None = Field(default=None, gt=0, le=500, description="원형 반지름 R(m)")
    a_m: float | None = Field(default=None, gt=0, le=1000, description="ㄱ자: 세로 팔 두께 / ㄷ자: 위 벽 두께")
    b_m: float | None = Field(default=None, gt=0, le=1000, description="ㄱ자: 가로 팔 두께 / ㄷ자: 아래 벽 두께")
    c_m: float | None = Field(default=None, gt=0, le=1000, description="ㄷ자: 왼쪽 벽 폭")
    edges: list[list[list[float]]] | None = Field(default=None, description="직접 그린 모양: 변마다 점 목록 [[x, y], ...] (m)")


class AnalyzeRequest(BaseModel):
    gu: str = Field(description="서울시 자치구 이름")
    month: int = Field(ge=1, le=12, description="분석 월(1~12)")
    years: int = Field(ge=1, le=100, description="분석 기간 t(년), 선택한 월을 t년 반복")
    width_m: float | None = Field(default=None, gt=0, le=1000, description="직사각형 가로 W(m) (shape가 없을 때)")
    depth_m: float | None = Field(default=None, gt=0, le=1000, description="직사각형 세로 L(m) (shape가 없을 때)")
    height_m: float = Field(gt=0, le=1000, description="건물 높이 H(m)")
    shape: ShapeIn | None = Field(default=None, description="건물 모양. 없으면 width_m × depth_m 직사각형")


def footprint_of(width_m, depth_m, shape: ShapeIn | None):
    """요청의 모양을 Footprint로 바꾼다. 모양이 성립하지 않으면 422."""
    try:
        if shape is None:
            return make_footprint("rect", width=width_m, depth=depth_m)
        return make_footprint(
            shape.kind, shape.width_m, shape.depth_m, shape.radius_m, shape.a_m, shape.b_m, shape.c_m, shape.edges
        )
    except ValueError as e:
        raise ServiceError(422, str(e))


def health():
    return {"status": "ok"}


def districts():
    return {"districts": dp.districts(_df())}


def stats():
    df = _df()
    return {
        "info": {
            "rows": int(len(df)),
            "years": [int(df["year"].min()), int(df["year"].max())],
            "n_districts": int(df["gu"].nunique()),
            "total_count": int(df["count"].sum()),
            "seoul_area_km2": float(df.drop_duplicates("gu")["area_km2"].sum()),
            "source": "낙뢰 발생 횟수·자치구 면적: 제공된 CSV (면적은 2016년 값을 전 기간에 적용)",
        },
        "yearly_counts": dp.yearly_counts(df),
        "monthly_density": dp.monthly_mean_density_seoul(df),
        "district_totals": dp.district_totals(df),
        "heatmap": dp.heatmap_matrix(df),
    }


def analyze(req: AnalyzeRequest):
    df = _df()
    try:
        dens = dp.mean_density(df, req.gu, req.month)
    except ValueError as e:
        raise ServiceError(404, str(e))
    fp = footprint_of(req.width_m, req.depth_m, req.shape)
    result = calc.analyze_footprint(D=dens["density_per_km2_month"], fp=fp, H=req.height_m, t=req.years)
    return {"density": dens, "calculation": result, "footprint": fp.to_dict()}


class ProtectionRequest(BaseModel):
    width_m: float | None = Field(default=None, gt=0, le=1000, description="직사각형 가로 W(m) (shape가 없을 때)")
    depth_m: float | None = Field(default=None, gt=0, le=1000, description="직사각형 세로 L(m) (shape가 없을 때)")
    shape: ShapeIn | None = Field(default=None, description="건물 모양")
    height_m: float = Field(gt=0, le=1000, description="건물 높이 H(m)")
    grade: Literal["I", "II", "III", "IV"] = Field(description="보호등급")
    rod_height_m: float = Field(ge=0.1, le=60, description="지붕면 기준 수뢰부 높이 h(m), 0.1~60")
    rod_x_m: float = Field(ge=0, description="수뢰부 x(가로 방향, m), 0~W")
    rod_y_m: float = Field(ge=0, description="수뢰부 y(세로 방향, m), 0~L")


def protection(req: ProtectionRequest):
    """회전구체법을 단순화한 보호범위. 낙뢰 발생 확률과는 별개의 결과다."""
    fp = footprint_of(req.width_m, req.depth_m, req.shape)
    try:
        return prot.analyze_footprint(fp, req.height_m, req.grade, req.rod_height_m, req.rod_x_m, req.rod_y_m)
    except ValueError as e:
        raise ServiceError(422, str(e))


class CompareRequest(AnalyzeRequest):
    grade: Literal["I", "II", "III", "IV"] = Field(description="보호등급")
    rod_height_m: float = Field(ge=0.1, le=60, description="지붕면 기준 수뢰부 높이 h(m)")
    rod_x_m: float | None = Field(default=None, ge=0, description="수뢰부 x(m). 없으면 보호 비교 생략")
    rod_y_m: float | None = Field(default=None, ge=0, description="수뢰부 y(m)")
    extra_points: list[list[float]] | None = Field(default=None, description="직접 찍은 비교 지점 [[x, y], ...] 최대 3개")


def compare(req: CompareRequest):
    """조건별 비교: 분석 기간(확률), 보호등급·수뢰부 위치(보호 비율). 수뢰부가 없으면 보호 비교는 null."""
    df = _df()
    try:
        dens = dp.mean_density(df, req.gu, req.month)
    except ValueError as e:
        raise ServiceError(404, str(e))
    fp = footprint_of(req.width_m, req.depth_m, req.shape)
    period = cmp.by_period(dens["density_per_km2_month"], fp, req.height_m, req.years)
    grades = positions = None
    if req.rod_x_m is not None and req.rod_y_m is not None:
        args = dict(fp=fp, H=req.height_m, h=req.rod_height_m, x=req.rod_x_m, y=req.rod_y_m)
        try:
            grades = cmp.by_grade(**args)
            extra = [tuple(p[:2]) for p in (req.extra_points or [])]
            for ex, ey in extra:
                if not fp.contains(ex, ey):
                    raise ValueError(f"비교 지점 ({ex}, {ey})가 지붕 밖입니다.")
            positions = cmp.by_position(grade=req.grade, extra=extra, **args)
        except ValueError as e:
            raise ServiceError(422, str(e))
    return {"period": period, "grades": grades, "positions": positions}


def verify():
    """10단계 최종 검증: 손계산·CSV·경계값 자동 대조 + 예시 건물(미림여고 A동)."""
    import verification  # verification이 service를 import하므로 함수 안에서 불러온다

    return verification.run_all()
