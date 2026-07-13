import { useEffect, useState } from "react";
import { Button, Input, Modal, Space, message, type TableColumnsType } from "antd";
import { Search, UserPlus } from "lucide-react";
import {
  fetchRoleUsers,
  type DepartmentItem,
  type RoleListItem,
  type UserListItem,
} from "@/api/auth";
import PermissionControl from "@/components/auth/PermissionControl";
import DataTable from "@/components/DataTable";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import Select from "@/components/Select";
import PullRoleUsersModal from "../PullRoleUsersModal";

type RoleUsersModalProps = {
  role: RoleListItem;
  departments: DepartmentItem[];
  open: boolean;
  onClose: () => void;
  onChanged: () => void;
};

const USER_STATUS_LABEL: Record<string, string> = {
  ACTIVE: "启用",
  DISABLED: "禁用",
};

function toProfileUser(user: UserListItem) {
  return {
    id: user.id,
    name: user.realName,
    username: user.username,
    avatar: user.avatar,
    phone: user.phone,
    email: user.email,
    companyName: user.companyName,
    departmentName: user.departmentName,
    postName: user.postName,
    feishuOpenId: user.feishuOpenId,
    feishuUserId: user.feishuUserId,
    feishuBindingStatus: user.feishuBindingStatus,
  };
}

/**
 * Show users attached to a role and provide the pull-user entry.
 */
function RoleUsersModal({
  role,
  departments,
  open,
  onClose,
  onChanged,
}: RoleUsersModalProps) {
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [total, setTotal] = useState(role.userCount);
  const [pullOpen, setPullOpen] = useState(false);

  async function loadUsers() {
    setLoading(true);
    try {
      const data = await fetchRoleUsers(role.id, {
        keyword: keyword.trim() || undefined,
        status: status || undefined,
        page,
        pageSize: 10,
      });
      setUsers(data.items);
      setTotal(data.total);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "角色用户加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!open) return;
    void loadUsers();
  }, [open, role.id, keyword, status, page]);

  useEffect(() => {
    if (!open) return;
    setKeyword("");
    setStatus("");
    setPage(1);
    setTotal(role.userCount);
  }, [open, role.id, role.userCount]);

  function handlePulled() {
    setPullOpen(false);
    setPage(1);
    void loadUsers();
    onChanged();
  }

  const columns: TableColumnsType<UserListItem> = [
    {
      title: "用户",
      dataIndex: "realName",
      width: 180,
      fixed: "left",
      render: (_value, user) => (
        <UserProfilePopover user={toProfileUser(user)} showSubtitle />
      ),
    },
    { title: "用户名", dataIndex: "username", width: 140 },
    {
      title: "手机号",
      dataIndex: "phone",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "部门",
      dataIndex: "departmentName",
      width: 180,
      render: (value?: string) => value || "-",
    },
    {
      title: "岗位",
      dataIndex: "postName",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <StatusTag
          variant={value === "ACTIVE" ? "success" : "warning"}
          label={USER_STATUS_LABEL[value] ?? value}
        />
      ),
    },
  ];

  return (
    <>
      <Modal
        open={open}
        title={`角色用户 - ${role.name}`}
        width={960}
        onCancel={onClose}
        footer={<Button onClick={onClose}>关闭</Button>}
        destroyOnClose
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <Space wrap>
            <Input
              allowClear
              prefix={<Search size={15} />}
              placeholder="搜索姓名、用户名、手机号"
              value={keyword}
              onChange={(event) => {
                setKeyword(event.target.value);
                setPage(1);
              }}
              className="w-[260px]"
            />
            <Select
              allowClear
              searchMode="off"
              placeholder="用户状态"
              value={status || undefined}
              onChange={(value) => {
                setStatus(value ?? "");
                setPage(1);
              }}
              className="w-[130px]"
              options={[
                { value: "ACTIVE", label: "启用" },
                { value: "DISABLED", label: "禁用" },
              ]}
            />
            <span className="text-sm text-slate-500">共 {total} 名用户</span>
          </Space>
          <PermissionControl permission="auth:role:pull-users">
            <Button
              type="primary"
              icon={<UserPlus size={16} />}
              onClick={() => setPullOpen(true)}
            >
              拉取用户
            </Button>
          </PermissionControl>
        </div>
        <DataTable<UserListItem>
          rowKey="id"
          columns={columns}
          dataSource={users}
          loading={loading}
          size="small"
          pagination={{
            current: page,
            pageSize: 10,
            total,
            showSizeChanger: false,
            onChange: (nextPage) => setPage(nextPage),
          }}
        />
      </Modal>
      {pullOpen ? (
        <PullRoleUsersModal
          open={pullOpen}
          role={role}
          departments={departments}
          onClose={() => setPullOpen(false)}
          onPulled={handlePulled}
        />
      ) : null}
    </>
  );
}

export default RoleUsersModal;
