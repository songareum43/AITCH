"""
SK 하이닉스 대규모 앙상블 마스터 파이프라인 (GPU 전용)
- Phase 1: 전체 피처(272개) 및 CNN 시퀀스 데이터 생성
- Phase 2: LightGBM (기확보된 최적 10개 피처 사용)
- Phase 3: XGBoost Ablation (1~30개 탐색 후 최적 개수로 OOF 생성)
- Phase 4: CatBoost Ablation (1~30개 탐색 후 최적 개수로 OOF 생성)
- Phase 5: 1D-CNN (StandardScaler 정규화 적용 후 OOF 생성)
- Phase 6: 메타 모델(Ridge) Stacking 앙상블 및 최종 점수 산출
"""

import os
import time
import numpy as np
import pandas as pd
import warnings

# --- Machine Learning ---
from sklearn.model_selection import KFold
from sklearn.metrics import mean_squared_error
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb
from xgboost import XGBRegressor
from catboost import CatBoostRegressor

# --- Deep Learning (PyTorch) ---
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader

warnings.filterwarnings('ignore')

# 1. 파일 경로 설정
DATA_PATH = r'train_data.csv'

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"==================================================")
print(f"🚀 [환경 설정] 사용 중인 디바이스: {device}")
print(f"==================================================")

# =====================================================================
# Phase 1: 데이터 로드 및 피처 엔지니어링 (Tabular 272 + CNN 시퀀스)
# =====================================================================
print("\n[Phase 1] 데이터 로딩 및 피처 엔지니어링 시작...")
df = pd.read_csv(DATA_PATH)
sensors = ['C1','C9','C11','C12','C15','C16','C17','C18','C25','C27',
           'C31','C32','C48','C52','C57','C58','C59','C60','C61','C62','C63']

wf_y   = df.groupby('C64')['C65'].first()
wf_lot = df.groupby('C64')['C20'].first()
feat = pd.DataFrame(index=wf_y.index)

for step in [1, 2, 3, 4, 5, 6]:
    sub = df[df['C7'] == step]
    grp = sub.groupby('C64')[sensors]
    feat = feat.join(grp.mean().add_prefix(f's{step}_mean_'))
    feat = feat.join(grp.std().add_prefix(f's{step}_std_'))

s4 = df[df['C7']==4].groupby('C64')[sensors].mean()
s4['C20'] = wf_lot
for s in ['C17','C63','C62','C61','C12','C16']:
    feat[f'LOT_mean_{s}'] = s4.groupby('C20')[s].transform('mean')
    feat[f'LOT_std_{s}']  = s4.groupby('C20')[s].transform('std')

feat['C17_x_C63'] = s4['C17'] * s4['C63']
feat['C12_x_C62'] = s4['C12'] * s4['C62']

golden_idx = wf_y[wf_y <= wf_y.quantile(0.10)].index
sub_m = s4[['C17','C63','C61']].dropna()
g_mean = sub_m.loc[sub_m.index.isin(golden_idx)].mean()
g_std  = sub_m.loc[sub_m.index.isin(golden_idx)].std().replace(0, 1e-8)
feat['mahalanobis'] = np.sqrt(((sub_m - g_mean) / g_std)**2).sum(axis=1)

X_all = feat.replace([np.inf, -np.inf], np.nan).fillna(feat.median()).fillna(0)
y = wf_y.values
print(f" -> Tabular 전체 피처 갯수: {X_all.shape[1]}개")

df_sorted = df.sort_values(by=['C64', 'C7'])
grouped = df_sorted.groupby('C64')
raw_sequences = [grouped.get_group(wid)[sensors].values for wid in wf_y.index]

all_seq_data = np.vstack(raw_sequences)
scaler_cnn = StandardScaler()
scaler_cnn.fit(all_seq_data)
sequences = [scaler_cnn.transform(seq) for seq in raw_sequences]
print(" -> 1D-CNN 시퀀스 데이터 StandardScaler 정규화 완료")

kf = KFold(n_splits=5, shuffle=True, random_state=42)
final_oofs = {}

# =====================================================================
# Phase 2: LightGBM (기확보된 최적 10개 피처 사용)
# =====================================================================
print("\n[Phase 2] LightGBM 학습 시작 (최적 피처 10개 고정)")
lgb_top10 = ['LOT_mean_C17', 'LOT_std_C12', 'LOT_std_C61', 'LOT_mean_C16', 
             'LOT_mean_C61', 'LOT_std_C17', 'LOT_mean_C62', 'LOT_std_C63', 
             'LOT_mean_C63', 'LOT_std_C16']

