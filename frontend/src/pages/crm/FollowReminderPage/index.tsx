import dayjs, { type Dayjs } from "dayjs";
import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Link } from "react-router-dom";
import {
  Button,
  DatePicker,
  Form,
  Modal,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import {
  createCCustomerFollowRecord,
  createCLeadFollowRecord,
  fetchCCrmMetaOptions,
  fetchCFieldOptions,
  fetchCFollowReminders,
  type FieldOptionGroups,
  type FollowReminderItem,
  type OptionItem,
} from "@/api/crm";
import {
  cancelReminderTask,
  doneReminderTask,
  updateReminderTask,
} from "@/api/reminders";
import FollowRecordModal from "@/components/crm/FollowRecordModal";
import MetricCard from "@/components/crm/MetricCard";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import {
  dateTimeOrDash,
  enumLabel,
  textOrDash,
  userOptions,
} from "../cCrmShared";

type ReminderStats = {
  total: number;
  overdue: number;
  today: number;
  tomorrow: number;
  future: number;
  week: number;
};

const reminderTypeOptions = [
  { label: "已超时", value: "overdue" },
  { label: "今日待跟进", value: "today" },
  { label: "明日待跟进", value: "tomorrow" },
  { label: "未来待跟进", value: "future" },
];

const bizTypeOptions = [
  { label: "线索跟进提醒", value: "lead" },
  { label: "客户跟进提醒", value: "customer" },
];

const reminderTypeLabelMap: Record<string, string> = {
  overdue: "已超时",
  today: "今日待办",
  tomorrow: "明日待办",
  future: "待跟进",
};

function reminderVariant(value?: string) {
  if (value === "overdue") return "danger";
  if (value === "today" || value === "tomorrow") return "warning";
  return "info";
}

function reminderRowClassName(record: FollowReminderItem) {
  if (record.reminderType === "overdue") return "crm-reminder-row-overdue";
  if (record.reminderType === "today") return "crm-reminder-row-today";
  return "crm-reminder-row-future";
}

function reminderTimeHint(record: FollowReminderItem) {
  if (!record.nextFollowTime) return "-";
  const target = dayjs(record.nextFollowTime);
  if (!target.isValid()) return "-";
  if (record.reminderType === "overdue") {
    const days = Math.max(
      0,
      dayjs().startOf("day").diff(target.startOf("day"), "day")
    );
    return `已超时${days || 1}天`;
  }
  if (record.reminderType === "today") return `今日 ${target.format("HH:mm")}`;
  if (record.reminderType === "tomorrow")
    return `明日 ${target.format("HH:mm")}`;
  return target.format("MM-DD HH:mm");
}

/**
 * Render C-end follow reminders page according to the CRM reminder prototype.
 */
function FollowReminderPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [rescheduleForm] = Form.useForm<{ nextFollowTime?: Dayjs }>();
  const [items, setItems] = useState<FollowReminderItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [stats, setStats] = useState<ReminderStats>({
    total: 0,
    overdue: 0,
    today: 0,
    tomorrow: 0,
    future: 0,
    week: 0,
  });
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [reminderType, setReminderType] = useState<string>();
  const [bizType, setBizType] = useState<string>();
  const [ownerId, setOwnerId] = useState<number>();
  const [reminderDate, setReminderDate] = useState<string>();
  const [followTarget, setFollowTarget] = useState<FollowReminderItem | null>(
    null
  );
  const [rescheduleTarget, setRescheduleTarget] =
    useState<FollowReminderItem | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);

  const loadMeta = async () => {
    try {
      const [meta, options] = await Promise.all([
        fetchCCrmMetaOptions(),
        fetchCFieldOptions(),
      ]);
      setUsers(meta.customerUsers);
      setOwnerScopeType(meta.customerOwnerScopeType);
      setFieldOptions(options);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败"
      );
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCFollowReminders({
        reminderType,
        bizType,
        ownerId: ownerScopeType === "SELF" ? undefined : ownerId,
        reminderDate,
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载跟进提醒失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadMeta();
  }, []);

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey, ownerScopeType]);

  const columns: TableColumnsType<FollowReminderItem> = useMemo(
    () => [
      {
        title: "提醒时间",
        dataIndex: "nextFollowTime",
        fixed: "left",
        width: 190,
        render: (value: string | undefined, record) => (
          <div>
            <div
              className={
                record.reminderType === "overdue"
                  ? "font-medium text-rose-600"
                  : record.reminderType === "today"
                  ? "font-medium text-amber-600"
                  : "font-medium"
              }
            >
              {dateTimeOrDash(value)}
            </div>
            <div
              className={
                record.reminderType === "overdue"
                  ? "mt-1 text-[11px] text-rose-600"
                  : "mt-1 text-[11px] text-slate-500"
              }
            >
              {reminderTimeHint(record)}
            </div>
          </div>
        ),
      },
      {
        title: "客户姓名",
        dataIndex: "bizName",
        width: 150,
        render: (value: string | undefined, record) => (
          <Link
            className="prototype-link"
            to={
              record.bizType === "lead"
                ? `/crm/leads/${record.bizId}`
                : `/crm/customers/${record.bizId}`
            }
          >
            {textOrDash(value)}
          </Link>
        ),
      },
      { title: "联系电话", dataIndex: "phone", width: 140, render: textOrDash },
      {
        title: "提醒类型",
        dataIndex: "bizType",
        width: 140,
        render: (value: string) => (
          <StatusTag
            variant="warning"
            label={value === "lead" ? "线索跟进" : "客户跟进"}
          />
        ),
      },
      {
        title: "提醒内容",
        dataIndex: "reminderContent",
        width: 320,
        render: (value: string | undefined, record) => {
          const content = value || `请按计划跟进${record.bizName || "客户"}`;
          return (
            <Tooltip title={content}>
              <span className="block max-w-[300px] truncate">{content}</span>
            </Tooltip>
          );
        },
      },
      {
        title: "客户状态",
        dataIndex: "customerStatus",
        width: 130,
        render: (value: string | undefined, record) => (
          <StatusTag
            variant={
              record.bizType === "lead" && value === "in_progress"
                ? "success"
                : "info"
            }
            label={enumLabel(
              fieldOptions,
              record.bizType === "lead" ? "FOLLOW_STATUS" : "CUSTOMER_STATUS",
              value
            )}
          />
        ),
      },
      {
        title: "归属销售",
        dataIndex: "ownerName",
        width: 150,
        render: (_, record) => (
          <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
        ),
      },
      {
        title: "状态",
        dataIndex: "reminderType",
        width: 120,
        render: (value: string) => (
          <StatusTag
            variant={reminderVariant(value)}
            label={reminderTypeLabelMap[value] || value || "-"}
          />
        ),
      },
      {
        title: "操作",
        key: "actions",
        fixed: "right",
        width: 230,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission={record.bizType === "lead" ? "crm:c-lead:follow" : "crm:c-customer:follow"}>
              <PermissionControl permission="reminder:task:done">
                <Button
                  size="small"
                  type="primary"
                  onClick={() => setFollowTarget(record)}
                >
                  {record.reminderType === "overdue" ? "立即跟进" : "跟进"}
                </Button>
              </PermissionControl>
            </PermissionControl>
            <PermissionControl permission="reminder:task:update">
              <Button
                size="small"
                onClick={() => {
                  setRescheduleTarget(record);
                  rescheduleForm.setFieldsValue({
                    nextFollowTime: record.nextFollowTime
                      ? dayjs(record.nextFollowTime)
                      : undefined,
                  });
                }}
              >
                改期
              </Button>
            </PermissionControl>
            <PermissionControl permission="reminder:task:done">
              <Button size="small" onClick={() => void markDone(record)}>
                完成
              </Button>
            </PermissionControl>
            <PermissionControl permission="reminder:task:cancel">
              <Button size="small" danger onClick={() => void cancelTask(record)}>
                取消
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    [fieldOptions, rescheduleForm]
  );

  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const resetSearch = () => {
    setReminderType(undefined);
    setBizType(undefined);
    setOwnerId(undefined);
    setReminderDate(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const submitFollow = async (
    payload: Parameters<typeof createCLeadFollowRecord>[1]
  ) => {
    if (!followTarget) return;
    setSubmitting(true);
    try {
      if (followTarget.bizType === "lead") {
        await createCLeadFollowRecord(followTarget.bizId, payload);
      } else {
        await createCCustomerFollowRecord(followTarget.bizId, payload);
      }
      await doneReminderTask(followTarget.id);
      messageApi.success("跟进已记录");
      setFollowTarget(null);
      search();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "记录跟进失败");
    } finally {
      setSubmitting(false);
    }
  };

  const submitReschedule = async () => {
    if (!rescheduleTarget) return;
    const values = await rescheduleForm.validateFields();
    setSubmitting(true);
    try {
      await updateReminderTask(rescheduleTarget.id, {
        title:
          rescheduleTarget.title ||
          (rescheduleTarget.bizType === "lead"
            ? "线索跟进提醒"
            : "客户跟进提醒"),
        content:
          rescheduleTarget.reminderContent ||
          `请按计划跟进${rescheduleTarget.bizName || "客户"}`,
        reminderTime: values.nextFollowTime!.format("YYYY-MM-DD HH:mm:ss"),
        receiverId: rescheduleTarget.ownerId,
        scheduleTypes: ["BEFORE_1_HOUR", "ON_TIME"],
      });
      messageApi.success("提醒时间已调整");
      setRescheduleTarget(null);
      search();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "调整提醒失败");
    } finally {
      setSubmitting(false);
    }
  };

  const markDone = async (record: FollowReminderItem) => {
    try {
      await doneReminderTask(record.id);
      messageApi.success("提醒已完成");
      search();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "操作失败");
    }
  };

  const cancelTask = async (record: FollowReminderItem) => {
    try {
      await cancelReminderTask(record.id, "跟进提醒列表取消");
      messageApi.success("提醒已取消");
      search();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "取消失败");
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="跟进提醒"
        actions={<Button icon={<i className="bi bi-bell" />}>提醒设置</Button>}
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          value={`${stats.overdue}`}
          label="已超时提醒"
          accent="text-rose-600"
          className="border-l-[3px] border-rose-500"
        />
        <MetricCard
          value={`${stats.today}`}
          label="今日待跟进"
          accent="text-amber-600"
          className="border-l-[3px] border-amber-500"
        />
        <MetricCard
          value={`${stats.tomorrow}`}
          label="明日待跟进"
          accent="text-emerald-600"
          className="border-l-[3px] border-emerald-500"
        />
        <MetricCard value={`${stats.week}`} label="本周待跟进" />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div>
            <label className="prototype-filter-label">提醒状态</label>
            <Select
              allowClear
              searchMode="off"
              value={reminderType}
              onChange={setReminderType}
              options={reminderTypeOptions}
              placeholder="全部状态"
            />
          </div>
          <div>
            <label className="prototype-filter-label">提醒类型</label>
            <Select
              allowClear
              searchMode="off"
              value={bizType}
              onChange={setBizType}
              options={bizTypeOptions}
              placeholder="全部类型"
            />
          </div>
          {ownerScopeType !== "SELF" ? (
            <div>
              <label className="prototype-filter-label">归属销售</label>
              <Select
                allowClear
                value={ownerId}
                onChange={setOwnerId}
                options={userOptions(users)}
                placeholder="全部销售"
              />
            </div>
          ) : null}
          <div>
            <label className="prototype-filter-label">提醒日期</label>
            <DatePicker
              className="w-full"
              value={reminderDate ? dayjs(reminderDate) : null}
              onChange={(value: Dayjs | null) =>
                setReminderDate(value?.format("YYYY-MM-DD"))
              }
              placeholder="请选择日期"
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button
            type="primary"
            icon={<i className="bi bi-search" />}
            onClick={search}
          >
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FollowReminderItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          rowClassName={reminderRowClassName}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1480 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <FollowRecordModal
        open={Boolean(followTarget)}
        loading={submitting}
        onCancel={() => setFollowTarget(null)}
        onSubmit={submitFollow}
      />
      <Modal
        destroyOnHidden
        open={Boolean(rescheduleTarget)}
        title="调整提醒时间"
        confirmLoading={submitting}
        onCancel={() => setRescheduleTarget(null)}
        onOk={submitReschedule}
      >
        <Form
          form={rescheduleForm}
          layout="vertical"
          onKeyDown={submitOnEnter(submitReschedule)}
        >
          <Form.Item
            label="下次跟进时间"
            name="nextFollowTime"
            rules={[{ required: true, message: "请选择下次跟进时间" }]}
          >
            <DatePicker
              className="w-full"
              showTime
              format="YYYY-MM-DD HH:mm"
              placeholder="请选择下次跟进时间"
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default FollowReminderPage;
