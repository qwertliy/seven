import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Form,
  Input,
  Modal,
  message,
  type TableColumnsType,
} from "antd";
import { useNavigate } from "react-router-dom";
import {
  createApprovalDefinition,
  fetchApprovalDefinitions,
  type ApprovalDefinitionFormPayload,
  type ApprovalDefinitionItem,
} from "@/api/approval";
import PermissionControl from "@/components/auth/PermissionControl";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import { formatDateTime } from "@/utils/date";

function DefinitionFormModal({
  open,
  loading,
  onCancel,
  onSubmit,
}: {
  open: boolean;
  loading: boolean;
  onCancel: () => void;
  onSubmit: (payload: ApprovalDefinitionFormPayload) => Promise<void>;
}) {
  const [form] = Form.useForm<ApprovalDefinitionFormPayload>();

  return (
    <Modal
      destroyOnHidden
      open={open}
      title="新增审批定义"
      onCancel={onCancel}
      confirmLoading={loading}
      onOk={async () => {
        const values = await form.validateFields();
        await onSubmit(values);
      }}
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{ bizType: "crm_contract", category: "crm" }}
      >
        <Form.Item
          label="定义编码"
          name="code"
          rules={[{ required: true, message: "请输入定义编码" }]}
        >
          <Input placeholder="例如 CONTRACT_APPROVAL" />
        </Form.Item>
        <Form.Item
          label="定义名称"
          name="name"
          rules={[{ required: true, message: "请输入定义名称" }]}
        >
          <Input placeholder="例如 合同审批" />
        </Form.Item>
        <Form.Item
          label="业务类型"
          name="bizType"
          rules={[{ required: true, message: "请选择业务类型" }]}
        >
          <Select
            searchMode="off"
            options={[
              { label: "合同审批", value: "crm_contract" },
              { label: "C端合同审批", value: "crm_c_contract" },
              { label: "免费服务审批", value: "crm_c_free_service" },
              { label: "供应商支出审批", value: "finance_supplier_expense" },
              { label: "费用审批", value: "finance_expense" },
            ]}
          />
        </Form.Item>
        <Form.Item
          label="分类"
          name="category"
          rules={[{ required: true, message: "请输入分类" }]}
        >
          <Input placeholder="例如 crm / finance" />
        </Form.Item>
        <Form.Item label="描述" name="description">
          <Input.TextArea rows={3} placeholder="请输入审批定义描述" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

/**
 * Render approval definition management page.
 */
function ApprovalDefinitionListPage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [items, setItems] = useState<ApprovalDefinitionItem[]>([]);
  const [keyword, setKeyword] = useState("");
  const [bizType, setBizType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [modalOpen, setModalOpen] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchApprovalDefinitions({
        keyword: keyword || undefined,
        bizType,
        status,
        page: 1,
        pageSize: 100,
      });
      setItems(response.items);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载审批定义失败"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  const columns: TableColumnsType<ApprovalDefinitionItem> = [
    {
      title: "定义名称",
      dataIndex: "name",
      width: 220,
      render: (value: string, record) => (
        <button
          className="text-left font-semibold text-slate-900 transition hover:text-sky-600"
          onClick={() =>
            navigate(`/approval/definitions/${record.id}/designer`)
          }
        >
          {value}
        </button>
      ),
    },
    { title: "定义编码", dataIndex: "code", width: 180 },
    {
      title: "业务类型",
      dataIndex: "bizTypeLabel",
      width: 140,
      render: (_, record) => record.bizTypeLabel || record.bizType || "-",
    },
    {
      title: "当前版本",
      dataIndex: "currentVersionNo",
      width: 120,
      render: (value?: number) => value || "-",
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => <ApprovalStatusTag status={value} />,
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 180,
      render: (value?: string) => formatDateTime(value),
    },
    {
      title: "描述",
      dataIndex: "description",
      render: (value?: string) => value || "-",
    },
    {
      title: "操作",
      key: "actions",
      width: 120,
      render: (_, record) => (
        <div className="flex flex-wrap gap-2">
          <Button
            size="small"
            onClick={() =>
              navigate(`/approval/definitions/${record.id}/designer`)
            }
          >
            设计流程
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="审批定义"
        actions={
          <PermissionControl permission="approval:definition:create">
            <Button
              type="primary"
              icon={<i className="bi bi-plus-lg" />}
              onClick={() => setModalOpen(true)}
            >
              新增审批定义
            </Button>
          </PermissionControl>
        }
      />

      <div className="prototype-filter-card">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="名称 / 编码"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={() => void loadData()}
            />
          </div>
          <div>
            <label className="prototype-filter-label">业务类型</label>
            <Select
              allowClear
              searchMode="off"
              value={bizType}
              onChange={setBizType}
              options={[
                { label: "合同审批", value: "crm_contract" },
                { label: "C端合同审批", value: "crm_c_contract" },
                { label: "免费服务审批", value: "crm_c_free_service" },
                { label: "供应商支出审批", value: "finance_supplier_expense" },
                { label: "费用审批", value: "finance_expense" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select
              allowClear
              searchMode="off"
              value={status}
              onChange={setStatus}
              options={[
                { label: "草稿", value: "DRAFT" },
                { label: "启用中", value: "ACTIVE" },
                { label: "已停用", value: "INACTIVE" },
              ]}
            />
          </div>
          <div className="flex items-end gap-3">
            <Button type="primary" onClick={() => void loadData()}>
              查询
            </Button>
            <Button
              onClick={() => {
                setKeyword("");
                setBizType(undefined);
                setStatus(undefined);
                void loadData();
              }}
            >
              重置
            </Button>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<ApprovalDefinitionItem>
          rowKey="id"
          className="prototype-ant-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={false}
          scroll={{ x: 1360 }}
        />
      </div>

      <DefinitionFormModal
        open={modalOpen}
        loading={submitting}
        onCancel={() => setModalOpen(false)}
        onSubmit={async (payload) => {
          setSubmitting(true);
          try {
            await createApprovalDefinition(payload);
            messageApi.success("审批定义已创建");
            setModalOpen(false);
            void loadData();
          } catch (error) {
            messageApi.error(
              error instanceof Error ? error.message : "创建失败"
            );
          } finally {
            setSubmitting(false);
          }
        }}
      />
    </div>
  );
}

export default ApprovalDefinitionListPage;

