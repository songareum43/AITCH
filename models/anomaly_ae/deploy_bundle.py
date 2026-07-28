#!/usr/bin/env python3
"""
deploy_bundle.py — AE 번들을 models/anomaly_ae/<version>/ 로 정식 배치 (헌법 4-1).

작업 번들(`src/agent_a_mlops/Autoencoder/artifacts/`)의 완성된 7파일 세트를 버전 폴더로
복사한다. 가드 3종:
  ① 대상 폴더가 이미 있으면 중단 — 덮어쓰기 금지 (헌법 4-1).
  ② 7파일이 전부 있어야 복사 — 불완전 세트 금지 (불가침 12).
  ③ 복사 후 manifest.json 의 sha256 로 무결성 확인 (infer verify 와 동일 계약).

ae_pipeline 의존성 없이 표준 라이브러리만 사용한다(어디서든 실행 가능).

사용:
  python models/anomaly_ae/deploy_bundle.py                     # src=기본 artifacts, version=ae_v1
  python models/anomaly_ae/deploy_bundle.py --version ae_v2
  python models/anomaly_ae/deploy_bundle.py --src <다른_번들> --version ae_v1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

# 번들 = 한 몸 7파일 (버전 동기 · 불가침 12). manifest 는 마지막(해시가 나머지를 지문화).
BUNDLE_FILES = [
    "model_seed42.pt", "scaler.pkl", "scorer.npz", "calib.json",
    "drift.json", "feature_spec.json", "manifest.json",
]

_HERE = Path(__file__).resolve()
DEST_ROOT = _HERE.parent                                  # models/anomaly_ae/
REPO_ROOT = _HERE.parents[2]                              # AITCH/
DEFAULT_SRC = REPO_ROOT / "src/agent_a_mlops/Autoencoder/artifacts"


def _sha256(path: Path) -> str:
    """파일 sha256 16진 다이제스트 (io_bundle.sha256_file 과 동일 계약)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def deploy(src: Path, version: str) -> Path:
    """src 번들 → models/anomaly_ae/<version>/ 복사 + 무결성 확인. 대상 경로 반환."""
    dest = DEST_ROOT / version

    # ① 덮어쓰기 금지 (헌법 4-1)
    if dest.exists():
        sys.exit(f"[중단] 이미 존재: {dest}\n"
                 "  새 버전 폴더명을 쓰세요 (덮어쓰기 금지 · 헌법 4-1).")

    # ② 완결성 (불가침 12)
    missing = [f for f in BUNDLE_FILES if not (src / f).exists()]
    if missing:
        sys.exit(f"[중단] 번들 미완성 — 누락: {missing}\n"
                 "  scorer.npz = `infer build-scorer`, drift.json/manifest.json = "
                 "`make_drift` 를 먼저 실행하세요.")

    dest.mkdir(parents=True)
    for f in BUNDLE_FILES:
        shutil.copy2(src / f, dest / f)

    # ③ manifest sha256 대조 (infer verify 와 동일)
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    expected = manifest.get("sha256", {})
    if not expected:
        sys.exit(f"[경고] {dest}/manifest.json 에 sha256 없음 — make_drift 재생성 필요.")
    bad = [name for name, exp in expected.items() if _sha256(dest / name) != exp]
    if bad:
        sys.exit(f"[경고] 배치했으나 해시 불일치: {bad}\n"
                 "  세트 정합을 확인하세요 (개별 파일 교체 금지 · 불가침 12).")

    print(f"[완료] {len(BUNDLE_FILES)}파일 → {dest}  (manifest 해시 {len(expected)}건 일치)")
    print("  다음: cd src/agent_a_mlops/Autoencoder && "
          f"python -m ae_pipeline.infer verify --bundle {dest}")
    return dest


def main(argv=None) -> None:
    """CLI 진입점."""
    ap = argparse.ArgumentParser(description="AE 번들 정식 배치 (헌법 4-1)")
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC,
                    help=f"작업 번들 폴더 (기본: {DEFAULT_SRC})")
    ap.add_argument("--version", default="ae_v1",
                    help="배치 버전 폴더명 (ae_v1, ae_v2, ...)")
    args = ap.parse_args(argv)
    deploy(args.src.resolve(), args.version)


if __name__ == "__main__":
    main()
