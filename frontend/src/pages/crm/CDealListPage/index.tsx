import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, Tooltip, message, type TableColumnsType } from "antd";
import {
  confirmCDeal,
  fetchCFieldOptions,
  fetchCCrmMetaOptions,
  fetchCDeals,
  type FieldOptionGroups,
  type COrderItem,
  type OptionItem,
} from "@/api/crm";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import RefundApplicationModal from "@/pages/crm/components/RefundApplicationModal";
import RefundHistoryDrawer from "@/pages/crm/components/RefundHistoryDrawer";
import COrderStatusTag from "@/components/COrderStatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import {
  cOrderStatusOptions,
  ConfirmDealModal,
  dateTimeOrDash,
  enumLabel,
  textOrDash,
  userOptions,
} from "../cCrmShared";

/**
 * Render C-end deal order list. The list is the source of the deal module.
 */
function CDealListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<COrderItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [stats, setStats] = useState({
    total: 0,
    paidCount: 0,
    unpaidCount: 0,
    totalAmount: 0,
    paidAmount: 0,
  });
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [ownerId, setOwnerId] = useState<number>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detailOrder, setDetailOrder] = useState<COrderItem | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [refundOrder, setRefundOrder] = useState<COrderItem | null>(null);
  const [refundHistoryOrder, setRefundHistoryOrder] = useState<COrderItem | null>(null);
  const [selectedOrderIds, setSelectedOrderIds] = useState<number[]>([]);
  const [batchRefundOpen, setBatchRefundOpen] = useState(false);
  const [dealOpen, setDealOpen] = useState(false);
  const [dealSubmitting, setDealSubmitting] = useState(false);

  const activeRefundStatuses = ["PENDING_APPROVAL", "APPROVING", "PENDING_REFUND", "REFUNDING", "FINANCE_PENDING"];
  const remainingRefundAmount = (record: COrderItem) =>
    Math.max(0, Number(record.paidAmount || 0) - Number(record.refundedAmount || 0));
  const canApplyRefund = (record: COrderItem) =>
    record.status !== "PENDING_PAY" &&
    record.status !== "CANCELLED" &&
    record.status !== "CANCELED" &&
    Number(record.paidAmount || 0) > 0 &&
    remainingRefundAmount(record) > 0 &&
    !activeRefundStatuses.includes(record.refundStatus || "");

  const loadMeta = async () => {
    try {
      const [meta, options] = await Promise.all([fetchCCrmMetaOptions(), fetchCFieldOptions()]);
      setUsers(meta.customerUsers);
      setOwnerScopeType(meta.customerOwnerScopeType);
      setFieldOptions(options);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败",
      );
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCDeals({
        keyword: keyword || undefined,
        status,
        ownerId: ownerScopeType === "SELF" ? undefined : ownerId,
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
      setSelectedOrderIds((previous) =>
        previous.filter((id) => response.items.some((item) => item.id === id)),
      );
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载成交列表失败",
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

  const columns: TableColumnsType<COrderItem> = useMemo(
    () => [
      { title: "订单编号", dataIndex: "orderNo", fixed: "left", width: 240 },
      {
        title: "客户姓名",
        dataIndex: "customerName",
        width: 130,
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.studentId}
            name={record.customerName}
            phone={record.phone}
          />
        ),
      },
      { title: "手机号", dataIndex: "phone", width: 140, render: textOrDash },
      {
        title: "报名项目",
        dataIndex: "productName",
        width: 240,
        ellipsis: { showTitle: false },
        render: (value?: string) => (
          <Tooltip placement="topLeft" title={value || "-"}>
            <span>{value || "-"}</span>
          </Tooltip>
        ),
      },
      {
        title: "成交金额",
        dataIndex: "amount",
        width: 130,
        render: (value?: number) => (
          <span className="font-semibold text-emerald-600">
            {formatCurrency(value)}
          </span>
        ),
      },
      { title: "成交渠道", dataIndex: "channelName", width: 160, render: textOrDash },
      {
        title: "已收金额",
        dataIndex: "paidAmount",
        width: 130,
        render: formatCurrency,
      },
      {
        title: "订单状态",
        dataIndex: "status",
        width: 160,
        render: (value: string | undefined, record) => (
          <COrderStatusTag
            status={value}
            refundStatus={record.refundStatus}
            orderEffectStatus={record.orderEffectStatus}
            orderEffectReason={record.orderEffectReason}
            paidAmount={record.paidAmount}
            refundedAmount={record.refundedAmount}
          />
        ),
      },
      {
        title: "免费服务审批",
        dataIndex: "freeServiceApprovalStatus",
        width: 150,
        render: (value: string | undefined, record) => {
          if (record.paymentStatus !== "FREE_SERVICE" && record.status !== "FREE_SERVICE") return "-";
          const label = enumLabel({}, "REFUND_APPROVAL_STATUS", value);
          return record.freeServiceApprovalInstanceId ? (
            <Button
              type="link"
              size="small"
              className="px-0"
              onClick={() => setApprovalInstanceId(record.freeServiceApprovalInstanceId)}
            >
              {label}
            </Button>
          ) : (
            label
          );
        },
      },
      {
        title: "先服务后收费审批",
        dataIndex: "serviceFirstApprovalStatus",
        width: 170,
        render: (value: string | undefined, record) => {
          if (!record.serviceFirst) return "-";
          const label = enumLabel({}, "REFUND_APPROVAL_STATUS", value);
          return record.serviceFirstApprovalInstanceId ? (
            <Button
              type="link"
              size="small"
              className="px-0"
              onClick={() => setApprovalInstanceId(record.serviceFirstApprovalInstanceId)}
            >
              {label}
            </Button>
          ) : (
            label
          );
        },
      },
      {
        title: "流水确认审批",
        dataIndex: "fundLedgerApprovalStatus",
        width: 160,
        render: (value: string | undefined, record) => {
          if (!record.fundLedgerId) return "-";
          const label = enumLabel({}, "REFUND_APPROVAL_STATUS", value);
          return record.fundLedgerApprovalInstanceId ? (
            <Button
              type="link"
              size="small"
              className="px-0"
              onClick={() => setApprovalInstanceId(record.fundLedgerApprovalInstanceId)}
            >
              {label}
            </Button>
          ) : (
            label
          );
        },
      },
      {
        title: "支付时间",
        dataIndex: "paidAt",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "合同编号",
        dataIndex: "contractNo",
        width: 260,
        render: textOrDash,
      },
      {
        title: "合同状态",
        dataIndex: "contractStatus",
        width: 120,
        render: (value?: string) => enumLabel({}, "C_CONTRACT_STATUS", value),
      },
      {
        title: "签署状态",
        dataIndex: "signStatus",
        width: 120,
        render: (value?: string) => enumLabel({}, "C_SIGN_STATUS", value),
      },
      {
        title: "负责人",
        dataIndex: "ownerName",
        width: 150,
        render: (_, record) => (
          <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
        ),
      },
      {
        title: "创建时间",
        dataIndex: "createdAt",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "操作",
        key: "actions",
        width: 190,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setDetailOrder(record)}
            >
              查看
            </Button>
            {record.status === "PENDING_PAY" ? (
              <PermissionControl permission="crm:c-deal:pay">
                <Button
                  size="small"
                  type="primary"
                  onClick={() => setPaymentOrder(record)}
                >
                  去支付
                </Button>
              </PermissionControl>
            ) : null}
            {canApplyRefund(record) ? (
              <PermissionControl permission="crm:c-deal:refund-apply">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => setRefundOrder(record)}
                  >
                  申请退款
                </Button>
              </PermissionControl>
            ) : null}
            {Number(record.refundedAmount || 0) > 0 || ["REFUNDED", "PARTIAL_REFUNDED", "REFUNDING", "FINANCE_PENDING", "PENDING_REFUND"].includes(record.refundStatus || "") ? (
              <PermissionControl permission="crm:c-deal:refund-history">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => setRefundHistoryOrder(record)}
                >
                  退款记录
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [],
  );

  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const resetSearch = () => {
    setKeyword("");
    setStatus(undefined);
    setOwnerId(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const selectedOrders = items.filter((item) => selectedOrderIds.includes(item.id));

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="成交列表"
        actions={
          <div className="flex flex-wrap gap-2">
            <PermissionControl permission="crm:c-deal:create">
              <Button type="primary" onClick={() => setDealOpen(true)}>
                添加成交
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-deal:refund-apply-batch">
              <Button
                disabled={selectedOrderIds.length === 0}
                onClick={() => setBatchRefundOpen(true)}
              >
                批量退款
              </Button>
            </PermissionControl>
            <PermissionControl permission="crm:c-deal:export">
              <Button icon={<i className="bi bi-download" />}>导出</Button>
            </PermissionControl>
          </div>
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="成交订单" />
        <MetricCard
          value={formatCurrency(stats.totalAmount)}
          label="成交金额"
          accent="text-emerald-600"
        />
        <MetricCard
          value={formatCurrency(stats.paidAmount)}
          label="已收金额"
          accent="text-blue-600"
        />
        <MetricCard
          value={`${stats.unpaidCount}`}
          label="待支付"
          accent="text-amber-600"
        />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="订单号 / 姓名 / 手机号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">订单状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部状态"
              value={status}
              onChange={setStatus}
              options={cOrderStatusOptions()}
            />
          </div>
          {ownerScopeType !== "SELF" ? (
            <div>
              <label className="prototype-filter-label">负责人</label>
              <Select
                allowClear
                placeholder="全部负责人"
                value={ownerId}
                onChange={setOwnerId}
                options={userOptions(users)}
              />
            </div>
          ) : null}
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<COrderItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          rowSelection={{
            selectedRowKeys: selectedOrderIds,
            onChange: (keys) => setSelectedOrderIds(keys.map((key) => Number(key))),
            getCheckboxProps: (record) => ({
              disabled: !canApplyRefund(record),
            }),
          }}
          scroll={{ x: 2350 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <COrderDetailDrawer
        open={Boolean(detailOrder)}
        order={detailOrder}
        onClose={() => setDetailOrder(null)}
        onPay={(order) => setPaymentOrder(order)}
      />
      <ChinaumsPaymentModal
        open={Boolean(paymentOrder)}
        order={paymentOrder}
        onClose={() => setPaymentOrder(null)}
        onPaid={async () => {
          await loadData();
          setPaymentOrder(null);
          setDetailOrder(null);
          messageApi.success("订单支付成功");
        }}
      />
      <RefundApplicationModal
        open={Boolean(refundOrder)}
        order={refundOrder}
        onClose={() => setRefundOrder(null)}
        onSubmitted={loadData}
      />
      <RefundApplicationModal
        open={batchRefundOpen}
        order={null}
        orders={selectedOrders}
        onClose={() => setBatchRefundOpen(false)}
        onSubmitted={async () => {
          await loadData();
          setSelectedOrderIds([]);
          setBatchRefundOpen(false);
        }}
      />
      <RefundHistoryDrawer
        open={Boolean(refundHistoryOrder)}
        order={refundHistoryOrder}
        onClose={() => setRefundHistoryOrder(null)}
      />
      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
      <ConfirmDealModal
        open={dealOpen}
        loading={dealSubmitting}
        sourceType="manual"
        fieldOptions={fieldOptions}
        onCancel={() => setDealOpen(false)}
        onSubmit={async (payload) => {
          setDealSubmitting(true);
          try {
            const result = await confirmCDeal(payload);
            messageApi.success(result.requiresApproval ? "成交已添加，合同待审批" : "成交已添加，电子合同已生成");
            setDealOpen(false);
            await loadData();
          } catch (error) {
            messageApi.error(error instanceof Error ? error.message : "添加成交失败");
          } finally {
            setDealSubmitting(false);
          }
        }}
      />
    </div>
  );
}

export default CDealListPage;
