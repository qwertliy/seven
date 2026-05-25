import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Form, Input, InputNumber, Modal, Tooltip, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { dateTimeOrDash, enumLabel, textOrDash } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import {
  createSystemOrderChannel,
  deleteSystemOrderChannel,
  fetchSystemOrderChannelDetail,
  fetchSystemOrderChannelRequests,
  fetchSystemOrderChannelOrders,
  fetchSystemOrderChannels,
  resubmitSystemOrderChannelPriceRequest,
  saveSystemOrderChannelPrices,
  updateSystemOrderChannel,
  type SystemOrderChannel,
  type SystemOrderChannelChangeRequest,
  type SystemOrderChannelOrder,
  type SystemOrderChannelProductPrice,
} from "@/api/system";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";

type ChannelFormValues = {
  channelName: string;
  channelType: string;
  status: string;
  remark?: string;
  productPrices: Array<{ productId: number; basePrice: number }>;
};

type PriceFormValues = {
  productPrices: Array<{ productId: number; basePrice: number }>;
};

type ProductPriceOption = {
  label: string;
  value: number;
  salePrice?: number;
  isAgreementPrice?: boolean;
};

const CHANNEL_TYPE_OPTIONS = [
  { label: "私企", value: "PRIVATE_ENTERPRISE" },
  { label: "国企", value: "STATE_OWNED_ENTERPRISE" },
  { label: "社会组织", value: "SOCIAL_ORGANIZATION" },
  { label: "个人", value: "INDIVIDUAL" },
  { label: "B端合同", value: "B_CONTRACT" },
];

function statusVariant(value?: string) {
  if (value === "APPROVED") return "success";
  if (value === "APPROVAL_REJECTED") return "danger";
  return "warning";
}

function SystemOrderChannelPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<SystemOrderChannel[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [channelType, setChannelType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [editing, setEditing] = useState<SystemOrderChannel | null>(null);
  const [priceChannel, setPriceChannel] = useState<SystemOrderChannel | null>(null);
  const [priceListChannel, setPriceListChannel] = useState<SystemOrderChannel | null>(null);
  const [orderChannel, setOrderChannel] = useState<SystemOrderChannel | null>(null);
  const [historyChannel, setHistoryChannel] = useState<SystemOrderChannel | null>(null);
  const [resubmitRequest, setResubmitRequest] = useState<SystemOrderChannelChangeRequest | null>(null);
  const [requests, setRequests] = useState<SystemOrderChannelChangeRequest[]>([]);
  const [requestLoading, setRequestLoading] = useState(false);
  const [channelOrders, setChannelOrders] = useState<SystemOrderChannelOrder[]>([]);
  const [orderLoading, setOrderLoading] = useState(false);
  const [orderKeyword, setOrderKeyword] = useState("");
  const [orderPage, setOrderPage] = useState(1);
  const [orderPageSize, setOrderPageSize] = useState(10);
  const [orderTotal, setOrderTotal] = useState(0);
  const [form] = Form.useForm<ChannelFormValues>();
  const [priceForm] = Form.useForm<PriceFormValues>();
  const [products, setProducts] = useState<CourseProductOption[]>([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [priceDrawerOpen, setPriceDrawerOpen] = useState(false);
  const [priceListDrawerOpen, setPriceListDrawerOpen] = useState(false);
  const [orderDrawerOpen, setOrderDrawerOpen] = useState(false);
  const [historyDrawerOpen, setHistoryDrawerOpen] = useState(false);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();

  const productOptions = useMemo(
    () =>
      products.map((item) => ({
        label: `${item.productName} (${item.productCode})`,
        value: item.id,
        salePrice: item.salePrice,
        isAgreementPrice: item.isAgreementPrice,
      })),
    [products],
  );

  const existingProductIds = useMemo(
    () => new Set((priceChannel?.productPrices || []).map((item) => item.productId)),
    [priceChannel],
  );

  const availableProductOptions = useMemo(
    () => productOptions.filter((item) => !existingProductIds.has(item.value)),
    [existingProductIds, productOptions],
  );

  const loadProducts = async () => {
    try {
      const options = await fetchCourseProductOptions({ status: "ON_SHELF", page: 1, pageSize: 100 });
      setProducts(options.items);
    } catch {
      setProducts([]);
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchSystemOrderChannels({
        keyword: keyword || undefined,
        channelType,
        status,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载渠道列表失败");
    } finally {
      setLoading(false);
    }
  };

  const loadRequests = async (channel: SystemOrderChannel) => {
    setRequestLoading(true);
    try {
      setRequests(await fetchSystemOrderChannelRequests(channel.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载审核记录失败");
    } finally {
      setRequestLoading(false);
    }
  };

  const loadChannelOrders = async (
    channel: SystemOrderChannel,
    nextPage = orderPage,
    nextPageSize = orderPageSize,
    nextKeyword = orderKeyword,
  ) => {
    setOrderLoading(true);
    try {
      const response = await fetchSystemOrderChannelOrders(channel.id, {
        keyword: nextKeyword || undefined,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setChannelOrders(response.items);
      setOrderTotal(response.total);
      setOrderPage(response.page);
      setOrderPageSize(response.pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载渠道订单失败");
    } finally {
      setOrderLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    void loadProducts();
  }, [page, pageSize, queryKey]);

  const submitSearch = () => {
    if (page === 1) {
      setQueryKey((value) => value + 1);
      return;
    }
    setPage(1);
  };

  const resetSearch = () => {
    setKeyword("");
    setChannelType(undefined);
    setStatus(undefined);
    if (page === 1) {
      setQueryKey((value) => value + 1);
      return;
    }
    setPage(1);
  };

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      channelType: "PRIVATE_ENTERPRISE",
      status: "ACTIVE",
      productPrices: [],
    });
    setDrawerOpen(true);
  };

  const openEdit = async (record: SystemOrderChannel) => {
    setEditing(record);
    const detailData = await fetchSystemOrderChannelDetail(record.id);
    form.setFieldsValue({
      channelName: detailData.channelName,
      channelType: detailData.channelType,
      status: detailData.status,
      remark: detailData.remark,
      productPrices: detailData.productPrices.map((item) => ({
        productId: item.productId,
        basePrice: Number(item.basePrice || 0),
      })),
    });
    setDrawerOpen(true);
  };

  const openAddPrice = async (record: SystemOrderChannel) => {
    const detailData = await fetchSystemOrderChannelDetail(record.id);
    setPriceChannel(detailData);
    setResubmitRequest(null);
    priceForm.resetFields();
    priceForm.setFieldsValue({ productPrices: [] });
    setPriceDrawerOpen(true);
  };

  const openPriceList = async (record: SystemOrderChannel) => {
    const detailData = await fetchSystemOrderChannelDetail(record.id);
    setPriceListChannel(detailData);
    await loadRequests(detailData);
    setPriceListDrawerOpen(true);
  };

  const openOrders = async (record: SystemOrderChannel) => {
    setOrderChannel(record);
    setOrderKeyword("");
    setOrderPage(1);
    setOrderPageSize(10);
    setOrderDrawerOpen(true);
    await loadChannelOrders(record, 1, 10, "");
  };

  const openHistory = async (record: SystemOrderChannel) => {
    setHistoryChannel(record);
    setHistoryDrawerOpen(true);
    await loadRequests(record);
  };

  const openResubmit = async (record: SystemOrderChannelChangeRequest) => {
    if (!historyChannel) return;
    const detailData = await fetchSystemOrderChannelDetail(historyChannel.id);
    setPriceChannel(detailData);
    setResubmitRequest(record);
    priceForm.resetFields();
    priceForm.setFieldsValue({
      productPrices: (record.productPrices || []).map((item) => ({
        productId: item.productId,
        basePrice: Number(item.basePrice || 0),
      })),
    });
    setPriceDrawerOpen(true);
  };

  const validateProductPrices = (productPrices: Array<{ productId: number; basePrice: number }>) => {
    const productIds = productPrices.map((item) => item.productId).filter(Boolean);
    if (new Set(productIds).size !== productIds.length) {
      messageApi.error("同一产品底价不能重复添加");
      return false;
    }
    return true;
  };

  const save = async () => {
    const values = await form.validateFields();
    try {
      const productPrices = values.productPrices || [];
      if (!editing && !validateProductPrices(productPrices)) {
        return;
      }
      const payload = {
        channelName: values.channelName,
        channelType: values.channelType,
        status: values.status,
        remark: values.remark,
        productPrices,
      };
      if (editing) {
        await updateSystemOrderChannel(editing.id, payload);
        messageApi.success("渠道已保存");
      } else {
        await createSystemOrderChannel(payload);
        messageApi.success("渠道审核已提交");
      }
      setDrawerOpen(false);
      setEditing(null);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存渠道失败");
    }
  };

  const submitPrice = async () => {
    if (!priceChannel) return;
    const values = await priceForm.validateFields();
    try {
      const productPrices = values.productPrices || [];
      if (!validateProductPrices(productPrices)) {
        return;
      }
      if (resubmitRequest) {
        await resubmitSystemOrderChannelPriceRequest(priceChannel.id, resubmitRequest.id, productPrices);
        messageApi.success("底价审核已重新提交");
      } else {
        await saveSystemOrderChannelPrices(priceChannel.id, productPrices);
        messageApi.success("底价审核已提交");
      }
      setPriceDrawerOpen(false);
      setPriceChannel(null);
      setResubmitRequest(null);
      if (historyChannel) {
        await loadRequests(historyChannel);
      }
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交底价审核失败");
    }
  };

  const remove = (record: SystemOrderChannel) => {
    Modal.confirm({
      title: "删除渠道",
      content: `确认删除渠道【${record.channelName}】？`,
      okButtonProps: { danger: true },
      async onOk() {
        await deleteSystemOrderChannel(record.id);
        messageApi.success("渠道已删除");
        await loadData();
      },
    });
  };

  const columns: TableColumnsType<SystemOrderChannel> = useMemo(
    () => [
      { title: "渠道编码", dataIndex: "channelCode", fixed: "left", width: 150 },
      { title: "渠道名称", dataIndex: "channelName", width: 190 },
      { title: "渠道类型", dataIndex: "channelTypeLabel", width: 130, render: textOrDash },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 120,
        render: (value?: string, record?: SystemOrderChannel) => {
          const label = record?.approvalStatusLabel || value || "-";
          const tag = <StatusTag variant={statusVariant(value)} label={label} />;
          const instanceId = record?.approvalInstanceId || record?.latestRequest?.approvalInstanceId;
          if (!instanceId) return tag;
          return (
            <button type="button" className="cursor-pointer border-0 bg-transparent p-0" onClick={() => setApprovalInstanceId(instanceId)} title="查看审批进程">
              {tag}
            </button>
          );
        },
      },
      { title: "状态", dataIndex: "statusLabel", width: 100, render: textOrDash },
      {
        title: "底价数",
        dataIndex: "productPrices",
        width: 100,
        render: (value?: SystemOrderChannel["productPrices"], record?: SystemOrderChannel) => (
          <Button type="link" size="small" className="px-0" onClick={() => record && void openPriceList(record)}>
            {value?.length || 0}
          </Button>
        ),
      },
      { title: "备注", dataIndex: "remark", width: 220, render: textOrDash },
      {
        title: "创建人",
        dataIndex: "creatorName",
        width: 150,
        render: (_, record) => <UserProfilePopover userId={record.createdBy} name={record.creatorName} />,
      },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 250,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            {record.approvalStatus === "APPROVED" && record.sourceType !== "B_CONTRACT" && record.channelType !== "SPECIAL" ? (
              <PermissionControl permission="system:order-channel:price">
                <Button size="small" color="default" variant="filled" onClick={() => void openAddPrice(record)}>
                  添加底价
                </Button>
              </PermissionControl>
            ) : null}
            {record.approvalStatus !== "APPROVED" && record.sourceType !== "B_CONTRACT" ? (
              <PermissionControl permission="system:order-channel:update">
                <Button size="small" color="default" variant="filled" onClick={() => void openEdit(record)}>
                  编辑
                </Button>
              </PermissionControl>
            ) : null}
            <PermissionControl permission="system:order-channel:request-history">
              <Button size="small" color="default" variant="filled" onClick={() => void openHistory(record)}>
                审核记录
              </Button>
            </PermissionControl>
            <PermissionControl permission="system:order-channel:orders">
              <Button size="small" color="default" variant="filled" onClick={() => void openOrders(record)}>
                订单
              </Button>
            </PermissionControl>
            {!record.isSystem && record.approvalStatus !== "APPROVED" && record.sourceType !== "B_CONTRACT" ? (
              <PermissionControl permission="system:order-channel:disable">
                <Button size="small" color="danger" variant="filled" onClick={() => remove(record)}>
                  删除
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [],
  );

  const productPriceColumns: TableColumnsType<SystemOrderChannelProductPrice> = [
    { title: "产品", dataIndex: "productNameSnapshot", width: 220, render: textOrDash },
    { title: "底价", dataIndex: "basePrice", width: 120 },
    { title: "原价", dataIndex: "originalPrice", width: 120, render: formatMoney },
    { title: "反费金额", dataIndex: "rebateAmount", width: 120, render: formatMoney },
    {
      title: "创建人",
      dataIndex: "creatorName",
      width: 140,
      render: (_, record) => <UserProfilePopover userId={record.createdBy} name={record.creatorName} compact />,
    },
  ];

  const priceColumns: TableColumnsType<SystemOrderChannelProductPrice> = [
    { title: "产品", dataIndex: "productNameSnapshot", fixed: "left", width: 260, render: textOrDash },
    { title: "底价", dataIndex: "basePrice", width: 130 },
    { title: "原价", dataIndex: "originalPrice", width: 130, render: formatMoney },
    { title: "反费金额", dataIndex: "rebateAmount", width: 130, render: formatMoney },
    { title: "来源", dataIndex: "sourceType", width: 130, render: (value?: string) => (value === "B_CONTRACT" ? "B端合同" : value === "LEGACY_DITCH" ? "老系统渠道" : "手动配置") },
    { title: "状态", dataIndex: "status", width: 110, render: (value?: string) => (value === "ACTIVE" ? "启用" : textOrDash(value)) },
    {
      title: "创建人",
      dataIndex: "creatorName",
      width: 150,
      render: (_, record) => <UserProfilePopover userId={record.createdBy} name={record.creatorName} />,
    },
    { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
  ];

  const orderColumns: TableColumnsType<SystemOrderChannelOrder> = [
    { title: "订单编号", dataIndex: "orderNo", fixed: "left", width: 210, render: textOrDash },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 160,
      render: (_, record) => <StudentProfilePopover studentId={record.studentId} name={record.customerName} phone={record.phone} />,
    },
    { title: "手机号", dataIndex: "phone", width: 140, render: textOrDash },
    {
      title: "产品",
      dataIndex: "productName",
      width: 240,
      ellipsis: { showTitle: false },
      render: (value?: string, record?: SystemOrderChannelOrder) => (
        <Tooltip title={record?.productName || value || "-"}>
          <span>{value || "-"}</span>
        </Tooltip>
      ),
    },
    { title: "成交金额", dataIndex: "amount", width: 120, render: formatMoney },
    { title: "已收金额", dataIndex: "paidAmount", width: 120, render: formatMoney },
    { title: "订单状态", dataIndex: "status", width: 110, render: (value?: string) => enumLabel({}, "C_ORDER_STATUS", value) },
    { title: "支付状态", dataIndex: "paymentStatus", width: 110, render: (value?: string) => enumLabel({}, "C_PAYMENT_STATUS", value) },
    {
      title: "返费支出",
      dataIndex: "rebatePaymentStatus",
      width: 130,
      render: (value?: string, record?: SystemOrderChannelOrder) => (
        <StatusTag
          variant={record?.rebatePaid ? "success" : value === "PAY_FAILED" ? "danger" : value ? "warning" : "info"}
          label={value ? enumLabel({}, "REBATE_PAYMENT_STATUS", value) : "未支出"}
        />
      ),
    },
    { title: "反费金额", dataIndex: "rebateAmount", width: 120, render: formatMoney },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} />,
    },
    { title: "成交时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
  ];

  const requestColumns: TableColumnsType<SystemOrderChannelChangeRequest> = [
    { title: "申请单号", dataIndex: "requestNo", fixed: "left", width: 170 },
    { title: "类型", dataIndex: "requestTypeLabel", width: 110, render: textOrDash },
    {
      title: "审批状态",
      dataIndex: "approvalStatus",
      width: 120,
      render: (value?: string, record?: SystemOrderChannelChangeRequest) => {
        const tag = <StatusTag variant={statusVariant(value)} label={record?.approvalStatusLabel || value || "-"} />;
        if (!record?.approvalInstanceId) return tag;
        return (
          <button type="button" className="cursor-pointer border-0 bg-transparent p-0" onClick={() => setApprovalInstanceId(record.approvalInstanceId)} title="查看审批进程">
            {tag}
          </button>
        );
      },
    },
    { title: "产品数", dataIndex: "productPrices", width: 90, render: (value?: SystemOrderChannelChangeRequest["productPrices"]) => value?.length || 0 },
    {
      title: "申请人",
      dataIndex: "applicantName",
      width: 140,
      render: (_, record) => <UserProfilePopover userId={record.applicantId} name={record.applicantName} compact />,
    },
    { title: "提交时间", dataIndex: "createdAt", width: 170, render: dateTimeOrDash },
    { title: "落地时间", dataIndex: "appliedAt", width: 170, render: dateTimeOrDash },
    { title: "备注", dataIndex: "remark", width: 220, render: textOrDash },
    {
      title: "操作",
      key: "actions",
      fixed: "right",
      width: 120,
      render: (_, record) => (
        <div className="prototype-table-actions">
          {record.approvalStatus === "APPROVAL_REJECTED" && (record.requestType === "ADD_PRICES" || record.requestType === "UPDATE_PRICES") ? (
            <PermissionControl permission="system:order-channel:price">
              <Button size="small" color="default" variant="filled" onClick={() => void openResubmit(record)}>
                编辑重提
              </Button>
            </PermissionControl>
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="渠道管理"
        actions={
          <PermissionControl permission="system:order-channel:create">
            <Button type="primary" onClick={openCreate}>
              新增渠道
            </Button>
          </PermissionControl>
        }
      />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(submitSearch)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="渠道编码 / 渠道名称" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">渠道类型</label>
            <Select allowClear searchMode="off" value={channelType} onChange={setChannelType} options={CHANNEL_TYPE_OPTIONS} />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select allowClear searchMode="off" value={status} onChange={setStatus} options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={submitSearch}>
            查询
          </Button>
          <Button onClick={resetSearch}>
            重置
          </Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<SystemOrderChannel>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (value) => `共 ${value} 条`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
          scroll={{ x: 1400 }}
        />
      </div>

      <Drawer
        title={editing ? "编辑待审渠道" : "提交渠道审核"}
        open={drawerOpen}
        width={860}
        onClose={() => setDrawerOpen(false)}
        destroyOnClose
      >
        <Form form={form} layout="vertical" onFinish={save} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="channelName" label="渠道名称" rules={[{ required: true, message: "请输入渠道名称" }]}>
              <Input placeholder="请输入渠道名称" disabled={Boolean(editing?.locked)} />
            </Form.Item>
            <Form.Item name="channelType" label="渠道类型" rules={[{ required: true, message: "请选择渠道类型" }]}>
              <Select searchMode="off" options={CHANNEL_TYPE_OPTIONS} disabled={Boolean(editing?.locked)} />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注">
            <Input.TextArea rows={3} disabled={Boolean(editing?.locked)} />
          </Form.Item>
          {!editing ? <PriceListForm products={productOptions} /> : null}
          <div className="flex justify-end gap-3">
            <Button onClick={() => setDrawerOpen(false)}>取消</Button>
            <Button type="primary" htmlType="submit">
              提交渠道审核
            </Button>
          </div>
        </Form>
      </Drawer>

      <Drawer
        title={resubmitRequest ? "编辑后重新提交底价审核" : "添加产品底价"}
        open={priceDrawerOpen}
        width={860}
        onClose={() => {
          setPriceDrawerOpen(false);
          setResubmitRequest(null);
        }}
        destroyOnClose
      >
        <div className="mb-4 rounded-[8px] border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
          {priceChannel ? `渠道：${priceChannel.channelName}（${priceChannel.channelCode}）` : "请选择渠道"}
        </div>
        <Form form={priceForm} layout="vertical" onFinish={submitPrice}>
          {resubmitRequest || availableProductOptions.length > 0 ? (
            <>
              <PriceListForm products={resubmitRequest ? productOptions : availableProductOptions} />
              <div className="mt-4 flex justify-end gap-3">
                <Button onClick={() => setPriceDrawerOpen(false)}>取消</Button>
                <Button type="primary" htmlType="submit">
                  {resubmitRequest ? "重新提交审核" : "提交底价审核"}
                </Button>
              </div>
            </>
          ) : (
            <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-5 text-sm text-slate-600">
              当前渠道已配置全部可选产品底价，暂无可添加产品。
            </div>
          )}
        </Form>
      </Drawer>

      <Drawer
        title={priceListChannel ? `产品底价 - ${priceListChannel.channelName}` : "产品底价"}
        open={priceListDrawerOpen}
        width={1080}
        onClose={() => setPriceListDrawerOpen(false)}
      >
        <div className="mb-4 text-sm font-medium text-slate-700">底价明细</div>
        <DataTable<SystemOrderChannelProductPrice>
          rowKey={(record) => record.id || `${record.productId}`}
          columns={priceColumns}
          dataSource={priceListChannel?.productPrices || []}
          pagination={false}
          scroll={{ x: 1270 }}
        />
        <div className="mb-3 mt-6 text-sm font-medium text-slate-700">底价审核记录</div>
        <DataTable<SystemOrderChannelChangeRequest>
          rowKey="id"
          columns={requestColumns}
          dataSource={requests.filter((item) => item.requestType === "ADD_PRICES" || item.requestType === "UPDATE_PRICES")}
          loading={requestLoading}
          pagination={false}
          scroll={{ x: 1300 }}
          expandable={{
            expandedRowRender: (record) => (
              <DataTable
                rowKey="productId"
                pagination={false}
                size="small"
                columns={[...productPriceColumns]}
                dataSource={record.productPrices || []}
              />
            ),
          }}
        />
      </Drawer>

      <Drawer
        title={orderChannel ? `渠道订单 - ${orderChannel.channelName}` : "渠道订单"}
        open={orderDrawerOpen}
        width={1280}
        onClose={() => setOrderDrawerOpen(false)}
      >
        <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-end">
          <div className="w-full md:w-80">
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="订单号 / 学员姓名 / 手机号 / 产品"
              value={orderKeyword}
              onChange={(event) => setOrderKeyword(event.target.value)}
              onPressEnter={() => orderChannel && void loadChannelOrders(orderChannel, 1, orderPageSize, orderKeyword)}
            />
          </div>
          <Button type="primary" onClick={() => orderChannel && void loadChannelOrders(orderChannel, 1, orderPageSize, orderKeyword)}>
            查询
          </Button>
          <Button
            onClick={() => {
              setOrderKeyword("");
              if (orderChannel) {
                void loadChannelOrders(orderChannel, 1, orderPageSize, "");
              }
            }}
          >
            重置
          </Button>
        </div>
        <DataTable<SystemOrderChannelOrder>
          rowKey="id"
          columns={orderColumns}
          dataSource={channelOrders}
          loading={orderLoading}
          pagination={{
            current: orderPage,
            pageSize: orderPageSize,
            total: orderTotal,
            showSizeChanger: true,
            showTotal: (value) => `共 ${value} 条`,
            onChange: (nextPage, nextPageSize) => {
              if (orderChannel) {
                void loadChannelOrders(orderChannel, nextPage, nextPageSize, orderKeyword);
              }
            },
          }}
          scroll={{ x: 1720 }}
        />
      </Drawer>

      <Drawer
        title={historyChannel ? `审核记录 - ${historyChannel.channelName}` : "审核记录"}
        open={historyDrawerOpen}
        width={1000}
        onClose={() => setHistoryDrawerOpen(false)}
      >
        <DataTable<SystemOrderChannelChangeRequest>
          rowKey="id"
          columns={requestColumns}
          dataSource={requests}
          loading={requestLoading}
          pagination={false}
          scroll={{ x: 1300 }}
          expandable={{
            expandedRowRender: (record) => (
              <DataTable
                rowKey="productId"
                pagination={false}
                size="small"
                columns={[
                  ...productPriceColumns,
                ]}
                dataSource={record.productPrices || []}
              />
            ),
          }}
        />
      </Drawer>

      <ApprovalDetailDrawer open={Boolean(approvalInstanceId)} instanceId={approvalInstanceId} onClose={() => setApprovalInstanceId(undefined)} />
    </div>
  );
}

function formatMoney(value?: number | null) {
  const amount = Number(value);
  if (value === undefined || value === null || Number.isNaN(amount)) {
    return "-";
  }

  return new Intl.NumberFormat("zh-CN", {
    style: "currency",
    currency: "CNY",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

function PriceListForm({ products }: { products: ProductPriceOption[] }) {
  const form = Form.useFormInstance();
  const watchedProductPrices = Form.useWatch("productPrices", form);
  const productMap = useMemo(
    () =>
      products.reduce<Record<number, ProductPriceOption>>((acc, item) => {
        acc[item.value] = item;
        return acc;
      }, {}),
    [products],
  );

  return (
    <Form.List name="productPrices">
      {(fields, { add, remove }) => (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <div className="font-medium text-slate-700">产品底价</div>
            <Button onClick={() => add({ basePrice: 0 })}>添加产品</Button>
          </div>
          {fields.map((field) => {
            const productPrices = watchedProductPrices || form.getFieldValue("productPrices") || [];
            const currentProductId = productPrices[field.name]?.productId;
            const currentBasePrice = productPrices[field.name]?.basePrice;
            const currentProduct = currentProductId ? productMap[currentProductId] : undefined;
            const hasFixedSalePrice = currentProduct && !currentProduct.isAgreementPrice && currentProduct.salePrice !== undefined && currentProduct.salePrice !== null;
            const rebateAmount = hasFixedSalePrice ? Math.max(0, Number(currentProduct.salePrice) - Number(currentBasePrice || 0)) : undefined;

            return (
              <div key={field.key} className="rounded-[8px] border border-slate-200 p-3">
                <div className="grid grid-cols-1 gap-3 md:grid-cols-[minmax(0,1fr)_180px_84px] md:items-start">
                  <Form.Item {...field} name={[field.name, "productId"]} label="产品" rules={[{ required: true, message: "请选择产品" }]}>
                    <Select
                      placeholder="请选择产品"
                      onChange={() => {
                        form.validateFields([["productPrices", field.name, "basePrice"]]).catch(() => undefined);
                      }}
                      options={products.map((item) => {
                        const selectedByOther = productPrices.some((price: { productId?: number }, index: number) => index !== field.name && price?.productId === item.value);
                        return { ...item, disabled: selectedByOther && currentProductId !== item.value };
                      })}
                    />
                  </Form.Item>
                  <Form.Item
                    {...field}
                    name={[field.name, "basePrice"]}
                    label="底价"
                    rules={[
                      { required: true, message: "请输入底价" },
                      {
                        validator: (_, value?: number) => {
                          const productId = form.getFieldValue(["productPrices", field.name, "productId"]);
                          const product = productId ? productMap[productId] : undefined;
                          if (!product || product.isAgreementPrice || product.salePrice === undefined || product.salePrice === null || value === undefined || value === null) {
                            return Promise.resolve();
                          }
                          if (Number(value) > Number(product.salePrice)) {
                            return Promise.reject(new Error("底价不能高于产品价格"));
                          }
                          return Promise.resolve();
                        },
                      },
                    ]}
                  >
                    <InputNumber className="w-full" min={0} step={0.01} precision={2} placeholder="请输入底价" />
                  </Form.Item>
                  <div className="flex items-start md:pt-[30px]">
                    <Button danger onClick={() => remove(field.name)}>
                      移除
                    </Button>
                  </div>
                </div>
                <div className="mt-1 flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-500">
                  <span>原价：{currentProduct?.isAgreementPrice ? "协议价" : formatMoney(currentProduct?.salePrice)}</span>
                  <span>反费金额：{hasFixedSalePrice ? formatMoney(rebateAmount) : "-"}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Form.List>
  );
}

export default SystemOrderChannelPage;
