"""휴대폰·태블릿 앱(브라우저 안 Python, Pyodide)에서 쓰는 입구. 2026-12-19

화면(py-worker.js)이 call("analyze", "{...json...}")처럼 부르면 service.py의 같은 함수를 실행하고
결과를 JSON 문자열로 돌려준다. PC 서버(main.py)와 같은 입력 검사·같은 계산을 쓴다.
"""
from __future__ import annotations

import json
import math

from pydantic import ValidationError

import service as svc

_MODELS = {"analyze": svc.AnalyzeRequest, "protection": svc.ProtectionRequest, "compare": svc.CompareRequest}
_NO_BODY = {"health": svc.health, "districts": svc.districts, "stats": svc.stats, "verify": svc.verify}


def _plain(o):
    """numpy 수 등 JSON으로 바로 못 바꾸는 값을 보통 수로 바꾼다."""
    if hasattr(o, "item"):
        return o.item()
    if isinstance(o, (set, tuple)):
        return list(o)
    raise TypeError(f"JSON으로 바꿀 수 없는 값: {type(o)}")


def call(name: str, body_json: str = "null") -> str:
    try:
        if name in _NO_BODY:
            data = _NO_BODY[name]()
        elif name in _MODELS:
            req = _MODELS[name].model_validate(json.loads(body_json))
            data = getattr(svc, name)(req)
        else:
            return json.dumps({"ok": False, "status": 404, "detail": f"알 수 없는 요청: {name}"})
        return json.dumps({"ok": True, "data": data}, default=_plain, ensure_ascii=False, allow_nan=False)
    except ValidationError:
        return json.dumps({"ok": False, "status": 422, "detail": "입력값이 올바르지 않습니다."}, ensure_ascii=False)
    except svc.ServiceError as e:
        return json.dumps({"ok": False, "status": e.status, "detail": e.detail}, ensure_ascii=False)
