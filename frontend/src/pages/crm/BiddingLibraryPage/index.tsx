import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, message, type TableColumnsType } from "antd";
import {
  createBiddingLibrary,
  fetchBiddingLibrary,
  fetchCrmMetaOptions,
  fetchEnterpriseOptions,
  updateBiddingLibrary,
  type BiddingLibraryFormPayload,
  type BiddingLibraryItem,
  type OptionItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import "@/styles/common.css";
import { submitOnEnter } from "@/utils/form";
import BiddingLibraryFormModal from "./BiddingLibraryFormModal";
import Select from "@/components/Select";

function BiddingLibraryPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [items, setItems] = useState<BiddingLibraryItem[]>([]);
  const [reminders, setReminders] = useState<BiddingLibraryItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [enterprises, setEnterprises] = useState<OptionItem[]>([]);
  const [stats, setStats] = useState({
    total: 0,
    yearlyCount: 0,
    biYearlyCount: 0,
    focusThisMonthCount: 0,
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [biddingCycle, setBiddingCycle] = useState<string>();
  const [projectType, setProjectType] = useState<string>();
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<BiddingLibraryItem | null>(
    null
  );

  const loadData = async () => {
    setLoading(true);
    try {
      const [meta, enterpriseOptions, response] = await Promise.all([
        fetchCrmMetaOptions(),
        fetchEnterpriseOptions(),
        fetchBiddingLibrary({
          keyword: keyword || undefined,
          biddingCycle,
          projectType,
          page,
          pageSize,
        }),
      ]);
      setUsers(meta.users);
      setEnterprises(enterpriseOptions);
      setItems(response.items);
      setReminders(response.reminders);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载招标库失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<BiddingLibraryItem> = [
    {
      title: "编号",
      dataIndex: "id",
      width: 90,
      render: (value: number) => `ZK${String(value).padStart(3, "0")}`,
    },
    {
      title: "甲方名称",
      dataIndex: "enterpriseName",
      width: 180,
      render: (value?: string) => value || "-",
    },
    { title: "招标项目类型", dataIndex: "projectType", width: 140 },
    {
      title: "招标周期",
      dataIndex: "biddingCycleLabel",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "历史招标月份",
      dataIndex: "historicalBiddingMonthsLabel",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "上次招标时间",
      dataIndex: "lastBiddingDate",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "上次中标方",
      dataIndex: "lastWinner",
      width: 160,
      render: (value?: string) => value || "-",
    },
    {
      title: "预估金额范围",
      dataIndex: "estimatedAmountRange",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "提醒设置",
      dataIndex: "reminderDaysAdvance",
      width: 140,
      render: (_, record) => (
        <div className="text-[12px] leading-5 text-slate-600">
          <div>提前{record.reminderDaysAdvance}天</div>
          <div className="text-slate-900">
            {record.reminderRecipientNames.join("、") || "-"}
          </div>
        </div>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="crm:bidding-library:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => {
                setEditingItem(record);
                setModalOpen(true);
              }}
            >
              编辑
            </Button>
          </PermissionControl>
          <Button size="small" color="default" variant="filled">
            查看历史
          </Button>
        </div>
      ),
    },
  ];

  const submitForm = async (payload: BiddingLibraryFormPayload) => {
    setSubmitting(true);
    try {
      if (editingItem) {
        await updateBiddingLibrary(editingItem.id, payload);
        messageApi.success("招标库已更新");
      } else {
        await createBiddingLibrary(payload);
        messageApi.success("招标库已新增");
      }
      setModalOpen(false);
      setEditingItem(null);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "招标库保存失败"
      );
    } finally {
      setSubmitting(false);
    }
  };

  const projectTypeOptions = useMemo(() => {
    const values = new Set(
      items.map((item) => item.projectType).filter(Boolean)
    );
    return [...values].map((item) => ({ label: item, value: item }));
  }, [items]);

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="招标库管理"
        actions={
          <PermissionControl permission="crm:bidding-library:create">
            <Button
              type="primary"
              icon={<i className="bi bi-plus-lg" />}
              onClick={() => {
                setEditingItem(null);
                setModalOpen(true);
              }}
            >
              手动新增
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-4 rounded-[8px] border border-amber-300 bg-amber-50 p-4">
        <div className="mb-3 text-sm font-semibold text-amber-800">
          <i className="bi bi-bell-fill mr-2" />
          即将到来的招标提醒
        </div>
        <div className="space-y-2">
          {reminders.length ? (
            reminders.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[6px] bg-white px-4 py-3"
              >
                <div className="text-sm text-slate-700">
                  <i className="bi bi-alarm text-amber-500 mr-2" />
                  <strong>{item.enterpriseName}</strong> - 预计
                  {item.historicalBiddingMonths?.[0]
                    ? `${item.historicalBiddingMonths[0]}月`
                    : "近期"}
                  招标（{item.projectType}）
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-semibold text-rose-600">
                    提前{item.reminderDaysAdvance}天提醒
                  </span>
                  <Button size="small" type="primary">
                    查看详情
                  </Button>
                </div>
              </div>
            ))
          ) : (
            <div className="rounded-[6px] bg-white px-4 py-3 text-sm text-slate-500">
              暂无即将到来的招标提醒
            </div>
          )}
        </div>
      </div>

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={`${stats.total}`}
          label="招标库总数"
          valueClassName="text-[18px] font-bold"
        />
        <MetricCard
          value={`${stats.yearlyCount}`}
          label="年度周期"
          valueClassName="text-[18px] font-bold text-blue-600"
        />
        <MetricCard
          value={`${stats.biYearlyCount}`}
          label="半年周期"
          valueClassName="text-[18px] font-bold text-emerald-600"
        />
        <MetricCard
          value={`${stats.focusThisMonthCount}`}
          label="本月需关注"
          valueClassName="text-[18px] font-bold text-amber-600"
        />
      </div>

      <div
        className="prototype-filter-card"
        onKeyDown={submitOnEnter(() => {
          setPage(1);
          setQueryKey((previous) => previous + 1);
        })}
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="甲方名称"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">招标周期</label>
            <Select
              allowClear
              placeholder="全部"
              value={biddingCycle}
              onChange={setBiddingCycle}
              options={[
                { label: "每年", value: "yearly" },
                { label: "每半年", value: "biyearly" },
                { label: "每两年", value: "every_two_years" },
                { label: "不定期", value: "irregular" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">项目类型</label>
            <Select
              allowClear
              placeholder="全部"
              value={projectType}
              onChange={setProjectType}
              options={projectTypeOptions}
            />
          </div>
          <div className="flex items-end gap-2">
            <Button
              type="primary"
              icon={<i className="bi bi-search" />}
              onClick={() => {
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              搜索
            </Button>
            <Button
              onClick={() => {
                setKeyword("");
                setBiddingCycle(undefined);
                setProjectType(undefined);
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              重置
            </Button>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<BiddingLibraryItem>
          rowKey="id"
          className="prototype-ant-table crm-project-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1560 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <BiddingLibraryFormModal
        open={modalOpen}
        initialValues={editingItem}
        enterprises={enterprises}
        users={users}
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

export default BiddingLibraryPage;
