import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Checkbox,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  message,
  type TableColumnsType,
} from "antd";
import {
  createUser,
  deleteUser,
  fetchDepartments,
  fetchPosts,
  fetchRoles,
  fetchUsers,
  resetUserPassword,
  updateUser,
  type DepartmentItem,
  type PostItem,
  type RoleListItem,
  type UserFormPayload,
  type UserListItem,
} from "../../api/auth";
import PermissionControl from "../../components/auth/PermissionControl";
import useAuth from "../../components/auth/useAuth";
import {
  canAccessUserRow,
  canResetUserPassword,
} from "../../components/auth/permission";
import PageHeader from "../../components/PageHeader";
import StatusTag from "../../components/StatusTag";
import "../../styles/common.css";
import "./index.css";

const statusLabelMap: Record<string, string> = {
  ACTIVE: "启用",
  DISABLED: "禁用",
};

function formatLoginAt(raw?: string) {
  if (!raw) return "-";
  try {
    return new Date(raw).toLocaleString("zh-CN", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return raw;
  }
}

type UserFormValues = {
  username: string;
  password: string;
  realName: string;
  phone: string;
  email: string;
  departmentId: string | undefined;
  postId: string | undefined;
  status: string;
  roleIds: number[];
};

function UserFormModal({
  mode,
  user,
  roles,
  departments,
  posts,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  user?: UserListItem;
  roles: RoleListItem[];
  departments: DepartmentItem[];
  posts: PostItem[];
  onClose: () => void;
  onSaved: (item: UserListItem) => void;
}) {
  const [form] = Form.useForm<UserFormValues>();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      let result: UserListItem;
      if (mode === "create") {
        const payload: UserFormPayload = {
          username: values.username.trim(),
          password: values.password,
          realName: values.realName.trim(),
          phone: values.phone?.trim() || undefined,
          email: values.email?.trim() || undefined,
          departmentId: values.departmentId
            ? Number(values.departmentId)
            : undefined,
          postId: values.postId ? Number(values.postId) : undefined,
          status: values.status,
          roleIds: values.roleIds ?? [],
        };
        const created = await createUser(payload);
        result = {
          id: created.id,
          username: created.username,
          realName: created.realName,
          phone: payload.phone,
          email: payload.email,
          departmentId: payload.departmentId,
          postId: payload.postId,
          status: payload.status,
          tokenVersion: 0,
          roleIds: payload.roleIds,
        };
      } else {
        const updated = await updateUser(user!.id, {
          realName: values.realName.trim(),
          phone: values.phone?.trim() || undefined,
          email: values.email?.trim() || undefined,
          departmentId: values.departmentId
            ? Number(values.departmentId)
            : undefined,
          postId: values.postId ? Number(values.postId) : undefined,
          status: values.status,
          roleIds: values.roleIds ?? [],
        });
        result = {
          id: user!.id,
          username: user!.username,
          realName: updated.realName,
          phone: values.phone?.trim() || undefined,
          email: values.email?.trim() || undefined,
          departmentId: values.departmentId
            ? Number(values.departmentId)
            : undefined,
          postId: values.postId ? Number(values.postId) : undefined,
          status: values.status,
          tokenVersion: user!.tokenVersion,
          lastLoginAt: user!.lastLoginAt,
          roleIds: values.roleIds ?? [],
        };
      }
      onSaved(result);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      form.setFields([
        {
          name: "realName",
          errors: [err instanceof Error ? err.message : "保存失败"],
        },
      ]);
    } finally {
      setIsSaving(false);
    }
  }

  const deptOptions = departments.map((d) => ({
    value: String(d.id),
    label: d.name,
  }));
  const postOptions = posts.map((p) => ({
    value: String(p.id),
    label: p.name,
  }));

  return (
    <Modal
      open
      title={mode === "create" ? "新增用户" : "编辑用户"}
      onCancel={onClose}
      width={600}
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
          username: user?.username ?? "",
          password: "",
          realName: user?.realName ?? "",
          phone: user?.phone ?? "",
          email: user?.email ?? "",
          departmentId: user?.departmentId?.toString() ?? undefined,
          postId: user?.postId?.toString() ?? undefined,
          status: user?.status ?? "ACTIVE",
          roleIds: user?.roleIds ?? [],
        }}
      >
        <div className="row g-0">
          {mode === "create" && (
            <div className="col-6 pe-2">
              <Form.Item
                name="username"
                label="用户名"
                rules={[{ required: true, message: "用户名不能为空" }]}
              >
                <Input placeholder="请输入用户名" />
              </Form.Item>
            </div>
          )}
          {mode === "create" && (
            <div className="col-6 ps-2">
              <Form.Item
                name="password"
                label="初始密码"
                rules={[
                  { required: true, message: "密码不能为空" },
                  { min: 6, message: "密码至少6位" },
                ]}
              >
                <Input.Password placeholder="至少6位" />
              </Form.Item>
            </div>
          )}
          <div className="col-6 pe-2">
            <Form.Item
              name="realName"
              label="姓名"
              rules={[{ required: true, message: "姓名不能为空" }]}
            >
              <Input placeholder="请输入真实姓名" />
            </Form.Item>
          </div>
          <div className="col-6 ps-2">
            <Form.Item name="phone" label="手机号">
              <Input placeholder="请输入手机号" />
            </Form.Item>
          </div>
          <div className="col-6 pe-2">
            <Form.Item name="email" label="邮箱">
              <Input placeholder="请输入邮箱" />
            </Form.Item>
          </div>
          <div className="col-6 ps-2">
            <Form.Item name="departmentId" label="所属部门">
              <Select placeholder="不限部门" allowClear options={deptOptions} />
            </Form.Item>
          </div>
          <div className="col-6 pe-2">
            <Form.Item name="postId" label="岗位">
              <Select placeholder="不限岗位" allowClear options={postOptions} />
            </Form.Item>
          </div>
          <div className="col-6 ps-2">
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
        <Form.Item name="roleIds" label="角色">
          <Checkbox.Group>
            <div className="user-role-checkboxes">
              {roles.map((r) => (
                <Checkbox key={r.id} value={r.id}>
                  {r.name}
                </Checkbox>
              ))}
            </div>
          </Checkbox.Group>
        </Form.Item>
      </Form>
    </Modal>
  );
}

