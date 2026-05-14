import { Tabs } from "antd";
import PageHeader from "@/components/PageHeader";
import FireOperatorLifecyclePage from "@/pages/education/FireOperatorLifecyclePage";

/** Render the unified lifecycle page with per-work-type tabs. */
function WorkLifecyclePage() {
  return (
    <div>
      <PageHeader title="工种生命周期管理" />
      <Tabs
        className="mb-4"
        defaultActiveKey="fire"
        items={[
          { key: "fire", label: "消防设施操作员", children: <FireOperatorLifecyclePage /> },
          { key: "engineer", label: "注册消防工程师", children: <div className="py-8 text-center text-slate-400">后续开发</div> },
          { key: "safety", label: "注册安全工程师", children: <div className="py-8 text-center text-slate-400">后续开发</div> },
          { key: "rescue", label: "应急救援员", children: <div className="py-8 text-center text-slate-400">后续开发</div> },
        ]}
      />
    </div>
  );
}

export default WorkLifecyclePage;
