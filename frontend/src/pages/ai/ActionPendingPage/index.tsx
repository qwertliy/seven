import { useMemo, useState } from "react";
import { Button, Card, Form, Input, Modal, Select, Space, Tag, message, type TableColumnsType } from "antd";
import {
  Bot,
  CheckCheck,
  Cpu,
  GraduationCap,
  RotateCcw,
  Search,
  ShieldAlert,
  UserRound,
} from "lucide-react";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatPrintDate, formatPrintTime } from "@/utils/date";
import ActionConfirmModal from "./components/ActionConfirmModal";
import {
  actionTypeOptions,
  actionTypeText,
  initialPendingActions,
  ownerOptions,
  riskLevelOptions,
  riskLevelText,
  sourceTypeOptions,
  sourceTypeText,
  type AiActionType,
  type AiPendingAction,
  type AiRiskLevel,
  type AiSourceType,
} from "./constants";
import "./index.css";

type FilterValues = {
  keyword?: string;
  actionType?: AiActionType;
  riskLevel?: AiRiskLevel;
  sourceType?: AiSourceType;
  ownerName?: string;
};

type TabKey = "all" | AiActionType;

const defaultPageSize = 10;
const initialTodayConfirmedCount = 23;
const initialTodayRejectedCount = 5;

function normalizeText(value?: string) {
  return value?.trim().toLowerCase() ?? "";
}

function matchesKeyword(action: AiPendingAction, keyword: string) {
  if (!keyword) {
    return true;
  }
  return [
    action.id,
    action.actionName,
    action.actionCode,
    action.targetTitle,
    action.targetMeta,
    action.studentName,
    action.initiatorName,
    action.ownerName,
  ]
    .filter(Boolean)
    .some((item) => item?.toLowerCase().includes(keyword));
}

function renderCreatedAt(value: string) {
  const current = new Date();
  const currentDate = formatPrintDate(current.toISOString());
  const yesterday = new Date(current);
  yesterday.setDate(current.getDate() - 1);
  const yesterdayDate = formatPrintDate(yesterday.toISOString());
  const valueDate = formatPrintDate(value);
  const valueTime = formatPrintTime(value);
  if (valueDate === currentDate) {
    return (
      <span className="text-xs text-slate-500">
        今天
        <br />
        {valueTime}
      </span>
    );
  }
  if (valueDate === yesterdayDate) {
    return (
      <span className="text-xs text-slate-500">
        昨天
        <br />
        {valueTime}
      </span>
    );
  }
  return (
    <span className="text-xs text-slate-500">
      {valueDate}
      <br />
      {valueTime}
    </span>
  );
}

function riskColor(value: AiRiskLevel) {
  if (value === "HIGH") {
    return "red";
  }
  if (value === "LOW") {
    return "green";
  }
  return "gold";
}

function countBadgeTone(type: TabKey) {
  if (type === "material") {
    return "warning";
  }
  if (type === "booking") {
    return "info";
  }
  if (type === "node") {
    return "danger";
  }
  return "";
}

function renderSource(action: AiPendingAction) {
  if (action.sourceType === "STUDENT") {
    return (
      <div>
        <div className="font-medium text-slate-800">
          <StudentProfilePopover
            studentId={action.studentId}
            name={action.studentName || action.initiatorName}
            phone={action.studentPhone}
            certificateName={action.certificateName}
          />
        </div>
        <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-violet-100 px-2 py-0.5 text-xs text-violet-700">
          <UserRound size={12} />
          {sourceTypeText[action.sourceType]}
        </span>
      </div>
    );
  }

  if (action.sourceType === "TEACHER") {
    return (
      <div>
        <div className="font-medium text-slate-800">
          <UserProfilePopover name={action.initiatorName} />
        </div>
        <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700">
          <GraduationCap size={12} />
          {sourceTypeText[action.sourceType]}
        </span>
      </div>
    );
  }

  return (
    <div>
      <div className="font-medium text-slate-800">{action.initiatorName}</div>
      <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700">
        <Cpu size={12} />
        {sourceTypeText[action.sourceType]}
      </span>
    </div>
  );
}

