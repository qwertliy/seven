import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Space, Tag, message, type TableColumnsType } from "antd";
import { RefreshCcw } from "lucide-react";
import {
  fetchAiPhoneCustomerGroups,
  syncAiPhoneCustomerGroups,
  type AiPhoneCustomerGroupItem,
} from "@/api/aiPhone";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatDateTime } from "@/utils/date";
import AiPhoneCustomerConfigTabs from "../components/AiPhoneCustomerConfigTabs";
import "@/styles/common.css";

function levelColor(level: number) {
  return { 1: "red", 2: "orange", 3: "blue", 4: "green" }[level] || "default";
}

/** AI客户分组管理页。 */
export default function AiPhoneCustomerGroupPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<AiPhoneCustomerGroupItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetchAiPhoneCustomerGroups({ page, pageSize });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载客户分组失败");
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
      const response = await syncAiPhoneCustomerGroups({ page, pageSize });
      setItems(response.items);
      setTotal(response.total);
      messageApi.success("客户分组已同步");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步客户分组失败");
    } finally {
      setLoading(false);
    }
  }

  const columns = useMemo<TableColumnsType<AiPhoneCustomerGroupItem>>(
    () => [
      {
        title: "分组名称",
        dataIndex: "name",
        width: 180,
        render: (value: string) => value || "-",
      },
      {
        title: "分组级别",
        dataIndex: "levelText",
        width: 170,
        render: (value: string, record) => <Tag color={levelColor(record.level)}>{value || "-"}</Tag>,
      },
      {
        title: "分组类型",
        dataIndex: "typeText",
        width: 130,
        render: (value: string) => <Tag color="green">{value || "-"}</Tag>,
      },
      {
        title: "客户数量",
        dataIndex: "customerCount",
        width: 120,
        render: (value: number) => <Tag color="blue">{value || 0} 人</Tag>,
      },
      {
        title: "描述",
        dataIndex: "description",
        width: 220,
        render: (value: string) => value || "-",
      },
      {
        title: "创建时间",
        dataIndex: "createdAt",
        width: 180,
        render: (value: string | null | undefined) => formatDateTime(value),
      },
      {
        title: "更新时间",
        dataIndex: "updatedAt",
        width: 180,
        render: (value: string | null | undefined) => formatDateTime(value),
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="客户分组管理"
        actions={
          <PermissionControl permission="ai-phone:customer-group:sync">
            <Button icon={<RefreshCcw size={16} />} loading={loading} onClick={() => void handleSync()}>
              同步
            </Button>
          </PermissionControl>
        }
      />
      <AiPhoneCustomerConfigTabs />

      <DataTable<AiPhoneCustomerGroupItem>
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={items}
        scroll={{ x: 1200 }}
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
  );
}
