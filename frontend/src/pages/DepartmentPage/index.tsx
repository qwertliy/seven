import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Select, message } from "antd";
import {
  createDepartment,
  deleteDepartment,
  fetchDepartments,
  updateDepartment,
  type DepartmentItem,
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
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  dept?: DepartmentItem;
  departments: DepartmentItem[];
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
      const payload = {
        name: values.name.trim(),
        parentId: values.parentId ? Number(values.parentId) : undefined,
        leader: values.leader?.trim() || undefined,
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
            <Form.Item name="leader" label="负责人">
              <Input placeholder="请输入负责人姓名" />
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

function DeptTreeRow({
  node,
  depth,
  departments,
  onEdit,
  onDelete,
  onAddChild,
}: {
  node: DeptNode;
  depth: number;
  departments: DepartmentItem[];
  onEdit: (dept: DepartmentItem) => void;
  onDelete: (dept: DepartmentItem) => void;
  onAddChild: (parentId: number) => void;
}) {
  const [expanded, setExpanded] = useState(true);
  const hasChildren = node.children.length > 0;

  return (
    <>
      <tr>
        <td>
          <div className="dept-tree-name" style={{ paddingLeft: depth * 24 }}>
            {hasChildren ? (
              <button
                className="dept-expand-btn"
                onClick={() => setExpanded(!expanded)}
              >
                <i
                  className={`bi ${expanded ? "bi-caret-down-fill" : "bi-caret-right-fill"}`}
                />
              </button>
            ) : (
              <span className="dept-expand-placeholder" />
            )}
            <i className="bi bi-building dept-tree-icon" />
            <span>{node.name}</span>
          </div>
        </td>
        <td className="text-muted" style={{ fontSize: 12 }}>
          {node.code}
        </td>
        <td>{node.leader ?? "-"}</td>
        <td>{node.phone ?? "-"}</td>
        <td>{node.sort}</td>
        <td>
          <StatusTag
            variant={node.status === "ACTIVE" ? "success" : "warning"}
            label={node.status === "ACTIVE" ? "启用" : "禁用"}
          />
        </td>
        <td>
          <div className="d-flex gap-2">
            <PermissionControl permission="auth:department:create">
              <Button
                size="small"
                icon={<i className="bi bi-plus" />}
                onClick={() => onAddChild(node.id)}
              >
                子部门
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:department:update">
              <Button size="small" onClick={() => onEdit(node)}>
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:department:delete">
              <Button size="small" danger onClick={() => onDelete(node)}>
                删除
              </Button>
            </PermissionControl>
          </div>
        </td>
      </tr>
      {expanded &&
        node.children.map((child) => (
          <DeptTreeRow
            key={child.id}
            node={child}
            depth={depth + 1}
            departments={departments}
            onEdit={onEdit}
            onDelete={onDelete}
            onAddChild={onAddChild}
          />
        ))}
    </>
  );
}

function DepartmentPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [modal, setModal] = useState<ModalState>({ type: "none" });
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    async function loadData() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const data = await fetchDepartments();
        setDepartments(data);
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : "数据加载失败");
      } finally {
        setIsLoading(false);
      }
    }
    loadData();
  }, []);

  const tree = useMemo(() => buildTree(departments), [departments]);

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
          <PermissionControl permission="auth:department:create">
            <Button
              type="primary"
              size="small"
              icon={<i className="bi bi-plus-lg" />}
              onClick={() => setModal({ type: "create" })}
            >
              新增部门
            </Button>
          </PermissionControl>
        }
      />

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      <div className="prototype-table-card">
        <div className="table-responsive">
          <table className="table prototype-table align-middle mb-0">
            <thead>
              <tr>
                <th style={{ minWidth: 200 }}>部门名称</th>
                <th>编码</th>
                <th>负责人</th>
                <th>联系电话</th>
                <th>排序</th>
                <th>状态</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr>
                  <td colSpan={7} className="text-center py-4 text-muted">
                    数据加载中...
                  </td>
                </tr>
              ) : tree.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-4 text-muted">
                    暂无部门数据
                  </td>
                </tr>
              ) : (
                tree.map((node) => (
                  <DeptTreeRow
                    key={node.id}
                    node={node}
                    depth={0}
                    departments={departments}
                    onEdit={(dept) => setModal({ type: "edit", dept })}
                    onDelete={(dept) => setModal({ type: "delete", dept })}
                    onAddChild={(parentId) =>
                      setModal({ type: "create", parentId })
                    }
                  />
                ))
              )}
            </tbody>
          </table>
        </div>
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
