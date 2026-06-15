import { useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import { Button, DatePicker, Drawer, Form, Input, InputNumber, Modal, Space, message, type TableColumnsType } from "antd";
import { DownloadOutlined } from "@ant-design/icons";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ApplicationDateShortcutBar, { type ApplicationDateRangeKey, type ApplicationDateRangeValue } from "@/components/finance/ApplicationDateShortcutBar";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, textOrDash } from "@/pages/crm/cCrmShared";
import {
  fetchFinanceSupplierExpenseDetail,
  fetchFinanceSupplierExpenseDetailExportData,
  fetchFinanceSupplierExpenses,
  payFinanceSupplierExpense,
  type FinanceSupplierExpense,
  type FinanceSupplierExpenseDetailItem,
} from "@/api/finance";
import { notifyBadgeCountsRefresh } from "@/api/badgeCounts";
import { submitOnEnter } from "@/utils/form";

type DetailExportColumn = "姓名" | "性别" | "身份证号" | "手机号" | "报考工种" | "合作价格（元）" | "供应商" | "到账账户" | "合计（元）";
type DetailExportRow = Record<DetailExportColumn, string | number>;

const DETAIL_EXPORT_COLUMNS: DetailExportColumn[] = ["姓名", "性别", "身份证号", "手机号", "报考工种", "合作价格（元）", "供应商", "到账账户", "合计（元）"];
const MIN_DETAIL_EXPORT_COLUMN_WIDTH = 10;
const MAX_DETAIL_EXPORT_COLUMN_WIDTH = 72;
const DETAIL_EXPORT_COLUMN_PADDING = 2;

function statusVariant(status?: string) {
  return status === "PAID" ? "success" : status === "CLOSED" ? "info" : "warning";
}

/**
 * Estimate Excel cell width, counting CJK characters as wider than ASCII.
 */
function getExcelDisplayWidth(value: unknown) {
  if (value === null || value === undefined) return 0;
  const lines = String(value).split(/\r?\n/);
  return Math.max(
    ...lines.map((line) =>
      Array.from(line).reduce((width, char) => {
        const codePoint = char.codePointAt(0) ?? 0;
        return width + (codePoint > 0xff ? 2 : 1);
      }, 0),
    ),
  );
}

/**
 * Build SheetJS column widths for supplier expense detail export.
 */
function buildDetailExportColumnWidths(rows: DetailExportRow[]) {
  return DETAIL_EXPORT_COLUMNS.map((column) => {
    const maxContentWidth = rows.reduce((maxWidth, row) => Math.max(maxWidth, getExcelDisplayWidth(row[column])), getExcelDisplayWidth(column));
    return {
      wch: Math.min(MAX_DETAIL_EXPORT_COLUMN_WIDTH, Math.max(MIN_DETAIL_EXPORT_COLUMN_WIDTH, maxContentWidth + DETAIL_EXPORT_COLUMN_PADDING)),
    };
  });
}

/**
 * Render supplier expense payable documents in finance payables.
 */
function SupplierExpensePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceSupplierExpense[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [paymentStatus, setPaymentStatus] = useState<string>();
  const [applicationDateRangeKey, setApplicationDateRangeKey] = useState<ApplicationDateRangeKey>("all");
  const [applicationDateRange, setApplicationDateRange] = useState<ApplicationDateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceSupplierExpense | null>(null);
  const [payingId, setPayingId] = useState<number>();
  const [exportingDetailId, setExportingDetailId] = useState<number>();
  const [payTarget, setPayTarget] = useState<FinanceSupplierExpense | null>(null);
  const [payForm] = Form.useForm<{ actualPayableAmount?: number; paidAt?: Dayjs; remark?: string }>();

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchFinanceSupplierExpenses({
        keyword: keyword || undefined,
        paymentStatus,
        paidAtStart: applicationDateRange?.[0]?.format("YYYY-MM-DD"),
        paidAtEnd: applicationDateRange?.[1]?.format("YYYY-MM-DD"),
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商支出失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const openDetail = async (record: FinanceSupplierExpense) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceSupplierExpenseDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商支出详情失败");
    }
  };

  const search = () => {
    setPage(1);
    setQueryKey((value) => value + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setPaymentStatus(undefined);
    setApplicationDateRangeKey("all");
    setApplicationDateRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const exportDetailItems = async (record: FinanceSupplierExpense) => {
    setExportingDetailId(record.id);
    try {
      const rows = await fetchFinanceSupplierExpenseDetailExportData(record.id);
      const exportRows: DetailExportRow[] = rows.map((item) => ({
        姓名: item.studentName || "",
        性别: item.gender || "",
        身份证号: item.idCardNo || "",
        手机号: item.phone || "",
        报考工种: item.productName || "",
        "合作价格（元）": item.cooperationPrice ?? "",
        供应商: item.supplierName || "",
        到账账户: item.payeeAccount || "",
        "合计（元）": item.groupTotal ?? "",
      }));
      const worksheet = XLSX.utils.json_to_sheet(exportRows);
      worksheet["!cols"] = buildDetailExportColumnWidths(exportRows);
      const workbook = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(workbook, worksheet, "供应商支出明细");
      XLSX.writeFile(workbook, `供应商支出明细-${record.expenseNo}.xlsx`);
      messageApi.success("供应商支出明细已导出");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "导出供应商支出明细失败");
    } finally {
      setExportingDetailId(undefined);
    }
  };

  const openPayModal = (record: FinanceSupplierExpense) => {
    setPayTarget(record);
    payForm.setFieldsValue({
      actualPayableAmount: Number(record.actualPayableAmount || 0),
      paidAt: dayjs(),
      remark: "",
    });
  };

  const submitPay = async () => {
    if (!payTarget) return;
    const values = await payForm.validateFields();
    setPayingId(payTarget.id);
    try {
      await payFinanceSupplierExpense(payTarget.id, {
        actualPayableAmount: values.actualPayableAmount,
        paidAt: values.paidAt?.toISOString(),
        remark: values.remark,
      });
      messageApi.success("供应商付款已确认");
      notifyBadgeCountsRefresh();
      setPayTarget(null);
      await loadData();
      setDetail(await fetchFinanceSupplierExpenseDetail(payTarget.id));
    } finally {
      setPayingId(undefined);
    }
  };

  const detailGroupMeta = useMemo(() => {
    const detailItems = detail?.items || [];
    const firstIndexByKey = new Map<string, number>();
    const countByKey = new Map<string, number>();
    detailItems.forEach((item, index) => {
      const key = item.groupKey || `${item.supplierName || ""}-${item.payeeAccountText || ""}`;
      if (!firstIndexByKey.has(key)) firstIndexByKey.set(key, index);
      countByKey.set(key, (countByKey.get(key) || 0) + 1);
    });
    return detailItems.map((item, index) => {
      const key = item.groupKey || `${item.supplierName || ""}-${item.payeeAccountText || ""}`;
      return { rowSpan: firstIndexByKey.get(key) === index ? countByKey.get(key) || 1 : 0 };
    });
  }, [detail?.items]);

  const columns: TableColumnsType<FinanceSupplierExpense> = useMemo(
    () => [
      { title: "支出单号", dataIndex: "expenseNo", fixed: "left", width: 190 },
      { title: "来源申请", dataIndex: "sourceNo", width: 180, render: textOrDash },
      { title: "订单数", dataIndex: "orderCount", width: 90, render: (value?: number) => value || 1 },
      {
        title: "总金额",
        dataIndex: "actualPayableAmount",
        width: 130,
        render: (value?: number) => <span className="font-semibold text-rose-600">{formatCurrency(value)}</span>,
      },
      { title: "已付金额", dataIndex: "paidAmount", width: 120, render: formatCurrency },
      {
        title: "付款状态",
        dataIndex: "paymentStatus",
        width: 120,
        render: (value?: string, record?: FinanceSupplierExpense) => <StatusTag variant={statusVariant(value)} label={record?.paymentStatusLabel || value || "-"} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 150, render: (_: unknown, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 100,
        fixed: "right",
        render: (_: unknown, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>
          </div>
        ),
      },
    ],
    [],
  );

  const detailColumns: TableColumnsType<FinanceSupplierExpenseDetailItem> = [
    { title: "序号", key: "index", width: 70, fixed: "left", render: (_: unknown, __: unknown, index: number) => index + 1 },
    {
      title: "姓名",
      dataIndex: "studentName",
      width: 150,
      render: (_: unknown, record) => <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.phone} />,
    },
    { title: "性别", dataIndex: "gender", width: 80, render: textOrDash },
    { title: "身份证号", dataIndex: "idCardNo", width: 180, render: textOrDash },
    { title: "手机号", dataIndex: "phone", width: 130, render: textOrDash },
    { title: "报考工种", dataIndex: "productName", width: 200, render: textOrDash },
    { title: "合作价格（元）", dataIndex: "defaultPayableAmount", width: 130, render: formatCurrency },
    {
      title: "到账账户",
      key: "payeeAccount",
      width: 300,
      render: (_: unknown, record, index) => ({
        children: (
          <div className="space-y-1 text-xs leading-5 text-slate-700">
            <div className="font-medium text-slate-900">{record.supplierName || "-"}</div>
            <div className="whitespace-normal">{record.payeeAccountText || "-"}</div>
          </div>
        ),
        props: { rowSpan: detailGroupMeta[index]?.rowSpan || 0 },
      }),
    },
    {
      title: "合计（元）",
      key: "groupTotal",
      width: 130,
      render: (_: unknown, record, index) => ({
        children: record.groupTotal === null || record.groupTotal === undefined ? "-" : formatCurrency(record.groupTotal),
        props: { rowSpan: detailGroupMeta[index]?.rowSpan || 0 },
      }),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="供应商支出" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="支出单号 / 申请单号 / 订单号 / 学员 / 供应商" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">付款状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部状态"
              value={paymentStatus}
              onChange={setPaymentStatus}
              options={[
                { label: "待付款", value: "PENDING_PAYMENT" },
                { label: "已付款", value: "PAID" },
                { label: "已关闭", value: "CLOSED" },
              ]}
            />
          </div>
        </div>
      </div>
      <ApplicationDateShortcutBar
        rangeKey={applicationDateRangeKey}
        range={applicationDateRange}
        startPlaceholder="付款开始"
        endPlaceholder="付款结束"
        onRangeKeyChange={setApplicationDateRangeKey}
        onRangeChange={setApplicationDateRange}
        onSearch={search}
        onReset={resetSearch}
      />
      <div className="prototype-table-card">
        <DataTable<FinanceSupplierExpense>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1260 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer
        open={Boolean(detail)}
        width={1120}
        title="供应商支出详情"
        extra={
          detail ? (
            <Space>
              <PermissionControl permission="finance:supplier-expense:export">
                <Button icon={<DownloadOutlined />} loading={exportingDetailId === detail.id} onClick={() => void exportDetailItems(detail)}>
                  导出明细
                </Button>
              </PermissionControl>
              {detail.paymentStatus !== "PAID" ? (
                <PermissionControl permission="finance:supplier-expense:pay">
                  <Button type="primary" loading={payingId === detail.id} onClick={() => openPayModal(detail)}>
                    确认付款
                  </Button>
                </PermissionControl>
              ) : null}
            </Space>
          ) : null
        }
        onClose={() => setDetail(null)}
      >
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <Info label="支出单号" value={detail.expenseNo} />
              <Info label="来源申请" value={detail.sourceNo} />
              <Info label="订单数" value={detail.orderCount || detail.items?.length || 1} />
              <Info label="总金额" value={formatCurrency(detail.actualPayableAmount)} />
              <Info label="付款状态" value={detail.paymentStatusLabel || detail.paymentStatus} />
              <Info label="付款时间" value={dateTimeOrDash(detail.paidAt)} />
              <Info label="资金流水ID" value={detail.fundLedgerId} />
              <Info label="处理人" value={detail.processorName} />
            </div>
            <DataTable<FinanceSupplierExpenseDetailItem>
              rowKey="id"
              size="small"
              columns={detailColumns}
              dataSource={detail.items ?? []}
              pagination={false}
              scroll={{ x: 1390 }}
            />
            <Info label="备注" value={detail.remark} />
          </div>
        ) : null}
      </Drawer>
      <Modal
        title="确认供应商付款"
        open={Boolean(payTarget)}
        width={520}
        okText="确认付款"
        cancelText="取消"
        confirmLoading={payingId === payTarget?.id}
        onCancel={() => setPayTarget(null)}
        onOk={() => void submitPay()}
      >
        <div className="mb-4 grid grid-cols-2 gap-3 text-sm">
          <Info label="支出单号" value={payTarget?.expenseNo} />
          <Info label="供应商" value={payTarget?.supplierNameSnapshot} />
          <Info label="应付金额" value={formatCurrency(payTarget?.actualPayableAmount)} />
          <Info label="付款状态" value={payTarget?.paymentStatusLabel || payTarget?.paymentStatus} />
        </div>
        <Form form={payForm} layout="vertical">
          <Form.Item label="实际付款金额" name="actualPayableAmount" rules={[{ required: true, message: "请输入实际付款金额" }]}>
            <InputNumber min={0} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item label="付款时间" name="paidAt" rules={[{ required: true, message: "请选择付款时间" }]}>
            <DatePicker showTime className="w-full" />
          </Form.Item>
          <Form.Item label="备注" name="remark">
            <Input.TextArea rows={3} maxLength={200} showCount placeholder="请输入付款备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

function Info({ label, value }: { label: string; value?: string | number | null }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 font-medium text-slate-800">{value || "-"}</div>
    </div>
  );
}

export default SupplierExpensePage;
