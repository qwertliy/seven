import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Input, Select, Space, Tag, message, type TableColumnsType } from "antd";
import { RefreshCcw, Search, Tags } from "lucide-react";
import {
  fetchAiPhoneCustomerTags,
  syncAiPhoneCustomerTags,
  type AiPhoneCustomerTagItem,
} from "@/api/aiPhone";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import AiPhoneCustomerConfigTabs from "../components/AiPhoneCustomerConfigTabs";
import "@/styles/common.css";

function departmentText(record: AiPhoneCustomerTagItem) {
  if (record.type === 0) return "全部部门";
  const names = record.departments.map((item) => item.name).filter(Boolean);
  return names.length ? names.join("、") : "-";
}

function typeColor(type: number) {
  return { 0: "blue", 1: "green", 2: "purple" }[type] || "default";
}

/** AI客户标签管理页。 */
export default function AiPhoneCustomerTagPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [allItems, setAllItems] = useState<AiPhoneCustomerTagItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [tagType, setTagType] = useState<number | undefined>();
  const [statistics, setStatistics] = useState<Record<string, number>>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetchAiPhoneCustomerTags({ page: 1, pageSize: 100 });
      setAllItems(response.items);
      setStatistics(response.statistics || {});
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载标签管理失败");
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
      const response = await syncAiPhoneCustomerTags({ page: 1, pageSize: 100 });
      setAllItems(response.items);
      setStatistics(response.statistics || {});
      messageApi.success("标签数据已同步");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步标签数据失败");
    } finally {
      setLoading(false);
    }
  }

  const filteredItems = useMemo(() => {
    const searchText = keyword.trim();
    return allItems.filter((item) => {
      const matchedKeyword = searchText
        ? item.name.includes(searchText) || item.id.includes(searchText) || (item.description || "").includes(searchText)
        : true;
      const matchedType = tagType === undefined ? true : item.type === tagType;
      return matchedKeyword && matchedType;
    });
  }, [allItems, keyword, tagType]);

  const pagedItems = useMemo(
    () => filteredItems.slice((page - 1) * pageSize, page * pageSize),
    [filteredItems, page, pageSize],
  );

  const columns = useMemo<TableColumnsType<AiPhoneCustomerTagItem>>(
    () => [
      {
        title: "标签名称",
        dataIndex: "name",
        width: 220,
        render: (value: string) => (
          <span className="inline-flex items-center gap-2">
            <span className="h-1.5 w-1.5 rounded-full bg-blue-500" />
            <span className="font-medium text-slate-900">{value || "-"}</span>
          </span>
        ),
      },
      {
        title: "标签类型",
        dataIndex: "typeText",
        width: 140,
        render: (value: string, record) => <Tag color={typeColor(record.type)}>{value || "-"}</Tag>,
      },
      {
        title: "可见部门",
        dataIndex: "departments",
        width: 260,
        render: (_: unknown, record) => <Tag color="green">{departmentText(record)}</Tag>,
      },
      {
        title: "用户数",
        dataIndex: "customerCount",
        width: 120,
        align: "center",
        render: (value: number) => <Tag color="blue">{value || 0}</Tag>,
      },
      {
        title: "描述",
        dataIndex: "description",
        width: 220,
        render: (value: string) => value || "-",
      },
      {
        title: "创建人",
        dataIndex: "createdBy",
        width: 140,
        render: (value: string) => value || "-",
      },
      {
        title: "操作",
        key: "actions",
        width: 160,
        align: "center",
        render: () => <span className="text-slate-400">-</span>,
      },
    ],
    [],
  );

  function handleSearch() {
    setPage(1);
  }

  function handleReset() {
    setKeyword("");
    setTagType(undefined);
    setPage(1);
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="标签管理"
        actions={
          <PermissionControl permission="ai-phone:customer-tag:sync">
            <Button icon={<RefreshCcw size={16} />} loading={loading} onClick={() => void handleSync()}>
              同步
            </Button>
          </PermissionControl>
        }
      />
      <AiPhoneCustomerConfigTabs />

      <div className="rounded-md border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <div className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Tags size={16} className="text-blue-500" />
            标签管理
          </div>
          <Space size={10}>
            <Tag color="blue">系统标签 {statistics.systemTagsCount ?? allItems.filter((item) => item.type === 0).length}</Tag>
            <Tag color="green">部门标签 {statistics.departmentTagsCount ?? allItems.filter((item) => item.type === 1).length}</Tag>
            <Tag>共 {filteredItems.length} 个标签</Tag>
          </Space>
        </div>
        <div className="flex flex-wrap gap-3 border-t border-slate-100 px-5 py-4">
          <Input
            allowClear
            placeholder="输入标签名称或ID"
            style={{ width: 220 }}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onPressEnter={handleSearch}
          />
          <Select
            allowClear
            placeholder="标签类型"
            style={{ width: 180 }}
            value={tagType}
            onChange={(value) => {
              setTagType(value);
              setPage(1);
            }}
            options={[
              { label: "系统标签", value: 0 },
              { label: "部门标签", value: 1 },
              { label: "个人标签", value: 2 },
            ]}
          />
          <Button type="primary" icon={<Search size={16} />} onClick={handleSearch}>
            搜索
          </Button>
          <Button icon={<RefreshCcw size={16} />} onClick={handleReset}>
            重置
          </Button>
        </div>
        <DataTable<AiPhoneCustomerTagItem>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={pagedItems}
          pagination={{
            current: page,
            pageSize,
            total: filteredItems.length,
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
