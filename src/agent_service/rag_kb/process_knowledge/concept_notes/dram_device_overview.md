# DRAM 소개·구조·동작·공정 개요 — 개념 노트

> 출처 문서: `dram_soja_ihae` (이주학TL, SK하이닉스 DRAM PTE) — 실제 내용은 "DRAM Process Integration 이해" 개론.
> provenance: `concept_note:claude` (표준 DRAM/공정 지식 기반, 그림 원본은 로컬에만).
> 📖 약어·전문용어 설명: [`_glossary_dram.md`](../_glossary_dram.md)
> 목차: I. DRAM 소개 · II. DRAM 구조 및 동작 원리 · III. DRAM Process 소개 · IV. Process Integration.

---

## I. DRAM 소개

### 1. 메모리 계층 (Memory Hierarchy)
- **폰 노이만 아키텍처**: 클록 신호에 맞춰 CPU·메모리가 순차 동작. 데이터/명령어 흐름 규칙 정의.
- **계층**: 레지스터 → 캐시(SRAM) → 주기억(DRAM) → 보조기억(SSD/HDD). 위로 갈수록 빠르고 비쌈/작음.
- **폰 노이만 병목**: CPU–메모리 단일 통로 직렬 처리 → 데이터↑ 시 지연. 대안 = **뉴로모픽**(뉴런마다 연산+메모리 분산).

### 2. DRAM 정의와 특징
- **DRAM = Dynamic Random Access Memory**: 임의 번지를 동일 시간에 R/W 가능(Random Access), 커패시터 전하가 새어 **주기적 재기억(Refresh) 필요**(Dynamic).
- **DRAM vs SRAM**: DRAM=1T1C(고밀도·저가·Refresh 필요), SRAM=6T(고속·저밀도·Refresh 불필요, 캐시용).

### 3. 역사
- **1947 트랜지스터**(Shockley·Brattain·Bardeen@Bell, 1956 노벨상), **1960 MOSFET**(Dawon Kahng@Bell).
- **1966 Dr. Robert Dennard(IBM) — 1-Transistor DRAM 발명**.
- **1970 1T1C DRAM 칩**(4Kb, address multiplexing, VDD 11.4~12.6V, access 300ns, refresh 2ms).

### 4. 성장과 한계
- **DRAM 가격**: 10년에 ~1/100. 단, 20nm대(2012~) 이후 둔화 — **EUV 노광 지연 + 커패시터 공정 A/R(Aspect Ratio) 난이도**.
- **무어의 법칙**(고든 무어, 24개월 2배; 하우스 18개월; 삼성 황의 법칙 1년 2배) — 2016년 이후 발열·집적·비용 문제로 한계.

---

## II. DRAM 구조 및 동작 원리

### 1. Chip Architecture
- **(1) Cell** = **1 Tr + 1 Cap** (데이터 저장). **(2) SWD**(Sub Word Driver, 스위치 선택). **(3) BLSA**(Bit Line Sense Amp, 데이터 증폭). **(4) Peri**(주변 회로).
- **주요 배선**: **WL**(Word Line, 게이트 제어), **BL**(Bit Line, 데이터 통로), **PL**(Plate, Cell Cap 상부전극), **Well**.
- **Access Tr 게이트 제어**: On = **VPP**(승압), Off = **VBBW**(음의 워드 오프 전압). 기판 VBB(negative bias). Data "0" = 전자(-) 추가.

### 2. 동작 (Operation)
- **기본**: WL로 선택된 Cell Tr을 On → BL로 Cell Cap에 **Write/Read** (0 or 1). 저장은 Higher Potential(Vcore).
- **Read (Sensing)**:
  - **Cs** = Storage Node(SN) Cap, **Cb** = Cell 구조 기생 Cap(BL 측).
  - Cell 선택→Tr on→SN이 S/A 연결된 BL과 접속. SN 전하가 BL로 흘러 **전하 분배(charge sharing)** → BL potential 변화 **ΔV = (Cs/(Cs+Cb))·(Vcore−Vpre)** 발생.
  - BLSA가 ΔV를 감지·증폭 → 데이터 출력. → *(Read 1/0 sensing 그림)*.
- **ΔV 확보가 핵심** → **Cs↑, Cb↓** 필요.

