# DRAM 기초 Device Physics — 개념 노트

> 출처 문서: `dram_device_physics` (이주학TL, SK하이닉스 DRAM PTE 강의)
> 성격: 슬라이드 OCR 텍스트에서 다루는 **개념을 표준 반도체 소자물리 지식으로 정리·보강**한 노트.
> provenance: `concept_note:claude` (표준 device physics 지식 기반, 그림 원본은 로컬에만 존재).
> 📖 약어·전문용어 설명: [`_glossary_dram.md`](../_glossary_dram.md)
> 용도: RAG 검색용 개념 근거 + 사람이 읽는 학습 요약. 슬라이드 원문 텍스트가 1차 근거, 이 노트는 개념 설명·연결.

---

## I. 반도체 기초 (Semiconductor Fundamentals)

### 1. 결정 구조 (Crystal Structure)
- **단결정(Single Crystal)**: 전 부피에 걸쳐 규칙적 3차원 주기성(장거리 질서). 예) Si 웨이퍼, 에피층.
- **다결정(Polycrystalline)**: 작은 결정립(grain) 단위로만 규칙적, 립 경계 존재. 예) Poly-Si.
- **비정질(Amorphous)**: 수 원자 거리 내 단거리 질서만, 뚜렷한 구조 없음. 예) SiO₂·Al₂O₃ 유전막.
- **APF(Atomic Packing Factor)** = 단위셀 내 원자 부피 / 단위셀 부피. 구조별 대표값:
  | 구조 | 예시 | 최밀충전 방향 | 원자/단위셀 | APF |
  |---|---|---|---|---|
  | Simple Cubic(SC) | Po | 입방체 모서리 | 8×1/8 = **1** | **0.52** |
  | Body-Centered Cubic(BCC) | Cr, W, Ta, Mo | 입방체 대각선 | 1 + 8×1/8 = **2** | **0.68** |
  | Face-Centered Cubic(FCC) | Cu, Ag, Au, Al | 면 대각선 | 6×1/2 + 8×1/8 = **4** | **0.74** |
- **FCC 적층 순서**: ABCABC… (입방체 대각선 방향).
- **다이아몬드 입방(Diamond Cubic)**: FCC 격자 2개가 대각선 1/4만큼 어긋나 맞물린 구조. 기저원자 (0,0,0)·(¼,¼,¼). **8 원자/단위셀**. C·Si·Ge·Sn.
- **징크블렌드(Zinc Blende)**: 다이아몬드 구조와 같으나 **두 종류 원자**. 예) GaAs(Ga@(0,0,0), As@(¼,¼,¼)), ZnS·SiC·AlP·GaP. **8 원자/단위셀**. → *(device_physics의 GaAs 결정 그림이 이것)*.

### 2. 실리콘과 결합 (Silicon & Bonding)
- **Si**: 원자번호 14, 원자량 28.09, 녹는점 1414℃, 밀도 2.33 g/cm³. **4가 원소**(최외각 전자 4개) → 인접 4개 Si와 **공유결합**, 다이아몬드 결정. 원재료 저렴, 산화막(SiO₂)이 우수한 절연막.
- **공유결합(Covalent Bonding)**: 전자를 공유해 안정. 두 원자의 **전기음성도 차**가 클수록 이온성↑, 작을수록(≈0) 공유결합성↑.
- **단결정 성장 — Czochralski(CZ)법**: 융액에 종자결정을 담가 회전·인상하며 단결정 잉곳 성장. → 웨이퍼 제조.
- **결정 방위(Miller Index)**: DRAM 자사 웨이퍼는 평면 **(100)** — Si 표면 dangling bond가 최소라 안정적 산화 계면(Nss 감소). 채널 방향 **<110>** — strained 적용에 유리.

### 3. 에너지 밴드와 캐리어 (Energy Band & Carriers)
- **에너지 밴드 형성**: 원자 간격이 좁아지며 이산 준위가 밴드로 분리 → **Conduction Band / Band gap / Valence Band**로 전기적 특성 결정(도체/반도체/절연체).
- **캐리어**: 전도대 전자(electron) + 가전자대 정공(hole).
- **DOS(Density of States)**: ΔE 구간 단위부피당 상태수.
- **점유확률**:
  - **Fermi–Dirac 분포** f(E): 상태 E의 전자 점유확률. **Fermi 준위 Ef** = 점유확률 50%인 에너지.
  - **Maxwell–Boltzmann 근사**: E − Ef > 3kT 이면 F-D의 분모 1을 무시 → M-B와 동등(비축퇴).
- **캐리어 농도** = ∫ DOS × 점유확률 → 유효상태밀도(Nc, Nv)로 표현. Ec−Ef(또는 Ei−Ev)가 n, p를 결정하며 도핑(Na, Nd)·게이트 전계로 조절.

