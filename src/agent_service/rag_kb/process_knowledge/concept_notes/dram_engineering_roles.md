# 소자 직무 및 업무 프로세스 — 개념 노트

> 출처 문서: `dram_jikmu_process` (이주학TL, SK하이닉스 DRAM PTE).
> provenance: `concept_note:claude` (슬라이드 텍스트 정의 + 반도체 업무 표준 지식. 사내 조직·툴·약어는 슬라이드 정의 우선, 그림 원본은 로컬에만).
> 📖 약어·전문용어 설명: [`_glossary_dram.md`](../_glossary_dram.md)
> **범위**: I. Process Integration 업무 · II. Layout & Design Rule 업무 · III. Device 업무 · IV. Fail Analysis 업무 · V. DRAM 구조/동작 · VI. DRAM Process.
> ⚠️ V·VI장은 [`dram_soja_ihae_concept_note.md`](../dram_soja_ihae/dram_soja_ihae_concept_note.md)의 II·III장과 동일 — 여기서는 **직무·업무 프로세스(I~IV)** 위주로 정리.

---

## I. Process Integration(PI) 업무

### 1. PI의 정의·역할
- **PI = DRAM 집적 공정 아키텍처(Architecture)를 설계**하는 직무. "Integration = 통합" — 공정·설계·Device를 통합해 고객/회사 만족 구현.
- 핵심 역할 4가지:
  1. 시장 경쟁력·개발 난이도를 고려한 **Tech Scaling**, 투자/제조비용 최소·공정 마진 최대가 되도록 **공정 설계**.
  2. 가공 Wafer의 **전기적 특성(EPM)·동작 특성(Wafer Test)** 검증 → 불량·완성도 확인 → 지속 개선으로 수율/품질 확보.
  3. 공정 한계 + 전기 특성 평가 종합 → **Design Rule을 설계팀에 제공**.
  4. Wafer 전 공정 결과를 관리하고 정해진 시간 내 완료되도록 관리.
- **"무한 책임&권한"**: photo/etch/imp/CLN/ThinFilm/CMP/Diff/Metal 전 단위공정 + Device + 제품특성 이해 필요.

### 2. 수율 분석 Sequence (PI 일과)
- **수율 열화 Trend 발생 → ①Big Data Mining → ②Spotfire 연계분석 → ③JMP 통계분석 → Inline 방어선 도출 → 수율 효과 파악**.
- Inline Para 도출 & 최적 Target 설정 → 개선 조건 진행 요청 → Inline 효과 파악.
- 예: OWT vs Inline 연계분석(CBL Site별 Real Cell OL, BLSNC Short Fail Window).

### 3. 품질 분석 Sequence
- **품질 불량 발생 Report → 연계분석/AUF/TEM 분석 → TF 운영·미팅 소집 → 개선 Item 도출 → PCCB Pass → Inline Monitoring Set-up**.
- 예: SNC Weak Open @ ISO Attack (Wafer Edge worse) → Active Attack 개선 → Trend 대폭 개선.
- **PCCB** = 공정변경 심의/승인 게이트(Qualification), **TF** = Task Force 협업조직.

### 4. 협업
- 유관 부서: 제조/기술(PI·PTE·FA·Device·Furnace·Etch·Cleaning·DA), 개발사업(PMD·PE·PDF), 미래기술연구원(PI·공정DTC·Diffusion) 등 다부서 협업. (SAC 모듈 미팅으로 Para 현실화 협의).

---

## II. Layout & Design Rule 업무

### 1. Design Rule (DR)
- **정의**: 공정 능력 한계를 고려해 반드시 지켜야 하는 설계 규정.
  - **LDR(Layout Design Rule)**: "크기" 규정.
  - **EDR(Electrical Design Rule)**: "전기적 특성" 규정 — 각 Layer의 저항(Rs, Rc), Dielectric BV, Capacitance 표준화·정량 정의(설계 시뮬레이션용 Rs/Rc/BV/CAP).
- **LDR 역할**: DR Integration(Schematic→Layout), DB Integration(Layout→Mask).

