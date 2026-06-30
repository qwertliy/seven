import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, Modal, Spin, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { textOrDash } from "@/pages/crm/cCrmShared";
import {
  fetchFinanceSupplierExpenseApplicationCandidates,
  submitFinanceSupplierExpenseApplicationRequest,
  type FinanceSupplierExpenseApplicationCandidate,
} from "@/api/finance";
import { fetchSystemSupplierPaymentAccounts, type SystemSupplierPaymentAccount } from "@/api/system";

type SupplierExpenseApplicationSubmitModalProps = {
  open: boolean;
  onClose: () => void;
  onSubmitted?: () => void | Promise<void>;
};

type FormValues = {
  payeeAccountIds?: Record<number, number>;
  remark?: string;
};

const CANDIDATE_PAGE_SIZE = 100;

type SupplierGroup = {
  supplierId: number;
  supplierName?: string;
  rows: FinanceSupplierExpenseApplicationCandidate[];
  accounts: SystemSupplierPaymentAccount[];
  totalAmount: number;
};

/**
 * Submit supplier expense applications from student orders.
 */
function SupplierExpenseApplicationSubmitModal({
  open,
  onClose,
  onSubmitted,
}: SupplierExpenseApplicationSubmitModalProps) {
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
  const [accountsBySupplierId, setAccountsBySupplierId] = useState<Record<number, SystemSupplierPaymentAccount[]>>({});
  const watchedPayeeAccountIds = Form.useWatch("payeeAccountIds", form) || {};

  const totalAmount = rows.reduce((sum, row) => sum + Number(row.defaultPayableAmount || 0), 0);
  const supplierIds = useMemo(() => Array.from(new Set(rows.map((item) => item.supplierId).filter(Boolean))), [rows]);
  const supplierGroups = useMemo<SupplierGroup[]>(
    () =>
      supplierIds.map((supplierId) => {
        const groupRows = rows.filter((item) => item.supplierId === supplierId);
        return {
          supplierId,
          supplierName: groupRows[0]?.supplierName,
          rows: groupRows,
          accounts: accountsBySupplierId[supplierId] || [],
          totalAmount: groupRows.reduce((sum, item) => sum + Number(item.defaultPayableAmount || 0), 0),
        };
      }),
    [accountsBySupplierId, rows, supplierIds],
  );
  const rowGroupMeta = useMemo(() => {
    const meta = new Map<number, { rowSpan: number; group: SupplierGroup }>();
    supplierGroups.forEach((group) => {
      group.rows.forEach((row, index) => {
        meta.set(row.orderId, { rowSpan: index === 0 ? group.rows.length : 0, group });
      });
    });
    return meta;
  }, [supplierGroups]);

  const formatGender = (value?: string) => value || "-";
  const formatPayeeAccount = (account?: SystemSupplierPaymentAccount) => {
    if (!account) {
      return "-";
    }
    return (
      <div className="space-y-1 text-xs leading-5 text-slate-700">
        <div className="font-medium text-slate-900">{account.accountName}</div>
        <div>纳税人识别号：{account.taxpayerNo || "-"}</div>
        <div>账户：{account.accountNo || "-"}</div>
        <div>开户行：{account.bankName || "-"}</div>
      </div>
    );
  };

  const loadCandidates = async (pageValue = candidatePage, pageSizeValue = candidatePageSize) => {
    setCandidateLoading(true);
    try {
      const response = await fetchFinanceSupplierExpenseApplicationCandidates({
        keyword: candidateKeyword || undefined,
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
    setAccountsBySupplierId({});
    setSelectedCandidateIds([]);
    setCandidateKeyword("");
    void loadInitial();
  }, [open]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const missingSupplierIds = supplierIds.filter((supplierId) => !accountsBySupplierId[supplierId]);
    if (!missingSupplierIds.length) {
      return;
    }
    missingSupplierIds.forEach((supplierId) => {
      fetchSystemSupplierPaymentAccounts(supplierId)
        .then((items) => {
          setAccountsBySupplierId((previous) => ({ ...previous, [supplierId]: items }));
          const defaultAccount = items.find((item) => item.isDefault && item.status === "ACTIVE") || items.find((item) => item.status === "ACTIVE");
          const current = form.getFieldValue(["payeeAccountIds", supplierId]);
          if (!current && defaultAccount) {
            form.setFieldValue(["payeeAccountIds", supplierId], defaultAccount.id);
          }
        })
        .catch((error) => {
          setAccountsBySupplierId((previous) => ({ ...previous, [supplierId]: [] }));
          messageApi.error(error instanceof Error ? error.message : "加载供应商收款账户失败");
        });
    });
  }, [accountsBySupplierId, form, messageApi, open, supplierIds]);

  const addSelectedCandidates = () => {
    const selectedRows = candidateList.filter((item) => selectedCandidateIds.includes(item.orderId));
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
    const payeeAccountIds = Object.fromEntries(
      supplierIds.map((supplierId) => [supplierId, Number(values.payeeAccountIds?.[supplierId])]),
    );
    setSaving(true);
    try {
      await submitFinanceSupplierExpenseApplicationRequest({
        orderIds: rows.map((item) => item.orderId),
        payeeAccountIds,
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
    { title: "序号", key: "index", width: 70, fixed: "left", render: (_: unknown, __: unknown, index: number) => index + 1 },
    {
      title: "姓名",
      dataIndex: "customerName",
      width: 150,
      render: (_: unknown, record) => <StudentProfilePopover studentId={record.studentId} name={record.customerName} phone={record.phone} />,
    },
    { title: "性别", dataIndex: "gender", width: 80, render: formatGender },
    { title: "身份证号", dataIndex: "idCardNo", width: 190, render: textOrDash },
    { title: "手机号", dataIndex: "phone", width: 130, render: textOrDash },
    { title: "报考工种", dataIndex: "productName", width: 220, render: textOrDash },
    { title: "合作价格（元）", dataIndex: "defaultPayableAmount", width: 130, render: formatCurrency },
    {
      title: "到账账户",
      key: "payeeAccount",
      width: 280,
      render: (_: unknown, record) => {
        const meta = rowGroupMeta.get(record.orderId);
        const accountId = watchedPayeeAccountIds[record.supplierId];
        const account = meta?.group.accounts.find((item) => item.id === accountId);
        return {
          children: (
            <div>
              <div className="mb-1 text-xs font-semibold text-slate-900">{record.supplierName || "-"}</div>
              {formatPayeeAccount(account)}
            </div>
          ),
          props: { rowSpan: meta?.rowSpan || 0 },
        };
      },
    },
    {
      title: "合计（元）",
      key: "groupTotal",
      width: 130,
      render: (_: unknown, record) => {
        const meta = rowGroupMeta.get(record.orderId);
        return {
          children: formatCurrency(meta?.group.totalAmount || 0),
          props: { rowSpan: meta?.rowSpan || 0 },
        };
      },
    },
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
    { title: "性别", dataIndex: "gender", width: 80, render: formatGender },
    { title: "身份证号", dataIndex: "idCardNo", width: 180, render: textOrDash },
    { title: "产品", dataIndex: "productName", width: 220, render: textOrDash },
    { title: "供应商", dataIndex: "supplierName", width: 180, render: textOrDash },
    { title: "供应价格", dataIndex: "defaultPayableAmount", width: 120, render: formatCurrency },
    { title: "默认账户", dataIndex: "defaultAccountName", width: 150, render: textOrDash },
  ];

  return (
    <>
      {contextHolder}
      <Modal
        open={open}
        width={1180}
        title="申请供应商支出"
        onCancel={onClose}
        footer={[
          <Button key="add" onClick={() => { setCandidateOpen(true); void loadCandidates(1, candidatePageSize); }}>添加订单</Button>,
          <Button key="cancel" onClick={onClose}>取消</Button>,
          <Button key="submit" type="primary" loading={saving} onClick={() => void submit()}>提交审批</Button>,
        ]}
      >
        <Spin spinning={loading}>
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
              <Summary label="供应商数量" value={`${supplierIds.length}`} />
              <Summary label="订单数量" value={`${rows.length}`} />
              <Summary label="申请总金额" value={formatCurrency(totalAmount)} />
              <Summary label="待选账户" value={`${supplierGroups.filter((item) => !watchedPayeeAccountIds[item.supplierId]).length}`} />
            </div>
            <Form form={form} layout="vertical">
              {supplierGroups.length > 0 ? (
                <div className="rounded-[8px] border border-slate-200 bg-white">
                  <div className="border-b border-slate-100 px-3 py-2 text-sm font-semibold text-slate-900">按供应商选择收款账户</div>
                  <div className="grid grid-cols-1 gap-3 p-3 md:grid-cols-2">
                    {supplierGroups.map((group) => (
                      <Form.Item
                        key={group.supplierId}
                        name={["payeeAccountIds", group.supplierId]}
                        label={`${group.supplierName || "未命名供应商"}（${group.rows.length} 单，${formatCurrency(group.totalAmount)}）`}
                        rules={[{ required: true, message: "请选择收款账户" }]}
                      >
                        <Select
                          showSearch
                          placeholder="请选择收款账户"
                          options={group.accounts
                            .filter((item) => item.status === "ACTIVE")
                            .map((item) => ({
                              value: item.id,
                              label: `${item.accountName} · ${item.bankName} · ${item.accountNo}`,
                            }))}
                        />
                      </Form.Item>
                    ))}
                  </div>
                </div>
              ) : null}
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
                scroll={{ x: 1460 }}
              />
            )}
          </div>
        </Spin>
      </Modal>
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
        <DataTable<FinanceSupplierExpenseApplicationCandidate>
          rowKey="orderId"
          columns={candidateColumns}
          dataSource={candidateList}
          loading={candidateLoading}
          rowSelection={{
            selectedRowKeys: selectedCandidateIds,
            onChange: (keys) => setSelectedCandidateIds(keys.map(Number)),
          }}
          pagination={{ current: candidatePage, pageSize: candidatePageSize, total: candidateTotal, showSizeChanger: true }}
          scroll={{ x: 1280 }}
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

export default SupplierExpenseApplicationSubmitModal;
