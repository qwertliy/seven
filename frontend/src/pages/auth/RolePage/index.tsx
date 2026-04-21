import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Input,
  Space,
  Table,
  type TableColumnsType,
} from "antd";
import { fetchRoles, type RoleListItem } from "@/api/auth";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import "@/styles/common.css";
import "./index.css";
import Select from "@/components/Select";

const dataScopeLabelMap: Record<string, string> = {
  ALL: "全部数据",
  DEPT: "本部门相关数据",
  DEPT_AND_CHILD: "本部门及子部门相关数据",
  SELF: "与本人相关数据",
  CUSTOM: "自定义数据权限",
  NONE: "无权限",
};

function RolePage() {
  const [nameKeyword, setNameKeyword] = useState("");
  const [codeKeyword, setCodeKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [roles, setRoles] = useState<RoleListItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    async function loadRoles() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const roleData = await fetchRoles();
        setRoles(roleData);
      } catch (error) {
        setErrorMessage(
          error instanceof Error ? error.message : "角色数据加载失败",
        );
      } finally {
        setIsLoading(false);
      }
    }
    loadRoles();
  }, []);

  const filteredRoles = useMemo(() => {
    return roles.filter((item) => {
      if (nameKeyword && !item.name.includes(nameKeyword.trim())) return false;
      if (codeKeyword && !item.code.includes(codeKeyword.trim())) return false;
      if (statusFilter && item.status !== statusFilter) return false;
      return true;
    });
  }, [codeKeyword, nameKeyword, roles, statusFilter]);

  const columns: TableColumnsType<RoleListItem> = [
    {
      title: "角色名称",
      dataIndex: "name",
      width: 180,
    },
    {
      title: "角色编码",
      dataIndex: "code",
      width: 180,
      render: (value: string) => <span className="text-muted">{value}</span>,
    },
    {
      title: "数据范围",
      dataIndex: "dataScope",
      width: 180,
      render: (value: string) => dataScopeLabelMap[value] ?? value,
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
      title: "系统角色",
      dataIndex: "isSystem",
      width: 120,
      render: (value: boolean) => (value ? "是" : "否"),
    },
    {
      title: "权限数",
      dataIndex: "permissionIds",
      width: 120,
      render: (value: number[]) => value.length,
    },
    {
      title: "操作",
      key: "actions",
      width: 220,
      fixed: "right",
      render: () => (
        <div className="prototype-table-actions">
          <PermissionControl permission="auth:role:update">
            <Button size="small" color="default" variant="filled">
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:role:assign-permissions">
            <Button size="small" color="default" variant="filled">
              分配权限
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:role:set-data-permission">
            <Button size="small" color="default" variant="filled">
              数据权限
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const resetFilters = () => {
    setNameKeyword("");
    setCodeKeyword("");
    setStatusFilter("");
    setPage(1);
  };

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="角色管理"
        actions={
          <PermissionControl permission="auth:role:create">
            <Button
              type="primary"
              icon={<i className="bi bi-plus-lg" />}
            >
              新增角色
            </Button>
          </PermissionControl>
        }
      />

      <div className="prototype-filter-card">
        <div className="row g-3 align-items-end">
          <div className="col-md-6 col-xl-3">
            <label className="prototype-filter-label">角色名称</label>
            <Input
              placeholder="请输入角色名称"
              allowClear
              value={nameKeyword}
              onChange={(event) => {
                setNameKeyword(event.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="col-md-6 col-xl-3">
            <label className="prototype-filter-label">角色编码</label>
            <Input
              placeholder="请输入角色编码"
              allowClear
              value={codeKeyword}
              onChange={(event) => {
                setCodeKeyword(event.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">状态</label>
            <Select
              searchMode="off"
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
        <Table<RoleListItem>
          className="prototype-ant-table"
          rowKey="id"
          columns={columns}
          dataSource={filteredRoles}
          loading={isLoading}
          scroll={{ x: 1120 }}
          pagination={{
            current: page,
            pageSize: 10,
            total: filteredRoles.length,
            showSizeChanger: false,
            showTotal: (total, range) =>
              `第 ${range[0]}-${range[1]} 条，共 ${total} 条角色`,
            onChange: (nextPage) => setPage(nextPage),
          }}
          locale={{ emptyText: "暂无符合条件的数据" }}
        />
      </div>
    </div>
  );
}

export default RolePage;
