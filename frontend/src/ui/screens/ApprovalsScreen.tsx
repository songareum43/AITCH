import { useMemo, useState } from "react";
import { briefs, incidentsAll, type Incident } from "../../mock/fdc";

/** S4 승인 센터 — TypeBot형 가로 선택지 체인 (정의서 v1.6: 쓰기(resume)는 이 체인에서만) */
const VERDICT_COLOR: Record<string, string> = {
  equipment_fault: "var(--pink)", process_shift: "var(--mint)",
  baseline_aging: "var(--blue)", escalate: "var(--alarm)",
};

export default function ApprovalsScreen({ initialId }: { initialId: string | null }) {
  const open = useMemo(
    () => incidentsAll.filter((i) => ["pending", "analyzing", "reopen"].includes(i.status)),
    [],
  );
  const [selId, setSelId] = useState(initialId ?? open[0]?.id ?? "");
  const inc: Incident | undefined = open.find((i) => i.id === selId);
  const brief = briefs[selId];
  const [opt, setOpt] = useState<string | null>(null);
  const [decision, setDecision] = useState<"" | "approve" | "modify" | "reject" | "escalate">("");
  const [reason, setReason] = useState("");
  const [reanalyze, setReanalyze] = useState(true);
  const [modVal, setModVal] = useState("");
  const [done, setDone] = useState(false);
  const pick = (id: string) => { setSelId(id); setOpt(null); setDecision(""); setDone(false); setReason(""); };
  const chosen = opt ?? brief?.recommended ?? null;
  const canConfirm =
    decision === "approve" || decision === "escalate" ||
    (decision === "modify" && modVal.trim() !== "") ||
    (decision === "reject" && reason.trim() !== "");

  return (
    <div className="scr">
      <div className="scrh">
        <div>
          <div className="t">Approvals</div>
          <div className="c num">LANGGRAPH RESUME · INCIDENT당 동시 PENDING 1건 (헌법 1-4)</div>
        </div>
      </div>

      <div className="chain">
        {/* ① 인시던트 */}
        <div className="cnode">
          <div className="cnh num">01 · INCIDENT</div>
          {open.map((i) => (
            <button key={i.id} className={"cinc" + (i.id === selId ? " on" : "")} onClick={() => pick(i.id)}>
              <span className={"qtick " + (i.sev === "critical" ? "crit" : "warn")} />
              <span className="tt">{i.title}</span>
              <span className="ss num">{i.chamber} · score {i.score}{i.regime ? " · REGIME" : ""}</span>
            </button>
          ))}
        </div>
        <div className="carrow">→</div>

        {/* ② 상황·근거 */}
        <div className="cnode wide">
          <div className="cnh num">02 · 판정 & 근거</div>
          {brief ? (
            <>
              <div className="verdict">
                <span className="vp" style={{ background: VERDICT_COLOR[brief.verdict] }} />
                <b>{brief.verdictKo}</b>
                <span className="num" style={{ color: "var(--faint)" }}>conf {brief.confidence.toFixed(2)}</span>
              </div>
              <div className="vreason">{brief.reason}</div>
              {brief.evidence.map((e, i) => (
                <div className="ev" key={i}><i className="num">E{i + 1}</i>{e}</div>
              ))}
              <div className="ev counter"><i className="num">반증</i>{brief.counter}</div>
            </>
          ) : (
            <div className="vreason" style={{ color: "var(--faint)" }}>
              리포트 수합 중 (ANALYZING) — Supervisor Brief 대기.{inc && inc.score < 31 ? " score<31 — 수동 분석 요청 건." : ""}
            </div>
          )}
        </div>
        <div className="carrow">→</div>

        {/* ③ 옵션 3종 */}
        <div className="cnode wide">
          <div className="cnh num">03 · 옵션 (병렬 리포트 3종)</div>
          {brief ? brief.options.map((o) => (
            <button
              key={o.key}
              className={"opt" + (chosen === o.key ? " on" : "") + (o.rejected ? " rej" : "")}
              onClick={() => setOpt(o.key)}
            >
              <div className="oh">
                <span className={"atype " + (o.key === "limit" ? "lim" : o.key === "recipe" ? "rcp" : "mnt")}>
                  {o.key === "limit" ? "LIM" : o.key === "recipe" ? "RCP" : "MNT"}
                </span>
                <b>{o.title}</b>
                {brief.recommended === o.key && <span className="rec num">추천 1위</span>}
                <span className="num" style={{ marginLeft: "auto", color: "var(--faint)" }}>{o.confidence.toFixed(2)}</span>
              </div>
              <div className="oa">{o.action} · {o.feasibility}</div>
              {o.rejected && <div className="orj">기각 사유 — {o.rejected}</div>}
            </button>
          )) : <div className="vreason" style={{ color: "var(--faint)" }}>—</div>}
        </div>
        <div className="carrow">→</div>

        {/* ④ 결정 */}
        <div className="cnode">
          <div className="cnh num">04 · 결정</div>
          {(["approve", "modify", "reject", "escalate"] as const).map((d) => (
            <button key={d} className={"dbtn " + d + (decision === d ? " on" : "")} onClick={() => { setDecision(d); setDone(false); }}>
              {d === "approve" ? "승인" : d === "modify" ? "수정 승인" : d === "reject" ? "반려" : "에스컬레이션"}
            </button>
          ))}
          <div className="cnfoot num">reject = 엔지니어 주도 (v1.4)</div>
        </div>

        {/* ⑤ 조건 노드 */}
        {(decision === "reject" || decision === "modify") && (
          <>
            <div className="carrow">→</div>
            <div className="cnode">
              <div className="cnh num">05 · {decision === "reject" ? "반려 상세" : "수정 값"}</div>
              {decision === "reject" ? (
                <>
                  <textarea className="cinput" placeholder="반려 사유 (필수)" value={reason} onChange={(e) => setReason(e.target.value)} />
                  <div className="tgl">
                    <button className={"fchip" + (reanalyze ? " on" : "")} onClick={() => setReanalyze(true)}>재분석 (analyzing)</button>
                    <button className={"fchip" + (!reanalyze ? " on" : "")} onClick={() => setReanalyze(false)}>종료 (closed)</button>
                  </div>
                </>
              ) : (
                <input className="cinput" placeholder="수정 값 (예: +3.2%)" value={modVal} onChange={(e) => setModVal(e.target.value)} />
              )}
            </div>
          </>
        )}

        <div className="carrow">→</div>
        {/* ⑥ 확정 */}
        <div className="cnode">
          <div className="cnh num">확정</div>
          <button className="gopill" disabled={!canConfirm || done} style={{ opacity: canConfirm && !done ? 1 : .45 }} onClick={() => setDone(true)}>
            Command(resume) 실행
          </button>
          {done && (
            <div className="cdone">
              <div className="num" style={{ color: "var(--mint-deep)", fontWeight: 700 }}>✓ {decision === "approve" ? "APPROVED" : decision === "modify" ? "APPROVED (MODIFIED)" : decision === "reject" ? (reanalyze ? "REJECTED → 재분석" : "REJECTED → 종료") : "ESCALATED"}</div>
              <div className="num" style={{ color: "var(--faint)", fontSize: 10 }}>
                approval_records 기록 · {decision === "approve" || decision === "modify" ? `fdc.correction 발행 (${chosen})` : "correction 미발행"}
              </div>
            </div>
          )}
          <div className="cnfoot num">Incident당 pending 1건 · 감사 추적 보존</div>
        </div>
      </div>
    </div>
  );
}
