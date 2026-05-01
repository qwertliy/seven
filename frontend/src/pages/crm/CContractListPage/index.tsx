import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Drawer,
  Form,
  Input,
  Modal,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import { submitBizApproval } from "@/api/approval";
import {
  fetchCCrmMetaOptions,
  fetchCContracts,
  fetchCContractTemplate,
  signCContract,
  updateCContractTemplate,
  type CContractItem,
  type CContractTemplateItem,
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
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import {
  cContractStatusOptions,
  cSignStatusOptions,
  dateTimeOrDash,
  enumLabel,
  textOrDash,
  userOptions,
} from "../cCrmShared";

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
  const [ownerId, setOwnerId] = useState<number>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [previewContract, setPreviewContract] = useState<CContractItem | null>(
    null,
  );
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [templateOpen, setTemplateOpen] = useState(false);
  const [templateLoading, setTemplateLoading] = useState(false);
  const [template, setTemplate] = useState<CContractTemplateItem | null>(null);
  const [templateForm] = Form.useForm<{
    templateName: string;
    content: string;
    status: string;
    remark?: string;
  }>();

  const loadMeta = async () => {
    try {
      const meta = await fetchCCrmMetaOptions();
      setUsers(meta.customerUsers);
      setOwnerScopeType(meta.customerOwnerScopeType);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败",
      );
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCContracts({
        keyword: keyword || undefined,
        status,
        signStatus,
        ownerId: ownerScopeType === "SELF" ? undefined : ownerId,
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
  }, [page, pageSize, queryKey, ownerScopeType]);

  const openTemplate = async () => {
    setTemplateOpen(true);
    setTemplateLoading(true);
    try {
      const response = await fetchCContractTemplate();
      setTemplate(response);
      templateForm.setFieldsValue({
        templateName: response.templateName,
        content: response.content,
        status: response.status,
        remark: response.remark,
      });
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载合同模板失败",
      );
    } finally {
      setTemplateLoading(false);
    }
  };

  const submitTemplate = async () => {
    setTemplateLoading(true);
    try {
      const values = await templateForm.validateFields();
      const response = await updateCContractTemplate(values);
      setTemplate(response);
      messageApi.success("合同模板已保存");
      setTemplateOpen(false);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存模板失败");
    } finally {
      setTemplateLoading(false);
    }
  };

  const columns: TableColumnsType<CContractItem> = useMemo(
    () => [
      { title: "合同编号", dataIndex: "contractNo", fixed: "left", width: 270 },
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
        title: "客户姓名",
        dataIndex: "customerName",
        width: 120,
        render: textOrDash,
      },
      { title: "手机号", dataIndex: "phone", width: 140, render: textOrDash },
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
        width: 120,
        render: textOrDash,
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
        width: 300,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setPreviewContract(record)}
            >
              预览
            </Button>
            <Button
              size="small"
              color="default"
              variant="filled"
              disabled={!record.approvalSummary?.instance?.id}
              onClick={() => {
                if (!record.approvalSummary?.instance?.id) return;
                setApprovalInstanceId(record.approvalSummary.instance.id);
                setApprovalOpen(true);
              }}
            >
              审批详情
            </Button>
            <PermissionControl permission="crm:c-contract:submit-approval">
              <Tooltip
                title={
                  record.approvalSummary?.canSubmit === false
                    ? "当前合同不可重复提交审批"
                    : undefined
                }
              >
                <Button
                  size="small"
                  type="primary"
                  disabled={
                    record.approvalSummary?.canSubmit === false ||
                    record.status === "APPROVED" ||
                    record.status === "ACTIVE"
                  }
                  onClick={async () => {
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
                  }}
                >
                  提交审批
                </Button>
              </Tooltip>
            </PermissionControl>
            <PermissionControl permission="crm:c-contract:sign">
              <Button
                size="small"
                disabled={
                  record.status !== "APPROVED" || record.signStatus === "SIGNED"
                }
                onClick={async () => {
                  try {
                    await signCContract(record.id);
                    messageApi.success("合同已签署");
                    void loadData();
                  } catch (error) {
                    messageApi.error(
                      error instanceof Error ? error.message : "签署失败",
                    );
                  }
                }}
              >
                签署
              </Button>
            </PermissionControl>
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
    setSignStatus(undefined);
    setOwnerId(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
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
              onClick={openTemplate}
            >
              电子合同模板
            </Button>
          </PermissionControl>
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="合同总数" />
        <MetricCard
          value={`${stats.pendingReview}`}
          label="待审批"
          accent="text-amber-600"
        />
        <MetricCard
          value={`${stats.approved}`}
          label="已通过"
          accent="text-emerald-600"
        />
        <MetricCard
          value={`${stats.signed}`}
          label="已签署"
          accent="text-blue-600"
        />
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
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>
            查询
          </Button>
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
          scroll={{ x: 1900 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer
        open={Boolean(previewContract)}
        title="电子合同预览"
        width={720}
        onClose={() => setPreviewContract(null)}
      >
        <div className="whitespace-pre-wrap rounded-[8px] border border-slate-200 bg-slate-50 p-5 text-sm leading-7 text-slate-700">
          {previewContract?.content}
        </div>
      </Drawer>
      <Modal
        destroyOnHidden
        open={templateOpen}
        width={840}
        title="电子合同模板"
        confirmLoading={templateLoading}
        onCancel={() => setTemplateOpen(false)}
        onOk={canUpdateTemplate ? submitTemplate : undefined}
        okText="保存"
        okButtonProps={{ disabled: !template || !canUpdateTemplate }}
      >
        <Form
          form={templateForm}
          layout="vertical"
          onKeyDown={submitOnEnter(submitTemplate)}
        >
          <Form.Item
            label="模板名称"
            name="templateName"
            rules={[{ required: true, message: "请输入模板名称" }]}
          >
            <Input />
          </Form.Item>
          <Form.Item
            label="模板内容"
            name="content"
            rules={[{ required: true, message: "请输入模板内容" }]}
          >
            <Input.TextArea rows={12} />
          </Form.Item>
          <Form.Item label="状态" name="status">
            <Select
              searchMode="off"
              options={[
                { label: "启用", value: "ACTIVE" },
                { label: "停用", value: "DISABLED" },
              ]}
            />
          </Form.Item>
          <Form.Item label="备注" name="remark">
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
      </Modal>
      <ApprovalDetailDrawer
        open={approvalOpen}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalOpen(false)}
      />
    </div>
  );
}

export default CContractListPage;
