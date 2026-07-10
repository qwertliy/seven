import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Drawer,
  Form,
  Input,
  InputNumber,
  Radio,
  message,
  type TableColumnsType,
} from "antd";
import DataTable from "@/components/DataTable";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash } from "@/pages/crm/cCrmShared";
import { type COrderItem } from "@/api/crm";
import {
  fetchFinanceInvoiceChannelLedgerCandidates,
  fetchFinanceInvoiceContractLedgerCandidates,
  fetchFinanceInvoiceOrderCandidates,
  submitFinanceInvoiceChannelApprovalRequest,
  submitFinanceInvoiceContractApprovalRequest,
  submitFinanceInvoiceOrderApprovalRequest,
  type FinanceInvoiceContractLedgerCandidate,
  type FinanceInvoiceOrderCandidate,
} from "@/api/finance";

type InvoiceApprovalSubmitDrawerProps = {
  open: boolean;
  sourceMode: "orders" | "contract" | "channel";
  orders?: COrderItem[];
  contractId?: number;
  contractNo?: string;
  channelId?: number;
  channelNo?: string;
  initialFundLedgerIds?: number[];
  onClose: () => void;
  onSubmitted?: () => void | Promise<void>;
};

type InvoiceApprovalFormValues = {
  batchInvoiceMode?: "INDEPENDENT" | "UNIFIED";
  advanceInvoice?: boolean;
  invoiceSubjectName?: string;
  invoiceTitle?: string;
  titleType?: string;
  taxNo?: string;
  personIdNo?: string;
  invoiceType?: string;
  buyerMobile?: string;
  advanceReason?: string;
  remark?: string;
};

type InvoiceInfoValues = {
  invoiceTitle?: string;
  titleType?: string;
  taxNo?: string;
  personIdNo?: string;
  invoiceType?: string;
  buyerMobile?: string;
  remark?: string;
};

const invoiceTypeOptions = [
  { label: "普票", value: "NORMAL" },
  { label: "专票", value: "SPECIAL" },
];

const titleTypeOptions = [
  { label: "个人", value: "PERSONAL" },
  { label: "企业", value: "ENTERPRISE" },
];

const batchModeOptions = [
  { label: "统一开票", value: "UNIFIED" },
  { label: "独立开票", value: "INDEPENDENT" },
];

const advanceInvoiceOptions = [
  { label: "否", value: false },
  { label: "是", value: true },
];

const TAX_NO_PATTERN = /^[0-9A-Z]{15}$|^[0-9A-Z]{18}$|^[0-9A-Z]{20}$/;
const TAX_NO_FORMAT_MESSAGE =
  "纳税识别号格式不正确，请输入 15、18 或 20 位大写字母或数字";

const EMPTY_ORDERS: COrderItem[] = [];

function normalizeTaxNo(value?: string) {
  return (value || "").trim().toUpperCase();
}

function validateTaxNoFormat(value?: string) {
  const taxNo = normalizeTaxNo(value);
  return !taxNo || TAX_NO_PATTERN.test(taxNo);
}

function validateInvoiceInfoComplete(
  info: InvoiceInfoValues,
  options?: { skipPersonIdNo?: boolean },
) {
  if (!info.invoiceTitle?.trim()) {
    return "请填写发票抬头";
  }
  if (!info.titleType) {
    return "请选择抬头类型";
  }
  if (!info.invoiceType) {
    return "请选择发票类型";
  }
  const invoiceType = String(info.invoiceType).toUpperCase();
  const titleType = String(info.titleType).toUpperCase();
  if (
    titleType === "PERSONAL" &&
    !options?.skipPersonIdNo &&
    !info.personIdNo?.trim()
  ) {
    return "个人抬头必须填写身份证号";
  }
  if (titleType === "ENTERPRISE" && !info.taxNo?.trim()) {
    return "企业抬头必须填写纳税识别号";
  }
  if (titleType === "ENTERPRISE" && !validateTaxNoFormat(info.taxNo)) {
    return TAX_NO_FORMAT_MESSAGE;
  }
  if (invoiceType === "SPECIAL") {
    if (titleType !== "ENTERPRISE") {
      return "专票必须选择企业抬头";
    }
    if (!info.taxNo?.trim()) {
      return "专票必须填写纳税识别号";
    }
    if (!validateTaxNoFormat(info.taxNo)) {
      return TAX_NO_FORMAT_MESSAGE;
    }
  }
  return "";
}

