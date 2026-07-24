# DRAM Process Integration 이해 — 개념 노트

> 출처 문서: `dram_process_integration` (이주학TL, SK하이닉스 DRAM PTE).
> provenance: `concept_note:claude` (슬라이드 텍스트의 공정 정의·엔지니어링 고려사항 정리 + 표준 공정 지식. 그림 원본은 로컬에만).
> 📖 약어·전문용어 설명: [`_glossary_dram.md`](../_glossary_dram.md)
> **범위**: I. DRAM 구조 · II. DRAM 동작 원리 · III. DRAM Process Flow.
> ⚠️ I·II(구조/동작)는 [`dram_soja_ihae_concept_note.md`](../dram_soja_ihae/dram_soja_ihae_concept_note.md)와 공통 — 여기서는 **III. Process Flow의 단계별 상세·엔지니어링 고려사항**을 중점 정리(이 덱의 고유 가치).

---

## I. DRAM 구조 (요약)

- **재료**: Wafer = 단결정 Si(모래 규소 → 용광로 → 잉곳 → Cutting/Polishing). 직경 300mm(12인치), 두께 775±25μm. *(Wafer는 SK hynix가 제조하지 않음 — 외부 조달)*.
- **4대 구성요소**:
  1. **Word Line(WL)**: Access Tr 게이트 On/Off 제어, SN High Data보다 승압 전원(VPP), Poly-Si(또는 WSi₂, W).
  2. **Bit Line(BL)**: Data Transfer Line, Read/Write 공용, **Half Vcore precharge(전력 절감)**.
  3. **Access Transistor**: 스위치용 NMOS 1개, Refresh 특성 위해 **High Vt**.
  4. **Capacitor**: Data 저장(SN Charge량), Refresh 필요.
- **3대 소자 특성**: PN Junction(전기 절연) / MOS-C(전하 저장) / MOSFET(Gate로 S-D 전류 On/Off 스위치).

## II. DRAM 동작 원리 (요약)
- **동작 Bias**: WL On=VPP/Off=VBBW, BL Write=VCORE/VSS(D1/D0)·Access=Charge sharing·Pre-charge=VBLP=VCORE/2, Well=VBB(negative). (ex. LPDDR4).
- **Data**: '0'=전자(-) 추가→Lower Potential(Vss), '1'=전자 제거(+)→Higher Potential(Vcore).
- **Read(Sensing)**: Cell Tr On→SN이 BL(S/A 연결)과 접속→전하분배로 BL potential ΔV 변화→BLSA 감지·증폭·출력.
- **Sensing Noise**: BL total Cap 성분들이 charge sharing/sensing 중 **Capacitor Coupling**으로 노이즈 유발.
- **Refresh**: Junction Leakage로 소실 전 재기록(7.8μs/64ms/8K).

---

## III. DRAM Process Flow ★이 덱의 핵심

### 전체 공정 순서 (12단계)
| 그룹 | 단계 | 목적 |
|---|---|---|
| **Transistor** | 1) ISO | Active/ISO 지역 구분 |
| | 2) Well | MOSFET Well 형성 |
| | 3) Gate | Cell Word Line 형성 |
| | 4) S/D | Cell Junction 형성 |
| **Bit Line** | 5) BLC | S/D ↔ BL 연결 Contact |
| | 6) BL | Cell BL 형성 |
| **Capacitor** | 7) SNC | S/D ↔ SN 연결 Contact |
| | 8) SN | Cap 하부전극 형성 |
| | 9) 유전막 & Plate | Cap 유전막·상부전극 |
| **MLM** | 10) M1C | 회로 배선 연결 |
| | 11) M1~ | 외부 회로 구성 |
| | 12) Passivation | Test/PKG 시 Chip 내부 보호 |

→ 이후 Wafer TEST. (각 단계 = Litho→Etch→Thin film/Diffusion→CMP/Clean 조합)

### 1. ISO (Isolation) — STI
- **Si-Substrate를 Trench로 파 Active 간 분리**(Shallow Trench Isolation). Isolation material: SiO₂, Si₃N₄.
- 흐름: ISO Hard Mask → Litho → **ISO Etch** → **ISO Gap-Fill**(빈 곳 채움).
- **엔지니어링 고려**:
  - Isolation 실패 시 **Cell-to-Cell Leakage**.
  - Si Etch 후 **Dangling Bond 주의**.
  - Peri Tr은 **STI Active spacing에 따라 Stress 변화**.

