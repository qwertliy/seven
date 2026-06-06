import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Tag, message, type TableColumnsType } from "antd";
import { Link2, RefreshCcw } from "lucide-react";
import {
  fetchAiPhoneCustomerChannels,
  syncAiPhoneCustomerChannels,
  type AiPhoneCustomerChannelItem,
} from "@/api/aiPhone";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import AiPhoneCustomerConfigTabs from "../components/AiPhoneCustomerConfigTabs";
import "@/styles/common.css";

function channelInitial(name: string) {
  return (name || "-").slice(0, 1);
}

/** AI客户渠道管理页。 */
export default function AiPhoneCustomerChannelPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<AiPhoneCustomerChannelItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetchAiPhoneCustomerChannels({ page, pageSize });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载渠道管理失败");
    } finally {
      setLoading(false);
    }
  }, [messageApi, page, pageSize]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleSync() {
    setLoading(true);
    try {
      const response = await syncAiPhoneCustomerChannels({ page, pageSize });
      setItems(response.items);
      setTotal(response.total);
      messageApi.success("渠道数据已同步");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步渠道数据失败");
    } finally {
      setLoading(false);
    }
  }

  const columns = useMemo<TableColumnsType<AiPhoneCustomerChannelItem>>(
    () => [
      {
        title: "渠道名称",
        dataIndex: "name",
        width: 360,
        render: (value: string) => (
          <span className="inline-flex items-center gap-2">
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-blue-500 text-xs font-semibold text-white">
              {channelInitial(value)}
            </span>
            <span className="font-medium text-slate-900">{value || "-"}</span>
          </span>
        ),
      },
      {
        title: "客户数量",
        dataIndex: "customerCount",
        width: 160,
        align: "center",
        render: (value: number) => value || 0,
      },
      {
        title: "状态",
        dataIndex: "statusText",
        width: 180,
        align: "center",
        render: (_: string, record) => (
          <Tag color={record.canDelete ? "green" : "default"}>
            {record.canDelete ? "可管理" : "系统内置"}
          </Tag>
        ),
      },
      {
        title: "操作",
        key: "actions",
        width: 180,
        align: "center",
        render: () => <span className="text-slate-400">-</span>,
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="渠道管理"
        actions={
          <div className="flex items-center gap-4">
            <span className="text-sm text-slate-500">共 {total} 个渠道</span>
            <PermissionControl permission="ai-phone:customer-channel:sync">
              <Button icon={<RefreshCcw size={16} />} loading={loading} onClick={() => void handleSync()}>
                同步
              </Button>
            </PermissionControl>
          </div>
        }
      />
      <AiPhoneCustomerConfigTabs />

      <div className="rounded-md border border-slate-200 bg-white">
        <div className="flex items-center gap-2 px-4 py-3 text-base font-semibold text-slate-900">
          <Link2 size={16} className="text-blue-500" />
          渠道管理
        </div>
        <DataTable<AiPhoneCustomerChannelItem>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={items}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
        />
      </div>
    </div>
  );
}
