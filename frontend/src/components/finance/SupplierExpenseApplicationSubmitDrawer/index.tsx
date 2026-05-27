import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Form, Input, Modal, Spin, Tag, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, textOrDash } from "@/pages/crm/cCrmShared";
import {
  fetchFinanceSupplierExpenseApplicationCandidates,
  submitFinanceSupplierExpenseApplicationRequest,
  type FinanceSupplierExpenseApplicationCandidate,
} from "@/api/finance";
import { fetchSystemSupplierPaymentAccounts, type SystemSupplierPaymentAccount } from "@/api/system";

type SupplierExpenseApplicationSubmitDrawerProps = {
  open: boolean;
  onClose: () => void;
  onSubmitted?: () => void | Promise<void>;
};

type FormValues = {
  payeeAccountId?: number;
  remark?: string;
};

const CANDIDATE_PAGE_SIZE = 100;

/**
 * Submit supplier expense applications from C-end deal orders.
 */
function SupplierExpenseApplicationSubmitDrawer({
  open,
  onClose,
  onSubmitted,
}: SupplierExpenseApplicationSubmitDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<FormValues>();
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [candidateOpen, setCandidateOpen] = useState(false);
  const [candidateLoading, setCandidateLoading] = useState(false);
  const [candidateKeyword, setCandidateKeyword] = useState("");
  const [candidateList, setCandidateList] = useState<FinanceSupplierExpenseApplicationCandidate[]>([]);
  const [selectedCandidateIds, setSelectedCandidateIds] = useState<number[]>([]);
  const [candidatePage, setCandidatePage] = useState(1);
  const [candidatePageSize, setCandidatePageSize] = useState(10);
  const [candidateTotal, setCandidateTotal] = useState(0);
  const [rows, setRows] = useState<FinanceSupplierExpenseApplicationCandidate[]>([]);
  const [accounts, setAccounts] = useState<SystemSupplierPaymentAccount[]>([]);

  const supplierId = rows[0]?.supplierId;
  const supplierName = rows[0]?.supplierName;
  const totalAmount = rows.reduce((sum, row) => sum + Number(row.defaultPayableAmount || 0), 0);

  const accountOptions = useMemo(
    () =>
      accounts
        .filter((item) => item.status === "ACTIVE")
        .map((item) => ({
          value: item.id,
          label: `${item.accountName} · ${item.bankName} · ${item.accountNo}`,
        })),
    [accounts],
  );

  const loadCandidates = async (pageValue = candidatePage, pageSizeValue = candidatePageSize) => {
    setCandidateLoading(true);
    try {
      const response = await fetchFinanceSupplierExpenseApplicationCandidates({
        keyword: candidateKeyword || undefined,
        supplierId,
        page: pageValue,
        pageSize: pageSizeValue,
      });
      setCandidateList(response.items);
      setCandidateTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载可申请订单失败");
    } finally {
      setCandidateLoading(false);
    }
  };

  const loadInitial = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceSupplierExpenseApplicationCandidates({ page: 1, pageSize: CANDIDATE_PAGE_SIZE });
      setRows(response.items.slice(0, 10));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商支出候选订单失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) {
      return;
    }
    form.resetFields();
    setRows([]);
    setAccounts([]);
    setSelectedCandidateIds([]);
    setCandidateKeyword("");
    void loadInitial();
  }, [open]);

  useEffect(() => {
    if (!open || !supplierId) {
      setAccounts([]);
      form.setFieldValue("payeeAccountId", undefined);
      return;
    }
    fetchSystemSupplierPaymentAccounts(supplierId)
      .then((items) => {
        setAccounts(items);
        const defaultAccount = items.find((item) => item.isDefault && item.status === "ACTIVE") || items.find((item) => item.status === "ACTIVE");
        form.setFieldValue("payeeAccountId", defaultAccount?.id);
      })
      .catch((error) => {
        setAccounts([]);
        messageApi.error(error instanceof Error ? error.message : "加载供应商收款账户失败");
      });
  }, [open, supplierId]);

  const addSelectedCandidates = () => {
    const selectedRows = candidateList.filter((item) => selectedCandidateIds.includes(item.orderId));
    const nextSupplierIds = new Set([...rows, ...selectedRows].map((item) => item.supplierId));
    if (nextSupplierIds.size > 1) {
      messageApi.warning("一次只能申请同一个供应商的订单");
      return;
    }
    const rowMap = new Map(rows.map((item) => [item.orderId, item]));
    selectedRows.forEach((item) => rowMap.set(item.orderId, item));
    setRows(Array.from(rowMap.values()));
    setCandidateOpen(false);
    setSelectedCandidateIds([]);
  };

  const removeRow = (orderId: number) => {
    setRows((previous) => previous.filter((item) => item.orderId !== orderId));
  };

  const submit = async () => {
    if (!rows.length) {
      messageApi.warning("请至少选择一个订单");
      return;
    }
    const values = await form.validateFields();
    setSaving(true);
    try {
      await submitFinanceSupplierExpenseApplicationRequest({
        orderIds: rows.map((item) => item.orderId),
        payeeAccountId: Number(values.payeeAccountId),
        remark: values.remark,
      });
      messageApi.success("供应商支出申请已提交审批");
      await onSubmitted?.();
      onClose();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交供应商支出申请失败");
    } finally {
      setSaving(false);
    }
  };

  const columns: TableColumnsType<FinanceSupplierExpenseApplicationCandidate> = [
    { title: "订单号", dataIndex: "orderNo", width: 180, fixed: "left" },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 180,
      render: (_: unknown, record) => <StudentProfilePopover studentId={record.studentId} name={record.customerName} phone={record.phone} />,
    },
    { title: "产品", dataIndex: "productName", width: 220, render: textOrDash },
    { title: "供应商", dataIndex: "supplierName", width: 180, render: textOrDash },
    { title: "供应价格", dataIndex: "defaultPayableAmount", width: 120, render: formatCurrency },
    { title: "支付时间", dataIndex: "paidAt", width: 180, render: dateTimeOrDash },
    {
      title: "操作",
      key: "actions",
      width: 90,
      fixed: "right",
      render: (_: unknown, record) => (
        <Button size="small" color="danger" variant="filled" onClick={() => removeRow(record.orderId)}>移除</Button>
      ),
    },
  ];

  const candidateColumns: TableColumnsType<FinanceSupplierExpenseApplicationCandidate> = [
    { title: "订单号", dataIndex: "orderNo", width: 180, fixed: "left" },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 180,
      render: (_: unknown, record) => <StudentProfilePopover studentId={record.studentId} name={record.customerName} phone={record.phone} />,
    },
    { title: "产品", dataIndex: "productName", width: 220, render: textOrDash },
    { title: "供应商", dataIndex: "supplierName", width: 180, render: textOrDash },
    { title: "供应价格", dataIndex: "defaultPayableAmount", width: 120, render: formatCurrency },
    { title: "默认账户", dataIndex: "defaultAccountName", width: 150, render: textOrDash },
  ];

  return (
    <>
      {contextHolder}
      <Drawer
        open={open}
        width={1040}
        title="申请供应商支出"
        onClose={onClose}
        extra={(
          <div className="flex gap-2">
            <Button onClick={() => { setCandidateOpen(true); void loadCandidates(1, candidatePageSize); }}>添加订单</Button>
            <Button type="primary" loading={saving} onClick={() => void submit()}>提交审批</Button>
          </div>
        )}
      >
        <Spin spinning={loading}>
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
              <Summary label="供应商" value={supplierName || "-"} />
              <Summary label="订单数量" value={`${rows.length}`} />
              <Summary label="申请总金额" value={formatCurrency(totalAmount)} />
              <Summary label="收款账户数" value={`${accounts.filter((item) => item.status === "ACTIVE").length}`} />
            </div>
            <Form form={form} layout="vertical">
              <Form.Item name="payeeAccountId" label="收款账户" rules={[{ required: true, message: "请选择收款账户" }]}>
                <Select
                  showSearch
                  placeholder={supplierId ? "请选择收款账户" : "请先选择订单"}
                  disabled={!supplierId}
                  options={accountOptions}
                />
              </Form.Item>
              <Form.Item name="remark" label="申请备注" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
                <Input.TextArea rows={3} placeholder="请输入申请备注" />
              </Form.Item>
            </Form>
            {!rows.length ? (
              <div className="rounded border border-dashed border-slate-300 py-10 text-center text-slate-500">暂无可申请订单，请点击添加订单</div>
            ) : (
              <DataTable<FinanceSupplierExpenseApplicationCandidate>
                rowKey="orderId"
                columns={columns}
                dataSource={rows}
                pagination={false}
                scroll={{ x: 1180 }}
              />
            )}
          </div>
        </Spin>
      </Drawer>
      <Modal
        open={candidateOpen}
        title="添加供应商订单"
        width={980}
        okText="添加"
        cancelText="取消"
        onOk={addSelectedCandidates}
        onCancel={() => setCandidateOpen(false)}
      >
        <div className="mb-3 flex gap-2">
          <Input
            allowClear
            placeholder="订单号 / 学员 / 手机号 / 产品 / 供应商"
            value={candidateKeyword}
            onChange={(event) => setCandidateKeyword(event.target.value)}
            onPressEnter={() => { setCandidatePage(1); void loadCandidates(1, candidatePageSize); }}
          />
          <Button type="primary" onClick={() => { setCandidatePage(1); void loadCandidates(1, candidatePageSize); }}>查询</Button>
        </div>
        {supplierName ? <Tag className="mb-3">当前供应商：{supplierName}</Tag> : null}
        <DataTable<FinanceSupplierExpenseApplicationCandidate>
          rowKey="orderId"
          columns={candidateColumns}
          dataSource={candidateList}
          loading={candidateLoading}
          rowSelection={{
            selectedRowKeys: selectedCandidateIds,
            onChange: (keys) => setSelectedCandidateIds(keys.map(Number)),
            getCheckboxProps: (record) => ({
              disabled: Boolean(supplierId && record.supplierId !== supplierId),
            }),
          }}
          pagination={{ current: candidatePage, pageSize: candidatePageSize, total: candidateTotal, showSizeChanger: true }}
          scroll={{ x: 1080 }}
          onChange={(pagination) => {
            const nextPage = pagination.current || 1;
            const nextPageSize = pagination.pageSize || 10;
            setCandidatePage(nextPage);
            setCandidatePageSize(nextPageSize);
            void loadCandidates(nextPage, nextPageSize);
          }}
        />
      </Modal>
    </>
  );
}

function Summary({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 truncate text-base font-semibold text-slate-800">{value}</div>
    </div>
  );
}

export default SupplierExpenseApplicationSubmitDrawer;
