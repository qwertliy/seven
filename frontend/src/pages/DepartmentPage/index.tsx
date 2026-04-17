import { type Key, useEffect, useMemo, useState } from "react";
import {
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  message,
  type TableColumnsType,
} from "antd";
import { useNavigate } from "react-router-dom";
import {
  createDepartment,
  deleteDepartment,
  fetchDepartments,
  fetchUsers,
  updateDepartment,
  type DepartmentItem,
  type UserListItem,
} from "../../api/auth";
import PermissionControl from "../../components/auth/PermissionControl";
import PageHeader from "../../components/PageHeader";
import StatusTag from "../../components/StatusTag";
import "../../styles/common.css";
import "./index.css";

type DeptNode = DepartmentItem & { children: DeptNode[] };

function buildTree(flat: DepartmentItem[]): DeptNode[] {
  const map = new Map<number, DeptNode>();
  flat.forEach((d) => map.set(d.id, { ...d, children: [] }));
  const roots: DeptNode[] = [];
  flat.forEach((d) => {
    if (d.parentId != null && map.has(d.parentId)) {
      map.get(d.parentId)!.children.push(map.get(d.id)!);
    } else {
      roots.push(map.get(d.id)!);
    }
  });
  return roots;
}

function DeptFormModal({
  mode,
  dept,
  departments,
  users,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  dept?: DepartmentItem;
  departments: DepartmentItem[];
  users: UserListItem[];
  onClose: () => void;
  onSaved: (saved: DepartmentItem) => void;
}) {
  const [form] = Form.useForm();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      let result: DepartmentItem;
      const leaderUser = users.find((u) => u.id === Number(values.leaderId));
      const payload = {
        name: values.name.trim(),
        parentId: values.parentId ? Number(values.parentId) : undefined,
        leader: leaderUser?.realName || values.leader?.trim() || undefined,
        leaderId: values.leaderId ? Number(values.leaderId) : undefined,
        phone: values.phone?.trim() || undefined,
        sort: values.sort ?? 0,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      if (mode === "create") {
        result = await createDepartment({
          ...payload,
          code: values.code.trim(),
        });
      } else {
        result = await updateDepartment(dept!.id, payload);
      }
      onSaved(result);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      form.setFields([
        {
          name: "name",
          errors: [err instanceof Error ? err.message : "保存失败"],
        },
      ]);
    } finally {
      setIsSaving(false);
    }
  }

  const parentOptions = departments
    .filter((d) => d.id !== dept?.id)
    .map((d) => ({ value: String(d.id), label: d.name }));

  const userOptions = users.map((u) => ({
    value: String(u.id),
    label: u.realName + (u.username ? ` (${u.username})` : ""),
  }));

  return (
    <Modal
      open
      title={mode === "create" ? "新增部门" : "编辑部门"}
      onCancel={onClose}
      width={540}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={isSaving} onClick={handleSubmit}>
            确认保存
          </Button>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          code: dept?.code ?? "",
          name: dept?.name ?? "",
          parentId: dept?.parentId?.toString() ?? undefined,
          leaderId: dept?.leaderId?.toString() ?? undefined,
          leader: dept?.leader ?? "",
          phone: dept?.phone ?? "",
          sort: dept?.sort ?? 0,
          status: dept?.status ?? "ACTIVE",
          remark: dept?.remark ?? "",
        }}
      >
        <div className="row g-0" style={{ gap: 0 }}>
          {mode === "create" && (
            <div className="col-6 pe-2">
              <Form.Item
                name="code"
                label="部门编码"
                rules={[{ required: true, message: "部门编码不能为空" }]}
              >
                <Input placeholder="如：MARKET_DEPT" />
              </Form.Item>
            </div>
          )}
          <div className={mode === "create" ? "col-6 ps-2" : "col-12"}>
            <Form.Item
              name="name"
              label="部门名称"
              rules={[{ required: true, message: "部门名称不能为空" }]}
            >
              <Input placeholder="请输入部门名称" />
            </Form.Item>
          </div>
        </div>
        <div className="row g-0">
          <div className="col-6 pe-2">
            <Form.Item name="parentId" label="上级部门">
              <Select
                placeholder="无（顶级部门）"
                allowClear
                options={parentOptions}
              />
            </Form.Item>
          </div>
          <div className="col-6 ps-2">
            <Form.Item name="leaderId" label="部门负责人">
              <Select
                placeholder="请选择负责人"
                allowClear
                showSearch
                filterOption={(input, option) =>
                  (option?.label ?? "")
                    .toLowerCase()
                    .includes(input.toLowerCase())
                }
                options={userOptions}
              />
            </Form.Item>
          </div>
        </div>
        <div className="row g-0">
          <div className="col-6 pe-2">
            <Form.Item name="phone" label="联系电话">
              <Input placeholder="请输入联系电话" />
            </Form.Item>
          </div>
          <div className="col-3 ps-2 pe-2">
            <Form.Item name="sort" label="排序">
              <InputNumber style={{ width: "100%" }} min={0} />
            </Form.Item>
          </div>
          <div className="col-3 ps-2">
            <Form.Item name="status" label="状态">
              <Select
                options={[
                  { value: "ACTIVE", label: "启用" },
                  { value: "DISABLED", label: "禁用" },
                ]}
              />
            </Form.Item>
          </div>
        </div>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="备注（选填）" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