### 4. 진성/외인성 실리콘 (Intrinsic vs Extrinsic)
- **도핑(Doping)**: 반도체에 불순물 첨가(이온주입/확산). Si 격자에 치환된 것 = 치환형 불순물.
- **N형**: 5가(P, As, Sb) 주입(Donor) → 잉여 전자, 자유전자처럼 동작.
- **P형**: 3가(B) 주입(Acceptor) → 정공(hole) 발생.
- 평형에서 n·p = nᵢ² (질량작용 법칙).

### 5. 캐리어 수송 (Carrier Transport)
- **열운동(Thermal, 무전계)**: 무작위 운동, ½mₑv_th² = (3/2)kT. **순 전류 0**.
- **드리프트(Drift, 전계 구동)**: Jₙ = qnμₙε. 이동도 μ는 산란으로 제한. 고전계에서 **속도 포화**.
- **확산(Diffusion, 농도구배 구동)**: 농도차에 의한 이동.
- **아인슈타인 관계식**: D/μ = kT/q — 확산계수는 온도·이동도에 비례. 평형에서 드리프트+확산 총전류 0.

---

## II. 접합 (Junction)

### 1. PN 접합 (PN Junction)
- **정의**: P형·N형 반도체 접합. 순방향 도통·역방향 차단의 **다이오드** 특성. DRAM에선 주로 S/D 접합 형태 → 소자 동작 해석의 기초.
- **공핍영역(Depletion/Space Charge Region)**: 접합부에서 자유 캐리어가 소진되고 고정 이온 전하만 남은 영역.
- **평형 도달 과정**: ①확산전류로 전자·정공 이동 → 고정 이온에 의한 공간전하 형성 → 반대방향 E-field. ②확산전류 ↔ 드리프트전류 균형 → **평형**. **Fermi 준위 균일**, **내장전위 Vbi = |φFn| + |φFp|** 발생.
- **공핍폭**: 농도에 반비례 — 농도 낮은 쪽이 더 넓게 공핍.
- **정성적 다이어그램 순서(포아송)**: (a)물리구조 → (b)전하분포 → (c)전계(전하 적분) → (d)전위(전계 적분) → (e)에너지밴드(전위의 상하반전). d²V/dx² = −ρ/(kε₀).
- **바이어스**: 순방향 → 장벽 낮아져 전류↑. 역방향 → 이상적으론 ≈ −I₀, 실제론 공핍영역 **SRH 생성전류**(Trap 통한)로 증가, 이는 공핍폭 W에 비례.
- **접합 커패시턴스(= 공핍층 Cap)**: 농도 높을수록 W 작아 C 큼. 직렬 연결이라 **낮은 농도 쪽이 C 결정**. m=1/2(step junction)·1/3(linear), 실제 1/3~1/2.
- **항복(Breakdown)**:
  - **Zener**: 고농도 접합(좁은 W), 고전계(>10⁶ V/m)에서 **터널링**.
  - **Avalanche**: 저농도 접합(넓은 W), 고전계로 가속된 전자가 공유결합 파괴(e-h 생성) → **충돌이온화**.

### 2. 금속-반도체 접합 (Metal-Semiconductor)
- **일함수**: Φm(금속), Φs(반도체) = E₀−Ef, 전자친화도 χ = E₀−Ec.
- **정류성 접촉(Schottky Barrier)**: Φm > Φns (또는 Φm < Φps) → 한 방향 전류. 다수 캐리어 수송(p-n 접합의 소수 캐리어와 대비).
- **옴 접촉(Ohmic)**: Φm < Φns (또는 Φm > Φps) → 자유로운 캐리어 흐름, 금속→n형 전자 축적.

---

## III. MOS 구조 (MOS Structure)

### 1. MOS 커패시터 (MOS-C)
- **이상적 MOS-C 가정**: ①Gate-Si 일함수차=0(qΦms=0) ②산화막 내 전하 0 ③DC 바이어스에서 게이트 전류 0 ④게이트 내 전위 일정 ⑤도핑 균일. → VGB=0V에서 **Flat Band**.
- **비이상 MOS-C(Φms<0)**: NMOS FET(Gate=N⁺ poly, Body=P형)에선 밴드밴딩 발생 → Flat Band에 별도 바이어스 필요.
- **MOS 방정식**: 산화막 전압 + 표면전위(Ψs, 반전 유발) + 표면전하 + 산화막 Cap(Cox)로 기술.
- **문턱전압 Vth**: 표면 소수캐리어(n) 농도 = bulk 다수캐리어(Na) 농도가 되는 순간. 표면전위 Ψs = 2φB에서 **강반전(Strong Inversion)**. Body Effect Parameter γ 포함.
- **산화막·계면 전하(비이상 요소)**:
  - **Mobile Ionic (Qm)**: Na⁺/K⁺, 확산 큼 — 현 공정선 무시 수준.
  - **Oxide Trapped (Qot)**: 산화막 내 트랩된 e/h, ±. 450~550℃ 어닐로 제거.
  - **Fixed Oxide (Qf)**: Si–SiO₂ 계면, 게이트 바이어스 무관 고정, 통상 +전하.
  - **Interface Trapped (Qit)**: dangling bond 트랩 — **채널 이동도 열화·C-V 기울기** 유발, 어닐로 감소.
  - → 이 전하들이 **Vt shift** 유발.

