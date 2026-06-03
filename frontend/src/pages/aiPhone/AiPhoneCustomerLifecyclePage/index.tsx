import { useCallback, useEffect, useState } from "react";
import { Button, Empty, Space, Tag, Tooltip, message } from "antd";
import { RefreshCcw, Timer } from "lucide-react";
import {
  fetchAiPhoneCustomerLifecycleGroups,
  syncAiPhoneCustomerLifecycleGroups,
  type AiPhoneCustomerLifecycleGroup,
  type AiPhoneCustomerLifecycleStatus,
} from "@/api/aiPhone";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatDateTime } from "@/utils/date";
import AiPhoneCustomerConfigTabs from "../components/AiPhoneCustomerConfigTabs";
import "@/styles/common.css";

function departmentText(group: AiPhoneCustomerLifecycleGroup) {
  const names = group.departments.map((item) => item.name).filter(Boolean);
  return names.length ? names.join("；") : "-";
}

function statusTitle(status: AiPhoneCustomerLifecycleStatus) {
  const markers = [
    status.timeFlag ? "需设置跟进时间" : "",
    status.amountFlag ? "需设置金额" : "",
    status.isDealed ? "成交状态" : "",
  ].filter(Boolean);
  return markers.length ? markers.join("，") : status.name;
}

/** AI客户生命周期管理页。 */
export default function AiPhoneCustomerLifecyclePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<AiPhoneCustomerLifecycleGroup[]>([]);
  const [loading, setLoading] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetchAiPhoneCustomerLifecycleGroups();
      setItems(response.items);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载客户生命周期失败");
    } finally {
      setLoading(false);
    }
  }, [messageApi]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleSync() {
    setLoading(true);
    try {
      const response = await syncAiPhoneCustomerLifecycleGroups();
      setItems(response.items);
      messageApi.success("客户生命周期已同步");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步客户生命周期失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="客户生命周期管理"
        actions={
          <PermissionControl permission="ai-phone:customer-lifecycle:sync">
            <Button icon={<RefreshCcw size={16} />} loading={loading} onClick={() => void handleSync()}>
              同步
            </Button>
          </PermissionControl>
        }
      />
      <AiPhoneCustomerConfigTabs />

      <div className="space-y-4">
        {!loading && !items.length ? <Empty description="暂无生命周期分组" /> : null}
        {items.map((group) => (
          <section key={group.id} className="rounded-md border border-slate-200 bg-white shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold text-slate-900">{group.name || "-"}</span>
                {group.isDefault ? <Tag color="blue">默认分组</Tag> : null}
              </div>
              <span className="text-sm text-slate-400">共 {group.statuses.length} 个阶段</span>
            </div>
            <div className="px-5 py-4">
              <div className="mb-3 text-sm text-slate-600">生命周期流程：</div>
              <div className="overflow-x-auto rounded-md bg-slate-50 px-6 py-5">
                <div className="flex min-w-max items-start gap-8">
                  {group.statuses.map((status, index) => (
                    <div key={status.id || `${status.name}-${index}`} className="flex items-start gap-8">
                      <Tooltip title={statusTitle(status)}>
                        <div className="w-24 text-center">
                          <div className="mx-auto flex h-8 w-8 items-center justify-center rounded-full bg-blue-500 text-sm font-semibold text-white">
                            {status.sort || index + 1}
                          </div>
                          <div className="mt-2 text-sm font-medium text-slate-800">{status.name || "-"}</div>
                          {(status.timeFlag || status.amountFlag || status.isDealed) ? (
                            <div className="mt-1 flex justify-center text-slate-400">
                              <Timer size={13} />
                            </div>
                          ) : null}
                        </div>
                      </Tooltip>
                      {index < group.statuses.length - 1 ? (
                        <div className="mt-4 h-px w-10 bg-slate-300" />
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>
              <div className="mt-4 grid grid-cols-1 gap-3 text-sm text-slate-500 md:grid-cols-2">
                <div>
                  <span className="text-slate-400">应用部门：</span>
                  <span>{departmentText(group)}</span>
                </div>
                <div>
                  <span className="text-slate-400">创建时间：</span>
                  <span>{formatDateTime(group.createdAt)}</span>
                </div>
                <div>
                  <span className="text-slate-400">更新时间：</span>
                  <span>{formatDateTime(group.updatedAt)}</span>
                </div>
                <div>
                  <span className="text-slate-400">创建者：</span>
                  <span>{group.createdBy || "-"}</span>
                </div>
              </div>
            </div>
          </section>
        ))}
        {loading ? (
          <div className="rounded-md border border-slate-200 bg-white px-5 py-10 text-center text-slate-400">
            加载中...
          </div>
        ) : null}
      </div>
    </div>
  );
}
