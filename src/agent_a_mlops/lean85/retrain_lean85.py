# -*- coding: utf-8 -*-
"""
retrain_lean85.py — lean-85 재학습 CLI (운영 SOP 진입점)

사용 (프로젝트 venv 활성화 후, handoff_lean85/ 에서):
    python retrain_lean85.py                          # 기본 경로 자동 탐색
    python retrain_lean85.py --data <누적_raw.csv> --pm-log <pm_log.json> --tag weekly
    python retrain_lean85.py --acceptance             # 재학습 + B2′ 수용검사(수 분 소요)

트리거 (README §재학습 SOP):
    ① 정기 주간(7일)   ② 요란 PM 기입 즉시   ③ PSI 경보/주간 RMSE 급등 시 수시
"""
import argparse
import json
import logging

import pandas as pd

import lean85_pipeline as lp

logger = logging.getLogger(__name__)


def main():
    ap = argparse.ArgumentParser(description="lean-85 재학습")
    ap.add_argument("--data", default=None, help="누적 raw 트레이스 CSV (기본: train_data.csv 자동 탐색)")
    ap.add_argument("--pm-log", default=None, help="pm_log.json 경로 (기본: 프로젝트 루트 자동 탐색)")
    ap.add_argument("--out", default=None, help="모델 저장 폴더 (기본: params.yaml lean85.model_store_dir = models/c65_predictor/v2_lean85)")
    ap.add_argument("--tag", default=None, help="버전 태그 (예: weekly, postPM)")
    ap.add_argument("--acceptance", action="store_true", help="재학습 후 B2′ 수용검사 실행")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    data_p = a.data or lp.find_file("train_data.csv")
    pm_p = a.pm_log or lp.find_file("pm_log.json")
    logger.info("[1/3] 데이터 로드: %s", data_p)
    raw = pd.read_csv(data_p)
    logger.info("      rows=%s | pm_log=%s", f"{len(raw):,}", pm_p)

    logger.info("[2/3] 피처 빌드 + 재학습 (동결 파라미터)")
    # return_table=True: 수용검사가 같은 raw 로 build_wafer_table 을 다시 돌리지 않게 재사용
    # (누적 raw 전체 집계 2회 → 1회, 리뷰 §3-4)
    vdir, model, mani, table = lp.retrain(raw, pm_p, out_dir=a.out, tag=a.tag,
                                          return_table=True)
    logger.info("      웨이퍼 %s | 기간 %s ~ %s", f"{mani['n_wafers_train']:,}",
                mani["train_period"][0][:10], mani["train_period"][1][:10])
    logger.info("      저장: %s", vdir)

    if a.acceptance:
        logger.info("[3/3] B2′ 수용검사 (기대 %s±%s)", lp.BENCH_POOLED, lp.BENCH_TOL)
        lean, params, rounds = lp.load_frozen()
        acc = lp.walkforward_acceptance(table, lean, params, rounds)
        mani["acceptance"] = acc
        with open(vdir / "manifest.json", "w", encoding="utf-8") as f:   # 리뷰 §2-4
            json.dump(mani, f, ensure_ascii=False, indent=2)
    else:
        logger.info("[3/3] 수용검사 생략 (--acceptance 로 실행 가능)")

    logger.info("\n완료. 예측:")
    logger.info('  python predict_lean85.py --model "%s" --data <신규_X.csv>', vdir)
    # 헌법 3-3: 재학습 시 models/CHANGELOG.md 기록 의무 (7장 "자주 하는 실수" 등재 항목)
    logger.warning("\n⚠️ 잊지 말 것 — models/CHANGELOG.md 에 아래를 즉시 기록하세요 (헌법 3-3):")
    logger.warning("   버전 %s | 날짜 %s | 담당 A | RMSE(수용검사 %s) | 피처 %d개 | 변경 사유",
                   vdir.name, mani["created_at_local"][:10],
                   mani.get("acceptance", {}).get("pooled_rmse", "미실행"),
                   mani["features_n"])


if __name__ == "__main__":
    main()
