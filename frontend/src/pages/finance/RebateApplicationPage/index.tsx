import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Form, Input, InputNumber, Modal, Switch, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import FileAssetList from "@/components/FileAssetList";
import FileUploader from "@/components/FileUploader";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel, textOrDash } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import {
  createFinanceRebateApplication,
  fetchFinanceRebateApplicationCandidates,
  fetchFinanceRebateApplicationDetail,
  fetchFinanceRebateApplications,
  payFinanceRebateApplication,
  submitFinanceRebateApplication,
  type FinanceRebateApplication,
  type FinanceRebateApplicationCandidate,
  type FinanceRebateApplicationItem,
} from "@/api/finance";
import { fetchSystemOrderChannelOptions, type SystemOrderChannelOption } from "@/api/system";

type RebateFormValues = {
  sourceNo: string;
  rebateReason: string;
  remark?: string;
  items: Array<{
    orderId: number;
    channelId?: number;
    rebateAmount?: number;
    amountModified?: boolean;
    amountRemark?: string;
    invoiceFiles: FinanceRebateApplicationItem["invoiceFiles"];
    transferScreenshotFiles: FinanceRebateApplicationItem["transferScreenshotFiles"];
  }>;
};

function defaultSourceNo() {
  const now = new Date();
  return `RB-${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, "0")}${String(now.getDate()).padStart(2, "0")}${String(now.getHours()).padStart(2, "0")}${String(now.getMinutes()).padStart(2, "0")}${String(now.getSeconds()).padStart(2, "0")}`;
}

function RebateApplicationPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [list, setList] = useState<FinanceRebateApplication[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [approvalStatus, setApprovalStatus] = useState<string>();
  const [paymentStatus, setPaymentStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const [detail, setDetail] = useState<FinanceRebateApplication | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [channelOptions, setChannelOptions] = useState<SystemOrderChannelOption[]>([]);
  const [form] = Form.useForm<RebateFormValues>();
  const formItems = Form.useWatch("items", form);
  const [createVisible, setCreateVisible] = useState(false);
  const [candidateVisible, setCandidateVisible] = useState(false);
  const [editingVisible, setEditingVisible] = useState(false);
  const [candidateList, setCandidateList] = useState<FinanceRebateApplicationCandidate[]>([]);
  const [candidateLoading, setCandidateLoading] = useState(false);
  const [candidateKeyword, setCandidateKeyword] = useState("");
  const [candidateMonth, setCandidateMonth] = useState("");
  const [missingChannel, setMissingChannel] = useState(false);
  const [selectedCandidateIds, setSelectedCandidateIds] = useState<number[]>([]);
  const [candidatePage, setCandidatePage] = useState(1);
  const [candidatePageSize, setCandidatePageSize] = useState(10);
  const [candidateTotal, setCandidateTotal] = useState(0);
  const [saving, setSaving] = useState(false);

  const loadList = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceRebateApplications({
        keyword: keyword || undefined,
        approvalStatus,
        paymentStatus,
        page,
        pageSize,
      });
      setList(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载返费支出失败");
    } finally {
      setLoading(false);
    }
  };

  const loadCandidates = async () => {
    setCandidateLoading(true);
    try {
      const response = await fetchFinanceRebateApplicationCandidates({
        keyword: candidateKeyword || undefined,
        month: candidateMonth || undefined,
        missingChannel,
        page: candidatePage,
        pageSize: candidatePageSize,
      });
      setCandidateList(response.items);
      setCandidateTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载候选订单失败");
    } finally {
      setCandidateLoading(false);
    }
  };

  useEffect(() => {
    void loadList();
  }, [page, pageSize, refreshKey]);

  useEffect(() => {
    void fetchSystemOrderChannelOptions().then(setChannelOptions).catch(() => setChannelOptions([]));
  }, []);

  useEffect(() => {
    if (!candidateVisible) return;
    void loadCandidates();
  }, [candidateVisible, candidatePage, candidatePageSize]);

  const openCreate = () => {
    form.resetFields();
    form.setFieldsValue({
      sourceNo: defaultSourceNo(),
      rebateReason: "渠道返费",
      items: [],
    });
    setCreateVisible(true);
    setEditingVisible(true);
  };

  const openCandidate = () => {
    setCandidateVisible(true);
    setSelectedCandidateIds([]);
    setCandidateKeyword("");
    setCandidateMonth("");
    setMissingChannel(false);
    setCandidatePage(1);
  };

  const isSpecialChannelId = (channelId?: number) => {
    const option = channelOptions.find((item) => item.value === channelId);
    return option?.channelType === "SPECIAL";
  };

  const appendSelectedOrders = async () => {
    const picked = candidateList.filter((item) => selectedCandidateIds.includes(item.orderId));
    if (!picked.length) {
      messageApi.warning("请先选择返费订单");
      return;
    }
    const current = form.getFieldValue("items") || [];
    const merged = [...current];
    picked.forEach((item) => {
      if (merged.some((currentItem) => currentItem.orderId === item.orderId)) {
        return;
      }
      merged.push({
        orderId: item.orderId,
        channelId: item.channelId,
        rebateAmount: item.defaultRebateAmount,
        amountModified: false,
        amountRemark: "",
        invoiceFiles: [],
        transferScreenshotFiles: [],
      });
    });
    form.setFieldValue("items", merged);
    setCandidateVisible(false);
    setEditingVisible(true);
    messageApi.success(`已添加 ${picked.length} 个订单`);
  };

  const submitCreate = async () => {
    const values = await form.validateFields();
    if (!values.items?.length) {
      messageApi.warning("请至少添加一个返费订单");
      return;
    }
    setSaving(true);
    try {
      await createFinanceRebateApplication(values);
      messageApi.success("返费申请已创建");
      setCreateVisible(false);
      setEditingVisible(false);
      setRefreshKey((value) => value + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "创建返费申请失败");
    } finally {
      setSaving(false);
    }
  };

  const openDetail = async (record: FinanceRebateApplication) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceRebateApplicationDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载返费详情失败");
    }
  };

  const columns: TableColumnsType<FinanceRebateApplication> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", fixed: "left", width: 180 },
      { title: "来源单号", dataIndex: "sourceNo", width: 160 },
      { title: "返费对象", dataIndex: "payeeName", width: 160, render: textOrDash },
      { title: "返费金额", dataIndex: "rebateAmount", width: 120, render: (value?: number) => <span className="font-semibold text-rose-600">{formatCurrency(value)}</span> },
      { title: "基数", dataIndex: "baseAmount", width: 120, render: formatCurrency },
      { title: "比例", dataIndex: "rebateRate", width: 100, render: (value?: number) => (value === undefined || value === null ? "-" : `${(value * 100).toFixed(2)}%`) },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 120,
        render: (value?: string, record?: FinanceRebateApplication) => {
          const tag = <StatusTag variant={value === "APPROVED" ? "success" : value === "APPROVAL_REJECTED" ? "danger" : "warning"} label={enumLabel({}, "REFUND_APPROVAL_STATUS", value)} />;
          return record?.approvalInstanceId ? (
            <button type="button" className="border-0 bg-transparent p-0" onClick={() => setApprovalInstanceId(record.approvalInstanceId)}>{tag}</button>
          ) : tag;
        },
      },
      {
        title: "付款状态",
        dataIndex: "paymentStatus",
        width: 120,
        render: (value?: string) => <StatusTag variant={value === "PAID" ? "success" : value === "PAY_FAILED" ? "danger" : "warning"} label={enumLabel({}, "REBATE_PAYMENT_STATUS", value)} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 140, render: (_value, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 180,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>
            {record.approvalStatus === "PENDING_APPROVAL" ? (
              <PermissionControl permission="finance:rebate-application:submit">
                <Button size="small" type="primary" onClick={async () => {
                  await submitFinanceRebateApplication(record.id, { remark: "" });
                  messageApi.success("已提交审批");
                  setRefreshKey((value) => value + 1);
                }}>提交审批</Button>
              </PermissionControl>
            ) : null}
            {record.approvalStatus === "APPROVED" && record.paymentStatus !== "PAID" ? (
              <PermissionControl permission="finance:rebate-application:pay">
                <Button size="small" color="default" variant="filled" onClick={async () => {
                  await payFinanceRebateApplication(record.id, { remark: "" });
                  messageApi.success("返费已付款");
                  setRefreshKey((value) => value + 1);
                }}>确认付款</Button>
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
      <PageHeader
        title="返费支出"
        actions={
          <div className="flex gap-2">
            <PermissionControl permission="finance:rebate-application:create">
              <Button onClick={openCandidate}>提交返费</Button>
            </PermissionControl>
            <PermissionControl permission="finance:rebate-application:create">
              <Button type="primary" onClick={openCreate}>新增返费申请</Button>
            </PermissionControl>
          </div>
        }
      />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(() => setRefreshKey((value) => value + 1))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="申请单号 / 来源单号 / 返费对象" />
          </div>
          <div>
            <label className="prototype-filter-label">审批状态</label>
            <Select allowClear searchMode="off" value={approvalStatus} onChange={setApprovalStatus} options={[{ label: "待审批", value: "PENDING_APPROVAL" }, { label: "审批中", value: "APPROVING" }, { label: "审批通过", value: "APPROVED" }, { label: "审批驳回", value: "APPROVAL_REJECTED" }, { label: "已取消", value: "CANCELLED" }]} />
          </div>
          <div>
            <label className="prototype-filter-label">付款状态</label>
            <Select allowClear searchMode="off" value={paymentStatus} onChange={setPaymentStatus} options={[{ label: "待付款", value: "PENDING_PAYMENT" }, { label: "付款中", value: "PAYING" }, { label: "已付款", value: "PAID" }, { label: "付款失败", value: "PAY_FAILED" }, { label: "已取消", value: "CANCELLED" }]} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={() => setRefreshKey((value) => value + 1)}>查询</Button>
          <Button onClick={() => { setKeyword(""); setApprovalStatus(undefined); setPaymentStatus(undefined); setPage(1); setRefreshKey((value) => value + 1); }}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceRebateApplication>
          rowKey="id"
          columns={columns}
          dataSource={list}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1500 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <Modal
        open={createVisible}
        title="新增返费申请"
        width={1100}
        confirmLoading={saving}
        onCancel={() => setCreateVisible(false)}
        onOk={submitCreate}
        okText="保存申请"
        destroyOnClose
      >
        <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submitCreate)}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Form.Item name="sourceNo" label="申请单号" rules={[{ required: true, message: "请输入申请单号" }]}>
              <Input />
            </Form.Item>
            <Form.Item name="rebateReason" label="返费原因" rules={[{ required: true, message: "请输入返费原因" }]}>
              <Input />
            </Form.Item>
            <Form.Item name="remark" label="备注">
              <Input />
            </Form.Item>
          </div>
          <div className="mb-3 flex items-center justify-between">
            <div className="font-medium text-slate-700">返费明细</div>
            <Button onClick={() => setEditingVisible(true)}>编辑明细</Button>
          </div>
          <Form.List name="items">
            {(fields) => (
              <div className="space-y-3">
                {fields.map((field, index) => (
                  <div key={field.key} className="rounded-[8px] border border-slate-200 p-3">
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                      <Form.Item name={[field.name, "orderId"]} label="订单ID" rules={[{ required: true, message: "请输入订单ID" }]}>
                        <InputNumber className="w-full" min={1} />
                      </Form.Item>
                      <Form.Item name={[field.name, "channelId"]} label="渠道">
                        <Select allowClear searchMode="off" options={channelOptions.map((item) => ({ label: item.label, value: item.value }))} />
                      </Form.Item>
                      <Form.Item name={[field.name, "rebateAmount"]} label="返费金额" rules={[{ required: true, message: "请输入返费金额" }]}>
                        <InputNumber className="w-full" min={0} precision={2} />
                      </Form.Item>
                      <Form.Item name={[field.name, "amountModified"]} label="金额已修改" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                      <Form.Item name={[field.name, "amountRemark"]} label="金额备注">
                        <Input />
                      </Form.Item>
                      <Form.Item name={[field.name, "invoiceFiles"]} label="发票" rules={[{ required: true, message: "请上传发票" }]}>
                        <FileUploader bizType="finance/rebate-invoice" maxCount={10} />
                      </Form.Item>
                      {isSpecialChannelId(formItems?.[index]?.channelId) ? (
                        <Form.Item name={[field.name, "transferScreenshotFiles"]} label="转账截图" rules={[{ required: true, message: "特殊渠道必须上传转账截图" }]}>
                          <FileUploader bizType="finance/rebate-transfer" maxCount={10} />
                        </Form.Item>
                      ) : null}
                    </div>
                    <div className="mt-2 text-xs text-slate-500">第 {index + 1} 条明细会参与返费审批。</div>
                  </div>
                ))}
              </div>
            )}
          </Form.List>
        </Form>
      </Modal>

      <Modal
        open={candidateVisible}
        title="候选返费订单"
        width={1200}
        okText="添加返费订单"
        onOk={appendSelectedOrders}
        onCancel={() => setCandidateVisible(false)}
        destroyOnClose
      >
        <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
          <Input allowClear placeholder="订单号 / 学员 / 手机号" value={candidateKeyword} onChange={(event) => setCandidateKeyword(event.target.value)} />
          <Input allowClear placeholder="YYYY-MM" value={candidateMonth} onChange={(event) => setCandidateMonth(event.target.value)} />
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <Switch checked={missingChannel} onChange={setMissingChannel} />
            仅看未关联渠道
          </label>
          <Button onClick={() => { setCandidatePage(1); void loadCandidates(); }}>查询</Button>
        </div>
        <DataTable<FinanceRebateApplicationCandidate>
          rowKey="orderId"
          loading={candidateLoading}
          rowSelection={{
            selectedRowKeys: selectedCandidateIds,
            onChange: (keys) => setSelectedCandidateIds(keys as number[]),
          }}
          columns={[
            { title: "订单号", dataIndex: "orderNo", width: 170 },
            { title: "学员", dataIndex: "customerName", width: 140 },
            { title: "手机号", dataIndex: "phone", width: 120 },
            { title: "产品", dataIndex: "productName", width: 180 },
            { title: "渠道", dataIndex: "channelName", width: 140, render: textOrDash },
            { title: "渠道类型", dataIndex: "channelType", width: 120, render: textOrDash },
            { title: "订单金额", dataIndex: "orderAmount", width: 120, render: formatCurrency },
            { title: "底价", dataIndex: "channelBasePrice", width: 120, render: formatCurrency },
            { title: "默认返费", dataIndex: "defaultRebateAmount", width: 120, render: formatCurrency },
            { title: "提示", dataIndex: "validationMessage", width: 220, render: textOrDash },
            { title: "创建时间", dataIndex: "createdAt", width: 170, render: dateTimeOrDash },
          ]}
          dataSource={candidateList}
          pagination={{ current: candidatePage, pageSize: candidatePageSize, total: candidateTotal, showSizeChanger: true }}
          scroll={{ x: 1600 }}
          onChange={(pagination) => {
            setCandidatePage(pagination.current || 1);
            setCandidatePageSize(pagination.pageSize || 10);
          }}
        />
      </Modal>

      <Drawer open={editingVisible} title="返费明细" width={1200} onClose={() => setEditingVisible(false)}>
        <div className="mb-3 flex items-center justify-between">
          <Button onClick={openCandidate}>添加返费订单</Button>
          <Button onClick={submitCreate} type="primary">提交保存</Button>
        </div>
        <Form.List name="items">
          {(fields, { remove }) => (
            <div className="space-y-4">
              {fields.map((field, index) => (
                <div key={field.key} className="rounded-[8px] border border-slate-200 p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <div className="font-medium text-slate-800">明细 {index + 1}</div>
                    <Button danger onClick={() => remove(field.name)}>移除</Button>
                  </div>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    <Form.Item name={[field.name, "orderId"]} label="订单ID" rules={[{ required: true, message: "请选择订单" }]}>
                      <InputNumber className="w-full" min={1} />
                    </Form.Item>
                    <Form.Item name={[field.name, "channelId"]} label="渠道">
                      <Select allowClear searchMode="off" options={channelOptions.map((item) => ({ label: item.label, value: item.value }))} />
                    </Form.Item>
                    <Form.Item name={[field.name, "rebateAmount"]} label="返费金额" rules={[{ required: true, message: "请输入返费金额" }]}>
                      <InputNumber className="w-full" min={0} precision={2} />
                    </Form.Item>
                    <Form.Item name={[field.name, "amountModified"]} label="金额已修改" valuePropName="checked">
                      <Switch />
                    </Form.Item>
                    <Form.Item name={[field.name, "amountRemark"]} label="金额备注">
                      <Input />
                    </Form.Item>
                    <Form.Item name={[field.name, "invoiceFiles"]} label="发票" rules={[{ required: true, message: "每单都要上传发票" }]}>
                      <FileUploader bizType="finance/rebate-invoice" maxCount={10} />
                    </Form.Item>
                    {isSpecialChannelId(formItems?.[index]?.channelId) ? (
                      <Form.Item name={[field.name, "transferScreenshotFiles"]} label="转账截图" rules={[{ required: true, message: "特殊渠道必须上传转账截图" }]}>
                        <FileUploader bizType="finance/rebate-transfer" maxCount={10} />
                      </Form.Item>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Form.List>
      </Drawer>

      <Drawer open={Boolean(detail)} width={840} title="返费支出详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="来源单号" value={detail.sourceNo} />
              <Info label="返费金额" value={formatCurrency(detail.rebateAmount)} />
              <Info label="基数" value={formatCurrency(detail.baseAmount)} />
              <Info label="比例" value={detail.rebateRate === undefined ? "-" : `${(detail.rebateRate * 100).toFixed(2)}%`} />
              <Info label="审批状态" value={enumLabel({}, "REFUND_APPROVAL_STATUS", detail.approvalStatus)} />
              <Info label="付款状态" value={enumLabel({}, "REBATE_PAYMENT_STATUS", detail.paymentStatus)} />
              <Info label="负责人" value={detail.ownerName} />
              <Info label="财务处理人" value={detail.financeProcessorName} />
              <Info label="财务处理时间" value={dateTimeOrDash(detail.financeProcessedAt)} />
            </div>
            <Info label="返费原因" value={detail.rebateReason} />
            <Info label="财务备注" value={detail.financeRemark} />
            <DataTable<FinanceRebateApplicationItem>
              rowKey="id"
              pagination={false}
              scroll={{ x: 1320 }}
              columns={[
                { title: "订单号", dataIndex: "orderNo", width: 160 },
                { title: "学员", dataIndex: "studentNameSnapshot", width: 130, render: (_value, record) => <UserProfilePopover userId={record.studentId} name={record.studentNameSnapshot} /> },
                { title: "手机号", dataIndex: "phoneSnapshot", width: 120, render: textOrDash },
                { title: "产品", dataIndex: "productNameSnapshot", width: 180, render: textOrDash },
                { title: "渠道", dataIndex: "channelName", width: 140, render: textOrDash },
                { title: "默认返费", dataIndex: "defaultRebateAmount", width: 120, render: formatCurrency },
                { title: "返费金额", dataIndex: "rebateAmount", width: 120, render: formatCurrency },
                { title: "发票", dataIndex: "invoiceFiles", width: 180, render: (value) => <FileAssetList files={value} size="small" emptyText="暂无发票" /> },
                { title: "转账截图", dataIndex: "transferScreenshotFiles", width: 180, render: (value) => <FileAssetList files={value} size="small" emptyText="暂无转账截图" /> },
              ]}
              dataSource={detail.items || []}
            />
          </div>
        ) : null}
      </Drawer>

      <ApprovalDetailDrawer open={Boolean(approvalInstanceId)} instanceId={approvalInstanceId} onClose={() => setApprovalInstanceId(undefined)} />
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

export default RebateApplicationPage;
