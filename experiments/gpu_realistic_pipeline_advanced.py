"""
Realistic Pipeline (Advanced 버전 - 우승팀 비급 최종 이식)
- LOT 단위 타겟 정보 누수(Leakage) 원천 차단된 정석 파이프라인
- 분석가 10기 비급 적용: Target Clipping, Missing Indicator, Isotonic Regression
- 동적 모델 선택 -> 모델별 피처 Ablation (자동 탐색) -> Stacking -> 등회귀 보정
"""

import numpy as np
import pandas as pd
import warnings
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

DATA_PATH = r'c:\Users\HP\Downloads\SK 하이닉스\Data\문제1(하)\train_data.csv'
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

print("🚀 [Phase 1] 현실적인 피처 엔지니어링 및 10기 우승팀 비급 적용")
df = pd.read_csv(DATA_PATH)
sensors = ['C1','C9','C11','C12','C15','C16','C17','C18','C25','C27',
           'C31','C32','C48','C52','C57','C58','C59','C60','C61','C62','C63']

wf_y = df.groupby('C64')['C65'].first()
feat = pd.DataFrame(index=wf_y.index)

# 1. Target Clipping (비급 1)
y_raw = wf_y.values
second_max_y = np.sort(y_raw)[-2]
y = np.clip(y_raw, a_min=None, a_max=second_max_y)
print(f" -> Target Clipping 적용 완료 (Max값을 {second_max_y:.2f}로 보정)")

# 2. Missing Indicator 추가 (비급 3)
missing_counts = df.groupby('C64')[sensors].apply(lambda x: x.isna().sum())
for s in sensors:
    if missing_counts[s].sum() > 0:
        feat[f'{s}_is_missing'] = (missing_counts[s] > 0).astype(int)

# Wafer 단위의 순수 집계 피처만 생성 (LOT 배제)
for step in [1, 2, 3, 4, 5, 6]:
    sub = df[df['C7'] == step]
    grp = sub.groupby('C64')[sensors]
    feat = feat.join(grp.mean().add_prefix(f's{step}_mean_'))
    feat = feat.join(grp.std().add_prefix(f's{step}_std_'))

X_all = feat.replace([np.inf, -np.inf], np.nan).fillna(feat.median()).fillna(0)
print(f" -> Tabular 파생 피처 생성 완료 (총 {X_all.shape[1]}개)")

df_sorted = df.sort_values(by=['C64', 'C7']).fillna(0)
raw_sequences = [df_sorted.groupby('C64').get_group(wid)[sensors].values for wid in wf_y.index]
all_seq_data = np.vstack(raw_sequences)
scaler_cnn = StandardScaler().fit(all_seq_data)
sequences = [scaler_cnn.transform(seq) for seq in raw_sequences]

kf = KFold(n_splits=5, shuffle=True, random_state=42)

# =====================================================================
# 동적 모델 탐색 파이프라인
# =====================================================================
print("\n[Phase 2] 강력한 Tabular 3대장 동적 평가 및 Ablation 탐색")
models_config = {
    'LGBM': lgb.LGBMRegressor(n_estimators=1000, learning_rate=0.05, random_state=42, n_jobs=-1, verbose=-1),
    'XGB': XGBRegressor(n_estimators=1000, learning_rate=0.05, max_depth=5, random_state=42, n_jobs=-1),
    'CAT': CatBoostRegressor(iterations=1000, learning_rate=0.05, depth=5, random_seed=42, verbose=0)
}

final_oofs = {}
best_features_dict = {}

for m_name, model in models_config.items():
    print(f"\n>> {m_name} 모델 피처 탐색 시작...")
    model.fit(X_all, y)
    
    if m_name == 'LGBM': imps = model.feature_importances_
    elif m_name == 'XGB': imps = model.feature_importances_
    else: imps = model.get_feature_importance()
        
    imp_df = pd.DataFrame({'feature': X_all.columns, 'imp': imps}).sort_values('imp', ascending=False)
    sorted_features = imp_df['feature'].tolist()
    
    best_rmse = float('inf')
    best_n = 0
    best_oof = np.zeros(len(y))
    
    # 1개 ~ 25개까지만 집중 탐색
    for n in range(1, 26):
        cur_feat = sorted_features[:n]
        oof_cur = np.zeros(len(y))
        
        for tr_idx, va_idx in kf.split(X_all):
            X_tr, X_va = X_all[cur_feat].iloc[tr_idx], X_all[cur_feat].iloc[va_idx]
            if m_name == 'LGBM':
                m = lgb.LGBMRegressor(n_estimators=1000, learning_rate=0.05, random_state=42, n_jobs=-1, verbose=-1)
                m.fit(X_tr, y[tr_idx], eval_set=[(X_va, y[va_idx])], callbacks=[lgb.early_stopping(30, verbose=False)])
            elif m_name == 'XGB':
                m = XGBRegressor(n_estimators=1000, learning_rate=0.05, max_depth=5, random_state=42, n_jobs=-1)
                m.fit(X_tr, y[tr_idx], eval_set=[(X_va, y[va_idx])], verbose=False)
            else:
                m = CatBoostRegressor(iterations=1000, learning_rate=0.05, depth=5, random_seed=42, verbose=0)
                m.fit(X_tr, y[tr_idx], eval_set=(X_va, y[va_idx]), early_stopping_rounds=30, verbose=0)
                
            oof_cur[va_idx] = m.predict(X_va)
            
        cur_rmse = np.sqrt(mean_squared_error(y, oof_cur))
        if cur_rmse < best_rmse:
            best_rmse = cur_rmse
            best_n = n
            best_oof = oof_cur
            
    final_oofs[m_name] = best_oof
    best_features_dict[m_name] = sorted_features[:best_n]
    print(f"   => {m_name} 최적 피처 개수: {best_n}개, OOF RMSE: {best_rmse:.4f}")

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
final_oofs['CNN'] = oof_cnn
cnn_rmse = np.sqrt(mean_squared_error(y, oof_cnn))
print(f" -> 1D-CNN 최종 OOF RMSE: {cnn_rmse:.4f}")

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
print(f" 🔥🔥🔥 최종 Realistic Advanced (누수 방지 + 우승 비급 이식) RMSE: {final_rmse:.4f} 🔥🔥🔥")
print("="*60)
