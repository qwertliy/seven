import { useEffect, useMemo, useState } from "react";
import { Button, Card, Form, Input, Modal, Select, Space, Statistic, message, type TableColumnsType } from "antd";
import { ReloadOutlined, SearchOutlined, SyncOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  advanceFireOperatorLifecycle,
  createFireOperatorSyncTask,
  fetchFireOperatorLifecycles,
  type LifecycleListResponse,
  type LifecycleNode,
  type LifecycleStudent,
} from "@/api/educationLifecycle";
import { formatDateTime } from "@/utils/date";
import StudentMaterialDrawer from "./StudentMaterialDrawer";

type FilterValues = {
  keyword?: string;
  warningStatus?: string;
  materialStatus?: string;
  nodeStatus?: string;
};

const NODE_OPTIONS: Array<{ value: LifecycleNode; label: string }> = [
  { value: "MATERIAL_FILLING", label: "资料填写" },
  { value: "MATERIAL_REVIEW", label: "资料审核" },
  { value: "PRE_REGISTRATION", label: "预报名" },
  { value: "EXAM_TIME_CONFIRMING", label: "考试时间确认" },
  { value: "MAKEUP_STUDENT", label: "补考学员" },
  { value: "PASSED_STUDENT", label: "考试通过学员" },
];

const WARNING_OPTIONS = [
  { value: "NORMAL", label: "正常" },
  { value: "TIMEOUT", label: "超时预警" },
  { value: "ABNORMAL", label: "异常" },
];

const MATERIAL_OPTIONS = [
  { value: "NOT_STARTED", label: "未开始" },
  { value: "FILLING", label: "填写中" },
  { value: "INCOMPLETE", label: "资料不完整" },
  { value: "PENDING_REVIEW", label: "待后台复核" },
  { value: "REJECTED", label: "资料有问题" },
  { value: "READY_TO_SUBMIT", label: "待核验报名" },
  { value: "SUBMITTED", label: "已提交报名待审核" },
];

const NODE_STATUS_OPTIONS = [
  { value: "PENDING", label: "待处理" },
  { value: "IN_PROGRESS", label: "进行中" },
  { value: "COMPLETED", label: "已完成" },
  { value: "TIMEOUT", label: "超时" },
  { value: "ABNORMAL", label: "异常" },
];

const DEFAULT_COUNT_MAP: Record<LifecycleNode, number> = {
  MATERIAL_FILLING: 0,
  MATERIAL_REVIEW: 0,
  PRE_REGISTRATION: 0,
  EXAM_TIME_CONFIRMING: 0,
  MAKEUP_STUDENT: 0,
  PASSED_STUDENT: 0,
};

function maskPhone(value?: string) {
  if (!value) return "-";
  return value.length > 7 ? `${value.slice(0, 3)}****${value.slice(-4)}` : value;
}

function warningTag(value: string, label: string) {
  if (value === "ABNORMAL") return <StatusTag variant="danger" label={label} />;
  if (value === "TIMEOUT") return <StatusTag variant="warning" label={label} />;
  return <StatusTag variant="success" label={label} />;
}

