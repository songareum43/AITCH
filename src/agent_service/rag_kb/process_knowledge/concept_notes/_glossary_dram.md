# DRAM 소자·공정 용어·약어 사전 (Glossary)

> DRAM 개념 노트 5종(device_physics·soja_ihae·dongjak_wonri·jikmu_process·process_integration)에
> 등장하는 전문용어·약어를 한 곳에 정리한 레퍼런스. provenance: `glossary:claude`(표준 반도체 지식 +
> 슬라이드 정의). 사내 전용 약어는 슬라이드 정의 우선.

---

## 1. 구조·배선·전압 (Chip Architecture)

| 용어 | 설명 |
|---|---|
| **1T1C** | 1 Transistor + 1 Capacitor — DRAM 단위 셀 구조. |
| **WL (Word Line)** | Access Tr 게이트를 On/Off 제어하는 배선. On=VPP, Off=VBBW. |
| **BL (Bit Line)** | 데이터 전송 배선(Read/Write 공용). Half Vcore로 precharge. |
| **PL (Plate)** | Cell Capacitor의 상부 전극(공통 전극). |
| **SN (Storage Node)** | Cell Capacitor의 하부 전극 = 전하를 저장하는 노드. |
| **Cs** | Storage Node(셀 커패시터) 용량. ΔV 확보의 핵심. |
| **Cb** | Bit Line 측 기생 용량(Cell 구조에 의한 Cap). 작을수록 유리. |
| **ΔV** | Read 시 전하분배로 생기는 BL 전위 변화 = (Cs/(Cs+Cb))·ΔVcell. BLSA가 감지. |
| **BLSA / S/A (Sense Amp)** | Bit Line Sense Amplifier — 미세한 ΔV를 감지·증폭. |
| **SWD (Sub Word Driver)** | 워드라인 구동 스위치 회로. |
| **Access Transistor** | 셀 선택 스위치용 NMOS 1개(Refresh 위해 High Vt). |
| **Cell / Core / Peri** | 칩 영역 구분 — Cell(셀 어레이 50~60%) / Core(BLSA·Cap·SWD 20~30%) / Peripheral(주변회로 20~30%). |
| **MAT** | Cell Array를 구성하는 블록 단위. |
| **VPP** | WL On 승압 전압(Storage High Data보다 높음). |
| **VBBW** | WL Off 전압(음의 워드 오프 바이어스). |
| **VBB** | 기판 음(−) 바이어스. |
| **VCORE / VSS** | 코어 동작 전압 / 접지(0V). Data '1'=Vcore, '0'=Vss. |
| **VBLP** | BL Precharge 전압 = VCORE/2. |
| **Refresh** | 누설로 사라지기 전 셀 데이터를 재기록(=Read/Write). 주기 7.8μs, 64ms 동안 8K회. |
| **Retention** | Gate Off 상태에서 저장 데이터를 유지하는 특성. |
| **tREF / tWR** | Refresh 주기 특성 / Write Recovery 시간. |

## 2. 결정·재료 (Crystal & Material)

| 용어 | 설명 |
|---|---|
| **APF (Atomic Packing Factor)** | 단위셀 내 원자부피/단위셀부피. SC 0.52, BCC 0.68, FCC 0.74. |
| **SC / BCC / FCC** | Simple / Body-Centered / Face-Centered Cubic 결정구조. |
| **Diamond Cubic** | FCC 2개가 대각선 ¼ 어긋나 맞물린 구조(C·Si·Ge). 8원자/셀. |
| **Zinc Blende** | 다이아몬드 구조에 두 종류 원자(GaAs·ZnS 등). 8원자/셀. |
| **Czochralski (CZ)** | 융액에 종자결정을 담가 회전·인상해 단결정 잉곳 성장하는 법. |
| **Ingot / Wafer** | 실리콘 단결정 봉(잉곳) → 절단·연마 → 웨이퍼(300mm, 775±25μm). |
| **Miller Index** | 결정 방위 표기((100), <110> 등). |
| **EOT (Equivalent Oxide Thickness)** | High-K 유전막을 SiO₂ 두께로 환산한 등가 산화막 두께. |
| **High-K** | 고유전율 물질(Cap 용량 확보용, 누설 trade-off). |
| **MIM (Metal-Insulator-Metal)** | Poly depletion 없는 금속-절연체-금속 커패시터 구조. |