type ModalState =
  | { type: "none" }
  | { type: "create"; parentId?: number }
  | { type: "edit"; dept: DepartmentItem }
  | { type: "delete"; dept: DepartmentItem };

function DepartmentPage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [modal, setModal] = useState<ModalState>({ type: "none" });
  const [isDeleting, setIsDeleting] = useState(false);
  const [expandedRowKeys, setExpandedRowKeys] = useState<Key[]>([]);

  useEffect(() => {
    async function loadData() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const [deptData, userData] = await Promise.all([
          fetchDepartments(),
          fetchUsers(),
        ]);
        setDepartments(deptData);
        setUsers(userData.items);
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : "数据加载失败");
      } finally {
        setIsLoading(false);
      }
    }
    loadData();
  }, []);

  const tree = useMemo(() => buildTree(departments), [departments]);

  useEffect(() => {
    setExpandedRowKeys(departments.map((item) => item.id));
  }, [departments]);

  const columns: TableColumnsType<DeptNode> = [
    {
      title: "部门名称",
      dataIndex: "name",
      width: 260,
      render: (value: string) => (
        <div className="dept-tree-name">
          <i className="bi bi-building dept-tree-icon" />
          <span>{value}</span>
        </div>
      ),
    },
    {
      title: "编码",
      dataIndex: "code",
      width: 180,
      render: (value: string) => <span className="text-muted">{value}</span>,
    },
    {
      title: "负责人",
      dataIndex: "leader",
      width: 140,
      render: (value?: string) => value ?? "-",
    },
    {
      title: "联系电话",
      dataIndex: "phone",
      width: 150,
      render: (value?: string) => value ?? "-",
    },
    {
      title: "排序",
      dataIndex: "sort",
      width: 100,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => (
        <StatusTag
          variant={value === "ACTIVE" ? "success" : "warning"}
          label={value === "ACTIVE" ? "启用" : "禁用"}
        />
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 240,
      fixed: "right",
      render: (_, node) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="auth:department:create">
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={<i className="bi bi-plus" />}
              onClick={() => setModal({ type: "create", parentId: node.id })}
            >
              子部门
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:department:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setModal({ type: "edit", dept: node })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:department:delete">
            <Button
              size="small"
              color="danger"
              variant="filled"
              onClick={() => setModal({ type: "delete", dept: node })}
            >
              删除
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  function handleSaved(saved: DepartmentItem) {
    setDepartments((prev) => {
      const idx = prev.findIndex((d) => d.id === saved.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = saved;
        return next;
      }
      return [...prev, saved];
    });
    setModal({ type: "none" });
    messageApi.success(
      modal.type === "create" ? "部门创建成功" : "部门保存成功",
    );
  }

  async function handleDeleteConfirm() {
    if (modal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deleteDepartment(modal.dept.id);
      setDepartments((prev) => prev.filter((d) => d.id !== modal.dept.id));
      setModal({ type: "none" });
      messageApi.success("部门已删除");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  const createInitialDept =
    modal.type === "create" && modal.parentId
      ? departments.find((d) => d.id === modal.parentId)
      : undefined;

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="部门管理"
        actions={
          <Space size={8} wrap>
            <PermissionControl permission="auth:post">
              <Button
                icon={<i className="bi bi-briefcase" />}
                onClick={() => navigate("/auth/posts")}
              >
                岗位管理
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:department:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => setModal({ type: "create" })}
              >
                新增部门
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      <div className="prototype-table-card">
        <Table<DeptNode>
          className="prototype-ant-table prototype-dept-table"
          rowKey="id"
          columns={columns}
          dataSource={tree}
          loading={isLoading}
          pagination={false}
          scroll={{ x: 1160 }}
          expandable={{
            expandedRowKeys,
            onExpandedRowsChange: (keys) => setExpandedRowKeys([...keys]),
          }}
          locale={{ emptyText: "暂无部门数据" }}
        />
      </div>

      {(modal.type === "create" || modal.type === "edit") && (
        <DeptFormModal
          mode={modal.type}
          dept={
            modal.type === "edit"
              ? modal.dept
              : createInitialDept
                ? ({
                    ...createInitialDept,
                    id: 0,
                    code: "",
                    name: "",
                    parentId: modal.parentId,
                  } as DepartmentItem)
                : undefined
          }
          departments={departments}
          users={users}
          onClose={() => setModal({ type: "none" })}
          onSaved={handleSaved}
        />
      )}

      <Modal
        open={modal.type === "delete"}
        title="删除部门"
        onCancel={() => setModal({ type: "none" })}
        width={400}
        footer={
          <div className="d-flex gap-2 justify-content-end">
            <Button onClick={() => setModal({ type: "none" })}>取消</Button>
            <Button
              danger
              type="primary"
              loading={isDeleting}
              onClick={handleDeleteConfirm}
            >
              确认删除
            </Button>
          </div>
        }
      >
        {modal.type === "delete" && (
          <div style={{ fontSize: 14, color: "#374151" }}>
            确认删除部门 <strong>「{modal.dept.name}」</strong>
            ？请确保该部门下无子部门及用户。
          </div>
        )}
      </Modal>
    </div>
  );
}

export default DepartmentPage;
