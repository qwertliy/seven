import { useMemo, useState } from "react";
import { Button, Card, Form, Input, Modal, Select, Space, Tag, message, type TableColumnsType } from "antd";
import { BarChart3, Eye, Pencil, Plus, RotateCcw, Search, Trash2, TrendingUp, Users } from "lucide-react";
import dayjs from "dayjs";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import { formatPrintDateTimeMinute } from "@/utils/date";
import {
  activityStatusColor,
  activityStatusOptions,
  activityStatusText,
  activityTypeOptions,
  activityTypeText,
  type ActivityFormValues,
  type ActivityItem,
  type ActivityStatus,
  type ActivityType,
} from "./constants";
import ActivityDetailModal from "./components/ActivityDetailModal";
import ActivityFormModal from "./components/ActivityFormModal";
import { getActivityStatus, nextActivityCode, readActivities, saveActivities } from "./storage";

type FilterValues = {
  keyword?: string;
  activityType?: ActivityType;
  status?: ActivityStatus;
};

type DetailState = {
  mode: "detail" | "data";
  record: ActivityItem;
} | null;

const defaultPageSize = 10;

function normalizeKeyword(value?: string) {
  return value?.trim().toLowerCase() ?? "";
}

/** Render operation activity management with local CRUD, filtering, and metrics. */
function ActivityManagementPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [activities, setActivities] = useState<ActivityItem[]>(() => readActivities());
  const [filters, setFilters] = useState<FilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(defaultPageSize);
  const [selectedRowKeys, setSelectedRowKeys] = useState<React.Key[]>([]);
  const [editingRecord, setEditingRecord] = useState<ActivityItem | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [detailState, setDetailState] = useState<DetailState>(null);

  const filteredActivities = useMemo(() => {
    const keyword = normalizeKeyword(filters.keyword);
    return activities.filter((activity) => {
      const matchedKeyword =
        !keyword ||
        activity.activityName.toLowerCase().includes(keyword) ||
        activity.activityCode.toLowerCase().includes(keyword);
      const matchedType = !filters.activityType || activity.activityType === filters.activityType;
      const matchedStatus = !filters.status || getActivityStatus(activity) === filters.status;
      return matchedKeyword && matchedType && matchedStatus;
    });
  }, [activities, filters]);

  const stats = useMemo(() => {
    const inProgressItems = activities.filter((item) => getActivityStatus(item) === "IN_PROGRESS");
    return {
      totalCount: activities.length,
      inProgressCount: inProgressItems.length,
      participantCount: activities.reduce((total, item) => total + item.participantCount, 0),
      conversionAmount: inProgressItems.reduce((total, item) => total + item.conversionAmount, 0),
    };
  }, [activities]);

  const columns: TableColumnsType<ActivityItem> = [
    {
      title: "活动编码",
      dataIndex: "activityCode",
      width: 130,
    },
    {
      title: "活动名称",
      dataIndex: "activityName",
      width: 220,
    },
    {
      title: "活动类型",
      dataIndex: "activityType",
      width: 120,
      render: (value: ActivityType) => activityTypeText[value],
    },
    {
      title: "状态",
      key: "status",
      width: 110,
      render: (_, record) => {
        const status = getActivityStatus(record);
        return <Tag color={activityStatusColor[status]}>{activityStatusText[status]}</Tag>;
      },
    },
    {
      title: "启用",
      dataIndex: "enabled",
      width: 90,
      render: (enabled: boolean) => (enabled ? "启用" : "停用"),
    },
    {
      title: "参与人次",
      dataIndex: "participantCount",
      width: 110,
      render: (value: number) => value.toLocaleString(),
    },
    {
      title: "转化金额",
      dataIndex: "conversionAmount",
      width: 120,
      render: (value: number) => `¥${value.toLocaleString()}`,
    },
    {
      title: "开始时间",
      dataIndex: "startAt",
      width: 160,
      render: (value: string) => formatPrintDateTimeMinute(value),
    },
    {
      title: "结束时间",
      dataIndex: "endAt",
      width: 160,
      render: (value: string) => formatPrintDateTimeMinute(value),
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 160,
      render: (value: string) => formatPrintDateTimeMinute(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 240,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Button
            size="small"
            color="default"
            variant="filled"
            icon={<Eye size={14} />}
            onClick={() => setDetailState({ mode: "detail", record })}
          >
            详情
          </Button>
          <Button
            size="small"
            color="default"
            variant="filled"
            icon={<BarChart3 size={14} />}
            onClick={() => setDetailState({ mode: "data", record })}
          >
            数据
          </Button>
          <Button
            size="small"
            color="default"
            variant="filled"
            icon={<Pencil size={14} />}
            onClick={() => {
              setEditingRecord(record);
              setFormOpen(true);
            }}
          >
            编辑
          </Button>
          <Button
            size="small"
            color="danger"
            variant="filled"
            icon={<Trash2 size={14} />}
            onClick={() => deleteActivity(record)}
          >
            删除
          </Button>
        </div>
      ),
    },
  ];

  function updateActivities(nextItems: ActivityItem[]) {
    setActivities(nextItems);
    saveActivities(nextItems);
  }

  function submitSearch() {
    setFilters(filterForm.getFieldsValue());
    setPage(1);
  }

  function resetSearch() {
    filterForm.resetFields();
    setFilters({});
    setPage(1);
  }

  function openCreateModal() {
    setEditingRecord(null);
    setFormOpen(true);
  }

  function submitActivity(values: ActivityFormValues) {
    const [startAt, endAt] = values.activityTime;
    const normalizedStartAt = dayjs(startAt as dayjs.ConfigType).format("YYYY-MM-DDTHH:mm:ss");
    const normalizedEndAt = dayjs(endAt as dayjs.ConfigType).format("YYYY-MM-DDTHH:mm:ss");
    const now = dayjs().format("YYYY-MM-DDTHH:mm:ss");

    if (editingRecord) {
      const nextItems = activities.map((item) =>
        item.id === editingRecord.id
          ? {
              ...item,
              activityName: values.activityName.trim(),
              activityType: values.activityType,
              enabled: values.enabled,
              participantCount: values.participantCount ?? 0,
              conversionAmount: values.conversionAmount ?? 0,
              startAt: normalizedStartAt,
              endAt: normalizedEndAt,
              ruleConfig: values.ruleConfig?.trim(),
              description: values.description?.trim(),
              updatedAt: now,
            }
          : item,
      );
      updateActivities(nextItems);
      messageApi.success("活动已保存");
    } else {
      const nextItem: ActivityItem = {
        id: String(Date.now()),
        activityCode: nextActivityCode(activities),
        activityName: values.activityName.trim(),
        activityType: values.activityType,
        enabled: values.enabled,
        participantCount: values.participantCount ?? 0,
        conversionAmount: values.conversionAmount ?? 0,
        startAt: normalizedStartAt,
        endAt: normalizedEndAt,
        createdAt: now,
        ruleConfig: values.ruleConfig?.trim(),
        description: values.description?.trim(),
      };
      updateActivities([nextItem, ...activities]);
      setPage(1);
      messageApi.success("活动已新增");
    }

    setFormOpen(false);
    setEditingRecord(null);
  }

  function deleteActivity(record: ActivityItem) {
    Modal.confirm({
      title: "删除活动",
      content: `确认删除活动「${record.activityName}」吗？`,
      okText: "删除",
      cancelText: "取消",
      okButtonProps: { danger: true },
      onOk: () => {
        updateActivities(activities.filter((item) => item.id !== record.id));
        setSelectedRowKeys((keys) => keys.filter((key) => key !== record.id));
        messageApi.success("活动已删除");
      },
    });
  }

  return (
    <>
      {contextHolder}
      <PageHeader
        title="活动管理"
        actions={
          <Button type="primary" icon={<Plus size={16} />} onClick={openCreateModal}>
            新增活动
          </Button>
        }
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-sm text-slate-500">活动总数</div>
              <div className="mt-2 text-2xl font-semibold">{stats.totalCount}</div>
            </div>
            <BarChart3 className="text-blue-500" size={28} />
          </div>
        </Card>
        <Card>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-sm text-slate-500">进行中活动</div>
              <div className="mt-2 text-2xl font-semibold">{stats.inProgressCount}</div>
            </div>
            <TrendingUp className="text-emerald-500" size={28} />
          </div>
        </Card>
        <Card>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-sm text-slate-500">累计参与人次</div>
              <div className="mt-2 text-2xl font-semibold">{stats.participantCount.toLocaleString()}</div>
            </div>
            <Users className="text-violet-500" size={28} />
          </div>
        </Card>
        <Card>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-sm text-slate-500">进行中转化金额</div>
              <div className="mt-2 text-2xl font-semibold">¥{stats.conversionAmount.toLocaleString()}</div>
            </div>
            <TrendingUp className="text-orange-500" size={28} />
          </div>
        </Card>
      </div>

      <div className="prototype-filter-card mt-4">
        <Form form={filterForm} layout="inline" onFinish={submitSearch}>
          <Form.Item name="keyword">
            <Input allowClear prefix={<Search size={16} />} placeholder="活动名称 / 编码" />
          </Form.Item>
          <Form.Item name="activityType">
            <Select allowClear showSearch className="min-w-40" options={activityTypeOptions} placeholder="全部类型" />
          </Form.Item>
          <Form.Item name="status">
            <Select allowClear showSearch className="min-w-36" options={activityStatusOptions} placeholder="全部状态" />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" icon={<Search size={16} />}>
                查询
              </Button>
              <Button icon={<RotateCcw size={16} />} onClick={resetSearch}>
                重置
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </div>

      <Card className="mt-4">
        <DataTable<ActivityItem>
          rowKey="id"
          columns={columns}
          dataSource={filteredActivities}
          rowSelection={{
            selectedRowKeys,
            onChange: setSelectedRowKeys,
          }}
          pagination={{
            current: page,
            pageSize,
            total: filteredActivities.length,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
        />
      </Card>

      <ActivityFormModal
        open={formOpen}
        mode={editingRecord ? "edit" : "create"}
        record={editingRecord}
        onCancel={() => {
          setFormOpen(false);
          setEditingRecord(null);
        }}
        onSubmit={submitActivity}
      />

      <ActivityDetailModal
        open={Boolean(detailState)}
        record={detailState?.record}
        mode={detailState?.mode ?? "detail"}
        status={detailState ? getActivityStatus(detailState.record) : undefined}
        onCancel={() => setDetailState(null)}
      />
    </>
  );
}

export default ActivityManagementPage;
