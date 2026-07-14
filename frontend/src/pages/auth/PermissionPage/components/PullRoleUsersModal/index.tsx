import { useEffect, useMemo, useState } from "react";
import { Button, Input, Modal, Tree, message, type TableColumnsType } from "antd";
import { Search, UserPlus } from "lucide-react";
import {
  fetchRoleAvailableUsers,
  pullRoleUsers,
  type DepartmentItem,
  type RoleListItem,
  type UserListItem,
} from "@/api/auth";
import DataTable from "@/components/DataTable";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import Select from "@/components/Select";

type PullRoleUsersModalProps = {
  role: RoleListItem;
  departments: DepartmentItem[];
  open: boolean;
  onClose: () => void;
  onPulled: (addedCount: number) => void;
};

type DeptNode = DepartmentItem & { children: DeptNode[] };

const USER_STATUS_LABEL: Record<string, string> = {
  ACTIVE: "启用",
  DISABLED: "禁用",
};

function buildDeptTree(flat: DepartmentItem[]): DeptNode[] {
  const map = new Map<number, DeptNode>();
  flat.forEach((item) => {
    map.set(item.id, { ...item, children: [] });
  });
  const roots: DeptNode[] = [];
  flat.forEach((item) => {
    const node = map.get(item.id);
    if (!node) return;
    if (item.parentId != null && map.has(item.parentId)) {
      map.get(item.parentId)!.children.push(node);
    } else {
      roots.push(node);
    }
  });
  return roots;
}

function deptTreeToDataNodes(tree: DeptNode[]) {
  return tree.map((node) => ({
    key: node.id,
    title: node.name,
    children: deptTreeToDataNodes(node.children),
  }));
}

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
 * Select users outside the role by organization tree and attach them in batch.
 */
function PullRoleUsersModal({
  role,
  departments,
  open,
  onClose,
  onPulled,
}: PullRoleUsersModalProps) {
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedDepartmentId, setSelectedDepartmentId] = useState<number>();
  const [selectedUserIds, setSelectedUserIds] = useState<number[]>([]);

  const deptTree = useMemo(() => buildDeptTree(departments), [departments]);
  const treeData = useMemo(() => deptTreeToDataNodes(deptTree), [deptTree]);

  async function loadUsers() {
    if (!selectedDepartmentId) {
      setUsers([]);
      setTotal(0);
      setSelectedUserIds([]);
      return;
    }
    setLoading(true);
    try {
      const data = await fetchRoleAvailableUsers(role.id, {
        keyword: keyword.trim() || undefined,
        status: status || undefined,
        departmentId: selectedDepartmentId,
        includeChildren: true,
        page,
        pageSize: 10,
      });
      setUsers(data.items);
      setTotal(data.total);
      setSelectedUserIds(data.items.map((item) => item.id));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "可拉取用户加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!open) return;
    void loadUsers();
  }, [open, role.id, keyword, status, selectedDepartmentId, page]);

  useEffect(() => {
    if (!open) return;
    setKeyword("");
    setStatus("");
    setPage(1);
    setSelectedDepartmentId(undefined);
    setSelectedUserIds([]);
  }, [open, role.id]);

  async function handleSubmit() {
    if (!selectedDepartmentId) {
      message.warning("请选择需要拉取用户的组织");
      return;
    }
    setSaving(true);
    try {
      const result = await pullRoleUsers(role.id, {
        userIds: selectedUserIds,
        departmentIds: [selectedDepartmentId],
        includeChildren: true,
      });
      message.success(`已拉取 ${result.addedCount} 名用户`);
      onPulled(result.addedCount);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "拉取用户失败");
    } finally {
      setSaving(false);
    }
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
    <Modal
      open={open}
      title={`拉取用户 - ${role.name}`}
      width={1080}
      onCancel={onClose}
      destroyOnClose
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <Button
            type="primary"
            icon={<UserPlus size={16} />}
            loading={saving}
            onClick={handleSubmit}
          >
            确认拉取
          </Button>
        </div>
      }
    >
      <div className="grid gap-4 md:grid-cols-[280px_minmax(0,1fr)]">
        <div className="min-h-[460px] rounded-[8px] border border-slate-200 bg-slate-50 p-3">
          <div className="mb-3 text-sm font-semibold text-slate-800">组织结构</div>
          <Tree
            defaultExpandAll
            treeData={treeData}
            selectedKeys={selectedDepartmentId ? [selectedDepartmentId] : []}
            onSelect={(keys) => {
              const nextId = Number(keys[0]);
              setSelectedDepartmentId(Number.isFinite(nextId) ? nextId : undefined);
              setSelectedUserIds([]);
              setPage(1);
            }}
          />
        </div>
        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Input
              allowClear
              prefix={<Search size={15} />}
              placeholder="搜索姓名、用户名、手机号"
              value={keyword}
              onChange={(event) => {
                setKeyword(event.target.value);
                setPage(1);
              }}
              className="max-w-[280px]"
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
            <span className="text-sm text-slate-500">
              {selectedDepartmentId ? `当前组织可拉取 ${total} 人，当前页已选 ${selectedUserIds.length} 人` : "请选择左侧组织"}
            </span>
          </div>
          <DataTable<UserListItem>
            rowKey="id"
            columns={columns}
            dataSource={users}
            loading={loading}
            size="small"
            rowSelection={{
              selectedRowKeys: selectedUserIds,
              preserveSelectedRowKeys: true,
              onChange: (keys) => {
                setSelectedUserIds(keys.map((key) => Number(key)));
              },
            }}
            pagination={{
              current: page,
              pageSize: 10,
              total,
              showSizeChanger: false,
              onChange: (nextPage) => setPage(nextPage),
            }}
          />
        </div>
      </div>
    </Modal>
  );
}

export default PullRoleUsersModal;