### 2. Well & LDD
- Litho → Cell Well(p-type) & LDD(n-type) implant(Diffusion) → CW imp PR Strip(Etch).

### 3. Cell Gate (BG, Buried Gate)
- 흐름: BG Hard Mask → Litho → **BG Etch** → **BG Oxidation** → **BG electrode & Capping Dep**. (Litho: BG Partition Mask Nega-SPT + BG CUT Mask).
- **원리**: Si(ISO)에 BG를 판 후 O(oxidation)·M(metal 전극) 형성 → Cell MOSFET 형성.
- **엔지니어링 고려(critical)**:
  - 분리 Mode(Vbbw 인가): 완전 절연체 아니므로 **Leakage 제어** 필요.
  - 연결 Mode(Vpp 인가): 완전 도체 아니므로 **낮은 저항** 필요.
  - → **Physical 분석 불가능한(눈에 안 보이는) critical 품질 불량** 영역.

### 4. BLC (Bit Line Contact)
- 흐름: Litho → BLC Etch → BLC Poly(Diffusion) → Capping Dep.
- **원리**: Cell Tr ↔ 도체 BL을 수직(vertical) 연결.
- **엔지니어링 고려**:
  - **Doped Poly 사용 → seam 발생 주의**.
  - 아래 WL 전극/인접 SNC 전극과 닿지 않도록 **Subloss 관리**.
  - 후속 Peri GOX 공정 시 Cell Mat 손상 방지 Blocking 중요 → (그래서 **Peri Gate Etch와 BL Etch 분리**).

### 5. BL (Bit Line)
- 흐름: Litho → BL Etch → BL Spacer Formation → ILD(Inter Layer Dielectric) Dep.
- **엔지니어링 고려**:
  - **NON Spacer로 Cb 최소화**.
  - BLC Poly Etch Profile(B-ISO) 확보 → CPS Scheme.
  - **BL Etch 시 Si 드러나는 위치에 따라 tREF(refresh) 열화(BIRD)**.
  - BL(도체)·Spacer OX 외 영역은 Nitride로 채움.

### 6. SNC / SNC2 (Storage Node Contact)
- **SNC 흐름**: SNC Hard Mask → Litho → SNC Etch → SNC Separation → SNC SP Etch → SNC Plug Poly Dep.
- **SNC 원리**: Cell Tr ↔ SC2(W)을 Poly-Si로 연결, **Ohmic Contact(Heavily Doped Poly)**.
- **SNC 고려**: Subloss·SNC Open에 따라 **Ph out-diffusion 변화**, BL/BLC와의 **SAC 주의**, **SNC-SNC seam & Poly Void 주의**.
- **SNC2**: SN 안정성 위해 SC2(W)를 **Honeycomb**으로 변형. Cell SC2(W)와 M0 한 번에 Etch, Peri Si Contact에 **Co Silicide**, PMOS S/D **PAI**(EOR·Slit Contact 결정 확인), Honeycomb 목침 불량(SPT 전환으로 감소).

### 7. Capacitor (SN → 유전막 → Plate)
- **형성 고려**:
  - **Aspect Ratio(A/R) 및 Step Coverage 확보** → Capacitance·Dielectric Strength.
  - **Cs(ΔV) ↔ Cap Leak Trade-off**.
  - Honeycomb + NFC에 의한 **SN Bending/Leaning & NFC Crack**.
  - **Edge에서의 PM 주기(Focus Ring)** ← *(식각 챔버 소모품 — 장비 매뉴얼/에러 KB(error_manual)의 Focus Ring PM과 연결)*.

### 8. MLM (Multi Layer Metallization)
- M1 = Damascene + Cu Electroplating, M2 = Dual Damascene. Cu(1.7μΩ·cm) < Al(3.0μΩ·cm), Low-K(κ~2.0) vs SiO₂(κ=4.0)로 RC 지연↓. (H-passivation 고려).

---

### 부록: 신뢰도 및 KB 연결
- 표준 DRAM 공정 흐름(STI·BG·BLC·BL·SNC·Capacitor·MLM/Damascene)은 업계 표준 — 검증됨.
- 사내 공정 약어·Scheme(BIRD·CPS·SC2·NFC·SAC·PAI·EOR 등)는 슬라이드 정의 우선.
- **KB 교차 연결**: Capacitor의 "Focus Ring PM", ISO/BG의 식각·plasma 관련 이슈는 **error_manual(RIE 장비 매뉴얼)** 및 process_knowledge와 연결되는 지점 — 검색 시 상호 참조 유용.