function FireOperatorLifecyclePanel() {
  const [form] = Form.useForm<FilterValues>();
  const [data, setData] = useState<LifecycleListResponse>({
    items: [],
    page: 1,
    pageSize: 20,
    total: 0,
    overview: {
      total: 0,
      nodeCounts: NODE_OPTIONS.map((item) => ({ node: item.value, nodeName: item.label, count: 0 })),
      cards: {
        materialPending: 0,
        materialIncomplete: 0,
        registrationPending: 0,
        shortlistPending: 0,
        unselectedExamTime: 0,
        scorePending: 0,
        makeupPending: 0,
        warningCount: 0,
        archivedPassed: 0,
      },
    },
  });
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [activeNode, setActiveNode] = useState<LifecycleNode>("MATERIAL_FILLING");
  const [materialDrawerOpen, setMaterialDrawerOpen] = useState(false);
  const [materialDrawerMode, setMaterialDrawerMode] = useState<"fill" | "view">("fill");
  const [materialDrawerRecord, setMaterialDrawerRecord] = useState<LifecycleStudent | null>(null);

  async function loadData(nextPage = page, nextPageSize = pageSize, node = activeNode) {
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      const result = await fetchFireOperatorLifecycles({
        keyword: values.keyword?.trim(),
        currentNode: node,
        warningStatus: values.warningStatus,
        materialStatus: values.materialStatus,
        nodeStatus: values.nodeStatus,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setData(result);
      setPage(result.page);
      setPageSize(result.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "生命周期数据加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData(1, pageSize);
  }, []);

  const nodeCountMap = useMemo(() => {
    const map = { ...DEFAULT_COUNT_MAP };
    data.overview.nodeCounts.forEach((item) => {
      map[item.node] = item.count;
    });
    return map;
  }, [data.overview.nodeCounts]);

  const activeNodeLabel = NODE_OPTIONS.find((item) => item.value === activeNode)?.label || "消防设施操作员";

  function handleCardClick(node: LifecycleNode) {
    setActiveNode(node);
    loadData(1, pageSize, node);
  }

  function handleVerifyRegistration(record: LifecycleStudent) {
    Modal.confirm({
      title: "核验报名",
      content: `确认将 ${record.studentName} 进入待核验报名流程吗？`,
      okText: "确认核验",
      cancelText: "取消",
      onOk: async () => {
        await advanceFireOperatorLifecycle(record.id, { toNode: "MATERIAL_REVIEW" });
        message.success("已登记为资料审核");
        loadData();
      },
    });
  }

  function openMaterialDrawer(record: LifecycleStudent, mode: "fill" | "view") {
    setMaterialDrawerRecord(record);
    setMaterialDrawerMode(mode);
    setMaterialDrawerOpen(true);
  }

  function handleAdvance(record: LifecycleStudent) {
    const currentIndex = NODE_OPTIONS.findIndex((item) => item.value === record.currentNode);
    const nextNode = NODE_OPTIONS[Math.min(currentIndex + 1, NODE_OPTIONS.length - 1)];
    if (!nextNode || nextNode.value === record.currentNode) return;
    Modal.confirm({
      title: "推进生命周期节点",
      content: `确认将 ${record.studentName} 推进到「${nextNode.label}」吗？`,
      okText: "确认推进",
      cancelText: "取消",
      onOk: async () => {
        await advanceFireOperatorLifecycle(record.id, { toNode: nextNode.value });
        message.success("节点已推进");
        loadData();
      },
    });
  }

  async function handleSync(record: LifecycleStudent, taskType: string) {
    await createFireOperatorSyncTask(record.id, taskType);
    message.success("同步任务已创建");
    loadData();
  }

  const columns: TableColumnsType<LifecycleStudent> = useMemo(() => {
    if (activeNode === "MATERIAL_FILLING") {
      return [
        {
          title: "学员姓名",
          dataIndex: "studentName",
          width: 150,
          render: (value, record) => (
            <div>
              <div className="font-medium text-slate-800">{value}</div>
              <div className="text-xs text-slate-400">{maskPhone(record.phone)}</div>
            </div>
          ),
        },
        { title: "资料状态", dataIndex: "materialStatusName", width: 140, render: (value) => <StatusTag variant="warning" label={value} /> },
        { title: "停留天数", dataIndex: "stayDays", width: 90, render: (value) => `${value || 0} 天` },
        { title: "下一步操作", dataIndex: "nextAction", width: 220, render: (value) => value || "-" },
        {
          title: "教务老师",
          dataIndex: "teacherName",
          width: 140,
          render: (value, record) => <UserProfilePopover userId={record.teacherId} name={value || "未分配"} />,
        },
        { title: "最近同步", dataIndex: "lastSyncedAt", width: 160, render: (value) => formatDateTime(value) },
        {
          title: "操作",
          key: "actions",
          width: 260,
          render: (_, record) => (
            <div className="prototype-table-actions">
              <Button size="small" color="primary" variant="filled" onClick={() => openMaterialDrawer(record, "fill")}>填写</Button>
              <Button size="small" color="default" variant="filled" onClick={() => openMaterialDrawer(record, "view")}>查看</Button>
              {record.materialStatus === "READY_TO_SUBMIT" ? (
                <Button size="small" color="default" variant="filled" onClick={() => handleVerifyRegistration(record)}>核验报名</Button>
              ) : null}
            </div>
          ),
        },
      ];
    }

    if (activeNode === "MATERIAL_REVIEW") {
      return [
        { title: "学员姓名", dataIndex: "studentName", width: 150 },
        { title: "预报名编号", dataIndex: "preRegistrationNo", width: 160, render: (value) => value || "-" },
        { title: "资料状态", dataIndex: "materialStatusName", width: 130 },
        { title: "当前状态", dataIndex: "nodeStatusName", width: 110 },
        { title: "下一步操作", dataIndex: "nextAction", width: 180, render: (value) => value || "-" },
        { title: "教务老师", dataIndex: "teacherName", width: 140, render: (value, record) => <UserProfilePopover userId={record.teacherId} name={value || "未分配"} /> },
        { title: "操作", key: "actions", width: 240, render: (_, record) => <div className="prototype-table-actions"><Button size="small" color="primary" variant="filled" onClick={() => handleVerifyRegistration(record)}>核验报名</Button><Button size="small" color="default" variant="filled" onClick={() => handleSync(record, "AUDIT_STATUS_SYNC")}>同步审核</Button></div> },
      ];
    }

    if (activeNode === "PRE_REGISTRATION") {
      return [
        { title: "学员姓名", dataIndex: "studentName", width: 150 },
        { title: "预报名编号", dataIndex: "preRegistrationNo", width: 160, render: (value) => value || "-" },
        { title: "资料状态", dataIndex: "materialStatusName", width: 130 },
        { title: "下一步操作", dataIndex: "nextAction", width: 180, render: (value) => value || "-" },
        { title: "操作", key: "actions", width: 220, render: (_, record) => <div className="prototype-table-actions"><Button size="small" color="primary" variant="filled" onClick={() => handleAdvance(record)}>登记预报名</Button><Button size="small" color="default" variant="filled" onClick={() => handleSync(record, "EXAM_TIME_SYNC")}>同步考试时间</Button></div> },
      ];
    }

    if (activeNode === "EXAM_TIME_CONFIRMING") {
      return [
        { title: "学员姓名", dataIndex: "studentName", width: 150 },
        { title: "预报名编号", dataIndex: "preRegistrationNo", width: 160, render: (value) => value || "-" },
        { title: "考试批次", dataIndex: "roundNo", width: 90 },
        { title: "时间差异", dataIndex: "warningStatusName", width: 120, render: (value, record) => (record.warningStatus === "NORMAL" ? value : <StatusTag variant="warning" label={value} />) },
        { title: "下一步操作", dataIndex: "nextAction", width: 180, render: (value) => value || "-" },
        { title: "操作", key: "actions", width: 220, render: (_, record) => <div className="prototype-table-actions"><Button size="small" color="primary" variant="filled" onClick={() => handleAdvance(record)}>维护时间</Button><Button size="small" color="default" variant="filled" onClick={() => handleSync(record, "SCORE_SYNC")}>同步成绩</Button></div> },
      ];
    }

    if (activeNode === "MAKEUP_STUDENT") {
      return [
        { title: "学员姓名", dataIndex: "studentName", width: 150 },
        { title: "轮次", dataIndex: "roundNo", width: 90 },
        { title: "资料状态", dataIndex: "materialStatusName", width: 130 },
        { title: "补考标记", dataIndex: "isMakeup", width: 120, render: (value) => value ? <StatusTag variant="warning" label="单科补考" /> : "-" },
        { title: "操作", key: "actions", width: 220, render: (_, record) => <div className="prototype-table-actions"><Button size="small" color="primary" variant="filled" onClick={() => handleAdvance(record)}>安排补考</Button><Button size="small" color="default" variant="filled" onClick={() => handleSync(record, "EXAM_TIME_SYNC")}>同步补考时间</Button></div> },
      ];
    }

    return [
      {
        title: "学员姓名",
        dataIndex: "studentName",
        width: 150,
        render: (value, record) => (
          <div>
            <div className="font-medium text-slate-800">{value}</div>
            <div className="text-xs text-slate-400">{maskPhone(record.phone)}</div>
          </div>
        ),
      },
      { title: "工种/订单", dataIndex: "workTypeName", width: 220, render: (_, record) => record.workTypeName || record.orderNo },
      { title: "当前节点", dataIndex: "currentNodeName", width: 140, render: (value) => <StatusTag variant="info" label={value} /> },
      { title: "资料状态", dataIndex: "materialStatusName", width: 130, render: (value) => <StatusTag variant="warning" label={value} /> },
      { title: "考试标记", key: "examFlags", width: 180, render: (_, record) => record.isDoubleFailedFreeRetake ? <StatusTag variant="danger" label="双科未过免费重考" /> : record.isMakeup ? <StatusTag variant="warning" label="补考" /> : "-" },
      { title: "停留天数", dataIndex: "stayDays", width: 90, render: (value) => `${value || 0} 天` },
      { title: "预警", dataIndex: "warningStatusName", width: 110, render: (value, record) => warningTag(record.warningStatus, value) },
      { title: "下一步操作", dataIndex: "nextAction", width: 220, render: (value) => value || "-" },
      { title: "教务老师", dataIndex: "teacherName", width: 140, render: (value, record) => <UserProfilePopover userId={record.teacherId} name={value || "未分配"} /> },
      { title: "最近同步", dataIndex: "lastSyncedAt", width: 160, render: (value) => formatDateTime(value) },
      { title: "操作", key: "actions", width: 250, render: (_, record) => <div className="prototype-table-actions"><Button size="small" color="primary" variant="filled" onClick={() => handleAdvance(record)}>推进</Button><Button size="small" color="default" variant="filled" onClick={() => handleSync(record, "EXAM_TIME_SYNC")}>同步时间</Button><Button size="small" color="default" variant="filled" onClick={() => handleSync(record, "SCORE_SYNC")}>同步成绩</Button></div> },
    ];
  }, [activeNode]);

  return (
    <div>
      <Card className="mb-4" title="流程总览">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5 xl:grid-cols-9">
          {data.overview.nodeCounts.map((item) => (
            <button
              key={item.node}
              type="button"
              className={`rounded-md border px-3 py-3 text-left transition ${activeNode === item.node ? "border-blue-500 bg-blue-50" : "border-slate-100 bg-slate-50 hover:bg-slate-100"}`}
              onClick={() => handleCardClick(item.node)}
            >
              <div className="text-xl font-semibold text-slate-900">{nodeCountMap[item.node]}</div>
              <div className="mt-1 text-xs text-slate-500">{item.nodeName}</div>
            </button>
          ))}
        </div>
      </Card>

      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {activeNode === "MATERIAL_FILLING" ? (
          <>
            <Card><Statistic title="未填完资料" value={data.overview.cards.materialPending} /></Card>
            <Card><Statistic title="资料有问题" value={data.overview.cards.materialIncomplete} /></Card>
            <Card><Statistic title="待核验报名" value={data.overview.cards.registrationPending} /></Card>
            <Card><Statistic title="预警/异常" value={data.overview.cards.warningCount} /></Card>
          </>
        ) : activeNode === "MATERIAL_REVIEW" ? (
          <>
            <Card><Statistic title="待审核资料" value={data.overview.cards.registrationPending} /></Card>
            <Card><Statistic title="待预报名" value={data.overview.cards.shortlistPending} /></Card>
            <Card><Statistic title="未选择考试时间" value={data.overview.cards.unselectedExamTime} /></Card>
            <Card><Statistic title="预警/异常" value={data.overview.cards.warningCount} /></Card>
          </>
        ) : activeNode === "PRE_REGISTRATION" ? (
          <>
            <Card><Statistic title="待预报名" value={data.overview.cards.shortlistPending} /></Card>
            <Card><Statistic title="待确认考试时间" value={data.overview.cards.unselectedExamTime} /></Card>
            <Card><Statistic title="待同步成绩" value={data.overview.cards.scorePending} /></Card>
            <Card><Statistic title="预警/异常" value={data.overview.cards.warningCount} /></Card>
          </>
        ) : activeNode === "MAKEUP_STUDENT" ? (
          <>
            <Card><Statistic title="待补考学员" value={data.overview.cards.makeupPending} /></Card>
            <Card><Statistic title="待确认考试时间" value={data.overview.cards.unselectedExamTime} /></Card>
            <Card><Statistic title="待同步成绩" value={data.overview.cards.scorePending} /></Card>
            <Card><Statistic title="预警/异常" value={data.overview.cards.warningCount} /></Card>
          </>
        ) : activeNode === "PASSED_STUDENT" ? (
          <>
            <Card><Statistic title="考试通过学员" value={data.overview.cards.archivedPassed} /></Card>
            <Card><Statistic title="补考学员" value={data.overview.cards.makeupPending} /></Card>
            <Card><Statistic title="待同步成绩" value={data.overview.cards.scorePending} /></Card>
            <Card><Statistic title="预警/异常" value={data.overview.cards.warningCount} /></Card>
          </>
        ) : (
          <>
            <Card><Statistic title="待确认考试时间" value={data.overview.cards.unselectedExamTime} /></Card>
            <Card><Statistic title="待同步成绩" value={data.overview.cards.scorePending} /></Card>
            <Card><Statistic title="补考学员" value={data.overview.cards.makeupPending} /></Card>
            <Card><Statistic title="预警/异常" value={data.overview.cards.warningCount} /></Card>
          </>
        )}
      </div>

      <Card className="mb-4">
        <Form form={form} layout="vertical">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <Form.Item name="keyword" label="学员姓名/电话/身份证"><Input allowClear placeholder="输入关键字" /></Form.Item>
            {activeNode === "MATERIAL_FILLING" ? <Form.Item name="materialStatus" label="资料状态"><Select allowClear showSearch options={MATERIAL_OPTIONS} placeholder="全部状态" /></Form.Item> : null}
            {activeNode !== "MATERIAL_FILLING" ? <Form.Item name="nodeStatus" label="当前状态"><Select allowClear options={NODE_STATUS_OPTIONS} placeholder="全部状态" /></Form.Item> : null}
            {activeNode !== "MATERIAL_FILLING" ? <Form.Item name="warningStatus" label="预警状态"><Select allowClear showSearch options={WARNING_OPTIONS} placeholder="全部预警" /></Form.Item> : null}
            <Form.Item label="当前节点"><Input value={activeNodeLabel} readOnly /></Form.Item>
          </div>
          <Space>
            <Button type="primary" icon={<SearchOutlined />} onClick={() => loadData(1, pageSize, activeNode)}>查询</Button>
            <Button icon={<ReloadOutlined />} onClick={() => { form.resetFields(); loadData(1, pageSize, activeNode); }}>重置</Button>
            <Button icon={<SyncOutlined />} onClick={() => loadData()}>刷新</Button>
          </Space>
        </Form>
      </Card>

      <Card title={activeNodeLabel}>
        <DataTable<LifecycleStudent>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={data.items}
          pagination={{
            current: page,
            pageSize,
            total: data.total,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条`,
            onChange: (nextPage, nextPageSize) => loadData(nextPage, nextPageSize, activeNode),
          }}
        />
      </Card>

      <StudentMaterialDrawer
        open={materialDrawerOpen}
        mode={materialDrawerMode}
        record={materialDrawerRecord}
        onClose={() => setMaterialDrawerOpen(false)}
      />
    </div>
  );
}

export default FireOperatorLifecyclePanel;