### 3. 커패시터 (Storage Node Cap, Cs)
- ΔV↑ 위해 Cs 확보. 미세화로 면적↓ → **High-K 유전체**로 EOT(등가산화막두께) scaling.
- 구조: **SIS → MIM(Metal-Insulator-Metal)** 전환 — poly depletion(tox' = tox + dep/3, ~15Å) 제거.
- High-K는 누설↑ 우려 → 밴드다이어그램/누설밀도 vs EOT trade-off 관리.

### 4. BL Cap (Cb)
- Cb는 ΔV를 희석 → 작을수록 유리. **Conventional 8F² (folded BL)** 구조.

### 5. Refresh
- **정의**: DRAM 셀 전하가 누설(Junction Leakage 등)로 사라지기 전에 다시 써주는 동작(= Read/Write와 동일, Active/Pre-charge).
- Row Address 선택 WL의 모든 Cell을 S/A로 증폭·재기록.
- **주기 7.8μs, 64ms 동안 8K(WL 수)회 수행**.

---

## III. DRAM Process 소개 (Unit Process)

**단위 공정 7단계 (덮고→깎고→반복)**:
1. **덮고 (Diffusion / Thin Film)** — 박막 증착.
2. **Patterning (Photo)** — 원하는 크기 패턴을 원하는 위치에.
3. **깎고 (Etch)**:
   - **Wet Etching**: 산성 용액에 웨이퍼 침지, Film별 chemical 선택.
   - **Dry Etching**: 진공 챔버에 gas 주입·power 인가 → **플라즈마**로 물리/화학 식각. (Etchback = P/R 없이 전면 식각).
4. **씻고 (Clean)** — 식각 잔류물·이물 chemical 제거. (P/R Strip = O2 gas dry etch로 감광막 제거).
5. **다시 덮고·평탄화 (CMP, Chemical Mechanical Planarization)** — 평탄화/분리(isolation).
6. **이온 주입 (Ion Implantation)** — 이온을 고전압 가속해 target 내부에 불순물 주입.
7. **반복**.

**전체 흐름**: Wafer 투입 → In-line Process(Photo·Etch·Thin film·Diffusion·C&C) → Wafer Test → PKG Process → PKG Test → Module 제작·출하.

---

## IV. Process Integration (P.I.)

### 1. Scaling
- **Wafer Size↑**(직경 ×1.5 → chip 수↑). **Scaling factor ~1/0.7 ~ S ~ √2** 세대 전환.
- 목표: **Low Power · High Density · High Speed + Low Price**.
- **집적도 향상: 8F² → 6F² → 4F²** (F=최소 feature). Patterning 난이도가 병목.

### 2. Lithography 기술
- **ArF Immersion**(액침) 돌파. F<40nm에서 **SADP**(Self-Aligned Double Patterning — litho backbone을 spacer화·제거해 pitch 분할), **SAQP**(Quadruple)로 확장.

### 3. 주요 공정 단계 (Cell 형성)
- **ISO(Isolation)**: STI(Si-Substrate를 Trench로 파 Active 간 분리) / LOCOS. ISO Hard Mask→Etch→Gap-Fill→Wall Oxidation. Cell Well(p) & LDD(n) implant.
- **Cell Gate (BG, Buried Gate)**: BG Hard Mask→ETCH→oxidation→electrode & Capping Dep.
- **BLC (Bit Line Contact) / BL**: BLC Etch→Poly→Capping; BL Etch→Spacer→ILD(Inter Layer Dielectric).
- **SNC (Storage Node Contact)**: SNC Hard Mask→Etch→Separation→Plug Poly Dep.
- **Capacitor**: Storage node cap 형성(High-K/MIM).
- **MLM (Multi Layer Metallization)**: M1 = Damascene + Cu Electroplating, M2 = Dual Damascene. Cu(1.7μΩ·cm) < Al(3.0μΩ·cm), Low-K(κ~2.0) vs SiO₂(κ=4.0)로 RC 지연↓.

### 4. PI(Process Integrator)의 역할
- 시장 요구 제품 개발 위해 **Unit 공정 Target 제시·관리** → 상품화. (공정 Target 설정/관리, 제품 개발 Target·품질 관리).

---

### 부록: 신뢰도
- 표준 DRAM 구조·동작·공정 지식(1T1C, ΔV 전하분배, Refresh 7.8μs/64ms/8K, 8F²→4F², SADP/SAQP, damascene Cu 등)은 교과서/업계 표준 — 검증됨.
- 사내 배선/전압 명명(VPP·VBBW·VBB·BLSA·SWD 등)은 슬라이드 정의 우선.