oof_lgb = np.zeros(len(y))
for tr_idx, va_idx in kf.split(X_all):
    X_tr, X_va = X_all[lgb_top10].iloc[tr_idx], X_all[lgb_top10].iloc[va_idx]
    y_tr, y_va = y[tr_idx], y[va_idx]
    
    model = lgb.LGBMRegressor(
        n_estimators=2000, learning_rate=0.0131, num_leaves=125, max_depth=10,
        min_child_samples=5, subsample=0.555, colsample_bytree=0.715,
        random_state=42, n_jobs=-1, verbose=-1
    )
    model.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], callbacks=[lgb.early_stopping(50, verbose=False)])
    oof_lgb[va_idx] = model.predict(X_va)

lgb_rmse = np.sqrt(mean_squared_error(y, oof_lgb))
final_oofs['LGBM'] = oof_lgb
print(f" -> LightGBM 최종 OOF RMSE: {lgb_rmse:.4f}")

# =====================================================================
# Phase 3: XGBoost Ablation & 학습
# =====================================================================
print("\n[Phase 3] XGBoost 피처 중요도 산출 및 Ablation 탐색 시작...")
xgb_params = {'n_estimators': 1000, 'learning_rate': 0.05, 'max_depth': 7, 'subsample': 0.8, 'colsample_bytree': 0.8, 'random_state': 42, 'n_jobs': -1}
xgb_base = XGBRegressor(**xgb_params)
xgb_base.fit(X_all, y, verbose=False)
xgb_imp = pd.DataFrame({'feature': X_all.columns, 'imp': xgb_base.feature_importances_}).sort_values('imp', ascending=False)
xgb_top_all = xgb_imp['feature'].tolist()

xgb_best_rmse = float('inf')
xgb_best_n = 0
xgb_best_oof = np.zeros(len(y))

# 1개부터 25개까지만 탐색 (노이즈 방지)
for n in range(1, 26):
    cur_feat = xgb_top_all[:n]
    oof_cur = np.zeros(len(y))
    for tr_idx, va_idx in kf.split(X_all):
        X_tr, X_va = X_all[cur_feat].iloc[tr_idx], X_all[cur_feat].iloc[va_idx]
        model = XGBRegressor(**xgb_params, early_stopping_rounds=50)
        model.fit(X_tr, y[tr_idx], eval_set=[(X_va, y[va_idx])], verbose=False)
        oof_cur[va_idx] = model.predict(X_va)
    
    cur_rmse = np.sqrt(mean_squared_error(y, oof_cur))
    print(f"  [XGB] Top {n:2d} 피처 RMSE: {cur_rmse:.4f}")
    if cur_rmse < xgb_best_rmse:
        xgb_best_rmse = cur_rmse
        xgb_best_n = n
        xgb_best_oof = oof_cur

final_oofs['XGB'] = xgb_best_oof
print(f" -> XGBoost 최적 피처 개수: {xgb_best_n}개, OOF RMSE: {xgb_best_rmse:.4f}")

# =====================================================================
# Phase 4: CatBoost Ablation & 학습
# =====================================================================
print("\n[Phase 4] CatBoost 피처 중요도 산출 및 Ablation 탐색 시작...")
cat_params = {'iterations': 1000, 'learning_rate': 0.05, 'depth': 7, 'random_seed': 42, 'verbose': 0}
cat_base = CatBoostRegressor(**cat_params)
cat_base.fit(X_all, y)
cat_imp = pd.DataFrame({'feature': X_all.columns, 'imp': cat_base.get_feature_importance()}).sort_values('imp', ascending=False)
cat_top_all = cat_imp['feature'].tolist()

cat_best_rmse = float('inf')
cat_best_n = 0
cat_best_oof = np.zeros(len(y))

for n in range(1, 26):
    cur_feat = cat_top_all[:n]
    oof_cur = np.zeros(len(y))
    for tr_idx, va_idx in kf.split(X_all):
        X_tr, X_va = X_all[cur_feat].iloc[tr_idx], X_all[cur_feat].iloc[va_idx]
        model = CatBoostRegressor(**cat_params)
        model.fit(X_tr, y[tr_idx], eval_set=(X_va, y[va_idx]), early_stopping_rounds=50, verbose=0)
        oof_cur[va_idx] = model.predict(X_va)
    
    cur_rmse = np.sqrt(mean_squared_error(y, oof_cur))
    print(f"  [CAT] Top {n:2d} 피처 RMSE: {cur_rmse:.4f}")
    if cur_rmse < cat_best_rmse:
        cat_best_rmse = cur_rmse
        cat_best_n = n
        cat_best_oof = oof_cur

final_oofs['CAT'] = cat_best_oof
print(f" -> CatBoost 최적 피처 개수: {cat_best_n}개, OOF RMSE: {cat_best_rmse:.4f}")

