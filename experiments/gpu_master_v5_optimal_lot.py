"""
V5 Optimal LOT Pipeline (우승팀 비급 적용 버전)
- 기존 V4/Master의 LOT_mean, LOT_std 강력한 로직 유지
- Target Clipping (이상치 제거)
- Missing Indicator 파생 변수
- Isotonic Regression (등회귀) 후처리
"""

import numpy as np
import pandas as pd
import warnings

# --- Machine Learning ---
from sklearn.model_selection import KFold
from sklearn.metrics import mean_squared_error
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.isotonic import IsotonicRegression
import lightgbm as lgb
from xgboost import XGBRegressor
from catboost import CatBoostRegressor

# --- Deep Learning (PyTorch) ---
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader

warnings.filterwarnings('ignore')

DATA_PATH = r'c:\Users\HP\Downloads\SK 하이닉스\Data\문제1(하)\train_data.csv'
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

print("🚀 [Phase 1] 데이터 로딩 및 분석가 10기 비급(Clipping, Missing) 적용")
df = pd.read_csv(DATA_PATH)
sensors = ['C1','C9','C11','C12','C15','C16','C17','C18','C25','C27',
           'C31','C32','C48','C52','C57','C58','C59','C60','C61','C62','C63']

wf_y = df.groupby('C64')['C65'].first()
wf_lot = df.groupby('C64')['C20'].first()
feat = pd.DataFrame(index=wf_y.index)

# 1. Target Clipping (분석가 10기 비급 1)
y_raw = wf_y.values
second_max_y = np.sort(y_raw)[-2]
y = np.clip(y_raw, a_min=None, a_max=second_max_y)
print(f" -> Target Clipping 완료 (Max값을 2번째 큰 값인 {second_max_y:.2f}로 보정)")

# 2. Missing Indicator 추가 (분석가 10기 비급 3)
missing_counts = df.groupby('C64')[sensors].apply(lambda x: x.isna().sum())
for s in sensors:
    if missing_counts[s].sum() > 0:
        feat[f'{s}_is_missing'] = (missing_counts[s] > 0).astype(int)

# LOT 피처 생성 (기존 강력한 로직 유지)
s4 = df[df['C7']==4].groupby('C64')[sensors].mean()
s4['C20'] = wf_lot
for s in ['C17','C63','C62','C61','C12','C16']:
    feat[f'LOT_mean_{s}'] = s4.groupby('C20')[s].transform('mean')
    feat[f'LOT_std_{s}']  = s4.groupby('C20')[s].transform('std')

feat['C17_x_C63'] = s4['C17'] * s4['C63']
feat['C12_x_C62'] = s4['C12'] * s4['C62']

X_all = feat.replace([np.inf, -np.inf], np.nan).fillna(feat.median()).fillna(0)
print(f" -> Tabular 파생 피처 생성 완료 (총 {X_all.shape[1]}개)")

# 시퀀스 데이터 생성 (CNN용)
df_sorted = df.sort_values(by=['C64', 'C7']).fillna(0)
raw_sequences = [df_sorted.groupby('C64').get_group(wid)[sensors].values for wid in wf_y.index]
all_seq_data = np.vstack(raw_sequences)
scaler_cnn = StandardScaler().fit(all_seq_data)
sequences = [scaler_cnn.transform(seq) for seq in raw_sequences]

kf = KFold(n_splits=5, shuffle=True, random_state=42)
final_oofs = {}

# ----------------- Tabular Models -----------------
print("\n[Phase 2] Tabular Models (LGBM, XGB, CAT) 최적 10개 피처 활용 학습")
best_10_features = [
    'LOT_mean_C17', 'LOT_std_C12', 'LOT_std_C61', 'LOT_mean_C16', 
    'LOT_mean_C61', 'LOT_std_C17', 'LOT_mean_C62', 'LOT_std_C63', 
    'LOT_mean_C63', 'LOT_std_C16'
]
X_top10 = X_all[best_10_features]

oof_lgb = np.zeros(len(y))
oof_xgb = np.zeros(len(y))
oof_cat = np.zeros(len(y))