function renderTarget(action: AiPendingAction) {
  if (action.studentName) {
    return (
      <div className="text-sm">
        <StudentProfilePopover
          studentId={action.studentId}
          name={action.studentName}
          phone={action.studentPhone}
          certificateName={action.certificateName}
        />
        <span className="text-slate-700"> · {action.certificateName}</span>
        <div className="mt-1 text-xs text-slate-400">{action.targetMeta}</div>
      </div>
    );
  }

  return (
    <div className="text-sm">
      <div className="font-medium text-slate-800">{action.targetTitle}</div>
      <div className="mt-1 text-xs text-slate-400">{action.targetMeta}</div>
    </div>
  );
}

/**
 * Render the AI assistant pending action queue based on the provided prototype.
 */
function ActionPendingPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [items, setItems] = useState<AiPendingAction[]>(initialPendingActions);
  const [filters, setFilters] = useState<FilterValues>({});
  const [activeTab, setActiveTab] = useState<TabKey>("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(defaultPageSize);
  const [selectedRowKeys, setSelectedRowKeys] = useState<React.Key[]>([]);
  const [activeAction, setActiveAction] = useState<AiPendingAction | null>(null);
  const [confirmedDelta, setConfirmedDelta] = useState(0);
  const [rejectedDelta, setRejectedDelta] = useState(0);

  const tabCounts = useMemo(() => {
    return items.reduce<Record<TabKey, number>>(
      (result, item) => {
        result.all += 1;
        result[item.actionType] += 1;
        return result;
      },
      { all: 0, material: 0, booking: 0, invoice: 0, batch: 0, node: 0 },
    );
  }, [items]);

  const filteredItems = useMemo(() => {
    const keyword = normalizeText(filters.keyword);
    return items.filter((item) => {
      const matchedTab = activeTab === "all" || item.actionType === activeTab;
      const matchedKeyword = matchesKeyword(item, keyword);
      const matchedType = !filters.actionType || item.actionType === filters.actionType;
      const matchedRisk = !filters.riskLevel || item.riskLevel === filters.riskLevel;
      const matchedSource = !filters.sourceType || item.sourceType === filters.sourceType;
      const matchedOwner = !filters.ownerName || item.ownerName === filters.ownerName;
      return matchedTab && matchedKeyword && matchedType && matchedRisk && matchedSource && matchedOwner;
    });
  }, [activeTab, filters, items]);

  const highRiskCount = items.filter((item) => item.riskLevel === "HIGH").length;
  const selectedActions = items.filter((item) => selectedRowKeys.includes(item.id));

  const columns: TableColumnsType<AiPendingAction> = [
    {
      title: "动作类型",
      dataIndex: "actionName",
      width: 210,
      render: (_, record) => (
        <div>
          <div className="font-medium text-slate-800">{record.actionName}</div>
          <div className="mt-1 font-mono text-xs text-slate-400">{record.actionCode}</div>
        </div>
      ),
    },
    {
      title: "目标对象",
      key: "target",
      width: 250,
      render: (_, record) => renderTarget(record),
    },
    {
      title: "风险等级",
      dataIndex: "riskLevel",
      width: 120,
      render: (value: AiRiskLevel) => (
        <Tag color={riskColor(value)} icon={<ShieldAlert size={13} />}>
          {riskLevelText[value]}
        </Tag>
      ),
    },
    {
      title: "AI 建议",
      key: "suggestion",
      width: 440,
      render: (_, record) => (
        <div className="whitespace-normal text-sm leading-5 text-slate-600">
          <span className={record.riskLevel === "HIGH" ? "font-semibold text-red-600" : "font-semibold text-blue-600"}>
            {record.suggestionLabel}：
          </span>
          {record.suggestion}
        </div>
      ),
    },
    {
      title: "发起人 / 来源",
      key: "source",
      width: 150,
      render: (_, record) => renderSource(record),
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 120,
      render: (value: string) => renderCreatedAt(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 185,
      render: (_, record) => (
        <div className="prototype-table-actions">
          {record.riskLevel === "HIGH" ? (
            <>
              <Button size="small" color="primary" variant="filled" onClick={() => setActiveAction(record)}>
                发起审批
              </Button>
              <Button size="small" color="default" variant="filled" onClick={() => transferAction(record)}>
                转人工
              </Button>
            </>
          ) : (
            <>
              <Button size="small" color="primary" variant="filled" onClick={() => setActiveAction(record)}>
                确认执行
              </Button>
              <Button size="small" color="default" variant="filled" onClick={() => rejectAction(record)}>
                驳回
              </Button>
            </>
          )}
        </div>
      ),
    },
  ];

  function removeActions(actionIds: string[]) {
    setItems((current) => current.filter((item) => !actionIds.includes(item.id)));
    setSelectedRowKeys((current) => current.filter((key) => !actionIds.includes(String(key))));
  }

  function search() {
    setFilters(filterForm.getFieldsValue());
    setPage(1);
  }

  function reset() {
    filterForm.resetFields();
    setFilters({});
    setActiveTab("all");
    setPage(1);
  }

  function confirmAction(action: AiPendingAction, remark: string) {
    void remark;
    removeActions([action.id]);
    setConfirmedDelta((value) => value + 1);
    setActiveAction(null);
    messageApi.success(action.riskLevel === "HIGH" ? "已发起审批，待有权限账号审批后生效" : "已确认执行并落库");
  }

  function rejectAction(action: AiPendingAction, remark = "") {
    void remark;
    removeActions([action.id]);
    setRejectedDelta((value) => value + 1);
    setActiveAction(null);
    messageApi.success("已驳回该动作");
  }

  function transferAction(action: AiPendingAction, remark = "") {
    void remark;
    removeActions([action.id]);
    setActiveAction(null);
    messageApi.success("已转人工处理");
  }

  function batchConfirm() {
    if (selectedActions.length === 0) {
      messageApi.warning("请先选择待确认动作");
      return;
    }
    const executableActions = selectedActions.filter((item) => item.riskLevel !== "HIGH");
    if (executableActions.length === 0) {
      messageApi.warning("高风险动作需单独发起审批");
      return;
    }

    Modal.confirm({
      title: "批量确认",
      content:
        executableActions.length === selectedActions.length
          ? `确认执行已选 ${executableActions.length} 条动作？`
          : `将确认执行 ${executableActions.length} 条非高风险动作，高风险动作需单独审批。`,
      okText: "确认执行",
      cancelText: "取消",
      onOk: () => {
        removeActions(executableActions.map((item) => item.id));
        setConfirmedDelta((value) => value + executableActions.length);
        messageApi.success(`已批量确认 ${executableActions.length} 条动作`);
      },
    });
  }

  const tabItems: Array<{ key: TabKey; label: string }> = [
    { key: "all", label: "全部" },
    { key: "material", label: actionTypeText.material },
    { key: "booking", label: actionTypeText.booking },
    { key: "invoice", label: actionTypeText.invoice },
    { key: "batch", label: actionTypeText.batch },
    { key: "node", label: actionTypeText.node },
  ];

  return (
    <>
      {contextHolder}
      <PageHeader
        title="待确认动作列表"
        actions={
          <Button icon={<CheckCheck size={16} />} onClick={batchConfirm}>
            批量确认
          </Button>
        }
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card>
          <div className="text-3xl font-semibold text-amber-600">{items.length}</div>
          <div className="mt-2 text-sm text-slate-500">待确认动作</div>
          <div className="mt-1 text-xs font-medium text-red-500">其中高风险 {highRiskCount} 条</div>
        </Card>
        <Card>
          <div className="text-3xl font-semibold text-green-600">{initialTodayConfirmedCount + confirmedDelta}</div>
          <div className="mt-2 text-sm text-slate-500">今日已确认执行</div>
          <div className="mt-1 text-xs text-emerald-500">↑ 较昨日 +6</div>
        </Card>
        <Card>
          <div className="text-3xl font-semibold text-slate-900">{initialTodayRejectedCount + rejectedDelta}</div>
          <div className="mt-2 text-sm text-slate-500">今日已驳回</div>
          <div className="mt-1 text-xs text-slate-700">AI 建议不采纳</div>
        </Card>
        <Card>
          <div className="text-3xl font-semibold text-red-600">{highRiskCount}</div>
          <div className="mt-2 text-sm text-slate-500">高风险待确认</div>
          <div className="mt-1 text-xs font-medium text-slate-700">需审批 / 强复核</div>
        </Card>
      </div>

      <div className="mt-4">
        <div className="ai-action-pending-tabs">
          {tabItems.map((item) => (
            <button
              key={item.key}
              type="button"
              className={`ai-action-pending-tab ${activeTab === item.key ? "active" : ""}`}
              onClick={() => {
                setActiveTab(item.key);
                setPage(1);
              }}
            >
              {item.label}
              <span className={`ai-action-pending-count ${countBadgeTone(item.key)}`}>{tabCounts[item.key]}</span>
            </button>
          ))}
        </div>

        <div className="prototype-filter-card !mb-0 !rounded-t-none">
          <Form form={filterForm} layout="vertical" onFinish={search}>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[1.15fr_2fr_0.95fr_1.1fr_0.95fr_auto]">
              <Form.Item label="关键词" name="keyword" className="!mb-0">
                <Input allowClear placeholder="动作编号/学员/目标对象" />
              </Form.Item>
              <Form.Item label="动作类型" name="actionType" className="!mb-0">
                <Select allowClear showSearch optionFilterProp="label" options={actionTypeOptions} placeholder="全部类型" />
              </Form.Item>
              <Form.Item label="风险等级" name="riskLevel" className="!mb-0">
                <Select allowClear showSearch optionFilterProp="label" options={riskLevelOptions} placeholder="全部" />
              </Form.Item>
              <Form.Item label="发起来源" name="sourceType" className="!mb-0">
                <Select allowClear showSearch optionFilterProp="label" options={sourceTypeOptions} placeholder="全部来源" />
              </Form.Item>
              <Form.Item label="负责人" name="ownerName" className="!mb-0">
                <Select allowClear showSearch optionFilterProp="label" options={ownerOptions} placeholder="全部" />
              </Form.Item>
              <Form.Item label=" " className="!mb-0">
                <Space>
                  <Button type="primary" htmlType="submit" icon={<Search size={16} />}>
                    搜索
                  </Button>
                  <Button icon={<RotateCcw size={16} />} onClick={reset}>
                    重置
                  </Button>
                </Space>
              </Form.Item>
            </div>
          </Form>
        </div>
      </div>

      <Card className="mt-4">
        <DataTable<AiPendingAction>
          rowKey="id"
          columns={columns}
          dataSource={filteredItems}
          rowClassName={(record) => (record.riskLevel === "HIGH" ? "ai-action-risk-row" : "")}
          rowSelection={{
            selectedRowKeys,
            onChange: setSelectedRowKeys,
          }}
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
      </Card>

      <p className="mt-3 text-xs leading-5 text-slate-400">
        <Bot className="mr-1 inline-block align-[-2px]" size={14} />
        本页汇总 AI 生成的写类待确认动作，均为 draft 状态，未经人工确认不落库。高风险动作仅可发起审批，草稿类白名单动作不进入本队列。
      </p>

      <ActionConfirmModal
        open={Boolean(activeAction)}
        action={activeAction}
        onCancel={() => setActiveAction(null)}
        onPrimary={confirmAction}
        onReject={rejectAction}
        onTransfer={transferAction}
      />
    </>
  );
}

export default ActionPendingPage;
