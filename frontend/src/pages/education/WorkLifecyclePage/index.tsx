import { useEffect, useMemo, useState } from "react";
import { Empty, Spin, Tabs, message } from "antd";
import PageHeader from "@/components/PageHeader";
import FireOperatorLifecyclePage from "@/pages/education/FireOperatorLifecyclePage";
import { fetchLifecycleWorkTypes, type LifecycleWorkType } from "@/api/educationLifecycle";

/** Render the unified lifecycle page with per-work-type tabs. */
function WorkLifecyclePage() {
  const [workTypes, setWorkTypes] = useState<LifecycleWorkType[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeKey, setActiveKey] = useState<string>();

  useEffect(() => {
    setLoading(true);
    fetchLifecycleWorkTypes()
      .then((items) => {
        setWorkTypes(items);
        const fire = items.find((item) => item.flowType === "FIRE_OPERATOR");
        setActiveKey(String((fire || items[0])?.id || ""));
      })
      .catch((error) => {
        message.error(error instanceof Error ? error.message : "生命周期工种加载失败");
      })
      .finally(() => setLoading(false));
  }, []);

  const tabItems = useMemo(
    () =>
      workTypes.map((item) => ({
        key: String(item.id),
        label: item.name,
        children: (
          <FireOperatorLifecyclePage
            workTypeId={item.id}
            workTypeName={item.name}
            flowType={item.flowType}
            nodes={item.nodes.map((node) => ({ node: node.node, nodeName: node.nodeName }))}
          />
        ),
      })),
    [workTypes],
  );

  return (
    <div>
      <PageHeader title="工种生命周期管理" />
      {loading ? (
        <div className="flex min-h-[240px] items-center justify-center rounded-[8px] bg-white">
          <Spin tip="正在加载工种" />
        </div>
      ) : tabItems.length ? (
        <Tabs className="mb-4" activeKey={activeKey} items={tabItems} onChange={setActiveKey} />
      ) : (
        <div className="rounded-[8px] bg-white py-12">
          <Empty description="暂无启用工种" />
        </div>
      )}
    </div>
  );
}

export default WorkLifecyclePage;
