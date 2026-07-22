"""
능동형 제조 AI 플랫폼 v4 — 고속 실무형 모델 추출 스크립트 (export_realistic_model.py)

experiment_results.md 에 기록된 Realistic Advanced Pipeline (RMSE 76.12)의
최적 피처 리스트 및 하이퍼파라미터를 사용하여 단 1회 학습 후 models/v1/ 폴더에 저장합니다 (헌법 4-1).

Optuna 탐색 및 Feature Ablation을 생략하므로 약 1~2분 내에 추출이 완료됩니다.
"""

import os
import sys
import warnings
from pathlib import Path

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import numpy as np
import pandas as pd
import joblib
from sklearn.model_selection import KFold
from sklearn.metrics import mean_squared_error
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.isotonic import IsotonicRegression
import lightgbm as lgb
from xgboost import XGBRegressor
from catboost import CatBoostRegressor

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader

warnings.filterwarnings('ignore')

# ---------------------------------------------------------------------------
# 경로 및 디바이스 설정
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "Data" / "문제1(하)" / "train_data.csv"
MODELS_DIR = BASE_DIR / "models" / "v1"   # 헌법 4-1: 버전 디렉토리 (v1 = 초기 모델, 덮어쓰기 금지)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"[Start] 실무형 모델 고속 추출 시작 (Device: {device})")

# ---------------------------------------------------------------------------
# 1. 데이터 로딩 및 피처 엔지니어링 (LOT 정보 누수 완전 배제)
# ---------------------------------------------------------------------------
print("\n[1/5] 데이터 로딩 및 분석가 비급 피처 엔지니어링 수행...")
df = pd.read_csv(DATA_PATH)
sensors = ['C1','C9','C11','C12','C15','C16','C17','C18','C25','C27',
           'C31','C32','C48','C52','C57','C58','C59','C60','C61','C62','C63']

wf_y = df.groupby('C64')['C65'].first()
feat = pd.DataFrame(index=wf_y.index)

# 비급 1: Target Clipping (이상치 극단값 제어)
y_raw = wf_y.values
second_max_y = np.sort(y_raw)[-2]
y = np.clip(y_raw, a_min=None, a_max=second_max_y)

# 비급 3: Missing Indicator
missing_counts = df.groupby('C64')[sensors].apply(lambda x: x.isna().sum())
for s in sensors:
    if missing_counts[s].sum() > 0:
        feat[f'{s}_is_missing'] = (missing_counts[s] > 0).astype(int)

for step in [1, 2, 3, 4, 5, 6]:
    sub = df[df['C7'] == step]
    grp = sub.groupby('C64')[sensors]
    feat = feat.join(grp.mean().add_prefix(f's{step}_mean_'))
    feat = feat.join(grp.std().add_prefix(f's{step}_std_'))

X_all = feat.replace([np.inf, -np.inf], np.nan).fillna(feat.median()).fillna(0)
print(f" -> 정형 피처 생성 완료 (총 {X_all.shape[1]}개)")

# 1D-CNN용 시퀀스 생성 및 Scaler 저장
df_sorted = df.sort_values(by=['C64', 'C7']).fillna(0)
raw_sequences = [df_sorted.groupby('C64').get_group(wid)[sensors].values for wid in wf_y.index]
all_seq_data = np.vstack(raw_sequences)
scaler_cnn = StandardScaler().fit(all_seq_data)
joblib.dump(scaler_cnn, MODELS_DIR / "realistic_scaler_cnn.joblib")
sequences = [scaler_cnn.transform(seq) for seq in raw_sequences]

