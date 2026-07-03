# Optuna Hyperparameter & Feature Selection Report

This document contains the detailed results of the 4 ML pipelines, including selected features and optimal hyperparameters.

## gpu_master_ablation_ensemble_optuna_v2.py

**Final Meta-Stacking RMSE:** `33.1391`

### LGBM
- **OOF RMSE:** `33.1345`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.09636965173469464, 'num_leaves': 101, 'max_depth': 10, 'subsample': 0.6766055411746777, 'colsample_bytree': 0.8967081627344178}
  ```
- **Selected Features:** 
  ```python
  ['LOT_mean_C61', 'LOT_std_C12', 'LOT_std_C17', 'LOT_mean_C62', 'LOT_mean_C16', 'LOT_mean_C63', 'LOT_std_C61', 'LOT_mean_C17']
  ```

### XGB
- **OOF RMSE:** `37.4823`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.05813085894068061, 'max_depth': 7, 'subsample': 0.9992159534165389, 'colsample_bytree': 0.7722343936134848}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 'LOT_mean_C17', 'C17_x_C63', 's1_mean_C61', 'LOT_mean_C12', 'LOT_mean_C62', 'LOT_std_C17', 'LOT_std_C63', 's4_mean_C17', 's4_std_C32', 'LOT_mean_C61', 'LOT_std_C61', 's1_mean_C12', 'LOT_mean_C16', 'LOT_std_C12', 'LOT_mean_C63', 'LOT_std_C16', 'LOT_std_C62']
  ```

### CAT
- **OOF RMSE:** `37.6119`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.087710408126015, 'depth': 8, 'l2_leaf_reg': 0.03923254543984053}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 's4_mean_C12', 's1_mean_C12', 'C17_x_C63', 'LOT_mean_C17', 's1_mean_C61', 'LOT_mean_C12', 'LOT_std_C17', 'LOT_mean_C62', 'LOT_mean_C61', 'LOT_mean_C16', 'LOT_mean_C63', 'LOT_std_C12', 'LOT_std_C61', 'LOT_std_C62', 'LOT_std_C16', 'LOT_std_C63', 's6_mean_C61']
  ```

---

## gpu_master_v5_optimal_lot_optuna_v2.py

**Final Meta-Stacking RMSE:** `33.4319`

### LGBM
- **OOF RMSE:** `33.2721`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.07317315611886971, 'num_leaves': 132, 'max_depth': 10, 'subsample': 0.853135480771314, 'colsample_bytree': 0.5346086478009537}
  ```
- **Selected Features:** 
  ```python
  ['LOT_std_C12', 'LOT_mean_C61', 'LOT_std_C17', 'LOT_mean_C16', 'LOT_mean_C62', 'LOT_mean_C12', 'LOT_mean_C17', 'LOT_mean_C63', 'LOT_std_C16', 'LOT_std_C63']
  ```

### XGB
- **OOF RMSE:** `37.5623`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.08092499713010479, 'max_depth': 6, 'subsample': 0.7924032382277734, 'colsample_bytree': 0.7748857195829583}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 'LOT_mean_C17', 'C17_x_C63', 's1_mean_C61', 'LOT_mean_C12', 'LOT_mean_C62', 'LOT_std_C17', 'LOT_std_C63', 'LOT_mean_C61', 's1_mean_C12', 's4_std_C32', 'LOT_std_C61', 's4_mean_C17', 'LOT_mean_C16', 'LOT_std_C16', 'LOT_std_C62', 'LOT_std_C12', 'LOT_mean_C63']
  ```

### CAT
- **OOF RMSE:** `37.4986`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.07477598410729841, 'depth': 8, 'l2_leaf_reg': 0.0019407615845090263}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 's4_mean_C12', 's1_mean_C12', 'C17_x_C63', 'LOT_mean_C17', 's1_mean_C61', 'LOT_mean_C12', 'LOT_std_C17', 'LOT_mean_C62', 'LOT_mean_C16', 'LOT_mean_C61', 'LOT_std_C12', 'LOT_mean_C63', 'LOT_std_C62', 'LOT_std_C61', 'LOT_std_C16', 'LOT_std_C63', 's6_mean_C61']
  ```

---

## gpu_realistic_pipeline_advanced_optuna_v2.py

**Final Meta-Stacking RMSE:** `76.1223`