function requestedAmountTooLargeMessage(
  candidate:
    | FinanceInvoiceOrderCandidate
    | FinanceInvoiceContractLedgerCandidate,
  requestedAmount: number,
) {
  const availableAmount = Number(candidate.availableAmount || 0);
  if (requestedAmount <= availableAmount + 0.000001) {
    return "";
  }
  const sourceNo =
    "orderNo" in candidate && candidate.orderNo
      ? candidate.orderNo
      : candidate.ledgerNo || candidate.sourceKey;
  return `【${sourceNo}】本次开票金额 ${formatCurrency(requestedAmount)} 超过可开票金额 ${formatCurrency(availableAmount)}`;
}

/**
 * Render the shared invoice approval submit drawer for deal orders and contract ledgers.
 */
function InvoiceApprovalSubmitDrawer({
  open,
  sourceMode,
  orders = EMPTY_ORDERS,
  contractId,
  contractNo,
  channelId,
  channelNo,
  initialFundLedgerIds,
  onClose,
  onSubmitted,
}: InvoiceApprovalSubmitDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<InvoiceApprovalFormValues>();
  const [orderCandidates, setOrderCandidates] = useState<
    FinanceInvoiceOrderCandidate[]
  >([]);
  const [ledgerCandidates, setLedgerCandidates] = useState<
    FinanceInvoiceContractLedgerCandidate[]
  >([]);
  const [selectedOrderKeys, setSelectedOrderKeys] = useState<string[]>([]);
  const [selectedLedgerKeys, setSelectedLedgerKeys] = useState<string[]>([]);
  const [amounts, setAmounts] = useState<Record<string, number>>({});
  const [itemInvoiceInfo, setItemInvoiceInfo] = useState<
    Record<string, InvoiceInfoValues>
  >({});
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const batchInvoiceMode = Form.useWatch("batchInvoiceMode", form);
  const batchAdvanceInvoice = Form.useWatch("advanceInvoice", form);
  const titleType = Form.useWatch("titleType", form);

  const isOrderMode = sourceMode === "orders";
  const isChannelMode = sourceMode === "channel";
  const orderSelectionKey = orders
    .map(
      (item) =>
        `${item.id}:${item.paymentStatus || ""}:${item.amount || 0}:${item.paidAmount || 0}`,
    )
    .join(",");
  const selectedOrders = useMemo(
    () => orders.filter(Boolean),
    [orderSelectionKey],
  );
  const firstOrderAdvanceInvoice = Boolean(
    selectedOrders[0] && selectedOrders[0].paymentStatus === "UNPAID",
  );
  const selectedOrdersAdvanceInvoice =
    isOrderMode && selectedOrders.length > 1
      ? Boolean(batchAdvanceInvoice)
      : firstOrderAdvanceInvoice;
  const isBatchOrderMode = isOrderMode && selectedOrders.length > 1;
  const isUnifiedBatchMode = isBatchOrderMode && batchInvoiceMode === "UNIFIED";
  const isIndependentMode =
    isBatchOrderMode && batchInvoiceMode === "INDEPENDENT";
  const title = isOrderMode
    ? selectedOrders.length > 1
      ? `批量开票审批（${selectedOrders.length} 单）`
      : "订单开票审批"
    : isChannelMode
      ? `渠道统一开票审批${channelNo ? `（${channelNo}）` : ""}`
      : `合同统一开票审批${contractNo ? `（${contractNo}）` : ""}`;
  const selectedLedgerCandidates = ledgerCandidates.filter((item) =>
    selectedLedgerKeys.includes(item.sourceKey),
  );
  const activeOrderCandidates = isOrderMode
    ? orderCandidates.filter((item) =>
        selectedOrderKeys.includes(item.sourceKey),
      )
    : [];
  const activeLedgerCandidates = isOrderMode ? [] : selectedLedgerCandidates;
  const activeSubjectCandidates = isOrderMode
    ? activeOrderCandidates
    : activeLedgerCandidates;
  const hasMissingSubject = activeSubjectCandidates.some(
    (item) => !item.businessSubjectId,
  );
  const activeSubjectIds = Array.from(
    new Set(
      activeSubjectCandidates
        .map((item) => item.businessSubjectId)
        .filter((id): id is number => typeof id === "number"),
    ),
  );
  const derivedSubjectName =
    activeSubjectIds.length === 1
      ? activeSubjectCandidates.find(
          (item) => item.businessSubjectId === activeSubjectIds[0],
        )?.businessSubjectName
      : undefined;
  const subjectTip = !activeSubjectCandidates.length
    ? "请选择开票明细"
    : activeSubjectIds.length > 1
      ? "所选明细主体不一致，不能合并开票"
      : hasMissingSubject
        ? "所选明细存在未配置主体的数据"
        : derivedSubjectName || "主体将由支付/收款主体自动带出";
  const independentExpandedRowKeys = isIndependentMode
    ? orderCandidates.map((item) => item.sourceKey)
    : [];
  const isAdvanceInvoice = isOrderMode ? selectedOrdersAdvanceInvoice : false;
  const activeAmountKeys = isOrderMode
    ? activeOrderCandidates.map((item) => item.sourceKey)
    : activeLedgerCandidates.map((item) => item.sourceKey);
  const showAdvanceSelector = isOrderMode && selectedOrders.length > 1;
  const totalRequestedAmount = useMemo(
    () =>
      activeAmountKeys.reduce(
        (sum, key) =>
          sum +
          (Number.isFinite(Number(amounts[key])) ? Number(amounts[key]) : 0),
        0,
      ),
    [activeAmountKeys.join(","), amounts],
  );
  const updateSelectedOrderKeys = useCallback((nextKeys: string[]) => {
    setSelectedOrderKeys((previous) => {
      if (
        previous.length === nextKeys.length &&
        previous.every((key, index) => key === nextKeys[index])
      ) {
        return previous;
      }
      return nextKeys;
    });
  }, []);
  const updateAmounts = useCallback((nextAmounts: Record<string, number>) => {
    setAmounts((previous) => {
      const previousKeys = Object.keys(previous);
      const nextKeys = Object.keys(nextAmounts);
      if (
        previousKeys.length === nextKeys.length &&
        previousKeys.every((key) => Object.is(previous[key], nextAmounts[key]))
      ) {
        return previous;
      }
      return nextAmounts;
    });
  }, []);
  const syncOrderSelection = useCallback(
    (
      candidates: FinanceInvoiceOrderCandidate[],
      nextAdvanceInvoice = Boolean(form.getFieldValue("advanceInvoice")),
    ) => {
      if (!isOrderMode) {
        return;
      }
      const useAdvanceAmount =
        selectedOrders.length > 1
          ? Boolean(nextAdvanceInvoice)
          : firstOrderAdvanceInvoice;
      const nextSelectedOrderKeys = candidates
        .filter((candidate) => {
          return useAdvanceAmount
            ? candidate.paymentStatus === "UNPAID" &&
                Number(candidate.orderAmount || 0) > 0
            : Number(candidate.availableAmount || 0) > 0;
        })
        .map((candidate) => candidate.sourceKey);
      updateSelectedOrderKeys(nextSelectedOrderKeys);
      updateAmounts(
        Object.fromEntries(
          candidates.map((candidate) => [
            candidate.sourceKey,
            Math.max(
              Number(
                useAdvanceAmount && candidate.paymentStatus === "UNPAID"
                  ? candidate.orderAmount
                  : candidate.availableAmount,
              ) || 0,
              0,
            ),
          ]),
        ),
      );
    },
    [
      firstOrderAdvanceInvoice,
      form,
      isOrderMode,
      selectedOrders,
      updateAmounts,
      updateSelectedOrderKeys,
    ],
  );
  const loadInitialData = useCallback(async () => {
    setLoading(true);
    try {
      if (isOrderMode) {
        const orderIds = selectedOrders.map((item) => item.id);
        if (!orderIds.length) {
          return;
        }
        const response = await fetchFinanceInvoiceOrderCandidates({
          orderIds,
          page: 1,
          pageSize: Math.max(orderIds.length, 10),
        });
        setOrderCandidates(response.items);
        if (selectedOrders.length === 1 && response.items[0]) {
          form.setFieldsValue({
            invoiceTitle:
              response.items[0].studentName ||
              response.items[0].customerName ||
              selectedOrders[0]?.customerName ||
              "",
            personIdNo: response.items[0].personIdNo || "",
            buyerMobile:
              response.items[0].phone || selectedOrders[0]?.phone || "",
          });
        }
        setItemInvoiceInfo(
          Object.fromEntries(
            response.items.map((item) => [
              item.sourceKey,
              {
                invoiceTitle: item.studentName || item.customerName || "",
                titleType: "PERSONAL",
                invoiceType: "NORMAL",
                personIdNo: item.personIdNo || "",
                buyerMobile: item.phone || "",
                remark: "",
              },
            ]),
          ),
        );
        syncOrderSelection(response.items);
        return;
      }

      if (isChannelMode) {
        if (!channelId) {
          return;
        }
        const response = await fetchFinanceInvoiceChannelLedgerCandidates(
          channelId,
          {
            onlyAvailable: !(
              initialFundLedgerIds && initialFundLedgerIds.length
            ),
            page: 1,
            pageSize: 100,
          },
        );
        setLedgerCandidates(response.items);
        const initialLedgerIdSet = new Set(initialFundLedgerIds || []);
        const initialLedgers = initialLedgerIdSet.size
          ? response.items.filter((item) =>
              initialLedgerIdSet.has(item.fundLedgerId),
            )
          : [];
        setSelectedLedgerKeys(
          initialLedgers.length
            ? initialLedgers.map((item) => item.sourceKey)
            : response.items.map((item) => item.sourceKey),
        );
        setAmounts(
          Object.fromEntries(
            response.items.map((item) => [
              item.sourceKey,
              Math.max(Number(item.availableAmount || 0), 0),
            ]),
          ),
        );
        return;
      }

      if (!contractId) {
        return;
      }
      const response = await fetchFinanceInvoiceContractLedgerCandidates(
        contractId,
        {
          onlyAvailable: !(initialFundLedgerIds && initialFundLedgerIds.length),
          page: 1,
          pageSize: 100,
        },
      );
      setLedgerCandidates(response.items);
      const initialLedgerIdSet = new Set(initialFundLedgerIds || []);
      const initialLedgers = initialLedgerIdSet.size
        ? response.items.filter((item) =>
            initialLedgerIdSet.has(item.fundLedgerId),
          )
        : [];
      const nextLedgerKeys = initialLedgers.length
        ? initialLedgers.map((item) => item.sourceKey)
        : response.items.map((item) => item.sourceKey);
      setSelectedLedgerKeys((previous) => {
        if (
          previous.length === nextLedgerKeys.length &&
          previous.every((key, index) => key === nextLedgerKeys[index])
        ) {
          return previous;
        }
        return nextLedgerKeys;
      });
      updateAmounts(
        Object.fromEntries(
          response.items.map((item) => [
            item.sourceKey,
            Math.max(Number(item.availableAmount || 0), 0),
          ]),
        ),
      );
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载开票候选数据失败",
      );
    } finally {
      setLoading(false);
    }
  }, [
    channelId,
    contractId,
    form,
    initialFundLedgerIds,
    isChannelMode,
    isOrderMode,
    selectedOrders,
    syncOrderSelection,
  ]);

  useEffect(() => {
    if (!open) {
      return;
    }
    form.resetFields();
    form.setFieldsValue({
      batchInvoiceMode: selectedOrders.length > 1 ? "UNIFIED" : undefined,
      advanceInvoice: firstOrderAdvanceInvoice,
      titleType: "PERSONAL",
      invoiceType: "NORMAL",
      invoiceTitle: isOrderMode ? selectedOrders[0]?.customerName || "" : "",
      buyerMobile: isOrderMode ? selectedOrders[0]?.phone || "" : "",
    });
    setOrderCandidates([]);
    setLedgerCandidates([]);
    setSelectedOrderKeys([]);
    setSelectedLedgerKeys([]);
    setAmounts({});
    setItemInvoiceInfo({});
    void loadInitialData();
  }, [
    form,
    firstOrderAdvanceInvoice,
    isOrderMode,
    loadInitialData,
    open,
    orderSelectionKey,
    sourceMode,
    channelId,
    contractId,
    initialFundLedgerIds,
  ]);

  const setItemAmount = (key: string, value?: number | null) => {
    setAmounts((previous) => ({ ...previous, [key]: Number(value || 0) }));
  };

  const setOrderInvoiceInfo = (
    key: string,
    patch: Partial<InvoiceInfoValues>,
  ) => {
    setItemInvoiceInfo((previous) => ({
      ...previous,
      [key]: {
        ...(previous[key] || {}),
        ...patch,
      },
    }));
  };

  const renderInvoiceInfoFields = (
    value: InvoiceInfoValues,
    onChange: (patch: Partial<InvoiceInfoValues>) => void,
    compact = false,
  ) => (
    <div
      className={`grid grid-cols-1 gap-3 ${compact ? "md:grid-cols-[minmax(180px,1.5fr)_120px_120px_minmax(180px,1.2fr)_minmax(160px,1fr)]" : "md:grid-cols-3"}`}
    >
      <div>
        <label className="prototype-filter-label">发票抬头</label>
        <Input
          value={value.invoiceTitle}
          maxLength={200}
          placeholder="请输入发票抬头"
          onChange={(event) => onChange({ invoiceTitle: event.target.value })}
        />
      </div>
      <div>
        <label className="prototype-filter-label">抬头类型</label>
        <Select
          searchMode="off"
          value={value.titleType || "PERSONAL"}
          options={titleTypeOptions}
          onChange={(next) => onChange({ titleType: String(next) })}
        />
      </div>
      <div>
        <label className="prototype-filter-label">发票类型</label>
        <Select
          searchMode="off"
          value={value.invoiceType || "NORMAL"}
          options={invoiceTypeOptions}
          onChange={(next) => onChange({ invoiceType: String(next) })}
        />
      </div>
      {(value.titleType || "PERSONAL") === "ENTERPRISE" ? (
        <div>
          <label className="prototype-filter-label">纳税识别号</label>
          <Input
            value={value.taxNo}
            maxLength={64}
            placeholder="请输入纳税识别号"
            onChange={(event) =>
              onChange({ taxNo: event.target.value.toUpperCase() })
            }
          />
        </div>
      ) : (
        <div>
          <label className="prototype-filter-label">身份证号</label>
          <Input
            value={value.personIdNo}
            maxLength={64}
            placeholder="请输入身份证号"
            onChange={(event) => onChange({ personIdNo: event.target.value })}
          />
        </div>
      )}
      <div>
        <label className="prototype-filter-label">接收手机号</label>
        <Input
          value={value.buyerMobile}
          maxLength={64}
          onChange={(event) => onChange({ buyerMobile: event.target.value })}
        />
      </div>
      <div className={compact ? "md:col-span-5" : "md:col-span-3"}>
        <label className="prototype-filter-label">发票备注</label>
        <Input.TextArea
          rows={2}
          value={value.remark}
          maxLength={1000}
          placeholder="请输入该订单发票票面备注"
          onChange={(event) => onChange({ remark: event.target.value })}
        />
      </div>
    </div>
  );

  const orderColumns: TableColumnsType<FinanceInvoiceOrderCandidate> = [
    { title: "订单编号", dataIndex: "orderNo", width: 170, fixed: "left" },
    {
      title: "流水号",
      dataIndex: "ledgerNo",
      width: 170,
      render: (value?: string) => value || "在线支付",
    },
    {
      title: "学员",
      dataIndex: "studentName",
      width: 160,
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName || record.customerName}
          phone={record.phone}
        />
      ),
    },
    {
      title: "报名项目",
      dataIndex: "productName",
      width: 220,
      render: (value?: string) => value || "-",
    },
    {
      title: "到账账户",
      dataIndex: "accountName",
      width: 180,
      render: (value?: string) => value || "-",
    },
    {
      title: "主体",
      dataIndex: "businessSubjectName",
      width: 180,
      render: (value?: string) => value || "未配置",
    },
    {
      title: "已收金额",
      dataIndex: "receivedAmount",
      width: 120,
      render: formatCurrency,
    },
    {
      title: "已开票金额",
      dataIndex: "issuedAmount",
      width: 120,
      render: formatCurrency,
    },
    {
      title: "审批中金额",
      dataIndex: "approvingAmount",
      width: 120,
      render: formatCurrency,
    },
    {
      title: "可开票金额",
      dataIndex: "availableAmount",
      width: 120,
      render: formatCurrency,
    },
    {
      title: "本次开票",
      key: "requestedAmount",
      width: 150,
      fixed: "right",
      render: (_, record) => (
        <InputNumber
          min={0.01}
          precision={2}
          className="w-full"
          value={amounts[record.sourceKey]}
          onChange={(value) => setItemAmount(record.sourceKey, value)}
        />
      ),
    },
  ];

  const ledgerColumns: TableColumnsType<FinanceInvoiceContractLedgerCandidate> =
    [
      {
        title: "流水号",
        dataIndex: "ledgerNo",
        width: 170,
        fixed: "left",
        render: (value?: string) => value || "-",
      },
      {
        title: "来源",
        dataIndex: "sourceType",
        width: 110,
        render: (value?: string) =>
          value === "CHANNEL_LEDGER" ? "渠道流水" : "订单分配",
      },
      {
        title: "关联订单",
        dataIndex: "orderNo",
        width: 170,
        render: (value: string | undefined, record) =>
          value || (record.sourceType === "CHANNEL_LEDGER" ? "渠道流水" : "-"),
      },
      {
        title: "流水金额",
        dataIndex: "ledgerAmount",
        width: 120,
        render: formatCurrency,
      },
      {
        title: "主体",
        dataIndex: "businessSubjectName",
        width: 180,
        render: (value?: string) => value || "未配置",
      },
      {
        title: "已分配金额",
        dataIndex: "allocatedAmount",
        width: 120,
        render: formatCurrency,
      },
      {
        title: "已开票金额",
        dataIndex: "issuedAmount",
        width: 120,
        render: formatCurrency,
      },
      {
        title: "审批中金额",
        dataIndex: "approvingAmount",
        width: 120,
        render: formatCurrency,
      },
      {
        title: "可开票金额",
        dataIndex: "availableAmount",
        width: 120,
        render: formatCurrency,
      },
      {
        title: "收款时间",
        dataIndex: "occurredAt",
        width: 170,
        render: dateTimeOrDash,
      },
      {
        title: "本次开票",
        key: "requestedAmount",
        width: 150,
        fixed: "right",
        render: (_, record) => (
          <InputNumber
            min={0.01}
            precision={2}
            className="w-full"
            value={amounts[record.sourceKey]}
            onChange={(value) => setItemAmount(record.sourceKey, value)}
          />
        ),
      },
    ];

  async function submit() {
    const values = await form.validateFields();
    const advanceInvoice = isAdvanceInvoice;
    if (advanceInvoice && !values.advanceReason?.trim()) {
      messageApi.warning("提前开票必须填写提前开票原因");
      return;
    }
    if (hasMissingSubject || !activeSubjectIds.length) {
      messageApi.warning("所选明细缺少支付/收款主体，请先补齐主体配置");
      return;
    }
    if (activeSubjectIds.length > 1) {
      messageApi.warning("所选明细主体不一致，不能合并开票");
      return;
    }
    setSubmitting(true);
    try {
      if (isOrderMode) {
        const items = activeOrderCandidates.map((item) => ({
          orderId: item.orderId,
          fundLedgerId: item.fundLedgerId,
          allocationId: item.allocationId,
          requestedAmount: Number(amounts[item.sourceKey] || 0),
          ...(isIndependentMode ? itemInvoiceInfo[item.sourceKey] || {} : {}),
        }));
        if (!items.length) {
          messageApi.warning("请选择需要开票的订单");
          return;
        }
        if (items.some((item) => item.requestedAmount <= 0)) {
          messageApi.warning("本次开票金额必须大于 0");
          return;
        }
        if (!advanceInvoice) {
          const overLimit = activeOrderCandidates
            .map((candidate) =>
              requestedAmountTooLargeMessage(
                candidate,
                Number(amounts[candidate.sourceKey] || 0),
              ),
            )
            .find(Boolean);
          if (overLimit) {
            messageApi.warning(overLimit);
            return;
          }
        }
        if (!isIndependentMode) {
          const invalidMessage = validateInvoiceInfoComplete(values, {
            skipPersonIdNo: isUnifiedBatchMode,
          });
          if (invalidMessage) {
            messageApi.warning(invalidMessage);
            return;
          }
        }
        if (isIndependentMode) {
          const invalidItem = activeOrderCandidates
            .map((candidate) => ({
              candidate,
              message: validateInvoiceInfoComplete(
                itemInvoiceInfo[candidate.sourceKey] || {},
              ),
            }))
            .find((item) => item.message);
          if (invalidItem) {
            messageApi.warning(
              `订单【${invalidItem.candidate.orderNo}】${invalidItem.message}`,
            );
            return;
          }
        }
        await submitFinanceInvoiceOrderApprovalRequest({
          ...values,
          invoiceTitle: isIndependentMode ? undefined : values.invoiceTitle,
          invoiceType: isIndependentMode ? undefined : values.invoiceType,
          remark: isIndependentMode ? undefined : values.remark,
          applicationMode: selectedOrders.length > 1 ? "BATCH" : "SINGLE",
          batchInvoiceMode:
            selectedOrders.length > 1
              ? values.batchInvoiceMode || "UNIFIED"
              : undefined,
          advanceInvoice,
          items,
        });
      } else {
        const items = activeLedgerCandidates.map((item) => ({
          fundLedgerId: item.fundLedgerId,
          allocationId: item.allocationId,
          orderId: item.orderId,
          requestedAmount: Number(amounts[item.sourceKey] || 0),
        }));
        if (!items.length) {
          messageApi.warning("请选择需要开票的收款流水");
          return;
        }
        if (items.some((item) => item.requestedAmount <= 0)) {
          messageApi.warning("本次开票金额必须大于 0");
          return;
        }
        const overLimit = activeLedgerCandidates
          .map((candidate) =>
            requestedAmountTooLargeMessage(
              candidate,
              Number(amounts[candidate.sourceKey] || 0),
            ),
          )
          .find(Boolean);
        if (overLimit) {
          messageApi.warning(overLimit);
          return;
        }
        if (isChannelMode) {
          if (!channelId) {
            messageApi.warning("渠道信息不存在");
            return;
          }
        } else if (!contractId) {
          messageApi.warning("合同信息不存在");
          return;
        }
        const invalidMessage = validateInvoiceInfoComplete(values);
        if (invalidMessage) {
          messageApi.warning(invalidMessage);
          return;
        }
        if (isChannelMode) {
          await submitFinanceInvoiceChannelApprovalRequest(channelId, {
            ...values,
            items,
          });
        } else {
          await submitFinanceInvoiceContractApprovalRequest(contractId, {
            ...values,
            items,
          });
        }
      }
      messageApi.success(
        advanceInvoice ? "提前开票审批已提交" : "开票审批已提交",
      );
      await onSubmitted?.();
      onClose();
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "提交开票审批失败",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      {contextHolder}
      <Drawer
        title={title}
        width={1120}
        open={open}
        onClose={onClose}
        destroyOnHidden
        extra={
          <div className="flex items-center gap-3">
            <span className="text-sm text-slate-500">
              本次合计：
              <strong className="text-slate-900">
                {formatCurrency(totalRequestedAmount)}
              </strong>
            </span>
            <Button onClick={onClose}>取消</Button>
            <Button
              type="primary"
              loading={submitting}
              onClick={() => void submit()}
            >
              提交审批
            </Button>
          </div>
        }
      >
        <div className="space-y-4">
          <Form form={form} layout="vertical">
            <div className="space-y-5">
              {isBatchOrderMode ? (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(240px,320px)_1fr] md:items-end">
                  <Form.Item
                    className="mb-0"
                    label="批量开票模式"
                    name="batchInvoiceMode"
                    rules={[{ required: true, message: "请选择批量开票模式" }]}
                  >
                    <Radio.Group
                      optionType="button"
                      buttonStyle="solid"
                      options={batchModeOptions}
                      onChange={(event) => {
                        const nextMode = String(event.target.value) as
                          | "INDEPENDENT"
                          | "UNIFIED";
                        form.setFieldValue("batchInvoiceMode", nextMode);
                        syncOrderSelection(
                          orderCandidates,
                          Boolean(form.getFieldValue("advanceInvoice")),
                        );
                      }}
                    />
                  </Form.Item>
                </div>
              ) : null}

              {isOrderMode ? (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_180px] md:items-end">
                  <div className="min-w-0">
                    <label className="prototype-filter-label">主体</label>
                    <div
                      className={`flex min-h-8 items-center rounded-[6px] border px-3 text-sm leading-6 ${
                        activeSubjectIds.length > 1 || hasMissingSubject
                          ? "border-red-200 bg-red-50 text-red-600"
                          : "border-slate-200 bg-slate-50 text-slate-700"
                      }`}
                    >
                      {subjectTip}
                    </div>
                  </div>
                  {showAdvanceSelector ? (
                    <Form.Item
                      className="mb-0 shrink-0"
                      label="提前开票"
                      name="advanceInvoice"
                    >
                      <Select
                        searchMode="off"
                        className="w-full md:w-28"
                        options={advanceInvoiceOptions}
                        onChange={(next) => {
                          const nextAdvance = Boolean(next);
                          form.setFieldValue("advanceInvoice", nextAdvance);
                          syncOrderSelection(orderCandidates, nextAdvance);
                        }}
                      />
                    </Form.Item>
                  ) : null}
                </div>
              ) : null}

              {!isIndependentMode ? (
                <div
                  className={`grid grid-cols-1 gap-x-4 ${isBatchOrderMode ? "md:grid-cols-2 xl:grid-cols-4" : "md:grid-cols-2"}`}
                >
                  <Form.Item
                    label="发票类型"
                    name="invoiceType"
                    rules={[{ required: true, message: "请选择发票类型" }]}
                  >
                    <Select searchMode="off" options={invoiceTypeOptions} />
                  </Form.Item>
                  <Form.Item
                    label="抬头类型"
                    name="titleType"
                    rules={[{ required: true, message: "请选择抬头类型" }]}
                  >
                    <Select searchMode="off" options={titleTypeOptions} />
                  </Form.Item>
                  <Form.Item
                    label="发票抬头"
                    name="invoiceTitle"
                    className={isBatchOrderMode ? "xl:col-span-2" : undefined}
                    rules={[
                      { required: true, message: "请输入发票抬头" },
                      { max: 200, message: "发票抬头不能超过 200 个字符" },
                    ]}
                  >
                    <Input
                      placeholder={
                        titleType === "ENTERPRISE"
                          ? "请输入单位名称"
                          : "请输入姓名"
                      }
                    />
                  </Form.Item>
                  {titleType === "ENTERPRISE" ? (
                    <Form.Item
                      label="纳税识别号"
                      name="taxNo"
                      className={isBatchOrderMode ? "xl:col-span-2" : undefined}
                      rules={[
                        { required: true, message: "请输入纳税识别号" },
                        { max: 64, message: "纳税识别号不能超过 64 个字符" },
                        {
                          validator: (_, value) =>
                            validateTaxNoFormat(value)
                              ? Promise.resolve()
                              : Promise.reject(new Error(TAX_NO_FORMAT_MESSAGE)),
                        },
                      ]}
                      normalize={(value) => normalizeTaxNo(value)}
                    >
                      <Input placeholder="请输入纳税识别号" />
                    </Form.Item>
                  ) : isUnifiedBatchMode ? null : (
                    <Form.Item
                      label="身份证号"
                      name="personIdNo"
                      preserve={false}
                      className={isBatchOrderMode ? "xl:col-span-2" : undefined}
                      rules={[
                        { required: true, message: "请输入身份证号" },
                        { max: 64, message: "身份证号不能超过 64 个字符" },
                      ]}
                    >
                      <Input placeholder="请输入身份证号" />
                    </Form.Item>
                  )}
                  <Form.Item
                    label="接收手机号"
                    name="buyerMobile"
                    className={isBatchOrderMode ? "xl:col-span-2" : undefined}
                    rules={[
                      { required: true, message: "请输入接收手机号" },
                      { max: 64, message: "手机号不能超过 64 个字符" },
                    ]}
                  >
                    <Input />
                  </Form.Item>
                </div>
              ) : null}
            </div>
            {isAdvanceInvoice ? (
              <Form.Item
                label="提前开票原因"
                name="advanceReason"
                rules={[
                  { required: true, message: "请输入提前开票原因" },
                  { max: 1000, message: "提前开票原因不能超过 1000 个字符" },
                ]}
              >
                <Input.TextArea
                  rows={3}
                  placeholder="当前订单未支付，系统将自动提交提前开票审批"
                />
              </Form.Item>
            ) : null}
            {!isIndependentMode ? (
              <Form.Item
                label="发票备注"
                name="remark"
                rules={[{ max: 1000, message: "发票备注不能超过 1000 个字符" }]}
              >
                <Input.TextArea rows={2} placeholder="请输入发票票面备注" />
              </Form.Item>
            ) : null}
          </Form>

          {isOrderMode ? (
            <DataTable<FinanceInvoiceOrderCandidate>
              rowKey="sourceKey"
              loading={loading}
              columns={orderColumns}
              dataSource={orderCandidates}
              pagination={false}
              rowSelection={{
                selectedRowKeys: selectedOrderKeys,
                onChange: (keys) =>
                  setSelectedOrderKeys(keys.map((key) => String(key))),
                getCheckboxProps: (record) => ({
                  disabled:
                    selectedOrders.length > 1
                      ? selectedOrdersAdvanceInvoice
                        ? !(
                            record.paymentStatus === "UNPAID" &&
                            Number(record.orderAmount || 0) > 0
                          )
                        : !(
                            record.paymentStatus === "PAID" &&
                            Number(record.availableAmount || 0) > 0
                          )
                      : selectedOrders[0]?.paymentStatus === "UNPAID"
                        ? !(
                            record.paymentStatus === "UNPAID" &&
                            Number(record.orderAmount || 0) > 0
                          )
                        : Number(record.availableAmount || 0) <= 0,
                }),
              }}
              rowClassName={(record) => {
                if (!showAdvanceSelector) return "";
                return selectedOrdersAdvanceInvoice
                  ? record.paymentStatus === "UNPAID"
                    ? ""
                    : "opacity-60"
                  : record.paymentStatus === "PAID"
                    ? ""
                    : "opacity-60";
              }}
              expandable={
                isIndependentMode
                  ? {
                      expandedRowKeys: independentExpandedRowKeys,
                      expandedRowRender: (record) => (
                        <div className="rounded-[8px] border border-slate-100 bg-white px-3 py-2">
                          {renderInvoiceInfoFields(
                            itemInvoiceInfo[record.sourceKey] || {},
                            (patch) =>
                              setOrderInvoiceInfo(record.sourceKey, patch),
                            true,
                          )}
                        </div>
                      ),
                    }
                  : undefined
              }
              scroll={{ x: 1470 }}
            />
          ) : (
            <DataTable<FinanceInvoiceContractLedgerCandidate>
              rowKey="sourceKey"
              loading={loading}
              columns={ledgerColumns}
              dataSource={ledgerCandidates}
              pagination={false}
              rowSelection={{
                selectedRowKeys: selectedLedgerKeys,
                onChange: (keys) =>
                  setSelectedLedgerKeys(keys.map((key) => String(key))),
                getCheckboxProps: (record) => ({
                  disabled: Number(record.availableAmount || 0) <= 0,
                }),
              }}
              scroll={{ x: 1560 }}
            />
          )}
        </div>
      </Drawer>
    </>
  );
}

export default InvoiceApprovalSubmitDrawer;