# ---------------------------------------------------------------------------
# 2. 확정된 최적 피처 및 파라미터 정의 (experiment_results.md 기준)
# ---------------------------------------------------------------------------
best_features = {
    'LGBM': ['s4_mean_C17', 's4_std_C63', 's4_mean_C25', 's4_std_C25', 's1_mean_C61', 's1_mean_C62', 's4_std_C17', 's4_std_C27', 's6_mean_C62', 's4_mean_C9', 's4_mean_C18', 's1_std_C25', 's4_std_C9', 's4_std_C18', 's4_mean_C63', 's1_mean_C25', 's4_std_C59', 's4_std_C58', 's4_mean_C27', 's4_mean_C58', 's6_mean_C61', 's6_mean_C25', 's4_mean_C61', 's4_std_C11'],
    'XGB': ['s6_mean_C12', 's1_mean_C61', 's4_std_C32', 's4_std_C1', 's4_mean_C17', 's6_std_C17', 's1_mean_C12', 's4_std_C17', 's4_mean_C25', 's1_mean_C62', 's6_mean_C61', 's6_mean_C9', 's4_mean_C11', 's4_std_C31', 's5_mean_C17', 's4_mean_C31', 's4_mean_C62', 's4_std_C62'],
    'CAT': ['s6_mean_C12', 's1_mean_C12', 's4_mean_C12', 's4_mean_C17', 's1_mean_C61', 's4_std_C32', 's6_mean_C61', 's4_std_C17', 's4_mean_C25', 's1_mean_C62', 's4_mean_C63', 's6_std_C17', 's4_std_C63', 's1_mean_C25', 's1_mean_C17', 's6_mean_C17', 's6_mean_C62', 's4_mean_C62', 's6_mean_C9', 's4_mean_C11']
}
joblib.dump(best_features, MODELS_DIR / "realistic_selected_features.joblib")

lgbm_params = {
    'n_estimators': 1000, 'learning_rate': 0.02927781869402385, 'num_leaves': 50,
    'max_depth': 10, 'subsample': 0.997420337122438, 'colsample_bytree': 0.8830696201564628,
    'random_state': 42, 'n_jobs': -1, 'verbose': -1
}

xgb_params = {
    'n_estimators': 1000, 'learning_rate': 0.022559325507410407, 'max_depth': 8,
    'subsample': 0.882001808170509, 'colsample_bytree': 0.7726079179714082,
    'random_state': 42, 'n_jobs': -1
}

cat_params = {
    'iterations': 1000, 'learning_rate': 0.07705061832221996, 'depth': 7,
    'l2_leaf_reg': 0.007939164491520713, 'random_seed': 42, 'verbose': 0
}

# ---------------------------------------------------------------------------
# 3. 5-Fold 트리 모델 학습 및 파일 Export
# ---------------------------------------------------------------------------
print("\n[2/5] Tree 기반 3대 모델 (LGBM / XGB / CatBoost) 5-Fold 학습 및 내보내기...")
kf = KFold(n_splits=5, shuffle=True, random_state=42)
final_oofs = {}

for m_name, params in [('LGBM', lgbm_params), ('XGB', xgb_params), ('CAT', cat_params)]:
    cols = best_features[m_name]
    X_sub = X_all[cols]
    oof = np.zeros(len(y))
    
    for fold, (tr_idx, va_idx) in enumerate(kf.split(X_sub)):
        X_tr, X_va = X_sub.iloc[tr_idx], X_sub.iloc[va_idx]
        
        if m_name == 'LGBM':
            model = lgb.LGBMRegressor(**params)
            model.fit(X_tr, y[tr_idx], eval_set=[(X_va, y[va_idx])], callbacks=[lgb.early_stopping(30, verbose=False)])
        elif m_name == 'XGB':
            model = XGBRegressor(**params)
            model.fit(X_tr, y[tr_idx], eval_set=[(X_va, y[va_idx])], verbose=False)
        else:
            model = CatBoostRegressor(**params)
            model.fit(X_tr, y[tr_idx], eval_set=(X_va, y[va_idx]), early_stopping_rounds=30, verbose=0)
            
        oof[va_idx] = model.predict(X_va)
        joblib.dump(model, MODELS_DIR / f"realistic_{m_name.lower()}_fold_{fold}.joblib")
        
    final_oofs[m_name] = oof
    rmse = np.sqrt(mean_squared_error(y, oof))
    print(f" -> {m_name:>4} 완료 | OOF RMSE: {rmse:.4f} (5개 Fold 저장 완료)")

# ---------------------------------------------------------------------------
# 4. 1D-CNN 모델 학습 및 PyTorch 모델 Export
# ---------------------------------------------------------------------------
print("\n[3/5] 1D-CNN 시퀀스 모델 5-Fold 학습 및 내보내기...")
class WaferDataset(Dataset):
    def __init__(self, seqs, lbls):
        self.seqs, self.lbls = seqs, lbls
        self.max_len = max(len(s) for s in seqs)
    def __len__(self): return len(self.seqs)
    def __getitem__(self, idx):
        padded = np.zeros((self.max_len, self.seqs[idx].shape[1]), dtype=np.float32)
        padded[:len(self.seqs[idx]), :] = self.seqs[idx]
        return torch.tensor(padded, dtype=torch.float32), torch.tensor(self.lbls[idx], dtype=torch.float32)

