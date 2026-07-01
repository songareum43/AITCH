"""
SK 하이닉스 대규모 앙상블 파이프라인 v2 (Tabular + 1D-CNN + Stacking)
- GPU PyTorch 1D-CNN 시퀀스 스케일링(정규화) 로직 완벽 적용
- 최적의 20개 Tabular 피처 필터링 적용
- LightGBM, XGBoost, CatBoost 트리 3대장 포함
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

# 1. 파일 경로 설정 (새 PC 환경에 맞게 수정하세요)
DATA_PATH = r'train_data.csv'

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"✅ 사용 중인 디바이스: {device}")

# =====================================================================
# 1. 데이터 로드 및 정형(Tabular) 피처 엔지니어링
# =====================================================================
print("데이터 로딩 중...")
df = pd.read_csv(DATA_PATH)
sensors = ['C1','C9','C11','C12','C15','C16','C17','C18','C25','C27',
           'C31','C32','C48','C52','C57','C58','C59','C60','C61','C62','C63']

wf_y   = df.groupby('C64')['C65'].first()
wf_lot = df.groupby('C64')['C20'].first()
feat = pd.DataFrame(index=wf_y.index)

print("Tabular 피처 엔지니어링 중...")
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

# 마할라노비스 유사도 거리 측정
golden_idx = wf_y[wf_y <= wf_y.quantile(0.10)].index
sub_m = s4[['C17','C63','C61']].dropna()
g_mean = sub_m.loc[sub_m.index.isin(golden_idx)].mean()
g_std  = sub_m.loc[sub_m.index.isin(golden_idx)].std().replace(0, 1e-8)
feat['mahalanobis'] = np.sqrt(((sub_m - g_mean) / g_std)**2).sum(axis=1)

feat = feat.replace([np.inf, -np.inf], np.nan).fillna(feat.median()).fillna(0)

# 최적 20개 피처 필터링 적용! (이전 Ablation Study 결과)
top20 = [
    's6_mean_C12', 'LOT_mean_C17', 's1_mean_C12', 'LOT_std_C17',
    'LOT_mean_C62', 's1_mean_C61', 'LOT_mean_C63', 'LOT_std_C63',
    's4_std_C63', 'LOT_mean_C61', 'LOT_std_C61', 's1_mean_C62',
    'mahalanobis', 's4_std_C32', 's6_mean_C9', 's4_mean_C25',
    's1_mean_C25', 's6_mean_C61', 's4_mean_C61', 's4_mean_C60'
]
X_tabular = feat[top20].values
y_tabular = wf_y.values
print(f"  -> 최종 Tabular 피처 수: {X_tabular.shape[1]}개 (최적 피처만 선택됨)")

# =====================================================================
# 2. 1D-CNN 시계열 시퀀스 추출 및 정규화
# =====================================================================
print("1D-CNN용 시계열 시퀀스 추출 및 정규화 중...")
df_sorted = df.sort_values(by=['C64', 'C7'])
grouped = df_sorted.groupby('C64')

raw_sequences = []
for wid in wf_y.index:
    seq = grouped.get_group(wid)[sensors].values
    raw_sequences.append(seq)

# 시퀀스 데이터 스케일링 (194점 폭주 원인 해결)
# 3차원 데이터 (N_wafers, Timesteps, Features) -> 2차원으로 풀어서 StandardScaler 적용 후 원복
all_seq_data = np.vstack(raw_sequences)
scaler_cnn = StandardScaler()
scaler_cnn.fit(all_seq_data)

sequences = []
for seq in raw_sequences:
    scaled_seq = scaler_cnn.transform(seq)
    sequences.append(scaled_seq)

# =====================================================================
# 3. PyTorch 1D-CNN 모델 정의 (안정화 적용)
# =====================================================================
class WaferDataset(Dataset):
    def __init__(self, seqs, lbls):
        self.seqs = seqs
        self.lbls = lbls
        self.max_len = max(len(s) for s in seqs)
        
    def __len__(self):
        return len(self.seqs)
        
    def __getitem__(self, idx):
        seq = self.seqs[idx]
        padded = np.zeros((self.max_len, seq.shape[1]), dtype=np.float32)
        padded[:len(seq), :] = seq
        
        x = torch.tensor(padded, dtype=torch.float32)
        y_val = torch.tensor(self.lbls[idx], dtype=torch.float32)
        return x, y_val

class WaferCNN(nn.Module):
    def __init__(self, num_features):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(num_features, 64, kernel_size=3, padding=1),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.Dropout(0.1),
            
            nn.Conv1d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128),
            nn.ReLU(),
            nn.AdaptiveAvgPool1d(1) # 시간축 압축
        )
        self.regressor = nn.Sequential(
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, 1)
        )
        
    def forward(self, x):
        x = x.transpose(1, 2)
        x = self.net(x)
        x = x.squeeze(-1)
        x = self.regressor(x)
        return x.squeeze(-1)

# =====================================================================
# 4. K-Fold 앙상블 (Stacking) 진행
# =====================================================================
kf = KFold(n_splits=5, shuffle=True, random_state=42)

oof_lgb = np.zeros(len(y_tabular))
oof_xgb = np.zeros(len(y_tabular))
oof_cat = np.zeros(len(y_tabular))
oof_cnn = np.zeros(len(y_tabular))

print("\n🚀 [K-Fold 교차검증 및 모델 학습 시작]")

for fold, (train_idx, valid_idx) in enumerate(kf.split(X_tabular)):
    print(f"\n========== FOLD {fold+1} / 5 ==========")
    
    X_tr, y_tr = X_tabular[train_idx], y_tabular[train_idx]
    X_va, y_va = X_tabular[valid_idx], y_tabular[valid_idx]
    
    # ----------------------------------------------------
    # (A) LightGBM (Optuna에서 찾은 최고 파라미터 적용)
    # ----------------------------------------------------
    lgb_model = lgb.LGBMRegressor(
        n_estimators=2000, learning_rate=0.0131, num_leaves=125, max_depth=10,
        min_child_samples=5, subsample=0.555, colsample_bytree=0.715,
        random_state=42, n_jobs=-1, verbose=-1
    )
    lgb_model.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], callbacks=[lgb.early_stopping(50, verbose=False)])
    oof_lgb[valid_idx] = lgb_model.predict(X_va)
    print(f" ✔️ LightGBM Fold {fold+1} RMSE: {np.sqrt(mean_squared_error(y_va, oof_lgb[valid_idx])):.4f}")
    
    # ----------------------------------------------------
    # (B) XGBoost (기본 파라미터로 강건하게 세팅)
    # ----------------------------------------------------
    xgb_model = XGBRegressor(
        n_estimators=1000, learning_rate=0.05, max_depth=7,
        subsample=0.8, colsample_bytree=0.8, early_stopping_rounds=50,
        random_state=42, n_jobs=-1, verbosity=0
    )
    xgb_model.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], verbose=False)
    oof_xgb[valid_idx] = xgb_model.predict(X_va)
    print(f" ✔️ XGBoost Fold {fold+1} RMSE: {np.sqrt(mean_squared_error(y_va, oof_xgb[valid_idx])):.4f}")

    # ----------------------------------------------------
    # (C) CatBoost (기본 파라미터로 강건하게 세팅)
    # ----------------------------------------------------
    cat_model = CatBoostRegressor(
        iterations=1000, learning_rate=0.05, depth=7,
        random_seed=42, verbose=0
    )
    cat_model.fit(X_tr, y_tr, eval_set=(X_va, y_va), early_stopping_rounds=50, verbose=0)
    oof_cat[valid_idx] = cat_model.predict(X_va)
    print(f" ✔️ CatBoost Fold {fold+1} RMSE: {np.sqrt(mean_squared_error(y_va, oof_cat[valid_idx])):.4f}")

    # ----------------------------------------------------
    # (D) PyTorch 1D-CNN
    # ----------------------------------------------------
    train_seqs = [sequences[i] for i in train_idx]
    train_lbls = [y_tabular[i] for i in train_idx]
    valid_seqs = [sequences[i] for i in valid_idx]
    valid_lbls = [y_tabular[i] for i in valid_idx]
    
    train_ds = WaferDataset(train_seqs, train_lbls)
    valid_ds = WaferDataset(valid_seqs, valid_lbls)
    
    train_loader = DataLoader(train_ds, batch_size=128, shuffle=True)
    valid_loader = DataLoader(valid_ds, batch_size=128, shuffle=False)
    
    cnn_model = WaferCNN(num_features=len(sensors)).to(device)
    criterion = nn.MSELoss()
    # 194점 폭주를 막기 위해 LR을 0.003 -> 0.001로 줄이고 스케줄러 적용
    optimizer = optim.AdamW(cnn_model.parameters(), lr=0.001, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', patience=3, factor=0.5)
    
    best_cnn_loss = float('inf')
    best_preds = []
    epochs = 40 
    
    for ep in range(epochs):
        cnn_model.train()
        for bx, by in train_loader:
            bx, by = bx.to(device), by.to(device)
            optimizer.zero_grad()
            preds = cnn_model(bx)
            loss = criterion(preds, by)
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
        val_rmse = np.sqrt(val_loss)
        scheduler.step(val_rmse)
        
        if val_loss < best_cnn_loss:
            best_cnn_loss = val_loss
            best_preds = ep_preds
            
    oof_cnn[valid_idx] = best_preds
    print(f" ✔️ 1D-CNN Fold {fold+1} Best RMSE: {np.sqrt(best_cnn_loss):.4f}")


# =====================================================================
# 5. 메타 앙상블 (Stacking) 평가
# =====================================================================
print("\n" + "="*60)
print(" 🎯 최종 단일 모델 OOF 평가")
print("="*60)
print(f" LightGBM : {np.sqrt(mean_squared_error(y_tabular, oof_lgb)):.4f}")
print(f" XGBoost  : {np.sqrt(mean_squared_error(y_tabular, oof_xgb)):.4f}")
print(f" CatBoost : {np.sqrt(mean_squared_error(y_tabular, oof_cat)):.4f}")
print(f" 1D-CNN   : {np.sqrt(mean_squared_error(y_tabular, oof_cnn)):.4f}")

# 메타 피처 생성 (4개 모델 예측값 결합)
X_meta = np.column_stack([oof_lgb, oof_xgb, oof_cat, oof_cnn])

# 메타 모델 (Ridge) 최적화 및 평가
meta_model = Ridge(alpha=1.0)
meta_oof = np.zeros(len(y_tabular))

for train_idx, valid_idx in kf.split(X_meta):
    meta_model.fit(X_meta[train_idx], y_tabular[train_idx])
    meta_oof[valid_idx] = meta_model.predict(X_meta[valid_idx])

final_rmse = np.sqrt(mean_squared_error(y_tabular, meta_oof))
print("\n" + "="*60)
print(f" 🔥🔥🔥 최종 Stacking 앙상블 RMSE: {final_rmse:.4f} 🔥🔥🔥")
print("="*60)
print("가중치 (LGB, XGB, CAT, CNN):", np.round(meta_model.coef_, 3))