### 2. MOS C-V 특성
- **소신호 Cap 측정**: 변조되는 전자 전하량의 변화를 측정한 것.
- **동작 모드별**(→ *TN/SNMOS Miller C-V 그림*):
  - **Accumulation**: Cap 최대(≈Cox).
  - **Depletion**: 전압이 +로 갈수록 공핍층 형성 → Cap 감소.
  - **Inversion**: 저주파에선 반전층 캐리어가 신호 추종(Cap 회복), 고주파에선 못 따라가 공핍단만 변조.
- **PDR(Poly Depletion, 게이트 폴리 공핍)**: Gate poly 농도·Tox에 따라 나타남. **Tox 감소 → Cox 증가 → PDR 열화**. *(주의: 슬라이드의 PDR은 "Poly Depletion"류 게이트 공핍 현상을 지칭 — 약어 원문 확인 권장)*.

### 3. MOSFET
- **정의**: MOS 구조로 게이트 전압이 채널(반전층)을 만들고 드레인 전압의 전계(드리프트)로 동작하는 트랜지스터. VLSI 근간(구조 간단·대칭·절연 용이·CMOS 저전력). DRAM Cell Tr도 NMOSFET의 일종.
- **구성**: Source·Gate·Drain·Bulk 4단자. 채널길이 **L**(게이트 아래 S-D 거리), 폭 **W**.
- **NMOSFET vs PMOSFET**: 채널 반전 캐리어가 전자(N) / 정공(P). S/D는 채널과 동일 type, Bulk는 반대 type. NMOS 바이어스: Vs=GND 기준, Vg≥Vs(채널 형성), Vd≥Vs, Vb≤Vs(S/D-Bulk 역바이어스).
- **Vds-Ids 특성**:
  - **Linear**: VDS 작을 때 저항처럼 ID ∝ VDS. Qinv = −Cox(VGS−VT), ID = (W/L)μCox[(VGS−VT)VDS − VDS²/2].
  - **Pinch-off/Saturation**: VDS ≥ VDS,sat에서 ID 포화. **ID,sat ∝ (VGS−VT)²** (Square-Law).
- **트랜스컨덕턴스 gm**: gm = ∂ID/∂VGS. 적은 게이트 전압으로 큰 드레인 전류 → Tr 성능지표. Vt 추출에 gm,max 사용.
- **서브문턱(Subthreshold, VG<VT, Weak Inversion)**: OFF 특성. **Subthreshold Swing SS** = Vt 이하에서 ID를 10배 줄이는 데 필요한 Vgs. Cdep/Cox에 좌우 — 작을수록 게이트 제어 우수.
- **바디 효과(Body Effect)**: Sub 바이어스에 따른 Vt 변화. Body Bias↑ → Vt↑, ID↓, 공핍폭↑ → Junction Cap↓. 기판농도↑·Tox↑ → Body Effect↑.

### 4. Short Channel MOSFET & Effects
- **Vt Roll-off(단채널 효과)**: 채널 길이 짧아질수록 Vt 감소. **전하 분배 모델**: S/D 공핍이 이미 채널 일부를 공핍시켜 게이트가 더 적은 전압으로 반전 → L↓일수록 심화. 완화: Toxe↓, rj(접합깊이)↓, NA↑(단, m·μ 열화 trade-off), LDD 구조.
- **DIBL(Drain-Induced Barrier Lowering)**: 드레인 전계가 소스측 장벽을 낮춰 Vt 저하 → 게이트 없이 드레인 전압만으로 전류. 완화: 접합깊이↓·공핍폭↓·Tox↓.
- **Channel Length Modulation**: 포화영역에서 유효 채널길이 변조 계수 λ → ID가 계속 증가(단채널에서 Idsat 미포화 원인).
- **속도 포화(Velocity Saturation)**: 수평 전계 ~3~4×10⁴ V/cm에서 캐리어 속도 포화(Si 전자·정공 포화속도 ~1×10⁷ cm/s). 단채널은 pinch-off 전에 속도포화로 Idsat 감소 → ID,sat ∝ (VGS−VT)^α (1<α<2).
- **Punch Through**: 드레인 전압↑ → 드레인·소스 공핍층이 맞닿음 → 게이트 없이 누설. 대책: **Halo(Acceptor/Boron) 도핑**으로 공핍폭 축소.
- **Snapback/Avalanche Breakdown**: 드레인서 충돌이온화된 정공이 기판 전위 상승 → 항복전압 감소. 대책: LDD로 전계↓, 기판저항↓.
- **Narrow Width Effect(NWE)**: Gate width 작아지면 모서리 e-field 분산 → 반전전하 감소 → Vt↑. 소자분리 방식 의존(LOCOS→NWE, STI→INWE 가능).
- **Reverse SCE**: OED에 의한 Boron segregation, S/D implant damage TED, Halo Boron 등으로 발생.
- **누설 메커니즘(I1~I8)**: ①PN 역바이어스 ②서브문턱(weak inversion) ③DIBL ④**GIDL**(Gate-Induced Drain Leakage) ⑤punch-through ⑥narrow-width ⑦gate-oxide tunneling ⑧hot-carrier injection.