class WaferCNN(nn.Module):
    def __init__(self, num_features):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(num_features, 64, 3, padding=1), nn.BatchNorm1d(64), nn.ReLU(),
            nn.Conv1d(64, 128, 3, padding=1), nn.BatchNorm1d(128), nn.ReLU(), nn.AdaptiveAvgPool1d(1)
        )
        self.regressor = nn.Sequential(nn.Linear(128, 64), nn.ReLU(), nn.Linear(64, 1))
    def forward(self, x): return self.regressor(self.net(x.transpose(1, 2)).squeeze(-1)).squeeze(-1)

oof_cnn = np.zeros(len(y))
for fold, (train_idx, valid_idx) in enumerate(kf.split(sequences)):
    train_loader = DataLoader(WaferDataset([sequences[i] for i in train_idx], [y[i] for i in train_idx]), batch_size=128, shuffle=True)
    valid_loader = DataLoader(WaferDataset([sequences[i] for i in valid_idx], [y[i] for i in valid_idx]), batch_size=128, shuffle=False)
    cnn_model = WaferCNN(len(sensors)).to(device)
    optimizer = optim.AdamW(cnn_model.parameters(), lr=0.001)
    
    best_preds, best_loss = [], float('inf')
    best_state_dict = None
    
    for ep in range(25):
        cnn_model.train()
        for bx, by in train_loader:
            optimizer.zero_grad()
            nn.MSELoss()(cnn_model(bx.to(device)), by.to(device)).backward()
            optimizer.step()
        cnn_model.eval()
        ep_preds, val_loss = [], 0
        with torch.no_grad():
            for bx, by in valid_loader:
                preds = cnn_model(bx.to(device))
                val_loss += nn.MSELoss()(preds, by.to(device)).item() * len(bx)
                ep_preds.extend(preds.cpu().numpy())
        if val_loss < best_loss:
            best_loss, best_preds = val_loss, ep_preds
            best_state_dict = cnn_model.state_dict()
            
    oof_cnn[valid_idx] = best_preds
    torch.save(best_state_dict, MODELS_DIR / f"realistic_cnn_fold_{fold}.pth")

final_oofs['CNN'] = oof_cnn
print(f" ->  CNN 완료 | OOF RMSE: {np.sqrt(mean_squared_error(y, oof_cnn)):.4f} (5개 Fold 가중치 저장 완료)")

# ---------------------------------------------------------------------------
# 5. Meta Stacking & Isotonic Regression Export
# ---------------------------------------------------------------------------
print("\n[4/5] 메타 스태킹(Ridge) 및 사후 보정(Isotonic) 모델 내보내기...")
X_meta = np.column_stack([final_oofs['LGBM'], final_oofs['XGB'], final_oofs['CAT'], final_oofs['CNN']])
meta_oof = np.zeros(len(y))

# 메타 스태킹 모델 (전체 데이터로 최종 학습하여 저장)
meta_ridge = Ridge(alpha=1.0)
meta_ridge.fit(X_meta, y)
joblib.dump(meta_ridge, MODELS_DIR / "realistic_meta_ridge.joblib")

for train_idx, valid_idx in kf.split(X_meta):
    m = Ridge(alpha=1.0)
    m.fit(X_meta[train_idx], y[train_idx])
    meta_oof[valid_idx] = m.predict(X_meta[valid_idx])

# Isotonic 보정 모델 저장
iso_reg = IsotonicRegression(out_of_bounds='clip')
iso_reg.fit(meta_oof, y)
joblib.dump(iso_reg, MODELS_DIR / "realistic_isotonic.joblib")
iso_oof = iso_reg.predict(meta_oof)

print("\n" + "="*60)
print(f" [Final] 최종 실무형 파이프라인 OOF RMSE: {np.sqrt(mean_squared_error(y, iso_oof)):.4f}")
print("="*60)
print(f"[Done] 추출 완료! 저장 위치: {MODELS_DIR}")