### LGBM
- **OOF RMSE:** `79.1609`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.02927781869402385, 'num_leaves': 50, 'max_depth': 10, 'subsample': 0.997420337122438, 'colsample_bytree': 0.8830696201564628}
  ```
- **Selected Features:** 
  ```python
  ['s4_mean_C17', 's4_std_C63', 's4_mean_C25', 's4_std_C25', 's1_mean_C61', 's1_mean_C62', 's4_std_C17', 's4_std_C27', 's6_mean_C62', 's4_mean_C9', 's4_mean_C18', 's1_std_C25', 's4_std_C9', 's4_std_C18', 's4_mean_C63', 's1_mean_C25', 's4_std_C59', 's4_std_C58', 's4_mean_C27', 's4_mean_C58', 's6_mean_C61', 's6_mean_C25', 's4_mean_C61', 's4_std_C11']
  ```

### XGB
- **OOF RMSE:** `77.5791`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.022559325507410407, 'max_depth': 8, 'subsample': 0.882001808170509, 'colsample_bytree': 0.7726079179714082}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 's1_mean_C61', 's4_std_C32', 's4_std_C1', 's4_mean_C17', 's6_std_C17', 's1_mean_C12', 's4_std_C17', 's4_mean_C25', 's1_mean_C62', 's6_mean_C61', 's6_mean_C9', 's4_mean_C11', 's4_std_C31', 's5_mean_C17', 's4_mean_C31', 's4_mean_C62', 's4_std_C62']
  ```

### CAT
- **OOF RMSE:** `78.0185`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.07705061832221996, 'depth': 7, 'l2_leaf_reg': 0.007939164491520713}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 's1_mean_C12', 's4_mean_C12', 's4_mean_C17', 's1_mean_C61', 's4_std_C32', 's6_mean_C61', 's4_std_C17', 's4_mean_C25', 's1_mean_C62', 's4_mean_C63', 's6_std_C17', 's4_std_C63', 's1_mean_C25', 's1_mean_C17', 's6_mean_C17', 's6_mean_C62', 's4_mean_C62', 's6_mean_C9', 's4_mean_C11']
  ```

---

## gpu_realistic_pipeline_basic_optuna_v2.py

**Final Meta-Stacking RMSE:** `76.3816`

### LGBM
- **OOF RMSE:** `79.0202`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.022576072241195306, 'num_leaves': 113, 'max_depth': 10, 'subsample': 0.8188821066289229, 'colsample_bytree': 0.8507574470681353}
  ```
- **Selected Features:** 
  ```python
  ['s4_mean_C17', 's4_std_C63', 's4_mean_C25', 's1_mean_C62', 's1_mean_C61', 's4_std_C25', 's6_mean_C62', 's4_std_C27', 's4_mean_C9', 's4_std_C17', 's1_std_C25', 's1_mean_C25', 's4_std_C9', 's4_mean_C18', 's4_std_C58', 's4_mean_C63', 's6_mean_C61', 's4_mean_C27', 's4_std_C18', 's4_std_C59', 's4_std_C60', 's6_mean_C25', 's4_mean_C61', 's6_mean_C9', 's4_std_C11']
  ```

### XGB
- **OOF RMSE:** `77.8738`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.025303687903090486, 'max_depth': 7, 'subsample': 0.6426405029559086, 'colsample_bytree': 0.8343528208616948}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 's1_mean_C61', 's4_std_C32', 's4_std_C1', 's4_mean_C17', 's6_std_C17', 's1_mean_C12', 's4_std_C17', 's4_mean_C25', 's6_mean_C61', 's1_mean_C62', 's6_mean_C9', 's4_std_C31', 's4_mean_C11', 's4_mean_C31', 's5_mean_C17', 's4_mean_C62']
  ```

### CAT
- **OOF RMSE:** `77.9859`
- **Best Parameters:** 
  ```json
  {'learning_rate': 0.08124307178916118, 'depth': 7, 'l2_leaf_reg': 0.6102864099388874}
  ```
- **Selected Features:** 
  ```python
  ['s6_mean_C12', 's1_mean_C12', 's4_mean_C12', 's4_mean_C17', 's1_mean_C61', 's4_std_C32', 's6_mean_C61', 's4_std_C17', 's4_mean_C25', 's1_mean_C62', 's6_std_C17', 's4_mean_C63', 's4_std_C63', 's1_mean_C25', 's1_mean_C17', 's4_mean_C62', 's4_std_C1', 's6_mean_C9', 's6_mean_C62', 's4_mean_C11', 's6_mean_C17']
  ```

---

