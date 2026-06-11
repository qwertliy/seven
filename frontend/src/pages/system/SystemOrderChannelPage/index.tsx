import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Input, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import { dateTimeOrDash, textOrDash } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import {
  fetchSystemOrderChannels,
  type SystemOrderChannel,
} from "@/api/system";

const CHANNEL_TYPE_OPTIONS = [
  { label: "私企", value: "PRIVATE_ENTERPRISE" },
  { label: "国企", value: "STATE_OWNED_ENTERPRISE" },
  { label: "社会组织", value: "SOCIAL_ORGANIZATION" },
  { label: "个人", value: "INDIVIDUAL" },
  { label: "B端合同", value: "B_CONTRACT" },
];

function statusVariant(value?: string) {
  if (value === "APPROVED") return "success";
  if (value === "APPROVAL_REJECTED") return "danger";
  return "warning";
}

/**
 * Render the read-only order channel management list.
 */
function SystemOrderChannelPage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<SystemOrderChannel[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [channelType, setChannelType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchSystemOrderChannels({
        keyword: keyword || undefined,
        channelType,
        status,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载渠道列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const submitSearch = () => {
    if (page === 1) {
      setQueryKey((value) => value + 1);
      return;
    }
    setPage(1);
  };

  const resetSearch = () => {
    setKeyword("");
    setChannelType(undefined);
    setStatus(undefined);
    if (page === 1) {
      setQueryKey((value) => value + 1);
      return;
    }
    setPage(1);
  };

  const columns: TableColumnsType<SystemOrderChannel> = useMemo(
    () => [
      { title: "渠道编码", dataIndex: "channelCode", fixed: "left", width: 150, render: textOrDash },
      { title: "渠道名称", dataIndex: "channelName", width: 190, render: textOrDash },
      { title: "渠道类型", dataIndex: "channelTypeLabel", width: 130, render: textOrDash },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 120,
        render: (value?: string, record?: SystemOrderChannel) => {
          const label = record?.approvalStatusLabel || value || "-";
          const tag = <StatusTag variant={statusVariant(value)} label={label} />;
          const instanceId = record?.approvalInstanceId || record?.latestRequest?.approvalInstanceId;
          if (!instanceId) return tag;
          return (
            <button
              type="button"
              className="cursor-pointer border-0 bg-transparent p-0"
              onClick={() => setApprovalInstanceId(instanceId)}
              title="查看审批进程"
            >
              {tag}
            </button>
          );
        },
      },
      { title: "状态", dataIndex: "statusLabel", width: 100, render: textOrDash },
      {
        title: "底价数",
        dataIndex: "productPrices",
        width: 100,
        render: (value?: SystemOrderChannel["productPrices"]) => value?.length || 0,
      },
      { title: "备注", dataIndex: "remark", width: 220, render: textOrDash },
      {
        title: "创建人",
        dataIndex: "creatorName",
        width: 150,
        render: (_, record) => <UserProfilePopover userId={record.createdBy} name={record.creatorName} />,
      },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 100,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => navigate(`/system/order-channels/${record.id}`)}
            >
              详情
            </Button>
          </div>
        ),
      },
    ],
    [navigate],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="渠道管理" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(submitSearch)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="渠道编码 / 渠道名称" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">渠道类型</label>
            <Select allowClear searchMode="off" value={channelType} onChange={setChannelType} options={CHANNEL_TYPE_OPTIONS} />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select allowClear searchMode="off" value={status} onChange={setStatus} options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={submitSearch}>
            查询
          </Button>
          <Button onClick={resetSearch}>
            重置
          </Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<SystemOrderChannel>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (value) => `共 ${value} 条`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
          scroll={{ x: 1390 }}
        />
      </div>

      <ApprovalDetailDrawer open={Boolean(approvalInstanceId)} instanceId={approvalInstanceId} onClose={() => setApprovalInstanceId(undefined)} />
    </div>
  );
}

export default SystemOrderChannelPage;
