# -*- coding: utf-8 -*-
"""KB 5컬렉션 개요 엑셀(kb_5collections_overview.xlsx) 재생성 스크립트.

각 컬렉션의 canonical 소스(jsonl)를 그대로 읽어 시트 1개씩 채우고,
'요약' 시트에 건수·kind·목적·Postgres 대응·스키마 형태를 집계한다.

컬럼 순서는 각 시트 내 레코드에서 처음 등장한 순서(first-seen)로 확정하며,
스키마가 섞인 컬렉션(process_knowledge 등)은 자연히 초합집합이 된다.
list/dict 값은 JSON 문자열로 직렬화한다.

로그 2종(limit_change_log·recipe_r2r_log)은 Postgres 전환(2026-07-10)에 따라
*_from_synthetic.jsonl(Postgres 테이블형 스키마)을 canonical 소스로 사용한다.
"""
import json
import logging
from pathlib import Path

import openpyxl

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("build_kb_overview")

HERE = Path(__file__).resolve().parent
OUT_XLSX = HERE.parent.parent.parent / "kb_5collections_overview.xlsx"

# 컬렉션 정의: (kb_type, [소스 파일들], kind, 목적, Postgres 대응, 스키마 형태)
COLLECTIONS = [
    (
        "error_manual",
        ["error_manual/error_manual.jsonl"],
        "knowledge",
        "장비 에러코드·정비 조치 검색 (옵션③ 정비 근거)",
        "rag_documents",
        "RAG-doc",
    ),
    (
        "process_knowledge",
        [
            "process_knowledge/process_knowledge_concept_seed.jsonl",
            "process_knowledge/process_knowledge_seed.jsonl",
            "process_knowledge/process_knowledge_tuning_seed.jsonl",
        ],
        "knowledge",
        "센서→원인 공정지식 + recipe 파라미터→효과 지식 (원인추론·옵션① 근거)",
        "rag_documents",
        "RAG-doc",
    ),
    (
        "historical_case",
        ["historical_case/historical_cases_synthetic_v2.jsonl"],
        "event",
        "유사 사건 검색 — 조치 고르기 전 판단(4지선다) 참조",
        "historical_cases",
        "RAG-doc",
    ),
    (
        "limit_change_log",
        ["limit_change_log/limit_corrections_from_synthetic_v2.jsonl"],
        "action_log",
        "실력치(관리한계) 재설정 근거·이력 (옵션② precedent)",
        "limit_corrections",
        "Postgres-table",
    ),
    (
        "recipe_r2r_log",
        ["recipe_r2r_log/recipe_corrections_from_synthetic_v2.jsonl"],
        "action_log",
        "검증된 recipe setpoint 튜닝 사례 (옵션① 값 결정 근거)",
        "recipe_corrections",
        "Postgres-table",
    ),
]


# 변경 이력(버전) — 요약 시트 하단에 기록. (버전, 날짜, 컬렉션, 이전→현재, 변경 요약)
CHANGELOG = [
    ("v1", "2026-07-10", "historical_case", "500 → 10,000",
     "synthetic_v1로 대체 · 중복 sensor/rule_id·null equipment 제거 · chamber→chamber_id(db historical_cases 정본)"),
    ("v1", "2026-07-10", "limit_change_log", "170 → 1,709",
     "from_synthetic(Postgres 테이블형)로 대체 — historical action_type=limit_correction 파생"),
    ("v1", "2026-07-10", "recipe_r2r_log", "78 → 1,080",
     "from_synthetic(Postgres 테이블형)로 대체 — historical action_type=recipe_r2r 파생"),
    ("v1", "2026-07-10", "process_knowledge", "101 → 106",
     "SHAP축→손잡이 tuning_axis 5장 추가 · plasma knob_param 리스트화(Vdc·RF 6손잡이 노출)"),
    ("v1", "2026-07-10", "error_manual", "586 → 586 (불변)",
     "건수 불변 · 공통 봉투 chamber·rule_id 필드만 제거"),
    ("v1", "2026-07-10", "(공통 payload)", "14 → 12 필드",
     "전건 null·db 근거 없는 chamber·rule_id 삭제 · payload_indexes에 chamber_id 추가 (db/init.sql 상위법 정렬)"),
    ("v2", "2026-07-13", "process_knowledge", "tuning 카드 정정",
     "104 플라즈마 knob C12·C31 → C1(RF_Power_Set) · 103 압력 knob → 미확정(에스컬레이션) · 102 가스 knob C48 → C4·C5·C48(✅)"),
    ("v2", "2026-07-13", "historical_case", "v1 → v2 재시딩 (10,000)",
     "PM v2 생성기: knob_param 직접 발급(C12·C17 제외, temp·pressure는 recipe서 제외) · v1은 _archive"),
    ("v2", "2026-07-13", "recipe_r2r_log", "1,080 → 648",
     "from_synthetic_v2: parameter_id=C1/C4/C5만(C12·C17 0건) · delta 음수포함·|D6|≤3% · 옛 E14 seed _archive"),
    ("v2", "2026-07-13", "limit_change_log", "1,709 → 1,775",
     "from_synthetic_v2: delta 음수포함·|A2|≤5% · 옛 E14 seed _archive"),
]


def load_jsonl(path: Path) -> list[dict]:
    """jsonl 파일을 dict 리스트로 로드한다 (빈 줄 스킵)."""
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def ordered_columns(rows: list[dict]) -> list[str]:
    """레코드 전체를 훑어 처음 등장한 순서로 컬럼(키)을 확정한다."""
    cols: list[str] = []
    seen = set()
    for r in rows:
        for k in r.keys():
            if k not in seen:
                seen.add(k)
                cols.append(k)
    return cols


def cell_value(v):
    """엑셀 셀에 넣을 값으로 정규화 (list/dict는 JSON 문자열)."""
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return v
    return v


def main() -> None:
    wb = openpyxl.Workbook()
    summary = wb.active
    summary.title = "요약"

    summary.append(["KB 5컬렉션 개요"])
    summary.append([])
    summary.append(
        ["컬렉션(kb_type)", "건수", "kind", "목적", "Postgres 대응", "스키마 형태", "시트"]
    )

    total = 0
    sheet_specs = []  # (title, rows) — 요약 다음에 실제 시트 작성
    for kb_type, srcs, kind, purpose, pg, schema_kind in COLLECTIONS:
        rows: list[dict] = []
        for s in srcs:
            p = HERE / s
            loaded = load_jsonl(p)
            rows.extend(loaded)
            log.info("%s <- %s (%d rows)", kb_type, s, len(loaded))
        total += len(rows)
        summary.append([kb_type, len(rows), kind, purpose, pg, schema_kind, kb_type])
        sheet_specs.append((kb_type, rows))

    summary.append(["합계", total, "", "", "", "", ""])

    # ── 변경 이력(버전) — KB 파일 변경 정리 ─────────────────────────────────
    summary.append([])
    summary.append([])
    summary.append(["■ 변경 이력 (버전)"])
    summary.append(["버전", "날짜", "컬렉션", "이전 → 현재", "변경 요약"])
    for row in CHANGELOG:
        summary.append(list(row))

    for title, rows in sheet_specs:
        ws = wb.create_sheet(title=title)
        cols = ordered_columns(rows)
        ws.append(cols)
        for r in rows:
            ws.append([cell_value(r.get(c)) for c in cols])
        log.info("sheet '%s': %d rows x %d cols", title, len(rows), len(cols))

    wb.save(OUT_XLSX)
    log.info("saved -> %s (total %d rows across 5 collections)", OUT_XLSX, total)


if __name__ == "__main__":
    main()