function ResetPasswordModal({
  user,
  onClose,
  onSuccess,
}: {
  user: UserListItem;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [form] = Form.useForm();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      await resetUserPassword(user.id, values.newPassword);
      onSuccess();
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      form.setFields([
        {
          name: "newPassword",
          errors: [err instanceof Error ? err.message : "重置失败"],
        },
      ]);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Modal
      open
      title={`重置密码 — ${user.realName}`}
      onCancel={onClose}
      width={400}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={isSaving} onClick={handleSubmit}>
            确认重置
          </Button>
        </div>
      }
    >
      <Form form={form} layout="vertical">
        <Form.Item
          name="newPassword"
          label="新密码"
          rules={[
            { required: true, message: "请输入新密码" },
            { min: 6, message: "密码至少6位" },
          ]}
        >
          <Input.Password placeholder="至少6位" />
        </Form.Item>
        <Form.Item
          name="confirmPassword"
          label="确认密码"
          dependencies={["newPassword"]}
          rules={[
            { required: true, message: "请再次输入密码" },
            ({ getFieldValue }) => ({
              validator(_, value) {
                if (!value || getFieldValue("newPassword") === value) {
                  return Promise.resolve();
                }
                return Promise.reject(new Error("两次输入密码不一致"));
              },
            }),
          ]}
        >
          <Input.Password placeholder="再次输入新密码" />
        </Form.Item>
        <div style={{ fontSize: 12, color: "#9ca3af" }}>
          重置后该用户所有登录设备将自动退出，需重新登录。
        </div>
      </Form>
    </Modal>
  );
}

type UserModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; user: UserListItem }
  | { type: "resetPassword"; user: UserListItem }
  | { type: "delete"; user: UserListItem };

function UserPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const { user: currentUser } = useAuth();
  const [usernameKeyword, setUsernameKeyword] = useState("");
  const [realNameKeyword, setRealNameKeyword] = useState("");
  const [phoneKeyword, setPhoneKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [roles, setRoles] = useState<RoleListItem[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [posts, setPosts] = useState<PostItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [modal, setModal] = useState<UserModalState>({ type: "none" });
  const [isDeleting, setIsDeleting] = useState(false);
  const [page, setPage] = useState(1);

  useEffect(() => {
    async function loadData() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const [userData, roleData, departmentData, postData] =
          await Promise.all([
            fetchUsers(),
            fetchRoles(),
            fetchDepartments(),
            fetchPosts(),
          ]);
        setUsers(userData.items);
        setRoles(roleData);
        setDepartments(departmentData);
        setPosts(postData);
      } catch (error) {
        setErrorMessage(
          error instanceof Error ? error.message : "用户数据加载失败",
        );
      } finally {
        setIsLoading(false);
      }
    }
    loadData();
  }, []);

  const roleMap = useMemo(
    () => new Map(roles.map((item) => [item.id, item])),
    [roles],
  );
  const departmentMap = useMemo(
    () => new Map(departments.map((item) => [item.id, item.name])),
    [departments],
  );
  const postMap = useMemo(
    () => new Map(posts.map((item) => [item.id, item.name])),
    [posts],
  );

  const filteredUsers = useMemo(() => {
    return users.filter((item) => {
      if (usernameKeyword && !item.username.includes(usernameKeyword.trim())) {
        return false;
      }
      if (realNameKeyword && !item.realName.includes(realNameKeyword.trim())) {
        return false;
      }
      if (phoneKeyword && !(item.phone ?? "").includes(phoneKeyword.trim())) {
        return false;
      }
      if (statusFilter && item.status !== statusFilter) return false;
      return true;
    });
  }, [phoneKeyword, realNameKeyword, statusFilter, usernameKeyword, users]);

  const columns: TableColumnsType<UserListItem> = [
    {
      title: "用户名",
      dataIndex: "username",
      width: 140,
      fixed: "left",
    },
    {
      title: "姓名",
      dataIndex: "realName",
      width: 120,
    },
    {
      title: "手机号",
      dataIndex: "phone",
      width: 140,
      render: (value?: string) => value ?? "-",
    },
    {
      title: "所属部门",
      dataIndex: "departmentId",
      width: 160,
      render: (value?: number) =>
        value ? (departmentMap.get(value) ?? "-") : "-",
    },
    {
      title: "岗位",
      dataIndex: "postId",
      width: 140,
      render: (value?: number) => (value ? (postMap.get(value) ?? "-") : "-"),
    },
    {
      title: "角色",
      dataIndex: "roleIds",
      width: 220,
      render: (value: number[]) => {
        const roleNames = value
          .map((id) => roleMap.get(id)?.name)
          .filter(Boolean) as string[];
        return roleNames.join("、") || "-";
      },
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => (
        <StatusTag
          variant={value === "ACTIVE" ? "success" : "warning"}
          label={statusLabelMap[value] ?? value}
        />
      ),
    },
    {
      title: "最近登录",
      dataIndex: "lastLoginAt",
      width: 180,
      render: (value?: string) => formatLoginAt(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 220,
      fixed: "right",
      render: (_, row) => {
        const rowRoleCodes = row.roleIds
          .map((id) => roleMap.get(id)?.code)
          .filter(Boolean) as string[];
        const canEditRow = canAccessUserRow(currentUser, {
          id: row.id,
          roleCodes: rowRoleCodes,
          status: row.status,
        });
        const canResetRow = canResetUserPassword(currentUser, {
          id: row.id,
          roleCodes: rowRoleCodes,
        });

        return (
          <div className="prototype-table-actions">
            <PermissionControl permission="auth:user:update">
              <Button
                size="small"
                color="default"
                variant="filled"
                disabled={!canEditRow}
                onClick={() =>
                  canEditRow && setModal({ type: "edit", user: row })
                }
              >
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:user:reset-password">
              <Button
                size="small"
                color="default"
                variant="filled"
                disabled={!canResetRow}
                onClick={() =>
                  canResetRow &&
                  setModal({ type: "resetPassword", user: row })
                }
              >
                重置密码
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:user:delete">
              <Button
                size="small"
                color="danger"
                variant="filled"
                disabled={row.id === currentUser?.id}
                title={row.id === currentUser?.id ? "不能删除当前登录用户" : ""}
                onClick={() =>
                  row.id !== currentUser?.id &&
                  setModal({ type: "delete", user: row })
                }
              >
                删除
              </Button>
            </PermissionControl>
          </div>
        );
      },
    },
  ];

  const resetFilters = () => {
    setUsernameKeyword("");
    setRealNameKeyword("");
    setPhoneKeyword("");
    setStatusFilter("");
    setPage(1);
  };

  function handleUserSaved(saved: UserListItem) {
    setUsers((prev) => {
      const idx = prev.findIndex((u) => u.id === saved.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = saved;
        return next;
      }
      return [...prev, saved];
    });
    setModal({ type: "none" });
    messageApi.success(
      modal.type === "create" ? "用户创建成功" : "用户保存成功",
    );
  }

  async function handleDeleteConfirm() {
    if (modal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deleteUser(modal.user.id);
      setUsers((prev) => prev.filter((u) => u.id !== modal.user.id));
      setModal({ type: "none" });
      messageApi.success("用户已删除");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="用户管理"
        actions={
          <Space size={8} wrap>
            <PermissionControl permission="auth:user:export">
              <Button icon={<i className="bi bi-download" />}>
                导出
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:user:create">
              <Button
                type="primary"
                icon={<i className="bi bi-person-plus" />}
                onClick={() => setModal({ type: "create" })}
              >
                新增用户
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="prototype-filter-card">
        <div className="row g-3 align-items-end">
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">用户名</label>
            <Input
              placeholder="请输入用户名"
              allowClear
              value={usernameKeyword}
              onChange={(event) => {
                setUsernameKeyword(event.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">姓名</label>
            <Input
              placeholder="请输入姓名"
              allowClear
              value={realNameKeyword}
              onChange={(event) => {
                setRealNameKeyword(event.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">手机号</label>
            <Input
              placeholder="请输入手机号"
              allowClear
              value={phoneKeyword}
              onChange={(event) => {
                setPhoneKeyword(event.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">状态</label>
            <Select
              placeholder="全部状态"
              allowClear
              value={statusFilter || undefined}
              onChange={(value) => {
                setStatusFilter(value ?? "");
                setPage(1);
              }}
              options={[
                { value: "ACTIVE", label: "启用" },
                { value: "DISABLED", label: "禁用" },
              ]}
            />
          </div>
          <div className="col-md-6 col-xl-4">
            <label className="prototype-filter-label">操作</label>
            <Space size={8} wrap>
              <Button type="primary" onClick={() => setPage(1)}>
                <i className="bi bi-search" /> 查询
              </Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space>
          </div>
        </div>
      </div>

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      <div className="prototype-table-card">
        <Table<UserListItem>
          className="prototype-ant-table"
          rowKey="id"
          columns={columns}
          dataSource={filteredUsers}
          loading={isLoading}
          scroll={{ x: 1520 }}
          pagination={{
            current: page,
            pageSize: 10,
            total: filteredUsers.length,
            showSizeChanger: false,
            showTotal: (total, range) =>
              `第 ${range[0]}-${range[1]} 条，共 ${total} 位用户`,
            onChange: (nextPage) => setPage(nextPage),
          }}
          locale={{ emptyText: "暂无符合条件的数据" }}
        />
      </div>

      {modal.type === "create" && (
        <UserFormModal
          mode="create"
          roles={roles}
          departments={departments}
          posts={posts}
          onClose={() => setModal({ type: "none" })}
          onSaved={handleUserSaved}
        />
      )}

      {modal.type === "edit" && (
        <UserFormModal
          mode="edit"
          user={modal.user}
          roles={roles}
          departments={departments}
          posts={posts}
          onClose={() => setModal({ type: "none" })}
          onSaved={handleUserSaved}
        />
      )}

      {modal.type === "resetPassword" && (
        <ResetPasswordModal
          user={modal.user}
          onClose={() => setModal({ type: "none" })}
          onSuccess={() => {
            setModal({ type: "none" });
            messageApi.success("密码重置成功，用户需重新登录");
          }}
        />
      )}

      <Modal
        open={modal.type === "delete"}
        title="删除用户"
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
            确认删除用户{" "}
            <strong>
              「{modal.user.realName}（{modal.user.username}）」
            </strong>
            ？此操作不可撤销。
          </div>
        )}
      </Modal>
    </div>
  );
}

export default UserPage;