---

## IV. TR 업무 연계 — EPM 파라미터 (SK하이닉스 DRAM 실무)

> EPM = 소자 특성 평가 파라미터. 슬라이드가 자체 정의하는 사내 용어이므로, 아래는 슬라이드 텍스트 정의를 정리한 것.

### 1. Peri TR (주변부 트랜지스터)
- **Thick / Slim Gox TR**: 구동전압별 게이트산화막 두께 구분 — Vpp 구동=Thick, Vdd 이하 구동=Slim. → *(Miller C-V·ROD 그림의 Thick/Slim Gox 곡선)*.
- **Vtsat / Vtlin / DIBL**: 서브문턱 전류로 Vth OFF 특성 확인(log scale). Vtsat=동작전압 off특성, Vtlin=linear mode Vt. **DIBL(mV) = Vtlin − Vtsat** — 단채널 마진 평가.
- **Subthreshold Swing(SS)**: ΔVgs/Δlog(Ids). 작을수록 게이트 제어 우수. Tox(Cox)·Nsub(Cdep) 작을수록↓, 단채널·back-bias 영향.
- **Idsat(Saturation Current)**: 동작전압 chip DC speed 결정, width당 전류. Long: (1/2)(W/L)μCox(Vgs−Vt)² / Short: Wv_sat·Cox(Vgs−Vt)^α.
- **BVDSS / Snapback**: off 상태 항복전압, 단채널 마진.
- **GIDL(Gate-Induced Drain Leakage)**: Gate-Drain overlap 영역 고전계 터널링(TAT/열방출+터널/BTBT) → e-h 쌍, SN charge loss. half-Vdd 조건 평가.
- **ROD(RO Delay)**: **Ring Oscillator** 주기 실측값 — 순수 technology 속도의 대표 파라미터. ROD↑=inverter 신호전달 느림. 개선: Vt↓(가장 직접적), contact 저항·gate depletion 개선. → *(Rev.1.b vs 1.a R/O Delay 그림)*.

### 2. Cell TR (셀 트랜지스터)
- WL array 형태, 기존 4단자(D·G·S·B)에 **NG(Neighbor Gate)·PG(Passing Gate)** 2단자 추가 — Active 공유 여부로 구분.
- **Vtsat**: Constant Current Method(10pA/cell 흐르는 전압). Read(SN Drain)/Write(BL Drain) 각각 측정.
- **Body Effect(VBD)**: Cell write 특성에 중요 — 작을수록 write 개선.
- **NG/PG Effect**: 이웃 WL on/off가 Cell Tr에 주는 영향.
- **Cell Rc = Rch(채널, 가변) + Rext(SNC·BLC junction/contact)**.
- **Retention(Pre-charge)**: Gate off에서 저장 data 유지 → 누설 이해 필요. Off leakage: ①Junction ②GIDL ③Cell Tr off ④Field Tr ⑤Capacitor leakage.

### 3. EDR — 기생 커패시턴스
- **WLPL Cap**: **Word Line ↔ Plate**(Cell Capacitor 상부전극) 간 기생 Cap(~aF/Cell). GIDL 누설·저항과 trade-off, Write(tWR)↔Retention(tREF) 균형 → 적정 수준 유지.
- **Bit-Line Cap(Cb)**: BL-WL 거리, BL CD·sidewall·분리막 거리의 함수. → *(셀 단면도의 WLPL C·WLBL C·BL·SN·SUB)*.

---

### 부록: 이 노트의 신뢰도
- **I~III(표준 소자물리)**: 교과서 수준 표준 지식 — 값·메커니즘 검증됨(APF, 분포함수, 항복 기구, C-V, SCE 등).
- **IV(EPM 사내 파라미터)**: 슬라이드 텍스트의 자체 정의를 정리 — 사내 명명(EPM/ROD/WLPL 등)은 원문 정의를 우선.
- 불확실 표기(예: PDR 약어)는 본문에 *주의*로 표시. 필요 시 웹 출처로 보강 가능.