# =====================================================================
# Phase 5: PyTorch 1D-CNN 학습
# =====================================================================
print("\n[Phase 5] 1D-CNN (시퀀스 스케일링 적용) 학습 시작...")
class WaferDataset(Dataset):
    def __init__(self, seqs, lbls):
        self.seqs = seqs
        self.lbls = lbls
        self.max_len = max(len(s) for s in seqs)
    def __len__(self): return len(self.seqs)
    def __getitem__(self, idx):
        seq = self.seqs[idx]
        padded = np.zeros((self.max_len, seq.shape[1]), dtype=np.float32)
        padded[:len(seq), :] = seq
        return torch.tensor(padded, dtype=torch.float32), torch.tensor(self.lbls[idx], dtype=torch.float32)

class WaferCNN(nn.Module):
    def __init__(self, num_features):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(num_features, 64, kernel_size=3, padding=1), nn.BatchNorm1d(64), nn.ReLU(), nn.Dropout(0.1),
            nn.Conv1d(64, 128, kernel_size=3, padding=1), nn.BatchNorm1d(128), nn.ReLU(), nn.AdaptiveAvgPool1d(1)
        )
        self.regressor = nn.Sequential(nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1))
    def forward(self, x):
        return self.regressor(self.net(x.transpose(1, 2)).squeeze(-1)).squeeze(-1)

oof_cnn = np.zeros(len(y))
for fold, (train_idx, valid_idx) in enumerate(kf.split(sequences)):
    train_ds = WaferDataset([sequences[i] for i in train_idx], [y[i] for i in train_idx])
    valid_ds = WaferDataset([sequences[i] for i in valid_idx], [y[i] for i in valid_idx])
    train_loader = DataLoader(train_ds, batch_size=128, shuffle=True)
    valid_loader = DataLoader(valid_ds, batch_size=128, shuffle=False)
    
    cnn_model = WaferCNN(num_features=len(sensors)).to(device)
    criterion = nn.MSELoss()
    optimizer = optim.AdamW(cnn_model.parameters(), lr=0.001, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', patience=3, factor=0.5)
    
    best_cnn_loss = float('inf')
    best_preds = []
    
    for ep in range(30):
        cnn_model.train()
        for bx, by in train_loader:
            bx, by = bx.to(device), by.to(device)
            optimizer.zero_grad()
            loss = criterion(cnn_model(bx), by)
            loss.backward()
            optimizer.step()
            
        cnn_model.eval()
        val_loss = 0
        ep_preds = []
        with torch.no_grad():
            for bx, by in valid_loader:
                bx, by = bx.to(device), by.to(device)
                preds = cnn_model(bx)
                val_loss += criterion(preds, by).item() * len(bx)
                ep_preds.extend(preds.cpu().numpy())
                
        val_loss /= len(valid_loader.dataset)
        scheduler.step(np.sqrt(val_loss))
        if val_loss < best_cnn_loss:
            best_cnn_loss = val_loss
            best_preds = ep_preds
            
    oof_cnn[valid_idx] = best_preds
    print(f"  [CNN] Fold {fold+1} Best RMSE: {np.sqrt(best_cnn_loss):.4f}")

final_oofs['CNN'] = oof_cnn
cnn_rmse = np.sqrt(mean_squared_error(y, oof_cnn))
print(f" -> 1D-CNN 최종 OOF RMSE: {cnn_rmse:.4f}")

# =====================================================================
# Phase 6: 메타 모델 (Ridge) Stacking 앙상블
# =====================================================================
print("\n" + "="*60)
print(" 🎯 단일 모델 최종 OOF 요약")
print("="*60)
print(f" LightGBM (고정 최적 10개) : {lgb_rmse:.4f}")
print(f" XGBoost  (Ablation 탐색) : {xgb_best_rmse:.4f} (피처 {xgb_best_n}개)")
print(f" CatBoost (Ablation 탐색) : {cat_best_rmse:.4f} (피처 {cat_best_n}개)")
print(f" 1D-CNN   (정규화 시퀀스) : {cnn_rmse:.4f}")

X_meta = np.column_stack([final_oofs['LGBM'], final_oofs['XGB'], final_oofs['CAT'], final_oofs['CNN']])
meta_model = Ridge(alpha=1.0)
meta_oof = np.zeros(len(y))

for train_idx, valid_idx in kf.split(X_meta):
    meta_model.fit(X_meta[train_idx], y[train_idx])
    meta_oof[valid_idx] = meta_model.predict(X_meta[valid_idx])

final_rmse = np.sqrt(mean_squared_error(y, meta_oof))
print("\n" + "="*60)
print(f" 🔥🔥🔥 최종 Stacking 앙상블 (다양성 극대화) RMSE: {final_rmse:.4f} 🔥🔥🔥")
print("="*60)
print("메타 가중치 (LGB, XGB, CAT, CNN):", np.round(meta_model.coef_, 3))
