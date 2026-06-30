import { useCallback, useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Avatar,
  Button,
  Checkbox,
  Col,
  Descriptions,
  Empty,
  Form,
  Image,
  Input,
  Modal,
  Row,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import type { FileAsset } from "@/api/storage";
import {
  createUser,
  deleteUser,
  fetchUserAiPhoneDetail,
  fetchCompanies,
  fetchDepartments,
  fetchPosts,
  fetchRoles,
  fetchUserPage,
  resetUserPassword,
  syncFeishuUsers,
  updateUser,
  type AiPhoneUserDetail,
  type CompanyItem,
  type DepartmentItem,
  type PostItem,
  type RoleListItem,
  type UserFormPayload,
  type UserListItem,
} from "@/api/auth";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import {
  canAccessUserRow,
  canResetUserPassword,
} from "@/components/auth/permission";
import PageHeader from "@/components/PageHeader";
import ImageAssetField from "@/components/ImageAssetField";
import StatusTag from "@/components/StatusTag";
import "@/styles/common.css";
import "./index.css";
import Select from "@/components/Select";
import { formatDateTime } from "@/utils/date";

const statusLabelMap: Record<string, string> = {
  ACTIVE: "启用",
  DISABLED: "禁用",
};

const DEFAULT_PAGE_SIZE = 10;

type UserListFilters = {
  username: string;
  realName: string;
  phone: string;
  companyId?: number;
  departmentId?: number;
  postId?: number;
  status: string;
};

function emptyUserListFilters(): UserListFilters {
  return {
    username: "",
    realName: "",
    phone: "",
    status: "",
  };
}

type UserFormValues = {
  username: string;
  password: string;
  realName: string;
  avatarFiles: FileAsset[];
  phone: string;
  email: string;
  wechat: string;
  wechatQrCodeUrl: FileAsset[];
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

  function toFileAssets(url?: string): FileAsset[] {
    if (!url) {
      return [];
    }
    return [{ name: "图片", key: url, url }];
  }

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
          avatar: values.avatarFiles?.[0]?.url || values.avatarFiles?.[0]?.key || undefined,
          phone: values.phone?.trim() || undefined,
          email: values.email?.trim() || undefined,
          wechat: values.wechat?.trim() || undefined,
          wechatQrCodeUrl: values.wechatQrCodeUrl?.[0]?.url || values.wechatQrCodeUrl?.[0]?.key || undefined,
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
          avatar: created.avatar,
          phone: payload.phone,
          email: payload.email,
          wechat: payload.wechat,
          wechatQrCodeUrl: payload.wechatQrCodeUrl,
          companyId: created.companyId,
          companyName: created.companyName,
          departmentId: payload.departmentId,
          postId: payload.postId,
          postName: created.postName,
          status: payload.status,
          tokenVersion: 0,
          roleIds: payload.roleIds,
        };
      } else {
        const updated = await updateUser(user!.id, {
          realName: values.realName.trim(),
          avatar: values.avatarFiles?.[0]?.url || values.avatarFiles?.[0]?.key || undefined,
          phone: values.phone?.trim() || undefined,
          email: values.email?.trim() || undefined,
          wechat: values.wechat?.trim() || undefined,
          wechatQrCodeUrl: values.wechatQrCodeUrl?.[0]?.url || values.wechatQrCodeUrl?.[0]?.key || undefined,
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
          avatar: updated.avatar,
          phone: values.phone?.trim() || undefined,
          email: values.email?.trim() || undefined,
          wechat: values.wechat?.trim() || undefined,
          wechatQrCodeUrl: values.wechatQrCodeUrl?.[0]?.url || values.wechatQrCodeUrl?.[0]?.key || undefined,
          companyId: updated.companyId,
          companyName: updated.companyName,
          departmentId: values.departmentId
            ? Number(values.departmentId)
            : undefined,
          postId: values.postId ? Number(values.postId) : undefined,
          postName: updated.postName,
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
      width={820}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={mode === "create" ? "auth:user:create" : "auth:user:update"}>
            <Button type="primary" loading={isSaving} onClick={handleSubmit}>
              确认保存
            </Button>
          </PermissionControl>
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
          avatarFiles: toFileAssets(user?.avatar),
          phone: user?.phone ?? "",
          email: user?.email ?? "",
          wechat: user?.wechat ?? "",
          wechatQrCodeUrl: toFileAssets(user?.wechatQrCodeUrl),
          departmentId: user?.departmentId?.toString() ?? undefined,
          postId: user?.postId?.toString() ?? undefined,
          status: user?.status ?? "ACTIVE",
          roleIds: user?.roleIds ?? [],
        }}
      >
        <Row gutter={16}>
          {mode === "create" && (
            <Col xs={24} md={12}>
              <Form.Item
                name="username"
                label="用户名"
                rules={[{ required: true, message: "用户名不能为空" }]}
              >
                <Input placeholder="请输入用户名" />
              </Form.Item>
            </Col>
          )}
          {mode === "create" && (
            <Col xs={24} md={12}>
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
            </Col>
          )}
          <Col xs={24} md={12}>
            <Form.Item
              name="realName"
              label="姓名"
              rules={[{ required: true, message: "姓名不能为空" }]}
            >
              <Input placeholder="请输入真实姓名" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="phone" label="手机号">
              <Input placeholder="请输入手机号" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="email" label="邮箱">
              <Input placeholder="请输入邮箱" />
            </Form.Item>
          </Col>
          <Col xs={24}>
            <div className="user-form-section">
              <div className="user-form-section-header">
                <div>
                  <div className="user-form-section-title">微信信息</div>
                  <div className="user-form-section-desc">用于学员联系教学老师，可按需维护微信号和二维码图片</div>
                </div>
              </div>
              <Row gutter={12}>
                <Col xs={24}>
                  <Form.Item
                    name="wechat"
                    label="微信号"
                    rules={[
                      { max: 100, message: "微信号不能超过100个字符" },
                    ]}
                  >
                    <Input placeholder="请输入微信号" />
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item name="wechatQrCodeUrl" label="微信二维码图片" className="mb-0">
                    <ImageAssetField bizType="auth/user/wechat-qr" label="上传微信二维码" visibility="PUBLIC" />
                  </Form.Item>
                </Col>
              </Row>
            </div>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="avatarFiles" label="头像">
              <ImageAssetField
                bizType="auth/user/avatar"
                label="上传头像"
                visibility="PUBLIC"
              />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="departmentId" label="所属部门">
              <Select placeholder="不限部门" allowClear options={deptOptions} />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="postId" label="岗位">
              <Select placeholder="不限岗位" allowClear options={postOptions} />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="status" label="状态">
              <Select
                searchMode="off"
                options={[
                  { value: "ACTIVE", label: "启用" },
                  { value: "DISABLED", label: "禁用" },
                ]}
              />
            </Form.Item>
          </Col>
        </Row>
        <Form.Item name="roleIds" label="角色">
          <Checkbox.Group className="user-role-checkboxes">
            {roles.map((r) => (
              <Checkbox key={r.id} value={r.id} className="user-role-checkbox-item">
                {r.name}
              </Checkbox>
            ))}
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
          <PermissionControl permission="auth:user:reset-password">
            <Button type="primary" loading={isSaving} onClick={handleSubmit}>
              确认重置
            </Button>
          </PermissionControl>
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
  | { type: "aiPhone"; user: UserListItem }
  | { type: "resetPassword"; user: UserListItem }
  | { type: "delete"; user: UserListItem };

function AiPhoneDetailModal({
  user,
  onClose,
}: {
  user: UserListItem;
  onClose: () => void;
}) {
  const [detail, setDetail] = useState<AiPhoneUserDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

  useEffect(() => {
    let mounted = true;
    async function loadDetail() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const data = await fetchUserAiPhoneDetail(user.id);
        if (mounted) {
          setDetail(data);
        }
      } catch (error) {
        if (mounted) {
          setErrorMessage(
            error instanceof Error ? error.message : "AI手机信息加载失败"
          );
        }
      } finally {
        if (mounted) {
          setIsLoading(false);
        }
      }
    }
    loadDetail();
    return () => {
      mounted = false;
    };
  }, [user.id]);

  const aiUser = detail?.aiUser;

  return (
    <Modal
      open
      title={`AI手机客户信息 — ${user.realName}`}
      onCancel={onClose}
      width={680}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>关闭</Button>
        </div>
      }
    >
      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}
      {isLoading ? (
        <div className="ai-phone-loading">正在加载AI手机员工信息...</div>
      ) : aiUser ? (
        <Descriptions column={{ xs: 1, sm: 1, md: 2 }} bordered size="small">
          <Descriptions.Item label="本系统用户">
            {detail?.localUser.realName ?? user.realName}
          </Descriptions.Item>
          <Descriptions.Item label="绑定手机号">
            {detail?.matchedMobile || user.phone || "-"}
          </Descriptions.Item>
          <Descriptions.Item label="AI手机员工姓名">
            {aiUser.employeeName || "-"}
          </Descriptions.Item>
          <Descriptions.Item label="员工ID">
            {aiUser.employeeId ?? "-"}
          </Descriptions.Item>
          <Descriptions.Item label="APP账号">
            {aiUser.appAccount || "-"}
          </Descriptions.Item>
          <Descriptions.Item label="APP昵称">
            {aiUser.appNickName || "-"}
          </Descriptions.Item>
          <Descriptions.Item label="职务">
            {aiUser.position || "-"}
          </Descriptions.Item>
          <Descriptions.Item label="所属部门">
            {aiUser.department || "-"}
          </Descriptions.Item>
          <Descriptions.Item label="手机号">
            {aiUser.mobile || "-"}
          </Descriptions.Item>
          <Descriptions.Item label="状态">
            <StatusTag
              variant={aiUser.status === 1 ? "success" : "warning"}
              label={aiUser.statusText || "未知"}
            />
          </Descriptions.Item>
        </Descriptions>
      ) : (
        <Empty description={detail?.message || "未找到AI手机员工信息"} />
      )}
    </Modal>
  );
}

function UserPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const { user: currentUser } = useAuth();
  const [draftFilters, setDraftFilters] = useState<UserListFilters>(() =>
    emptyUserListFilters()
  );
  const [appliedFilters, setAppliedFilters] = useState<UserListFilters>(() =>
    emptyUserListFilters()
  );
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [roles, setRoles] = useState<RoleListItem[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [posts, setPosts] = useState<PostItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [modal, setModal] = useState<UserModalState>({ type: "none" });
  const [isDeleting, setIsDeleting] = useState(false);
  const [isSyncingFeishu, setIsSyncingFeishu] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);

  const loadUsers = useCallback(
    async (
      nextPage: number,
      nextPageSize: number,
      filters: UserListFilters
    ) => {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const data = await fetchUserPage({
          username: filters.username.trim() || undefined,
          realName: filters.realName.trim() || undefined,
          phone: filters.phone.trim() || undefined,
          companyId: filters.companyId,
          departmentId: filters.departmentId,
          postId: filters.postId,
          status: filters.status || undefined,
          page: nextPage,
          pageSize: nextPageSize,
        });
        setUsers(data.items);
        setTotal(data.total);
        setPage(data.page);
        setPageSize(data.pageSize);
      } catch (error) {
        setErrorMessage(
          error instanceof Error ? error.message : "用户数据加载失败"
        );
      } finally {
        setIsLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    async function loadData() {
      setErrorMessage("");
      try {
        const [companyData, roleData, departmentData, postData] =
          await Promise.all([
            fetchCompanies(),
            fetchRoles(),
            fetchDepartments(),
            fetchPosts(),
          ]);
        setCompanies(companyData);
        setRoles(roleData);
        setDepartments(departmentData);
        setPosts(postData);
      } catch (error) {
        setErrorMessage(
          error instanceof Error ? error.message : "用户基础数据加载失败"
        );
      }
    }
    loadData();
  }, []);

  useEffect(() => {
    void loadUsers(1, DEFAULT_PAGE_SIZE, emptyUserListFilters());
  }, [loadUsers]);

  const companyMap = useMemo(
    () => new Map(companies.map((item) => [item.id, item.name])),
    [companies]
  );
  const roleMap = useMemo(
    () => new Map(roles.map((item) => [item.id, item])),
    [roles]
  );
  const departmentMap = useMemo(
    () => new Map(departments.map((item) => [item.id, item])),
    [departments]
  );
  const postMap = useMemo(
    () => new Map(posts.map((item) => [item.id, item])),
    [posts]
  );

  const departmentOptions = useMemo(
    () =>
      departments
        .filter(
          (item) =>
            !draftFilters.companyId || item.companyId === draftFilters.companyId
        )
        .map((item) => ({ value: item.id, label: item.name })),
    [departments, draftFilters.companyId]
  );

  const postOptions = useMemo(
    () => posts.map((item) => ({ value: item.id, label: item.name })),
    [posts]
  );

  const columns: TableColumnsType<UserListItem> = [
    {
      title: "头像",
      dataIndex: "avatar",
      width: 80,
      fixed: "left",
      render: (value: string | undefined, row) => (
        <Avatar src={value} className="user-table-avatar">
          {row.realName?.slice(0, 1) ?? row.username?.slice(0, 1) ?? "用"}
        </Avatar>
      ),
    },
    { title: "用户名", dataIndex: "username", width: 140, fixed: "left" },
    { title: "姓名", dataIndex: "realName", width: 96, fixed: "left" },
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
        value ? departmentMap.get(value)?.name ?? "-" : "-",
    },
    {
      title: "岗位",
      dataIndex: "postId",
      width: 140,
      render: (value?: number, row?: UserListItem) =>
        row?.postName ?? (value ? postMap.get(value)?.name ?? "-" : "-"),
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
      title: "公司",
      dataIndex: "companyId",
      width: 240,
      render: (value?: number, row?: UserListItem) =>
        row?.companyName ?? (value ? companyMap.get(value) ?? "-" : "-"),
    },
    {
      title: "微信号",
      dataIndex: "wechat",
      width: 150,
      render: (value?: string) => value || "-",
    },
    {
      title: "微信二维码",
      dataIndex: "wechatQrCodeUrl",
      width: 120,
      render: (value?: string) =>
        value ? (
          <Image
            src={value}
            alt="微信二维码"
            width={44}
            height={44}
            className="rounded-[8px] object-cover"
          />
        ) : (
          "-"
        ),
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
      title: "飞书绑定",
      dataIndex: "feishuBindingStatus",
      width: 140,
      render: (value?: string, row?: UserListItem) => {
        const bound = Boolean(row?.feishuOpenId || row?.feishuUserId);
        return (
          <StatusTag
            variant={bound ? "success" : "info"}
            label={bound ? "已绑定" : value === "ACTIVE" ? "已绑定" : "未绑定"}
          />
        );
      },
    },
    {
      title: "最近登录",
      dataIndex: "lastLoginAt",
      width: 180,
      render: (value?: string) => formatDateTime(value),
    },
    {
      title: "飞书同步时间",
      dataIndex: "feishuLastSyncedAt",
      width: 180,
      render: (value?: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 340,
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
            {canEditRow ? (
              <PermissionControl permission="auth:user:update">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => setModal({ type: "edit", user: row })}
                >
                  编辑
                </Button>
              </PermissionControl>
            ) : null}
            <PermissionControl permission="auth:user:ai-phone">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => setModal({ type: "aiPhone", user: row })}
              >
                AI手机系统管理
              </Button>
            </PermissionControl>
            {canResetRow ? (
              <PermissionControl permission="auth:user:reset-password">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => setModal({ type: "resetPassword", user: row })}
                >
                  重置密码
                </Button>
              </PermissionControl>
            ) : null}
            {row.id !== currentUser?.id ? (
              <PermissionControl permission="auth:user:delete">
                <Button
                  size="small"
                  color="danger"
                  variant="filled"
                  onClick={() => setModal({ type: "delete", user: row })}
                >
                  删除
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        );
      },
    },
  ];

  const resetFilters = () => {
    const nextFilters = emptyUserListFilters();
    setDraftFilters(nextFilters);
    setAppliedFilters(nextFilters);
    void loadUsers(1, pageSize, nextFilters);
  };

  function handleSearch() {
    const nextFilters = { ...draftFilters };
    setAppliedFilters(nextFilters);
    void loadUsers(1, pageSize, nextFilters);
  }

  function handleUserSaved() {
    setModal({ type: "none" });
    messageApi.success(
      modal.type === "create" ? "用户创建成功" : "用户保存成功"
    );
    void loadUsers(modal.type === "create" ? 1 : page, pageSize, appliedFilters);
  }

  async function handleDeleteConfirm() {
    if (modal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deleteUser(modal.user.id);
      setModal({ type: "none" });
      messageApi.success("用户已删除");
      const nextPage = users.length <= 1 && page > 1 ? page - 1 : page;
      void loadUsers(nextPage, pageSize, appliedFilters);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  async function handleSyncFeishu() {
    setIsSyncingFeishu(true);
    setErrorMessage("");
    try {
      const result = await syncFeishuUsers();
      void loadUsers(page, pageSize, appliedFilters);
      messageApi.success(
        `飞书同步完成，共 ${result.total} 人；新增 ${
          result.createdUsers
        } 人，补绑 ${result.createdBindings + result.updatedBindings} 条`
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "飞书同步失败");
    } finally {
      setIsSyncingFeishu(false);
    }
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="用户管理"
        actions={
          <Space size={8} wrap>
            <PermissionControl permission="auth:user:sync-feishu">
              <Button
                loading={isSyncingFeishu}
                icon={<i className="bi bi-cloud-download" />}
                onClick={handleSyncFeishu}
              >
                同步飞书用户
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:user:export">
              <Button icon={<i className="bi bi-download" />}>导出</Button>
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
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-6 gap-3 items-end">
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">用户名</label>
            <Input
              placeholder="请输入用户名"
              allowClear
              value={draftFilters.username}
              onChange={(event) => {
                setDraftFilters((prev) => ({
                  ...prev,
                  username: event.target.value,
                }));
              }}
              onPressEnter={handleSearch}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">姓名</label>
            <Input
              placeholder="请输入姓名"
              allowClear
              value={draftFilters.realName}
              onChange={(event) => {
                setDraftFilters((prev) => ({
                  ...prev,
                  realName: event.target.value,
                }));
              }}
              onPressEnter={handleSearch}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">手机号</label>
            <Input
              placeholder="请输入手机号"
              allowClear
              value={draftFilters.phone}
              onChange={(event) => {
                setDraftFilters((prev) => ({
                  ...prev,
                  phone: event.target.value,
                }));
              }}
              onPressEnter={handleSearch}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">状态</label>
            <Select
              searchMode="off"
              placeholder="全部状态"
              allowClear
              value={draftFilters.status || undefined}
              onChange={(value) => {
                setDraftFilters((prev) => ({
                  ...prev,
                  status: value ?? "",
                }));
              }}
              options={[
                { value: "ACTIVE", label: "启用" },
                { value: "DISABLED", label: "禁用" },
              ]}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">公司</label>
            <Select
              placeholder="全部公司"
              allowClear
              value={draftFilters.companyId}
              onChange={(value) => {
                setDraftFilters((prev) => ({
                  ...prev,
                  companyId: value,
                  departmentId: undefined,
                }));
              }}
              options={companies.map((item) => ({
                value: item.id,
                label: item.name,
              }))}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">部门</label>
            <Select
              placeholder="全部部门"
              allowClear
              value={draftFilters.departmentId}
              onChange={(value) => {
                setDraftFilters((prev) => ({
                  ...prev,
                  departmentId: value,
                }));
              }}
              options={departmentOptions}
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">岗位</label>
            <Select
              placeholder="全部岗位"
              allowClear
              value={draftFilters.postId}
              onChange={(value) => {
                setDraftFilters((prev) => ({
                  ...prev,
                  postId: value,
                }));
              }}
              options={postOptions}
            />
          </div>
          <div className="xl:col-span-2">
            <label className="prototype-filter-label">操作</label>
            <Space size={8} wrap>
              <Button type="primary" onClick={handleSearch}>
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
        <DataTable<UserListItem>
          className="prototype-ant-table"
          rowKey="id"
          columns={columns}
          dataSource={users}
          loading={isLoading}
          scroll={{ x: 2440 }}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: false,
            showTotal: (total, range) =>
              `第 ${range[0]}-${range[1]} 条，共 ${total} 位用户`,
            onChange: (nextPage, nextPageSize) => {
              void loadUsers(
                nextPage,
                nextPageSize || DEFAULT_PAGE_SIZE,
                appliedFilters
              );
            },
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

      {modal.type === "aiPhone" && (
        <AiPhoneDetailModal
          user={modal.user}
          onClose={() => setModal({ type: "none" })}
        />
      )}

      {modal.type === "resetPassword" && (
        <ResetPasswordModal
          user={modal.user}
          onClose={() => setModal({ type: "none" })}
          onSuccess={() => {
            setModal({ type: "none" });
            messageApi.success("密码重置成功，用户需重新登录");
            void loadUsers(page, pageSize, appliedFilters);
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
            <PermissionControl permission="auth:user:delete">
              <Button
                danger
                type="primary"
                loading={isDeleting}
                onClick={handleDeleteConfirm}
              >
                确认删除
              </Button>
            </PermissionControl>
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