## 3. 캐리어·밴드 (Carrier & Band)

| 용어 | 설명 |
|---|---|
| **DOS (Density of States)** | 단위 에너지·부피당 상태 수. |
| **Fermi-Dirac 분포** | 상태의 전자 점유확률 함수. Fermi 준위 Ef = 점유확률 50%. |
| **Maxwell-Boltzmann** | E−Ef>3kT에서 F-D의 근사(비축퇴 반도체). |
| **Donor / Acceptor** | 5가(P·As·Sb, 전자 공여)=N형 / 3가(B·In, 정공)=P형 도핑 불순물. |
| **Drift / Diffusion** | 전계 구동 이동(J=qnμε) / 농도구배 구동 이동. |
| **Einstein 관계식** | D/μ = kT/q — 확산계수와 이동도 관계. |
| **Hole (정공)** | 가전자대의 빈 자리, +캐리어. (슬라이드 일부 '양자'로 표기됨 — 정공이 정확). |

## 4. 접합 (Junction)

| 용어 | 설명 |
|---|---|
| **PN Junction** | P·N형 접합. 순방향 도통·역방향 차단(다이오드). |
| **Depletion / Space Charge Region** | 자유 캐리어가 소진되고 고정 이온만 남은 공핍 영역. |
| **Vbi (Built-in Potential)** | 내장 전위 장벽 = |φFn|+|φFp|. |
| **SRH (Shockley-Read-Hall)** | 트랩을 통한 생성/재결합. 역방향 생성전류의 원인(공핍폭 비례). |
| **Zener Breakdown** | 고농도·좁은 공핍폭에서 터널링 항복. |
| **Avalanche Breakdown** | 저농도·넓은 공핍폭에서 충돌이온화 항복. |
| **Schottky / Ohmic Contact** | 금속-반도체 정류성 접촉(장벽) / 저저항 접촉. |
| **Work Function (Φm, Φs)** | 진공준위−Fermi준위. Φms=금속-반도체 일함수 차. |

## 5. MOS / MOSFET

| 용어 | 설명 |
|---|---|
| **MOS-C** | Metal-Oxide-Semiconductor Capacitor. |
| **MOSFET** | MOS 구조 전계효과 트랜지스터. 4단자(S/G/D/B). |
| **Flat Band** | 밴드 밴딩이 없는 상태(이상 MOS-C에서 VGB=0V). |
| **Vt / Vth (문턱전압)** | 채널 반전(inversion)이 시작되는 게이트 전압. |
| **Inversion / Accumulation / Depletion** | 반전(소수캐리어 채널 형성) / 축적 / 공핍 — MOS 동작 모드. |
| **Deep Depletion** | VG를 소수캐리어 생성보다 빠르게 sweep 시 반전층 미형성 → 공핍층 과다 확장. |
| **Qm/Qot/Qf/Qit** | 산화막 전하: Mobile ion / Oxide-Trapped / Fixed / Interface-Trapped. |
| **C-V** | Capacitance-Voltage 특성(MOS Cap 평가). |
| **gm (Transconductance)** | ∂ID/∂VGS — 적은 게이트전압에 큰 드레인전류(Tr 성능지표). |
| **SS (Subthreshold Swing)** | Vt 이하에서 ID를 10배 줄이는 데 필요한 Vgs(작을수록 OFF 우수). |
| **Body Effect** | 기판 바이어스에 따른 Vt 변화(Body Bias↑→Vt↑). |
| **Idsat** | 포화 드레인 전류(소자 동작 speed 지표). |
| **Linear / Saturation Region** | Vds-Ids 저항성 영역 / 포화 영역(ID∝(VGS−VT)²). |
| **CMOS** | N채널·P채널 MOSFET 상보 구성(저전력 VLSI). |

## 6. Short Channel Effects (단채널 효과)

