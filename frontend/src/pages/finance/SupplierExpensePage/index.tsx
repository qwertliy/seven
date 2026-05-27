import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Form, Input, InputNumber, Modal, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, textOrDash } from "@/pages/crm/cCrmShared";
import { fetchFinanceSupplierExpenseDetail, fetchFinanceSupplierExpenses, payFinanceSupplierExpense, type FinanceSupplierExpense } from "@/api/finance";
import { submitOnEnter } from "@/utils/form";

type PayFormValues = {
  actualPayableAmount?: number;
  remark?: string;
};

function statusVariant(status?: string) {
  return status === "PAID" ? "success" : status === "CLOSED" ? "info" : "warning";
}

function SupplierExpensePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceSupplierExpense[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [paymentStatus, setPaymentStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceSupplierExpense | null>(null);
  const [payTarget, setPayTarget] = useState<FinanceSupplierExpense | null>(null);
  const [paying, setPaying] = useState(false);
  const [payForm] = Form.useForm<PayFormValues>();

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceSupplierExpenses({
        keyword: keyword || undefined,
        paymentStatus,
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
  };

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

  const openPay = (record: FinanceSupplierExpense) => {
    setPayTarget(record);
    payForm.setFieldsValue({ actualPayableAmount: record.actualPayableAmount, remark: undefined });
  };

  const submitPay = async () => {
    if (!payTarget) return;
    const values = await payForm.validateFields();
    setPaying(true);
    try {
      await payFinanceSupplierExpense(payTarget.id, values);
      messageApi.success("供应商付款已确认");
      setPayTarget(null);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "确认供应商付款失败");
    } finally {
      setPaying(false);
    }
  };

  const columns: TableColumnsType<FinanceSupplierExpense> = useMemo(
    () => [
      { title: "支出单号", dataIndex: "expenseNo", fixed: "left", width: 180 },
      { title: "订单号", dataIndex: "orderNo", fixed: "left", width: 180, render: textOrDash },
      {
        title: "学员",
        dataIndex: "studentNameSnapshot",
        width: 190,
        render: (_: unknown, record) => (
          <StudentProfilePopover studentId={record.studentId} name={record.studentNameSnapshot} phone={record.phoneSnapshot} />
        ),
      },
      { title: "产品", dataIndex: "productNameSnapshot", width: 190, render: textOrDash },
      { title: "供应商", dataIndex: "supplierNameSnapshot", width: 190, render: textOrDash },
      { title: "默认应付", dataIndex: "defaultPayableAmount", width: 120, render: formatCurrency },
      { title: "实际应付", dataIndex: "actualPayableAmount", width: 120, render: formatCurrency },
      { title: "已付金额", dataIndex: "paidAmount", width: 120, render: formatCurrency },
      {
        title: "付款状态",
        dataIndex: "paymentStatus",
        width: 120,
        render: (value?: string, record?: FinanceSupplierExpense) => <StatusTag variant={statusVariant(value)} label={record?.paymentStatusLabel || value || "-"} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 140, render: (_: unknown, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 180,
        fixed: "right",
        render: (_: unknown, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>
            {record.paymentStatus !== "PAID" ? (
              <PermissionControl permission="finance:supplier-expense:pay">
                <Button size="small" type="primary" onClick={() => openPay(record)}>确认付款</Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="供应商支出" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(() => setQueryKey((value) => value + 1))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="支出单号 / 订单号 / 学员 / 供应商" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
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
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={() => { setPage(1); setQueryKey((value) => value + 1); }}>查询</Button>
          <Button onClick={() => { setKeyword(""); setPaymentStatus(undefined); setPage(1); setQueryKey((value) => value + 1); }}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceSupplierExpense>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1850 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer open={Boolean(detail)} width={680} title="供应商支出详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="grid grid-cols-2 gap-4 text-sm">
            <Info label="支出单号" value={detail.expenseNo} />
            <Info label="来源申请ID" value={detail.applicationId} />
            <Info label="订单号" value={detail.orderNo} />
            <Info label="供应商" value={detail.supplierNameSnapshot} />
            <Info label="收款户名" value={String(detail.payeeAccountSnapshot?.accountName || "-")} />
            <Info label="开户行" value={String(detail.payeeAccountSnapshot?.bankName || "-")} />
            <Info label="收款账户" value={String(detail.payeeAccountSnapshot?.accountNo || "-")} />
            <Info label="纳税人识别号" value={String(detail.payeeAccountSnapshot?.taxpayerNo || "-")} />
            <Info label="产品" value={detail.productNameSnapshot} />
            <Info label="默认应付" value={formatCurrency(detail.defaultPayableAmount)} />
            <Info label="实际应付" value={formatCurrency(detail.actualPayableAmount)} />
            <Info label="已付金额" value={formatCurrency(detail.paidAmount)} />
            <Info label="付款状态" value={detail.paymentStatusLabel || detail.paymentStatus} />
            <Info label="付款时间" value={dateTimeOrDash(detail.paidAt)} />
            <Info label="资金流水ID" value={detail.fundLedgerId} />
            <Info label="处理人" value={detail.processorName} />
            <Info label="备注" value={detail.remark} />
          </div>
        ) : null}
      </Drawer>
      <Modal
        open={Boolean(payTarget)}
        title="确认供应商付款"
        okText="确认付款"
        confirmLoading={paying}
        onCancel={() => setPayTarget(null)}
        onOk={() => void submitPay()}
      >
        <Form form={payForm} layout="vertical">
          <Form.Item name="actualPayableAmount" label="实际付款金额" rules={[{ required: true, message: "请输入实际付款金额" }]}>
            <InputNumber className="w-full" min={0} precision={2} />
          </Form.Item>
          <Form.Item name="remark" label="财务备注" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
            <Input.TextArea rows={3} placeholder="如实际付款与默认金额不一致，请填写说明" />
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
      <div className="mt-1 font-medium text-slate-800">{value ?? "-"}</div>
    </div>
  );
}

export default SupplierExpensePage;