### 2. Misalign & Photo Key
- **Misalignment 인자**: Wafer(구부러짐·Shift), Reticle(Lens 조사 시 사이즈 감소·미세 Rotation).
- **Photo Key**:
  - **Wafer Align Key**: MASK를 Wafer에 정렬(장비별 ASML/Canon/Nikon). Line/Space 패턴, 정렬 시 CD 균일.
  - **Overlay Vernier**: 하부·상부 Layer 간 overlay 틀어짐 측정.

### 3. Alignment / Align Tree
- **Align**: 하부 Layer와의 정렬 방식 선정. Layer 간 관계 고려해 **SAB 최소화**로 Process Margin 개선. X/Y 독립 설정 가능.
- **DAA(Direct Align Accuracy)**: 기준 layer A에 align하는 B가 A 정중심 대비 틀어질 수 있는 정도(노광장비 spec으로 사전 규정).

### 4. CD & CDU
- **CD(Critical Dimension)**: 정확한 크기. 1 Pitch = Line + Space. **CD-SEM**(가속전압 <1kV, low vacuum, 자동 측정)으로 측정.
- **CDU(CD Uniformity)**: TCDU = √(BCDU² + FCDU² + WCDU²) (Between/Field/Within).

### 5. SAB (Separation of A to B) 계산 ★핵심 실무
- **정의**: 상·하부 Layer 간 align이 어긋날 수 있는 확률적 수치. 두 Layer가 최소한 떨어져야(또는 포함해야) 하는 Layout 마진.
- **적용 Case**: ①Overlap(연결 위해 >SAB Inner-placing) ②Separation(분리 위해 >SAB Outer-placing) ③Implant Layer(thermal Diffusion Factor 감안).
- **계산식**: SAB = √(D² + D'² + T² + T'²) 형태 — D=DAA(overlay target), T=상부 CD tolerance, T'=하부 CD tolerance.
- **Design Rule 추출**:
  - Implant: DR = SAB + IMP Tilt + CD Bias(PR Slope) + Dopant Diffusion Length.
  - Contact: DR = SAB + CD Bias(Bottom Slope) + CD Bias(Top Widening).
  - Line & Space: DR = SAB + CD Bias(Slope E/T).
- **Overlap Margin** = Layout Design − 상부 CD 감소 + 하부 CD 감소 − SAB. (예제: BLC2_ISO = 40 − 3 + 1 − 20 = 18nm).
- **용어**: **PD(Pattern Dummy)** = 패터닝 도움 위해 패턴 주변에 형성하는 구조체. **MoC(Metal 0 Contact)** = Tr의 Active·Gate를 M0 배선에 연결하는 Contact.

### 6. Test Pattern
- **정의**: Main Chip 동작 특성을 예측/확인하려고 소자·공정 Issue를 성분별로 세분화해 전기 측정 가능하게 만든 모듈.
- 용도: 공정 적절성 파악, DR Verify, Device 특성(Speed·Refresh·Leakage) 예측, LINE 공정 안정도 파악.

---

## III. Device 업무

### 1. 역할
- **Cell/Peri Transistor 특성 확보** — 설계용 Tr target 제시, 양산 소자 margin 확보, EDR·Tr 특성 개선/유지(Rc·Rs 개선, Cap trend 관리).

### 2. 소자 분류 (참고)
- **수동소자(Passive)**: 저항(전류 방해·전위차), 커패시터(전압 급변 억제·주파수 반비례 저항·필터), 인덕터(전류 급변 억제·주파수 비례 저항). Diode(단방향 전류).
- **능동소자(Active)**: BJT, MOSFET — 증폭·스위칭.
- **CMOS**: P채널·N채널 MOSFET을 전원 간 직렬, 게이트 공통 입력·드레인 공통 출력.

### 3. Memory Requirements (MOSFET 요구 특성)
- **① On 특성**: High Speed = High On Current (cf. Ring Oscillator Delay).
- **② Off 특성**: Low Power = Low Off Current.
- **③ Low Cost** — DRAM은 Cost가 좌우 → **Scaling!**

### 4. DRAM Chip Architecture (면적 비중)
- **Cell (50~60%)**: Cell Transistor.
- **Core (20~30%)**: BLSA(sensing), Cell Capacitor, Control Logic, SWD.
- **Peripheral (20~30%)**: WL/BL Contacts, Interface, Voltage Generator.
- **EPM(Electrical Parameter Monitor)**: 소자 전기특성 카탈로그(→ device_physics 노트 IV장 EPM 상세 참조).