| 용어 | 설명 |
|---|---|
| **Vt Roll-off** | 채널 길이↓ 시 Vt 감소(전하분배 모델). |
| **DIBL (Drain-Induced Barrier Lowering)** | 드레인 전계가 소스 장벽을 낮춰 Vt 저하. = Vtlin−Vtsat. |
| **Channel Length Modulation** | 포화영역에서 유효채널 변조(계수 λ) → Idsat 미포화. |
| **Velocity Saturation** | 고전계(~3~4E4 V/cm)에서 캐리어 속도 포화(Si ~1E7 cm/s). |
| **Punch Through** | 드레인·소스 공핍층이 맞닿아 누설. Halo(Boron) 도핑으로 방지. |
| **Snapback** | 충돌이온화 정공이 기판 전위 상승→항복전압 감소. LDD로 완화. |
| **LDD (Lightly Doped Drain)** | 낮은 접합 도핑으로 peak E-field↓ → Hot-carrier↓(저항↑ trade-off). |
| **Halo Doping** | 공핍폭 축소용 고농도 Acceptor(Boron) 도핑. |
| **NWE / INWE** | Narrow Width Effect / Inverse NWE — 게이트 폭 감소에 따른 Vt 변화. |
| **GIDL (Gate-Induced Drain Leakage)** | Gate-Drain overlap 고전계 터널링 누설(BTBT 등). |
| **Hot Carrier** | 고전계로 가속된 고에너지 캐리어(신뢰성 열화 유발). |

## 7. 공정 (Process)

| 용어 | 설명 |
|---|---|
| **ISO / STI / LOCOS** | Isolation / Shallow Trench Isolation / LOCal Oxidation of Silicon — 소자 분리. |
| **BG (Buried Gate)** | 매립 게이트(Cell WL). BG Hard Mask→Etch→Oxidation→Electrode. |
| **S/D** | Source/Drain(Cell Junction). |
| **BLC / BL** | Bit Line Contact(S/D↔BL 연결) / Bit Line 형성. |
| **SNC / SNC2** | Storage Node Contact(S/D↔SN 연결) / SN 안정화용 2차 콘택(Honeycomb). |
| **MLM (Multi Layer Metallization)** | 다층 금속배선(M1C·M1~). |
| **Damascene / Dual Damascene** | 절연막에 홈을 파고 금속(Cu) 매립·CMP하는 배선 공정. |
| **Cu / Low-K** | 구리 배선(1.7μΩcm<Al 3.0) / 저유전율 절연막(κ~2.0)으로 RC 지연↓. |
| **Passivation** | Test/PKG 시 칩 내부 보호막. |
| **CMP (Chemical Mechanical Planarization)** | 화학·기계적 연마 평탄화/분리. |
| **Ion Implantation** | 이온을 고전압 가속해 불순물 주입. |
| **Wet / Dry Etch** | 용액 침지 식각 / 플라즈마 식각. Etchback=P/R 없이 전면 식각. |
| **P/R Strip** | 패턴 형성 후 감광막(Photo Resist) 제거(O₂ dry etch). |
| **ILD (Inter Layer Dielectric)** | 층간 절연막. |
| **Spacer** | 게이트/BL 측벽 절연 구조. |
| **8F²/6F²/4F²** | 셀 면적(F=최소 feature). 값이 작을수록 고집적. |
| **SADP / SAQP** | Self-Aligned Double/Quadruple Patterning — spacer로 pitch 분할(F<40nm). |
| **ArF Immersion / EUV** | 액침 ArF 노광 / 극자외선 노광. |
| **A/R (Aspect Ratio)** | 종횡비(커패시터 등 깊은 구조의 깊이/폭). |
| **Co Silicide / PAI** | 코발트 실리사이드(저저항 접촉) / Pre-Amorphization Implant. |
| **EOR (End Of Range)** | 이온주입 손상 영역 결함. |
| **Seam / Void / Subloss** | 증착 이음새 / 공동 / 하부 손실(콘택 불량 인자). |
| **BIRD / CPS** | (사내) BL Etch 시 Si 노출로 tREF 열화 / Contact Profile Scheme. |
| **SC2** | (사내) SN 콘택용 텅스텐(W) 구조. |
| **NFC** | (사내) 커패시터 지지 구조 관련(SN Bending/Crack 인자). |
| **SAC (Self-Aligned Contact)** | 자기정렬 콘택(BL/BLC와의 간섭 주의 항목). |
| **Honeycomb** | SN 안정성 위한 벌집형 배치. |
| **Focus Ring** | 식각 챔버 소모품(플라즈마 균일도). Edge PM 주기 관련 → error_manual(RIE 장비)과 연결. |

