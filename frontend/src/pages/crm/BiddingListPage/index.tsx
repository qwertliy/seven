import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Input,
  message,
  type TableColumnsType,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { Link } from "react-router-dom";
import {
  createOpportunityBidding,
  fetchBiddings,
  fetchCrmMetaOptions,
  fetchOpportunities,
  updateOpportunityBidding,
  type BiddingListItem,
  type OpportunityBiddingFormPayload,
  type OpportunityItem,
  type OptionItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import StageTag from "@/components/crm/StageTag";
import { formatCurrency } from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import UserProfilePopover from "@/components/UserProfilePopover";
import "@/styles/common.css";
import { submitOnEnter } from "@/utils/form";
import BiddingFormModal from "../OpportunityDetailPage/BiddingFormModal";
import Select from "@/components/Select";

function getBiddingTone(status: string) {
  if (status === "WON") {
    return "success" as const;
  }
  if (["LOST", "ABANDONED"].includes(status)) {
    return "danger" as const;
  }
  if (status === "SUBMITTED") {
    return "info" as const;
  }
  if (status === "PENDING") {
    return "warning" as const;
  }
  return "info" as const;
}

function BiddingListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [items, setItems] = useState<BiddingListItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [opportunities, setOpportunities] = useState<OpportunityItem[]>([]);
  const [stats, setStats] = useState({
    total: 0,
    inProgressCount: 0,
    wonCount: 0,
    wonRate: 0,
    lostCount: 0,
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [biddingType, setBiddingType] = useState<string>();
  const [bidDeadline, setBidDeadline] = useState<string>();
  const [ownerId, setOwnerId] = useState<number>();
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<BiddingListItem | null>(null);
  const [selectedOpportunityId, setSelectedOpportunityId] = useState<number>();

  const loadData = async () => {
    setLoading(true);
    try {
      const [meta, opportunityResponse, response] = await Promise.all([
        fetchCrmMetaOptions(),
        fetchOpportunities({ page: 1, pageSize: 100 }),
        fetchBiddings({
          keyword: keyword || undefined,
          status,
          biddingType,
          bidDeadline,
          ownerId,
          page,
          pageSize,
        }),
      ]);
      setUsers(meta.users);
      setOpportunities(opportunityResponse.items);
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载招投标列表失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<BiddingListItem> = [
    {
      title: "项目编号",
      dataIndex: "projectCode",
      width: 120,
      render: (_, record) =>
        record.projectCode || `ZB${String(record.id).padStart(8, "0")}`,
    },
    {
      title: "项目名称",
      dataIndex: "biddingName",
      width: 260,
      fixed: "left",
      render: (_, record) => (
        <Link
          className="prototype-link font-medium"
          to={`/crm/biddings/${record.id}`}
        >
          {record.biddingName}
        </Link>
      ),
    },
    {
      title: "招标单位",
      dataIndex: "enterpriseName",
      width: 180,
      render: (_, record) =>
        record.enterpriseName || record.tenderCompany || "-",
    },
    {
      title: "项目类型",
      dataIndex: "biddingType",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "预算金额",
      dataIndex: "budgetAmount",
      width: 130,
      render: (value?: number) => formatCurrency(value),
    },
    {
      title: "投标金额",
      dataIndex: "bidAmount",
      width: 130,
      render: (value?: number) => (
        <span className="font-semibold">{formatCurrency(value)}</span>
      ),
    },
    {
      title: "投标状态",
      dataIndex: "statusLabel",
      width: 120,
      render: (_, record) => (
        <StageTag
          label={record.statusLabel || record.status}
          tone={getBiddingTone(record.status)}
        />
      ),
    },
    {
      title: "投标截止",
      dataIndex: "bidDeadline",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="crm:bidding:update">
            <Button
              size="small"
              type={record.status === "PENDING" ? "primary" : "default"}
              onClick={() => {
                setEditingItem(record);
                setSelectedOpportunityId(record.opportunityId);
                setModalOpen(true);
              }}
            >
              编辑
            </Button>
          </PermissionControl>
          <Link to={`/crm/biddings/${record.id}`}>
            <Button size="small" color="default" variant="filled">
              详情
            </Button>
          </Link>
          {record.status === "WON" ? (
            <Link
              to={`/crm/contracts?enterpriseId=${
                record.enterpriseId || ""
              }&amount=${
                record.bidAmount || record.budgetAmount || ""
              }&name=${encodeURIComponent(record.biddingName)}&ownerId=${
                record.ownerId || ""
              }`}
            >
              <Button size="small" color="default" variant="filled">
                签合同
              </Button>
            </Link>
          ) : null}
          {record.status === "ABANDONED" ? (
            <Button size="small" color="default" variant="filled">
              竞对分析
            </Button>
          ) : null}
        </div>
      ),
    },
  ];

  const ownerOptions = useMemo(
    () => users.map((item) => ({ label: item.name, value: item.id })),
    [users]
  );
  const submitForm = async (payload: OpportunityBiddingFormPayload) => {
    const targetOpportunityId =
      editingItem?.opportunityId || selectedOpportunityId;
    if (!targetOpportunityId) {
      messageApi.error("请选择关联商机后再保存");
      return;
    }
    setSubmitting(true);
    try {
      if (editingItem) {
        await updateOpportunityBidding(editingItem.id, payload);
        messageApi.success("招投标已更新");
      } else {
        await createOpportunityBidding(targetOpportunityId, payload);
        messageApi.success("招投标已创建");
      }
      setModalOpen(false);
      setEditingItem(null);
      setSelectedOpportunityId(undefined);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "招投标保存失败"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="招投标管理"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button icon={<i className="bi bi-download" />}>导出</Button>
            <PermissionControl permission="crm:bidding:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => {
                  setEditingItem(null);
                  setSelectedOpportunityId(undefined);
                  setModalOpen(true);
                }}
              >
                新增投标
              </Button>
            </PermissionControl>
          </div>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
        <MetricCard
          value={`${stats.total}`}
          label="投标项目"
          valueClassName="text-[18px] font-bold"
        />
        <MetricCard
          value={`${stats.inProgressCount}`}
          label="进行中"
          valueClassName="text-[18px] font-bold text-amber-600"
        />
        <MetricCard
          value={`${stats.wonCount}`}
          label="已中标"
          valueClassName="text-[18px] font-bold text-emerald-600"
        />
        <MetricCard
          value={`${stats.wonRate}%`}
          label="中标率"
          valueClassName="text-[18px] font-bold text-blue-600"
        />
        <MetricCard
          value={`${stats.lostCount}`}
          label="流失标"
          valueClassName="text-[18px] font-bold text-rose-600"
        />
      </div>

      <div
        className="prototype-filter-card"
        onKeyDown={submitOnEnter(() => {
          setPage(1);
          setQueryKey((previous) => previous + 1);
        })}
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="项目名称/招标单位"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">投标状态</label>
            <Select
              searchMode="off"
              allowClear
              placeholder="全部状态"
              value={status}
              onChange={setStatus}
              options={[
                { label: "准备中", value: "PENDING" },
                { label: "已投标", value: "SUBMITTED" },
                { label: "已中标", value: "WON" },
                { label: "已落标", value: "LOST" },
                { label: "流失标", value: "ABANDONED" },
                { label: "已放弃", value: "ABANDONED" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">项目类型</label>
            <Select
              searchMode="off"
              allowClear
              placeholder="全部类型"
              value={biddingType}
              onChange={setBiddingType}
              options={[
                { label: "公开招标", value: "公开招标" },
                { label: "邀请招标", value: "邀请招标" },
                { label: "竞争性谈判", value: "竞争性谈判" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">投标截止</label>
            <DatePicker
              className="w-full"
              placeholder="年 / 月 / 日"
              value={bidDeadline ? dayjs(bidDeadline) : null}
              onChange={(value: Dayjs | null) =>
                setBidDeadline(value?.format("YYYY-MM-DD"))
              }
            />
          </div>
          <div>
            <label className="prototype-filter-label">负责人</label>
            <Select
              allowClear
              placeholder="全部负责人"
              value={ownerId}
              onChange={setOwnerId}
              options={ownerOptions}
            />
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <Button
            type="primary"
            icon={<i className="bi bi-search" />}
            onClick={() => {
              setPage(1);
              setQueryKey((previous) => previous + 1);
            }}
          >
            查询
          </Button>
          <Button
            onClick={() => {
              setKeyword("");
              setStatus(undefined);
              setBiddingType(undefined);
              setBidDeadline(undefined);
              setOwnerId(undefined);
              setPage(1);
              setQueryKey((previous) => previous + 1);
            }}
          >
            重置
          </Button>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<BiddingListItem>
          rowKey="id"
          className="prototype-ant-table crm-project-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1600 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <BiddingFormModal
        open={modalOpen}
        initialValues={editingItem}
        opportunities={opportunities}
        selectedOpportunityId={selectedOpportunityId}
        onOpportunityChange={setSelectedOpportunityId}
        loading={submitting}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        onSubmit={submitForm}
      />
    </div>
  );
}

export default BiddingListPage;
