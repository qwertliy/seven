import { useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import { Button, DatePicker, Drawer, Form, Input, InputNumber, Modal, Space, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import FileUploader from "@/components/FileUploader";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash } from "@/pages/crm/cCrmShared";
import {
  fetchFinanceInvoiceApplicationDetail,
  fetchFinanceInvoiceApplications,
  issueFinanceInvoiceApplication,
  redFlushFinanceInvoiceApplication,
  voidFinanceInvoiceApplication,
  type FinanceInvoiceApplication,
  type FinanceInvoiceApplicationItem,
  type FinanceInvoiceApplicationStats,
} from "@/api/finance";
import type { FileAsset } from "@/api/storage";

const SOURCE_TYPE_LABELS: Record<string, string> = {
  C_ORDER: "成交订单",
  C_ORDER_BATCH: "成交订单批量",
  CONTRACT_UNIFIED: "合同统一开票",
};

const STATUS_VARIANT: Record<string, "info" | "success" | "warning" | "danger"> = {
  PENDING_ISSUE: "warning",
  ISSUED: "success",
  PENDING_RED_FLUSH: "warning",
  PARTIAL_RED_FLUSHED: "warning",
  RED_FLUSHED: "danger",
  VOIDED: "danger",
  EXCEPTION: "danger",
};

const STATUS_FILTERS: Record<string, string[]> = {
  PENDING_ISSUE: ["PENDING_ISSUE"],
  ISSUED: ["ISSUED"],
  PENDING_RED_FLUSH: ["PENDING_RED_FLUSH"],
  RED_FLUSHED: ["RED_FLUSHED", "PARTIAL_RED_FLUSHED"],
};

const EMPTY_STATS: FinanceInvoiceApplicationStats = {
  pendingIssueCount: 0,
  issuedCount: 0,
  pendingRedFlushCount: 0,
  redFlushedCount: 0,
};

type IssueFormValues = {
  invoiceNo: string;
  invoiceCode?: string;
  issuedAt: Dayjs;
  issuedAmount: number;
  invoiceFiles: FileAsset[];
  remark?: string;
};

type RedFlushFormValues = {
  amount: number;
  redFlushInvoiceNo?: string;
  redFlushFiles: FileAsset[];
  reason: string;
};

type VoidFormValues = {
  reason: string;
  files: FileAsset[];
};

/**
 * Render finance invoice application list and processing actions.
 */
function InvoiceApplicationPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceInvoiceApplication[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [statusList, setStatusList] = useState<string[]>();
  const [sourceType, setSourceType] = useState<string>();
  const [stats, setStats] = useState<FinanceInvoiceApplicationStats>(EMPTY_STATS);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceInvoiceApplication | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [issuing, setIssuing] = useState<FinanceInvoiceApplication | null>(null);
  const [redFlushing, setRedFlushing] = useState<FinanceInvoiceApplication | null>(null);
  const [voiding, setVoiding] = useState<FinanceInvoiceApplication | null>(null);
  const [issueForm] = Form.useForm<IssueFormValues>();
  const [redForm] = Form.useForm<RedFlushFormValues>();
  const [voidForm] = Form.useForm<VoidFormValues>();

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchFinanceInvoiceApplications({
        keyword: keyword || undefined,
        sourceType,
        status: statusList ? undefined : status,
        statuses: statusList,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
      setStats(response.stats || EMPTY_STATS);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载开票申请失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const openDetail = async (record: FinanceInvoiceApplication) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceInvoiceApplicationDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载开票申请详情失败");
    }
  };

  const openIssue = (record: FinanceInvoiceApplication) => {
    setIssuing(record);
    issueForm.setFieldsValue({
      issuedAmount: record.invoiceAmount,
      issuedAt: dayjs(),
      invoiceFiles: [],
    });
  };

  const submitIssue = async () => {
    if (!issuing) return;
    const values = await issueForm.validateFields();
    try {
      await issueFinanceInvoiceApplication(issuing.id, {
        ...values,
        issuedAt: values.issuedAt.toISOString(),
      });
      messageApi.success("已确认开票");
      setIssuing(null);
      issueForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "确认开票失败");
    }
  };

  const openRedFlush = (record: FinanceInvoiceApplication) => {
    setRedFlushing(record);
    redForm.setFieldsValue({
      amount: Math.max((record.issuedAmount || 0) - (record.redFlushedAmount || 0), 0),
      redFlushFiles: [],
      reason: record.redFlushReason || "",
    });
  };

  const submitRedFlush = async () => {
    if (!redFlushing) return;
    const values = await redForm.validateFields();
    try {
      await redFlushFinanceInvoiceApplication(redFlushing.id, values);
      messageApi.success("已红冲发票");
      setRedFlushing(null);
      redForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "红冲发票失败");
    }
  };

  const submitVoid = async () => {
    if (!voiding) return;
    const values = await voidForm.validateFields();
    try {
      await voidFinanceInvoiceApplication(voiding.id, values);
      messageApi.success("已作废发票");
      setVoiding(null);
      voidForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "作废发票失败");
    }
  };

  const columns: TableColumnsType<FinanceInvoiceApplication> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", width: 180, fixed: "left" },
      { title: "来源类型", dataIndex: "sourceType", width: 130, render: (value?: string) => SOURCE_TYPE_LABELS[value || ""] || value || "-" },
      { title: "来源对象", dataIndex: "sourceNo", width: 180 },
      { title: "发票抬头", dataIndex: "invoiceTitle", width: 220 },
      { title: "税号", dataIndex: "taxNo", width: 180, render: (value?: string) => value || "-" },
      { title: "发票类型", dataIndex: "invoiceTypeLabel", width: 120, render: (_: string, record) => record.invoiceTypeLabel || record.invoiceType },
      {
        title: "开票金额",
        dataIndex: "invoiceAmount",
        width: 130,
        render: (value?: number) => <span className="font-semibold text-slate-900">{formatCurrency(value)}</span>,
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 120,
        render: (value: string, record) => <StatusTag variant={STATUS_VARIANT[value] || "info"} label={record.statusLabel || value} />,
      },
      {
        title: "审批",
        dataIndex: "approvalInstanceId",
        width: 110,
        render: (value?: number) => value ? (
          <Button size="small" color="default" variant="filled" onClick={() => setApprovalInstanceId(value)}>
            审批详情
          </Button>
        ) : "-",
      },
      { title: "发票号码", dataIndex: "invoiceNo", width: 170, render: (value?: string) => value || "-" },
      { title: "红冲原因", dataIndex: "redFlushReason", width: 240, render: (value?: string) => value || "-" },
      { title: "开票时间", dataIndex: "issuedAt", width: 180, render: dateTimeOrDash },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 260,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
              详情
            </Button>
            {record.status === "PENDING_ISSUE" ? (
              <PermissionControl permission="finance:invoice-application:issue">
                <Button size="small" color="default" variant="filled" onClick={() => openIssue(record)}>
                  开票
                </Button>
              </PermissionControl>
            ) : null}
            {["ISSUED", "PARTIAL_RED_FLUSHED", "PENDING_RED_FLUSH"].includes(record.status) ? (
              <PermissionControl permission="finance:invoice-application:red-flush">
                <Button size="small" color="danger" variant="filled" onClick={() => openRedFlush(record)}>
                  红冲
                </Button>
              </PermissionControl>
            ) : null}
            {record.status === "ISSUED" ? (
              <PermissionControl permission="finance:invoice-application:void">
                <Button size="small" color="danger" variant="filled" onClick={() => { setVoiding(record); voidForm.setFieldsValue({ files: [] }); }}>
                  作废
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [voidForm],
  );

  const detailItemColumns: TableColumnsType<FinanceInvoiceApplicationItem> = [
    { title: "订单号", dataIndex: "orderNo", width: 170 },
    {
      title: "学员",
      dataIndex: "studentNameSnapshot",
      width: 150,
      render: (_, record) => (
        <StudentProfilePopover studentId={record.studentId} name={record.studentNameSnapshot} phone={record.phoneSnapshot} />
      ),
    },
    { title: "产品", dataIndex: "productNameSnapshot", width: 220 },
    { title: "流水号", dataIndex: "ledgerNo", width: 170 },
    { title: "开票金额", dataIndex: "invoiceAmount", width: 130, render: formatCurrency },
    { title: "已红冲", dataIndex: "redFlushedAmount", width: 130, render: formatCurrency },
  ];

  return (
    <>
      {contextHolder}
      <PageHeader
        title="开票申请"
        actions={(
          <Space>
            <Input.Search
              allowClear
              placeholder="申请号 / 来源 / 抬头 / 税号 / 发票号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onSearch={() => { setPage(1); setQueryKey((value) => value + 1); }}
              style={{ width: 300 }}
            />
            <Select
              allowClear
              placeholder="来源类型"
              value={sourceType}
              onChange={setSourceType}
              options={[
                { label: "成交订单", value: "C_ORDER" },
                { label: "成交订单批量", value: "C_ORDER_BATCH" },
                { label: "合同统一开票", value: "CONTRACT_UNIFIED" },
              ]}
              style={{ width: 150 }}
            />
            <Select
              allowClear
              placeholder="状态"
              value={status}
              onChange={(value) => {
                setStatus(value);
                setStatusList(undefined);
              }}
              options={[
                { label: "待开票", value: "PENDING_ISSUE" },
                { label: "已开票", value: "ISSUED" },
                { label: "待红冲", value: "PENDING_RED_FLUSH" },
                { label: "部分红冲", value: "PARTIAL_RED_FLUSHED" },
                { label: "已红冲", value: "RED_FLUSHED" },
                { label: "已作废", value: "VOIDED" },
              ]}
              style={{ width: 130 }}
            />
            <Button onClick={() => { setPage(1); setQueryKey((value) => value + 1); }}>查询</Button>
          </Space>
        )}
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <button type="button" className="text-left" onClick={() => { setStatus("PENDING_ISSUE"); setStatusList(undefined); setPage(1); setQueryKey((value) => value + 1); }}>
          <MetricCard value={`${stats.pendingIssueCount}`} label="未开票" accent="text-amber-600" />
        </button>
        <button type="button" className="text-left" onClick={() => { setStatus("ISSUED"); setStatusList(undefined); setPage(1); setQueryKey((value) => value + 1); }}>
          <MetricCard value={`${stats.issuedCount}`} label="已开票" accent="text-emerald-600" />
        </button>
        <button type="button" className="text-left" onClick={() => { setStatus("PENDING_RED_FLUSH"); setStatusList(undefined); setPage(1); setQueryKey((value) => value + 1); }}>
          <MetricCard value={`${stats.pendingRedFlushCount}`} label="待红冲" accent="text-orange-600" />
        </button>
        <button type="button" className="text-left" onClick={() => { setStatus("RED_FLUSHED"); setStatusList(STATUS_FILTERS.RED_FLUSHED); setPage(1); setQueryKey((value) => value + 1); }}>
          <MetricCard value={`${stats.redFlushedCount}`} label="已红冲" accent="text-rose-600" />
        </button>
      </div>
      <DataTable<FinanceInvoiceApplication>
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
        scroll={{ x: 1880 }}
      />
      <Drawer
        title="开票申请详情"
        width={860}
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
      >
        {detail ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 text-sm md:grid-cols-3">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="来源类型" value={SOURCE_TYPE_LABELS[detail.sourceType] || detail.sourceType} />
              <Info label="来源对象" value={detail.sourceNo || "-"} />
              <Info label="发票抬头" value={detail.invoiceTitle} />
              <Info label="发票类型" value={detail.invoiceTypeLabel || detail.invoiceType} />
              <Info label="开票金额" value={formatCurrency(detail.invoiceAmount)} />
              <Info label="状态" value={detail.statusLabel || detail.status} />
              <Info label="发票号码" value={detail.invoiceNo || "-"} />
              <Info label="红冲原因" value={detail.redFlushReason || "-"} />
              <Info label="开票时间" value={dateTimeOrDash(detail.issuedAt)} />
            </div>
            <DataTable<FinanceInvoiceApplicationItem>
              rowKey="id"
              columns={detailItemColumns}
              dataSource={detail.items || []}
              pagination={false}
            />
          </div>
        ) : null}
      </Drawer>
      <Modal title="确认开票" open={Boolean(issuing)} onOk={() => void submitIssue()} onCancel={() => setIssuing(null)} width={640}>
        <Form form={issueForm} layout="vertical">
          <Form.Item label="发票号码" name="invoiceNo" rules={[{ required: true, message: "请输入发票号码" }]}>
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item label="发票代码" name="invoiceCode">
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item label="开票时间" name="issuedAt" rules={[{ required: true, message: "请选择开票时间" }]}>
            <DatePicker showTime className="w-full" />
          </Form.Item>
          <Form.Item label="开票金额" name="issuedAmount" rules={[{ required: true, message: "请输入开票金额" }]}>
            <InputNumber min={0.01} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item label="发票文件" name="invoiceFiles">
            <FileUploader bizType="finance/invoice" maxCount={1} buttonText="上传发票" />
          </Form.Item>
          <Form.Item label="备注" name="remark">
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>
      <Modal title="红冲发票" open={Boolean(redFlushing)} onOk={() => void submitRedFlush()} onCancel={() => setRedFlushing(null)} width={640}>
        <Form form={redForm} layout="vertical">
          <Form.Item label="红冲金额" name="amount" rules={[{ required: true, message: "请输入红冲金额" }]}>
            <InputNumber min={0.01} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item label="红冲发票号码" name="redFlushInvoiceNo">
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item label="红冲文件" name="redFlushFiles">
            <FileUploader bizType="finance/invoice-red-flush" maxCount={1} buttonText="上传红冲发票" />
          </Form.Item>
          <Form.Item label="红冲原因" name="reason" rules={[{ required: true, message: "请输入红冲原因" }]}>
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>
      <Modal title="作废发票" open={Boolean(voiding)} onOk={() => void submitVoid()} onCancel={() => setVoiding(null)} width={640}>
        <Form form={voidForm} layout="vertical">
          <Form.Item label="作废原因" name="reason" rules={[{ required: true, message: "请输入作废原因" }]}>
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
          <Form.Item label="作废凭证" name="files">
            <FileUploader bizType="finance/invoice-void" maxCount={1} buttonText="上传凭证" />
          </Form.Item>
        </Form>
      </Modal>
      <ApprovalDetailDrawer open={Boolean(approvalInstanceId)} instanceId={approvalInstanceId} onClose={() => setApprovalInstanceId(undefined)} />
    </>
  );
}

function Info({ label, value }: { label: string; value?: string | number | null }) {
  return (
    <div className="rounded border border-slate-100 bg-slate-50 px-3 py-2">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 truncate font-medium text-slate-900">{value || "-"}</div>
    </div>
  );
}

export default InvoiceApplicationPage;
