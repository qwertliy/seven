import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Drawer,
  Dropdown,
  Input,
  message,
  Tabs,
  type MenuProps,
  type TableColumnsType,
  type TableProps,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { submitBizApproval } from "@/api/approval";
import {
  fetchCCrmMetaOptions,
  fetchCContractDetail,
  fetchCContracts,
  fetchCDealProductOptions,
  recordCContractDownload,
  signCContract,
  type CContractItem,
  type CDealProductOption,
  type CContractSignInitiation,
  type OptionItem,
} from "@/api/crm";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { submitOnEnter } from "@/utils/form";
import { Download } from "lucide-react";
import "@/styles/common.css";
import {
  cContractStatusOptions,
  cSignStatusOptions,
  dateTimeOrDash,
  enumLabel,
  textOrDash,
  userOptions,
} from "../cCrmShared";
import ContractTemplateManager from "./ContractTemplateManager";
import SignInitiationModal from "./SignInitiationModal";

type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

const CREATED_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type CreatedRangeShortcutKey = (typeof CREATED_RANGE_OPTIONS)[number]["key"];
type CreatedRangeKey = "all" | CreatedRangeShortcutKey | undefined;

function createdRangeFor(key: CreatedRangeShortcutKey): DateRangeValue {
  const now = dayjs();
  if (key === "today") return [now.startOf("day"), now.endOf("day")];
  if (key === "week") {
    const start = now.startOf("day").subtract((now.day() + 6) % 7, "day");
    return [start, start.add(6, "day").endOf("day")];
  }
  if (key === "month") return [now.startOf("month"), now.endOf("month")];
  if (key === "quarter") {
    const quarterStartMonth = Math.floor(now.month() / 3) * 3;
    const start = now.month(quarterStartMonth).startOf("month");
    return [start, start.add(2, "month").endOf("month")];
  }
  return [now.startOf("year"), now.endOf("year")];
}

/**
 * Escape text for a small print window HTML document.
 */
function escapeHtml(value?: string | null) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/**
 * Return a filesystem-safe PDF filename for one contract.
 */
function contractPdfFilename(contract: CContractItem) {
  const baseName = contract.contractName || contract.contractNo || "电子合同";
  return `${baseName.replace(/[\\/:*?"<>|]/g, "_")}.pdf`;
}

/**
 * Open a blank print window from the user gesture.
 */
function openContractPrintWindow() {
  return window.open("", "_blank", "width=960,height=720");
}

/**
 * Render one printable contract document and trigger the browser PDF flow.
 */
function printContractPdf(contract: CContractItem, printWindow: Window) {
  const filename = contractPdfFilename(contract);
  printWindow.document.write(`<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(filename)}</title>
  <style>
    @page { size: A4; margin: 0; }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: #f8fafc;
      color: #0f172a;
      font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;
    }
    .contract-print-page {
      width: 794px;
      min-height: 1123px;
      margin: 0 auto;
      padding: 74px 72px;
      background: #fff;
      font-size: 16px;
      line-height: 2;
    }
    .contract-page-break { break-after: page; page-break-after: always; }
    .contract-signature-result {
      display: inline-flex;
      align-items: center;
      vertical-align: middle;
    }
    .contract-signature-result img {
      width: 120px;
      height: auto;
      max-height: 48px;
      object-fit: contain;
    }
    img { max-width: 100%; }
    @media print {
      body { background: #fff; }
      .contract-print-page { width: auto; min-height: auto; margin: 0; }
    }
  </style>
</head>
<body>
  <main class="contract-print-page">${contract.content || ""}</main>
</body>
</html>`);
  printWindow.document.close();
  printWindow.focus();
  window.setTimeout(() => printWindow.print(), 250);
}

/**
 * Render C-end electronic contract management page.
 */
function CContractListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const { permissionCodes } = useAuth();
  const canUpdateTemplate = permissionCodes.includes(
    "crm:c-contract:template:update",
  );
  const [items, setItems] = useState<CContractItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [productOptions, setProductOptions] = useState<CDealProductOption[]>([]);
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [stats, setStats] = useState({
    total: 0,
    pendingReview: 0,
    approved: 0,
    signed: 0,
  });
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [signStatus, setSignStatus] = useState<string>();
  const [activeTab, setActiveTab] = useState<"pending" | "signed">("pending");
  const [productId, setProductId] = useState<number>();
  const [ownerId, setOwnerId] = useState<number>();
  const [createdRangeKey, setCreatedRangeKey] = useState<CreatedRangeKey>("all");
  const [createdRange, setCreatedRange] = useState<DateRangeValue>(null);
  const [createdAtSortOrder, setCreatedAtSortOrder] = useState<
    "ascend" | "descend" | undefined
  >();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [previewContract, setPreviewContract] = useState<CContractItem | null>(
    null,
  );
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [templateDrawerOpen, setTemplateDrawerOpen] = useState(false);
  const [pdfDownloadingId, setPdfDownloadingId] = useState<number | null>(null);
  const [signInitiation, setSignInitiation] =
    useState<CContractSignInitiation | null>(null);

  const loadMeta = async () => {
    try {
      const [meta, products] = await Promise.all([
        fetchCCrmMetaOptions(),
        fetchCDealProductOptions({ limit: 100 }),
      ]);
      setUsers(meta.customerUsers);
      setOwnerScopeType(meta.customerOwnerScopeType);
      setProductOptions(products);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败",
      );
    }
  };

  const searchProducts = (nextKeyword: string) => {
    fetchCDealProductOptions({ keyword: nextKeyword || undefined, limit: 100 })
      .then(setProductOptions)
      .catch(() => setProductOptions([]));
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCContracts({
        keyword: keyword || undefined,
        status,
        signStatus,
        signStatusGroup: activeTab,
        productId,
        ownerId: ownerScopeType === "SELF" ? undefined : ownerId,
        createdFrom: createdRange?.[0]?.startOf("day").toISOString(),
        createdTo: createdRange?.[1]?.endOf("day").toISOString(),
        sortField: createdAtSortOrder ? "createdAt" : undefined,
        sortOrder: createdAtSortOrder,
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载合同列表失败",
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
  }, [page, pageSize, queryKey, ownerScopeType, createdAtSortOrder, activeTab]);

  useEffect(() => {
    const contractId = signInitiation?.contract.id;
    if (!contractId || signInitiation.contract.signStatus === "SIGNED") return;
    let stopped = false;
    const pollSigningStatus = async () => {
      try {
        const latest = await fetchCContractDetail(contractId);
        if (stopped) return;
        if (latest.signStatus === "SIGNED") {
          setSignInitiation((previous) =>
            previous ? { ...previous, contract: latest } : previous,
          );
          messageApi.success("合同已完成签署");
          void loadData();
        }
      } catch {
        // Keep polling; a transient network failure should not close the signing modal.
      }
    };
    void pollSigningStatus();
    const timer = window.setInterval(() => {
      void pollSigningStatus();
    }, 5000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [signInitiation?.contract.id, signInitiation?.contract.signStatus]);

  const openTemplateList = () => {
    setTemplateDrawerOpen(true);
  };

  const columns: TableColumnsType<CContractItem> = useMemo(
    () => [
      { title: "合同编号", dataIndex: "contractNo", fixed: "left", width: 180 },
      {
        title: "客户姓名",
        dataIndex: "customerName",
        fixed: "left",
        width: 120,
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.studentId}
            name={record.customerName}
            phone={record.phone}
            className="[&_.text-xs]:hidden"
          />
        ),
      },
      {
        title: "手机号",
        dataIndex: "phone",
        fixed: "left",
        width: 140,
        render: textOrDash,
      },
      {
        title: "合同名称",
        dataIndex: "contractName",
        width: 220,
        ellipsis: true,
      },
      {
        title: "订单编号",
        dataIndex: "orderNo",
        width: 240,
        render: textOrDash,
      },
      {
        title: "合同金额",
        dataIndex: "amount",
        width: 130,
        render: (value?: number) => (
          <span className="font-semibold text-emerald-600">
            {formatCurrency(value)}
          </span>
        ),
      },
      {
        title: "合同状态",
        dataIndex: "status",
        width: 120,
        render: (value?: string) => (
          <StatusTag
            variant={
              value === "APPROVED" || value === "ACTIVE"
                ? "success"
                : value === "PENDING_REVIEW"
                  ? "warning"
                  : "info"
            }
            label={enumLabel({}, "C_CONTRACT_STATUS", value)}
          />
        ),
      },
      {
        title: "签署状态",
        dataIndex: "signStatus",
        width: 120,
        render: (value?: string) => enumLabel({}, "C_SIGN_STATUS", value),
      },
      {
        title: "审批状态",
        key: "approval",
        width: 140,
        render: (_, record) =>
          record.approvalSummary?.instance ? (
            <ApprovalStatusTag
              status={record.approvalSummary.instance.status}
            />
          ) : (
            <span className="text-slate-400">未提交</span>
          ),
      },
      {
        title: "特殊条款",
        dataIndex: "hasSpecialTerms",
        width: 100,
        render: (value: boolean) => (value ? "有" : "无"),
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
        sorter: true,
        sortOrder: createdAtSortOrder,
        render: dateTimeOrDash,
      },
      {
        title: "签署时间",
        dataIndex: "signedAt",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "操作",
        key: "actions",
        width: 130,
        fixed: "right",
        render: (_, record) => {
          const menuItems: MenuProps["items"] = [
            ...(record.approvalSummary?.instance?.id ? [{ key: "approval", label: "审批详情" }] : []),
            ...(
              permissionCodes.includes("crm:c-contract:submit-approval") &&
              record.approvalSummary?.canSubmit !== false &&
              record.status !== "APPROVED" &&
              record.status !== "ACTIVE"
                ? [{ key: "submit-approval", label: "提交审批" }]
                : []
            ),
            ...(
              permissionCodes.includes("crm:c-contract:sign") &&
              record.status === "APPROVED" &&
              record.signStatus !== "SIGNED"
                ? [{ key: "sign", label: "发起签署" }]
                : []
            ),
          ];
          const handleMenuClick: MenuProps["onClick"] = async ({ key }) => {
            if (key === "approval" && record.approvalSummary?.instance?.id) {
              setApprovalInstanceId(record.approvalSummary.instance.id);
              setApprovalOpen(true);
              return;
            }
            if (key === "submit-approval") {
              try {
                await submitBizApproval("crm_c_contract", record.id, {
                  comment: "C端合同手动提交审批",
                });
                messageApi.success("合同已提交审批");
                void loadData();
              } catch (error) {
                messageApi.error(
                  error instanceof Error ? error.message : "提交审批失败",
                );
              }
              return;
            }
            if (key === "sign") {
              try {
                const response = await signCContract(record.id);
                setSignInitiation(response);
                messageApi.success("签署链接已生成");
                void loadData();
              } catch (error) {
                messageApi.error(
                  error instanceof Error ? error.message : "签署失败",
                );
              }
            }
          };
          return (
            <div className="prototype-table-actions pr-2">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => setPreviewContract(record)}
              >
                预览
              </Button>
              {menuItems.length ? (
                <Dropdown menu={{ items: menuItems, onClick: handleMenuClick }} trigger={["hover"]}>
                  <Button
                    aria-label="更多操作"
                    title="更多操作"
                    size="small"
                    color="default"
                    variant="filled"
                    icon={<i className="bi bi-three-dots" />}
                  >
                    <span className="sr-only">更多操作</span>
                  </Button>
                </Dropdown>
              ) : null}
            </div>
          );
        },
      },
    ],
    [createdAtSortOrder, permissionCodes],
  );

  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const applyCreatedRangeAll = () => {
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const applyCreatedRangeShortcut = (key: CreatedRangeShortcutKey) => {
    setCreatedRangeKey(key);
    setCreatedRange(createdRangeFor(key));
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const resetSearch = () => {
    setKeyword("");
    setStatus(undefined);
    setSignStatus(undefined);
    setActiveTab("pending");
    setProductId(undefined);
    setOwnerId(undefined);
    setCreatedRangeKey("all");
    setCreatedRange(null);
    setCreatedAtSortOrder(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  const tabItems = [
    { key: "pending", label: "待签署合同" },
    { key: "signed", label: "已签署合同" },
  ] as const;

  const handleTableChange: TableProps<CContractItem>["onChange"] = (
    pagination,
    _filters,
    sorter,
  ) => {
    const nextSorter = Array.isArray(sorter) ? sorter[0] : sorter;
    setPage(pagination.current || 1);
    setPageSize(pagination.pageSize || 10);
    setCreatedAtSortOrder(
      nextSorter?.field === "createdAt" ? nextSorter.order ?? undefined : undefined,
    );
  };

  const downloadPreviewPdf = async (contract: CContractItem) => {
    const printWindow = openContractPrintWindow();
    if (!printWindow) {
      messageApi.warning("浏览器拦截了下载窗口，请允许弹窗后重试");
      return;
    }
    setPdfDownloadingId(contract.id);
    try {
      await recordCContractDownload(contract.id);
      printContractPdf(contract, printWindow);
    } catch (error) {
      printWindow.close();
      messageApi.error(error instanceof Error ? error.message : "下载记录失败");
    } finally {
      setPdfDownloadingId(null);
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="C端合同管理"
        actions={
          <PermissionControl permission="crm:c-contract:template">
            <Button
              icon={<i className="bi bi-file-earmark-text" />}
              onClick={openTemplateList}
            >
              电子合同模板
            </Button>
          </PermissionControl>
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="合同总数" />
        <MetricCard value={`${stats.pendingReview}`} label="待审批" accent="text-amber-600" />
        <MetricCard value={`${stats.approved}`} label="已通过" accent="text-emerald-600" />
        <MetricCard value={`${stats.signed}`} label="已签署" accent="text-blue-600" />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="合同号 / 订单号 / 姓名"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">合同状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部状态"
              value={status}
              onChange={setStatus}
              options={cContractStatusOptions()}
            />
          </div>
          <div>
            <label className="prototype-filter-label">合同产品</label>
            <Select
              allowClear
              searchMode="remote"
              placeholder="全部合同产品"
              value={productId}
              onChange={setProductId}
              onSearch={searchProducts}
              options={productOptions.map((item) => ({
                value: item.id,
                label: `${item.productName}（${item.productCode}）`,
              }))}
            />
          </div>
          <div>
            <label className="prototype-filter-label">签署状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部签署状态"
              value={signStatus}
              onChange={setSignStatus}
              options={cSignStatusOptions()}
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
      </div>
      <Tabs
        activeKey={activeTab}
        items={tabItems.map((item) => ({ key: item.key, label: item.label }))}
        onChange={(key) => {
          setActiveTab(key as "pending" | "signed");
          setSignStatus(undefined);
          setPage(1);
          setQueryKey((previous) => previous + 1);
        }}
      />
      <div className="crm-created-shortcut-bar">
        <div className="flex flex-wrap gap-2">
          <Button size="small" type={createdRangeKey === "all" ? "primary" : "default"} onClick={applyCreatedRangeAll}>
            全部
          </Button>
          {CREATED_RANGE_OPTIONS.map((option) => (
            <Button key={option.key} size="small" type={createdRangeKey === option.key ? "primary" : "default"} onClick={() => applyCreatedRangeShortcut(option.key)}>
              {option.label}
            </Button>
          ))}
        </div>
        <DatePicker.RangePicker
          className="crm-created-range-picker"
          value={createdRange}
          onChange={(value) => {
            setCreatedRangeKey(value ? undefined : "all");
            setCreatedRange(value as DateRangeValue);
          }}
          placeholder={["创建开始", "创建结束"]}
        />
        <div className="crm-created-shortcut-actions">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<CContractItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1960 }}
          onChange={handleTableChange}
        />
      </div>
      <Drawer
        open={Boolean(previewContract)}
        title="电子合同预览"
        width={940}
        extra={
          previewContract ? (
            <PermissionControl permission="crm:c-contract:download">
              <Button
                type="primary"
                icon={<Download size={16} />}
                loading={pdfDownloadingId === previewContract.id}
                onClick={() => void downloadPreviewPdf(previewContract)}
              >
                下载 PDF
              </Button>
            </PermissionControl>
          ) : null
        }
        onClose={() => setPreviewContract(null)}
      >
        <div
          className="contract-admin-preview-paper mx-auto min-h-[1123px] w-[794px] rounded-[4px] border border-slate-200 bg-white px-[72px] py-[74px] text-[16px] leading-8 text-slate-900 shadow-sm"
          dangerouslySetInnerHTML={{ __html: previewContract?.content || "" }}
        />
        <style>
          {`
            .contract-admin-preview-paper .contract-signature-result {
              display: inline-flex;
              align-items: center;
              vertical-align: middle;
            }
            .contract-admin-preview-paper .contract-signature-result img {
              width: 120px;
              height: auto;
              max-height: 48px;
              object-fit: contain;
            }
          `}
        </style>
      </Drawer>
      <ContractTemplateManager
        open={templateDrawerOpen}
        canUpdate={canUpdateTemplate}
        onClose={() => setTemplateDrawerOpen(false)}
      />
      <SignInitiationModal
        value={signInitiation}
        onClose={() => setSignInitiation(null)}
      />
      <ApprovalDetailDrawer
        open={approvalOpen}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalOpen(false)}
      />
    </div>
  );
}

export default CContractListPage;