for tr_idx, va_idx in kf.split(X_top10):
    X_tr, X_va = X_top10.iloc[tr_idx], X_top10.iloc[va_idx]
    y_tr, y_va = y[tr_idx], y[va_idx]
    
    # LGBM
    model_lgb = lgb.LGBMRegressor(n_estimators=1000, learning_rate=0.01, random_state=42, n_jobs=-1, verbose=-1)
    model_lgb.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], callbacks=[lgb.early_stopping(50, verbose=False)])
    oof_lgb[va_idx] = model_lgb.predict(X_va)
    
    # XGB
    model_xgb = XGBRegressor(n_estimators=1000, learning_rate=0.05, max_depth=5, random_state=42, n_jobs=-1)
    model_xgb.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], verbose=False)
    oof_xgb[va_idx] = model_xgb.predict(X_va)
    
    # CAT
    model_cat = CatBoostRegressor(iterations=1000, learning_rate=0.05, depth=5, random_seed=42, verbose=0)
    model_cat.fit(X_tr, y_tr, eval_set=(X_va, y_va), early_stopping_rounds=50, verbose=0)
    oof_cat[va_idx] = model_cat.predict(X_va)

final_oofs['LGBM'] = oof_lgb
final_oofs['XGB'] = oof_xgb
final_oofs['CAT'] = oof_cat

# ----------------- 1D-CNN -----------------
print("\n[Phase 3] 1D-CNN 학습 (시퀀스 스케일링 적용)")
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
            nn.Conv1d(num_features, 64, kernel_size=3, padding=1), nn.BatchNorm1d(64), nn.ReLU(),
            nn.Conv1d(64, 128, kernel_size=3, padding=1), nn.BatchNorm1d(128), nn.ReLU(), nn.AdaptiveAvgPool1d(1)
        )
        self.regressor = nn.Sequential(nn.Linear(128, 64), nn.ReLU(), nn.Linear(64, 1))
    def forward(self, x): return self.regressor(self.net(x.transpose(1, 2)).squeeze(-1)).squeeze(-1)

oof_cnn = np.zeros(len(y))
for fold, (train_idx, valid_idx) in enumerate(kf.split(sequences)):
    train_ds = WaferDataset([sequences[i] for i in train_idx], [y[i] for i in train_idx])
    valid_ds = WaferDataset([sequences[i] for i in valid_idx], [y[i] for i in valid_idx])
    train_loader = DataLoader(train_ds, batch_size=128, shuffle=True)
    valid_loader = DataLoader(valid_ds, batch_size=128, shuffle=False)
    
    cnn_model = WaferCNN(num_features=len(sensors)).to(device)
    optimizer = optim.AdamW(cnn_model.parameters(), lr=0.001)
    
    best_preds = []
    best_loss = float('inf')
    for ep in range(25):
        cnn_model.train()
        for bx, by in train_loader:
            bx, by = bx.to(device), by.to(device)
            optimizer.zero_grad()
            nn.MSELoss()(cnn_model(bx), by).backward()
            optimizer.step()
            
        cnn_model.eval()
        ep_preds = []
        val_loss = 0
        with torch.no_grad():
            for bx, by in valid_loader:
                bx, by = bx.to(device), by.to(device)
                preds = cnn_model(bx)
                val_loss += nn.MSELoss()(preds, by).item() * len(bx)
                ep_preds.extend(preds.cpu().numpy())
        if val_loss < best_loss:
            best_loss = val_loss
            best_preds = ep_preds
    oof_cnn[valid_idx] = best_preds
    print(f"  [CNN] Fold {fold+1} 완료")
final_oofs['CNN'] = oof_cnn

# ----------------- Meta & Isotonic -----------------
print("\n[Phase 4] Meta Stacking & Isotonic Regression (분석가 10기 비급 4)")
X_meta = np.column_stack([final_oofs['LGBM'], final_oofs['XGB'], final_oofs['CAT'], final_oofs['CNN']])
meta_model = Ridge(alpha=1.0)
meta_oof = np.zeros(len(y))

for train_idx, valid_idx in kf.split(X_meta):
    meta_model.fit(X_meta[train_idx], y[train_idx])
    meta_oof[valid_idx] = meta_model.predict(X_meta[valid_idx])

base_rmse = np.sqrt(mean_squared_error(y, meta_oof))
print(f" -> 등회귀 보정 전 메타 앙상블 RMSE: {base_rmse:.4f}")

iso_reg = IsotonicRegression(out_of_bounds='clip')
iso_oof = np.zeros(len(y))
for train_idx, valid_idx in kf.split(meta_oof):
    iso_reg.fit(meta_oof[train_idx], y[train_idx])
    iso_oof[valid_idx] = iso_reg.predict(meta_oof[valid_idx])

final_rmse = np.sqrt(mean_squared_error(y, iso_oof))
print("\n" + "="*60)
print(f" 🔥🔥🔥 최종 V5 (최적화+비급) RMSE: {final_rmse:.4f} 🔥🔥🔥")
print("="*60)