## 8. Design Rule · Layout

| 용어 | 설명 |
|---|---|
| **DR (Design Rule)** | 공정 한계 고려해 지켜야 하는 설계 규정. |
| **LDR / EDR** | Layout DR(크기 규정) / Electrical DR(전기특성 규정: Rs·Rc·BV·CAP). |
| **DB (Data Base)** | 공유·통합 관리 데이터 집합(Layout→Mask). |
| **DAA (Direct Align Accuracy)** | 기준 layer 대비 정렬 layer가 틀어질 수 있는 정도(노광 spec). |
| **SAB (Separation of A to B)** | 상·하부 layer 간 최소 이격/포함 마진 = √(D²+D'²+T²+T'²). |
| **CD (Critical Dimension)** | 정확한 패턴 크기. 1 Pitch=Line+Space. CD-SEM으로 측정. |
| **CDU** | CD Uniformity = √(BCDU²+FCDU²+WCDU²). |
| **Overlay Vernier** | 상·하부 layer overlay 틀어짐 측정 key. |
| **Align Tree** | layer 간 정렬 순서/방식 체계. |
| **PD (Pattern Dummy)** | 패터닝 보조용 주변 더미 구조체. |
| **MoC (Metal 0 Contact)** | Tr Active·Gate를 M0 배선에 연결하는 콘택. |
| **Rs / Rc / BV** | Sheet 저항 / Contact 저항 / Breakdown Voltage. |

## 9. 측정·FA·업무 (Measurement / Fail Analysis / Job)

| 용어 | 설명 |
|---|---|
| **EPM (Electrical Parameter Monitor)** | 소자 전기특성 평가 파라미터 모음. |
| **Peri / Core / Cell TR** | 주변부 / 코어(Sense Amp·SWD) / 셀 트랜지스터. |
| **Thick / Slim Gox** | 두꺼운/얇은 게이트 산화막 TR(Vpp/Vdd 구동별). |
| **ROD (RO Delay)** | Ring Oscillator 주기 실측값 — technology 속도 대표 지표. |
| **Test Pattern (T/P)** | Main Chip 특성 예측용 전기측정 모듈. |
| **Vtsat / Vtlin** | 포화/선형 모드 문턱전압(DIBL=Vtlin−Vtsat). |
| **BVDSS** | 드레인-소스 항복전압. |
| **CVT / Constant Current Method** | 일정 전류가 흐르는 전압으로 Vt 측정하는 법. |
| **NG / PG (Neighbor / Passing Gate)** | Cell에서 Active 공유/비공유 이웃 WL. |
| **Cell Rc (Rch+Rext)** | 셀 저항 = 채널 저항 + 외부(콘택/접합) 저항. |
| **WLPL Cap** | Word Line ↔ Plate 간 기생 커패시턴스(~aF/Cell). |
| **PCCB** | 공정변경 심의·승인 게이트(Qualification). |
| **TF (Task Force)** | 불량 개선 협업 조직. |
| **AUF** | 불량 맵 분석(연계분석 항목). |
| **Redundancy** | 불량 셀을 여분 셀로 대체(Repair). |
| **Burn-In (B/I)** | 고온·고전압 stress로 초기 불량 screen. |
| **SEM / TEM / FIB** | 주사전자현미경 / 투과전자현미경(원자배열) / 집속이온빔(밀링·샘플제작). |
| **THEMOS / PHEMOS** | 적외선 발열/발광 현미경(누설·불량 위치 검출). |
| **SpotFire / JMP / Mosaid / ADVAN** | 데이터 분석 / 통계 / 전기분석 툴·테스터. |
| **De-Process** | 층을 화학·RIE·연마로 제거해 하부 노출(FA용). |
| **PI (Process Integration)** | 집적 공정 아키텍처 설계 직무. |
| **PTE** | Production Technology Enhancement(양산기술). |
| **FA (Fail Analysis)** | 불량 분석 직무(수율/개발/품질). |
| **수율 (WT/PKG/MMT)** | Wafer Test / Package / Module 수율. |
