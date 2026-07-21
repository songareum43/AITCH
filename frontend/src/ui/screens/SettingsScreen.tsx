import { paramsView, site } from "../../mock/fdc";
import ThemeSeg, { type ThemeMode } from "../ThemeSeg";

/** Settings — 테마·버전·파라미터 스냅샷 (정본: config/params.yaml — 하드코딩 금지 원칙) */
export default function SettingsScreen({
  theme, onTheme, dark,
}: { theme: ThemeMode; onTheme: (t: ThemeMode) => void; dark: boolean }) {
  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">Settings</div>
          <div className="c num">테마 · 버전 · CONFIG 스냅샷 (읽기 전용)</div>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1fr 1fr 1fr" }}>
        <div className="col">
          <div className="card">
            <div className="chead"><span className="t">테마</span></div>
            <div className="krow">
              <b>블루프린트 {theme === "system" ? `시스템 (현재 ${dark ? "다크" : "라이트"})` : dark ? "다크" : "라이트"}</b>
              <span style={{ marginLeft: "auto" }}><ThemeSeg theme={theme} onTheme={onTheme} /></span>
            </div>
            <div className="scrfoot num" style={{ padding: "0 16px 12px" }}>시스템 = OS 설정 추종 (기본) · 라이트 = 시연 테마 (정의서 v1.5) · 다크 = #0a1626 심해 네이비</div>
          </div>
          <div className="card">
            <div className="chead"><span className="t">버전</span></div>
            {[
              ["예측 모델", "FDC+시간 99피처 · RMSE 76.5 (80:19 시간 컷) · 정기 재학습 운영 (멘토 확정 7/19)"],
              ["AE", "v1 — MLP·50장 배치 감지 (피처 99 통일 검증 중)"],
              ["관리선", "v1~v3 (control_limits is_active)"],
              ["API Contract", "v4.6"],
              ["임베딩·생성", site.versions + " · bge-m3 · qwen3:30b"],
            ].map(([k, v]) => (
              <div className="krow" key={k}><b style={{ width: 90 }}>{k}</b><span className="num" style={{ color: "var(--label)", fontSize: 11 }}>{v}</span></div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="chead"><span className="t">파라미터 스냅샷</span><span className="cap num">정본 = config/params.yaml</span></div>
          {paramsView.map((p) => (
            <div className="krow" key={p.k}>
              <span style={{ fontSize: 12 }}>{p.k}</span>
              <b className="num" style={{ marginLeft: "auto" }}>{p.v}</b>
            </div>
          ))}
          <div className="scrfoot num" style={{ padding: "4px 16px 12px" }}>수정은 화면이 아니라 params.yaml PR로 (합의안 v1 근거 필수)</div>
        </div>

        <div className="col">
          <div className="card">
            <div className="chead"><span className="t">Agent 게이트 3중화</span><span className="cap num">2026-07-14 PM 확정</span></div>
            {[
              ["① 자동", "context_score ≥ 31 (B7)"],
              ["② 즉시", "severity = critical (점수 무관)"],
              ["③ 수동", "엔지니어 'AI 분석 요청' — trigger_type='manual' · RAG 태깅"],
            ].map(([k, v]) => (
              <div className="krow" key={k}><b style={{ width: 56 }}>{k}</b><span style={{ fontSize: 12, color: "var(--label)" }}>{v}</span></div>
            ))}
          </div>
          <div className="card">
            <div className="chead"><span className="t">불변 원칙 (헌법 요약)</span></div>
            {[
              "승인 없는 실력치·Recipe·정비·Disposition 변경 금지",
              "fdc.alert 단일 경보 채널 — 우회 호출 금지",
              "C65 feature 사용 금지 · Wafer 그룹 분할",
              "Incident당 동시 pending 1건",
              "센서는 C코드 — 표시 계층만 발표명",
            ].map((t) => (
              <div className="krow" key={t}><span className="dot" style={{ width: 5, height: 5, background: "var(--faint)" }} /><span style={{ fontSize: 12 }}>{t}</span></div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
