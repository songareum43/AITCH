"""
[공용] Qdrant 벡터 DB 클라이언트 유틸리티 (팀원 C, D 공용)

R2R 이력 검색(팀원 C)과 매뉴얼/Reg 검색(팀원 D)이 공통으로 사용하는
Qdrant 연결, 임베딩 모델 로딩, 컬렉션 생성 함수를 제공합니다.
"""

import hashlib
import json
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Callable

from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PointStruct, VectorParams
from sentence_transformers import SentenceTransformer

for _stream in (sys.stdout, sys.stderr):
    if _stream.encoding and _stream.encoding.lower() != "utf-8":
        _stream.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 한글 로그 깨짐 방지 (logging 기본 출력은 stderr)

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ [Common] %(message)s")
log = logging.getLogger("qdrant-client")

DEFAULT_QDRANT_URL = "http://localhost:6333"
# 기본 모델: BAAI/bge-m3 (골든셋 32문항 실측에서 KURE-v1보다 Recall@1/3·MRR 전부 우세 — ADR-001 참조)
# 비교군: nlpai-lab/KURE-v1 (초기 잠정 후보, 롤백/재검증 대비 계속 병행 유지)
# 근거: rag_kb/_shared/ADR-001-embedding-model.md (2026-07-03 확정)
EMBEDDING_MODEL_NAME = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-m3")
EMBEDDING_MODEL_COMPARISON = os.environ.get("EMBEDDING_MODEL_COMPARISON", "nlpai-lab/KURE-v1")
EMBEDDING_VECTOR_SIZE = 1024  # 두 모델 모두 bge-m3 계열이라 차원 동일

_embedding_models: dict[str, SentenceTransformer] = {}

EMBED_MANIFEST_DIR = Path(__file__).resolve().parent / "rag_kb" / "_shared" / "embed_manifests"


def get_qdrant_client() -> QdrantClient:
    """환경변수 QDRANT_URL 기준으로 Qdrant 클라이언트를 생성합니다."""
    url = os.environ.get("QDRANT_URL", DEFAULT_QDRANT_URL)
    return QdrantClient(url=url)


def get_embedding_model(model_name: str = None) -> SentenceTransformer:
    """임베딩 모델을 로드합니다 (모델별로 최초 호출 시 1회만 로드 후 재사용).

    model_name을 생략하면 기본 모델(EMBEDDING_MODEL_NAME, KURE-v1)을 사용합니다.
    비교 평가 시에는 EMBEDDING_MODEL_COMPARISON(bge-m3)을 명시적으로 넘기세요.
    """
    name = model_name or EMBEDDING_MODEL_NAME
    if name not in _embedding_models:
        log.info(f"임베딩 모델 로드 중: {name}")
        _embedding_models[name] = SentenceTransformer(name)
    return _embedding_models[name]


def embed_text(text: str, model_name: str = None) -> list[float]:
    """텍스트를 임베딩하여 1024차원 벡터를 반환합니다 (기본: KURE-v1)."""
    model = get_embedding_model(model_name)
    return model.encode(text, normalize_embeddings=True).tolist()


def collection_name_for(base_name: str, model_name: str = None) -> str:
    """모델별 컬렉션명을 반환합니다. 기본 모델은 base_name 그대로, 비교 모델은 접미사를 붙입니다."""
    name = model_name or EMBEDDING_MODEL_NAME
    if name == EMBEDDING_MODEL_NAME:
        return base_name
    suffix = name.split("/")[-1].lower().replace("-", "_").replace(".", "")
    return f"{base_name}__{suffix}"


def ensure_collection(client: QdrantClient, collection_name: str, vector_size: int = EMBEDDING_VECTOR_SIZE) -> None:
    """컬렉션이 없으면 COSINE distance로 새로 생성합니다 (bge-m3 권장 방식)."""
    existing = [c.name for c in client.get_collections().collections]
    if collection_name in existing:
        log.info(f"컬렉션 이미 존재: {collection_name}")
        return

    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
    )
    log.info(f"컬렉션 생성 완료: {collection_name} (dim={vector_size})")


def _point_id(collection_name: str, record_id: str) -> str:
    """collection_name + 레코드 ID로 결정론적 UUID를 만듭니다 (같은 ID 재적재 시 덮어쓰기 위함)."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{collection_name}:{record_id}"))


def upsert_record(
    client: QdrantClient,
    collection_name: str,
    record: dict,
    embed_text_builder: Callable[[dict], str],
    id_field: str,
    model_name: str = None,
) -> str:
    """레코드 1건을 임베딩하여 컬렉션에 upsert합니다 (증분 적재용 기본 단위).

    같은 id_field 값으로 다시 호출하면 기존 포인트를 덮어씁니다(멱등).
    반환값: 생성된 Qdrant point ID.
    """
    text = embed_text_builder(record)
    vector = embed_text(text, model_name=model_name)
    point_id = _point_id(collection_name, record[id_field])
    client.upsert(collection_name=collection_name, points=[PointStruct(id=point_id, vector=vector, payload=record)])
    return point_id


def _embed_manifest_path(collection_name: str) -> Path:
    return EMBED_MANIFEST_DIR / f"embed_manifest__{collection_name}.json"


def _load_embed_manifest(collection_name: str) -> dict:
    path = _embed_manifest_path(collection_name)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _save_embed_manifest(collection_name: str, manifest: dict) -> None:
    path = _embed_manifest_path(collection_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def upsert_jsonl(
    client: QdrantClient,
    collection_name: str,
    jsonl_path: str,
    embed_text_builder: Callable[[dict], str],
    id_field: str,
    model_name: str = None,
    incremental: bool = True,
) -> int:
    """JSONL 소스 문서를 한 줄씩 읽어 임베딩 후 컬렉션에 upsert합니다.

    embed_text_builder: 레코드(dict)에서 임베딩할 텍스트를 만드는 함수.
    id_field: 레코드의 고유 ID로 쓸 필드명 (예: manual_id, knowledge_id).
    model_name: 생략 시 기본 모델(KURE-v1) 사용. 비교 평가 시 EMBEDDING_MODEL_COMPARISON 등을 명시.
    incremental: True(기본)면 이전 실행과 임베딩 텍스트가 동일한 레코드는 재임베딩을 건너뜁니다
        (rag_kb/_shared/embed_manifests/embed_manifest__{collection}.json에 레코드별 텍스트 해시 기록).
        False면 전체를 무조건 다시 임베딩합니다.
    """
    # collection_name은 호출부(qdrant_ingest.py)가 collection_name_for()로 이미 모델별로 구분해서 넘겨주므로
    # 그대로 매니페스트 키로 쓰면 됨 (여기서 model_name을 또 붙이면 이중 접미사가 붙어 캐시가 어긋남 — 실제 겪은 버그)
    manifest = _load_embed_manifest(collection_name) if incremental else {}

    embedded, skipped = 0, 0
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            text = embed_text_builder(record)
            text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            record_id = str(record[id_field])

            if incremental and manifest.get(record_id) == text_hash:
                skipped += 1
                continue

            vector = embed_text(text, model_name=model_name)
            point_id = _point_id(collection_name, record_id)
            client.upsert(collection_name=collection_name, points=[PointStruct(id=point_id, vector=vector, payload=record)])
            manifest[record_id] = text_hash
            embedded += 1

    if incremental:
        _save_embed_manifest(collection_name, manifest)
    log.info(f"{collection_name}: {embedded}건 임베딩·upsert, {skipped}건 변경없음 스킵 ({Path(jsonl_path).name})")
    return embedded