---

## IV. Fail Analysis(FA) 업무

### 1. 역할 (3대 업무)
- **I. 수율 개선**: 완제품 중 고객 제공 수량 Maximize. Wafer 수율(WT Cum/WT1H/cFTA/FTA), Package 수율(PKG Cum/T3H/T3C/PDA), Module 수율(MMT/ET/AT/ARS).
- **II. 제품 개발**: Inline Baseline Setup, 개발 수율 목표 달성, 내부 인증(Qualification), Issue 해결 — 관련 인자 도출·불량분석·Feedback.
- **III. 품질 개선**: 자사 내부 품질(신뢰성 Reflow/EFR/HTOL/LTOL/HAST/HTS, 품질 Gate QPE/QPA/QMA/PPT/RRT) + 고객 불량 대응. Fail 원인 확인 → 개선조직 Feedback → 개선 확인 순환.

### 2. DRAM Test Flow
- S/L Test Pattern으로 TR/저항/CAP 전기특성 → Main Chip 성능·Fab 이상 파악.
- Main Chip DC/Function Fail Screen(@95℃, @−10℃ Computing/−30℃ Mobile) → **Redundancy Cell 대체(Repair)** → Repair 검증 → **Burn-In(125℃ & High Vext로 초기 Fail Screen)** → Package Main Test → Speed Screen → Module Test. (Mobile은 단품 PKG, Module 공정 없음).

### 3. FA 분석 Sequence
- **Data 분석 → Electrical 분석 → Physical 분석** (뒤로 갈수록 TAT↑, 정확도↑; Know-how 쌓이면 Data/Elec 만으로 원인 파악 가능).

### 4. FA Tools
- **Data**: SpotFire.
- **Electrical**: Mosaid, ADVAN(M7 Advan T5363 Manual Test), **THEMOS/PHEMOS**(적외선 카메라 Thermal/Photo Emission Microscope — Joule 효과 발열/누설 불량 위치 검출).
- **Physical**:
  - **De-Process**: Chemical(Nitric Acid Fuming, H₃PO₄, H₂O₂, HF 10:1)·RIE·Polisher로 층 제거(DECAP).
  - **SEM(Scanning Electron Microscope)**: e-beam 주사 → 2차 전자 검출 → morphology 이미지.
  - **TEM(Transmission Electron Microscope)**: 전자빔 투과 → 미세구조·격자결함·결정구조·원자배열 관찰(파장이 원자 면간거리보다 작아 원자배열까지). Intensity/Contrast 차 해석.
  - **FIB(Focused Ion Beam)**: 이온빔 집속 — 이미지 + Sputtering 밀링 + Deposition. 주로 SEM/TEM용 샘플 제작·정확한 불량 Point 추적.

---

## V·VI. DRAM 구조/동작 · Process (요약 — 상세는 soja_ihae 노트)
- **구조**: Cell(1T1C)·SWD·BLSA·Peri, WL/BL/PL/Well, Access Tr On=VPP/Off=VBBW.
- **동작**: WL 선택→Cell Tr On→BL Write/Read. Read=전하분배 ΔV=(Cs/(Cs+Cb))ΔV를 BLSA 증폭. Refresh 7.8μs/64ms/8K.
- **Process**: 단위공정(Diffusion·Photo·Etch·Clean·CMP·Implant), ISO(STI/LOCOS), 8F²→6F²→4F², Litho(ArF Immersion·SADP·SAQP), Cell Gate(BG)·BLC·BL·SNC·Capacitor·MLM(Damascene Cu).

---

### 부록: 신뢰도
- **I~IV(직무·툴·Design Rule)**: SK하이닉스 사내 업무 프로세스 — **슬라이드 정의를 정리**한 것이며, 표준 반도체 업무(FA 툴 SEM/TEM/FIB 원리, SAB/CD/CDU 개념)는 업계 표준으로 정확. 사내 조직명·수율지표 약어·Para명은 슬라이드 원문 우선.
- **V·VI**: 표준 DRAM 지식(soja_ihae 노트와 동일 근거).
