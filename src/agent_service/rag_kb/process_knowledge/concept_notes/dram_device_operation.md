# 반도체 소자의 동작원리 이해 — 개념 노트

> 출처 문서: `dram_dongjak_wonri` (이주학TL, SK하이닉스 DRAM PTE).
> provenance: `concept_note:claude` (표준 소자물리 지식 기반, 그림 원본은 로컬에만).
> 📖 약어·전문용어 설명: [`_glossary_dram.md`](../_glossary_dram.md)
> **범위**: I. Semiconductor Fundamentals · II. Junction · III. MOS Structure.
> ⚠️ 이 덱은 [`dram_device_physics_concept_note.md`](../dram_device_physics/dram_device_physics_concept_note.md)의 I~III장과 **동일한 표준 소자물리**를 다룹니다(EPM 실무 파트 제외). 개념 상세는 그 노트를 참조하고, 여기서는 **핵심 요약 + 이 덱에만 있는 추가 포인트**를 정리합니다.

---

## 핵심 요약 (device_physics I~III와 공통)

### I. Semiconductor Fundamentals
- **결정구조**: 단결정/다결정/비정질, APF(SC 0.52 / BCC 0.68 / FCC 0.74), 다이아몬드·징크블렌드(8원자/셀).
- **Si**: 4가 원소, 인접 4개 Si와 공유결합, 다이아몬드 결정, SiO₂ 절연막.
- **결합**: 공유결합 — 전기음성도 차↑ → 이온성↑, 차↓ → 공유성↑.
- **에너지 밴드**: Conduction / Band gap / Valence → 도체·반도체·절연체.
- **캐리어 분포**: DOS × 점유확률(Fermi–Dirac; E−Ef>3kT면 Maxwell–Boltzmann). Ef = 점유확률 50% 준위(0K에서 바닥상태 최고 에너지).
- **도핑**: 5가(P/As/Sb)=Donor→N형(잉여전자), 3가(B/In)=Acceptor→P형(정공).
- **수송**: 열운동(순전류 0) / 드리프트 Jₙ=qnv=qnμₙε / 확산(농도구배) / 아인슈타인 D/μ=kT/q.

### II. Junction
- **PN 접합**: Forward 도통·Reverse 차단(다이오드). DRAM은 S/D junction 형태. 내장전위 **Vbi=|φFn|+|φFp|**, 공핍폭은 농도에 반비례(낮은 농도 쪽이 더 공핍).
- **평형**: 확산전류 ↔ E-field 드리프트전류 균형 → Fermi 준위 균일.
- **정성 다이어그램(포아송)**: 물리구조→전하→전계→전위→밴드(전위 상하반전).
- **역방향**: 이상 −I₀, 실제 **SRH 생성전류**(공핍폭 W에 비례, 온도↑ 시 EHP↑).
- **접합 Cap**: 농도↑→W↓→C↑, 낮은 농도 쪽이 결정. m=1/2(step)·1/3(linear).
- **항복**: Zener(고농도·좁은 W·터널링) / Avalanche(저농도·넓은 W·충돌이온화).

### III. MOS Structure
- **MOS-C 이상 가정** 5가지 → VGB=0V에서 Flat Band(Φms=0).
- **문턱전압 Vth**: 표면 소수캐리어=bulk 다수캐리어 되는 순간, Si 표면 반전(inversion). Body Effect Parameter γ.
- **산화막/계면 전하**: Qm(mobile ion)·Qot(oxide trap)·Qf(fixed, +)·Qit(interface trap, 이동도 열화·C-V slope) → Vt shift.
- **MOSFET**: 4단자(S/G/D/B), 채널 L·폭 W. NMOS(반전 캐리어=전자)/PMOS(정공). Vds-Ids: Linear(저항성) → Pinch-off → **Saturation ID∝(VGS−VT)²**. gm=∂ID/∂VGS. Subthreshold Swing(작을수록 OFF 우수). Body Effect(Body Bias↑→Vt↑).
- **Short Channel**: Vt roll-off(charge sharing), DIBL, channel length modulation(λ), velocity saturation(~1E7 cm/s), Punch Through(Halo/Boron 도핑), Snapback(LDD로 전계↓).

---

## 이 덱에만 있는(또는 강조된) 추가 포인트

### 1. Deep Depletion (MOS C-V, p49)
- **VG sweep 속도를 소수캐리어 생성 속도보다 빠르게** 하면 → Inversion layer가 형성되지 못함 → charge balance 유지 위해 공핍층이 Wdmax **이상**으로 증가 → **"Deep Depletion"** 상태, capacitance 추가 감소.
- (참고: 저주파=반전층 carrier 추종, 고주파=depletion edge space-charge만 변조 — 여기에 초고속 sweep의 세 번째 케이스가 Deep Depletion.)

### 2. LDD(Lightly Doped Drain) 구조 상세 (p74)
- 낮은 pn 접합 도핑 → **peak E-field 감소** → **Hot-carrier 효과 감소**(✓). 단 **직렬 저항 증가**(✗).
- SCE 완화 위해 Junction Depth를 얇게(LDD) 하되, 너무 얇으면 저항↑ → **Deep S/D**로 자체 저항 증가를 보완.

### 3. Velocity Saturation 정량 비교 (p77~78)
- 수평 전계 ~3~4×10⁴ V/cm에서 속도 포화 시작. Si 전자·정공 포화속도 ~1×10⁷ cm/s.
- Vgs=1.2V(수직전계 1E6 V/cm)에서 Long Ch(Lg=1μm) vs Short Ch(Lg=0.09μm) 평균 수평전계 비교 → 단채널은 pinch-off 전 속도포화로 Idsat 감소, **Idsat ∝ Vg**(장채널은 ∝ Vg²).

### 4. BJT 동작 원리 (참고, p81)
- Snapback을 이해하기 위한 참고로 BJT(평형→Active 활성모드) 동작을 부록으로 소개.

---

### 부록: 신뢰도
- 전 내용이 표준 소자물리 — device_physics 노트와 동일 근거로 검증됨. Deep Depletion·LDD trade-off·velocity saturation 정량은 교과서 표준.
