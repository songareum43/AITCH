import type { LiveChamberView, SensorKey } from "../live/useLiveFdc";
import { TODAY_ISO } from "../mock/alarms";
import AlarmGantt, { type GanttScope } from "./AlarmGantt";
import ChannelDetail, { type Pick } from "./ChannelDetail";

/**
 * 시간 패널 — **간트와 세부 그래프를 한 카드로** 묶는다.
 *
 * 둘을 따로 두면 x축이 같아도 카드 경계·헤더가 사이를 갈라 "이 그래프가 저 막대를
 * 설명한다"가 안 읽힌다. 한 카드에 넣고 좌측 여백(113px)을 공유하면 발동 구간 음영이
 * 위 간트 막대 바로 아래에 서서 관계가 글자 없이 보인다. 이 카드의 존재 이유가 그 정렬이다.
 *
 * 선택기(장비 / 챔버 / 지표)는 **화면 레벨로 올라갔다** (2026-08-07 축 분리).
 * 시간축과 wafer 순번축을 가르면서, 두 축이 공유하는 주어(장비·챔버)가 한쪽에 갇히면
 * 안 됐다 — 그 둘은 헤더가 든다. 지표만 시간축 쪽에 남았고 그것도 화면 레벨이다
 * (2026-08-08 부터 두 축은 아예 다른 화면 — ChamberTimeScreen / ChamberWaferScreen).
 * 이 카드는 이제 **그리는 일만** 한다.
 */
export default function Timeline({
  views, selectedId, scope, dayIso, pick, onPick,
}: {
  /** 선택 장비에 속한 챔버들 */
  views: LiveChamberView[];
  selectedId: string;
  scope: GanttScope;
  dayIso: string;
  pick: Pick | null;
  onPick: (p: { chamber: string; rule: string; sensor?: SensorKey }) => void;
}) {
  const view = views.find((v) => v.ch.id === selectedId) ?? views[0];
  const chamberId = view.ch.id;

  return (
    <div className="card gntcard">
      <div className="chead">
        <span className="t">지표별 발동 이력</span>
        <span className="cap num">
          {scope === "all" ? "전 챔버" : chamberId} · {dayIso}{dayIso === TODAY_ISO && " (오늘)"} · CHANNEL × TIME
        </span>
      </div>

      <AlarmGantt
        views={views} chamberId={chamberId} scope={scope} dayIso={dayIso}
        pick={pick} onPick={onPick}
      />

      {pick && <ChannelDetail pick={pick} dayIso={dayIso} />}
    </div>
  );
}
