import { type ReactNode } from "react";

type Hotspot = {
  id: number;
  label: string;
  x: string;
  y: string;
  forbidden?: boolean;
};

const hotspots: Hotspot[] = [
  { id: 1, label: "报警信息区", x: "20%", y: "20%" },
  { id: 2, label: "消音键", x: "24%", y: "74%" },
  { id: 3, label: "复位键", x: "38%", y: "76%", forbidden: true },
  { id: 4, label: "末端试水阀", x: "74%", y: "42%" },
  { id: 5, label: "压力表", x: "84%", y: "30%" },
];

function HotspotMark({ item }: { item: Hotspot }) {
  return (
    <div
      className={`absolute flex h-8 w-8 items-center justify-center rounded-full text-xs font-semibold text-white shadow-[0_0_0_5px_rgba(37,99,235,0.14)] ${
        item.forbidden ? "bg-red-600" : "bg-blue-600"
      }`}
      style={{ left: item.x, top: item.y }}
      title={item.label}
    >
      {item.id}
    </div>
  );
}

function SectionTitle({ icon, title, count }: { icon?: ReactNode; title: string; count?: string }) {
  return (
    <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
      {icon}
      <span>{title}</span>
      {count ? <span className="text-xs font-normal text-slate-400">{count}</span> : null}
    </div>
  );
}

/** Render the 2D scene canvas preview with hotspots used by scene detail and PAD preview modals. */
function ScenePreviewCanvas() {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.15fr_1fr]">
      <div>
        <SectionTitle title="场景预览与热点标注" count="5 个点位" />
        <div className="relative h-[360px] overflow-hidden rounded-lg border border-slate-300 bg-gradient-to-b from-slate-200 to-slate-50">
          <div className="absolute inset-0 bg-[linear-gradient(90deg,rgba(15,23,42,0.05)_1px,transparent_1px),linear-gradient(rgba(15,23,42,0.05)_1px,transparent_1px)] bg-[length:34px_34px]" />
          <div className="absolute left-[8%] top-[10%] h-[72%] w-[40%] rounded-xl border-[6px] border-slate-500 bg-slate-800">
            <div className="absolute left-[12%] right-[12%] top-[9%] h-[24%] rounded bg-slate-950 p-3 font-mono text-[11px] leading-5 text-cyan-300">
              FIRE ALARM
              <br />
              ZONE 03 · LOOP 12
            </div>
            <div className="absolute bottom-[10%] left-[12%] right-[12%] grid grid-cols-3 gap-2">
              {["消音", "确认", "复位", "自检", "启动", "停止"].map((item) => (
                <div
                  key={item}
                  className="flex h-9 items-center justify-center rounded-md bg-slate-200 text-xs font-semibold text-slate-700"
                >
                  {item}
                </div>
              ))}
            </div>
          </div>
          <div className="absolute right-[11%] top-[16%] h-[60%] w-[30%] rounded-2xl border-[8px] border-slate-500" />
          <div className="absolute right-[20%] top-[38%] h-[74px] w-[74px] rounded-full border-[9px] border-red-500 bg-white" />
          {hotspots.map((item) => (
            <HotspotMark key={item.id} item={item} />
          ))}
          <div className="absolute bottom-3 left-3 rounded-md bg-white/85 px-3 py-1 text-xs text-slate-600">
            支持热点指认、步骤命中和禁止性错误判定
          </div>
        </div>
      </div>
      <div>
        <SectionTitle title="热点点位" count="点击 PAD 时按此顺序提示" />
        <div className="overflow-hidden rounded-lg border border-slate-100">
          {hotspots.map((item) => (
            <div key={item.id} className="flex items-center gap-3 border-b border-slate-100 px-3 py-3 last:border-b-0">
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold text-white ${
                  item.forbidden ? "bg-red-600" : "bg-blue-600"
                }`}
              >
                {item.id}
              </span>
              <div className="min-w-0 flex-1">
                <div className="font-medium text-slate-900">{item.label}</div>
                <div className="mt-0.5 font-mono text-xs text-slate-400">
                  x:{item.x} y:{item.y}
                </div>
              </div>
              {item.forbidden ? (
                <span className="rounded-full bg-red-50 px-2 py-1 text-xs font-medium text-red-600">
                  清本题
                </span>
              ) : null}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default ScenePreviewCanvas;
