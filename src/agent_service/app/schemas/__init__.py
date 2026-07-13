"""Agent Service 입출력 스키마 (Pydantic v2).

- alert.py   : fdc.alert 수신 계약 (AlertModel) — API Contract §3
- (추후) report.py, brief.py : 리포트 3종·Supervisor Brief — Contract §5·§6 / 프롬프트 라이브러리 §1~§5
"""

from .alert import (
    AlertModel,
    Violation,
    Tttm,
    SuspectWindow,
    PredictionContext,
    SpcFlag,
)

__all__ = [
    "AlertModel",
    "Violation",
    "Tttm",
    "SuspectWindow",
    "PredictionContext",
    "SpcFlag",
]
