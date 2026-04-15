import { useEffect, useMemo, useState } from "react";
import {
  fetchDepartments,
  fetchPosts,
  fetchRoles,
  fetchUsers,
  type DepartmentItem,
  type PostItem,
  type RoleListItem,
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

function UserPage() {
  const { user } = useAuth();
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

      if (statusFilter && item.status !== statusFilter) {
        return false;
      }

      return true;
    });
  }, [phoneKeyword, realNameKeyword, statusFilter, usernameKeyword, users]);

  const resetFilters = () => {
    setUsernameKeyword("");
    setRealNameKeyword("");
    setPhoneKeyword("");
    setStatusFilter("");
  };

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="用户管理"
        actions={
          <>
            <PermissionControl permission="auth:user:export">
              <button className="btn btn-outline-secondary btn-sm">
                <i className="bi bi-download" /> 导出
              </button>
            </PermissionControl>
            <PermissionControl permission="auth:user:create">
              <button className="btn btn-primary btn-sm">
                <i className="bi bi-person-plus" /> 新增用户
              </button>
            </PermissionControl>
          </>
        }
      />

      <div className="prototype-filter-card">
        <div className="row g-3 align-items-end">
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">用户名</label>
            <input
              className="form-control form-control-sm"
              placeholder="请输入用户名"
              value={usernameKeyword}
              onChange={(event) => setUsernameKeyword(event.target.value)}
            />
          </div>
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">姓名</label>
            <input
              className="form-control form-control-sm"
              placeholder="请输入姓名"
              value={realNameKeyword}
              onChange={(event) => setRealNameKeyword(event.target.value)}
            />
          </div>
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">手机号</label>
            <input
              className="form-control form-control-sm"
              placeholder="请输入手机号"
              value={phoneKeyword}
              onChange={(event) => setPhoneKeyword(event.target.value)}
            />
          </div>
          <div className="col-md-4 col-xl-2">
            <label className="prototype-filter-label">状态</label>
            <select
              className="form-select form-select-sm"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
            >
              <option value="">全部状态</option>
              <option value="ACTIVE">启用</option>
              <option value="DISABLED">禁用</option>
            </select>
          </div>
          <div className="col-md-4 col-xl-2 d-flex gap-2">
            <button className="btn btn-primary btn-sm w-100">
              <i className="bi bi-search" /> 查询
            </button>
            <button
              className="btn btn-outline-secondary btn-sm w-100"
              onClick={resetFilters}
            >
              重置
            </button>
          </div>
        </div>
      </div>

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      <div className="prototype-table-card">
        <div className="table-responsive">
          <table className="table prototype-table align-middle mb-0">
            <thead>
              <tr>
                <th>用户名</th>
                <th>姓名</th>
                <th>手机号</th>
                <th>所属部门</th>
                <th>岗位</th>
                <th>角色</th>
                <th>状态</th>
                <th>最近登录</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr>
                  <td colSpan={9} className="text-center py-4 text-muted">
                    数据加载中...
                  </td>
                </tr>
              ) : filteredUsers.length === 0 ? (
                <tr>
                  <td colSpan={9} className="text-center py-4 text-muted">
                    暂无符合条件的数据
                  </td>
                </tr>
              ) : (
                filteredUsers.map((row) => {
                  const roleNames = row.roleIds
                    .map((id) => roleMap.get(id)?.name)
                    .filter(Boolean) as string[];
                  const rowRoleCodes = row.roleIds
                    .map((id) => roleMap.get(id)?.code)
                    .filter(Boolean) as string[];
                  const canEditRow = canAccessUserRow(user, {
                    id: row.id,
                    roleCodes: rowRoleCodes,
                    status: row.status,
                  });
                  const canResetRow = canResetUserPassword(user, {
                    id: row.id,
                    roleCodes: rowRoleCodes,
                  });

                  return (
                    <tr key={row.id}>
                      <td>{row.username}</td>
                      <td>{row.realName}</td>
                      <td>{row.phone ?? "-"}</td>
                      <td>
                        {row.departmentId
                          ? (departmentMap.get(row.departmentId) ?? "-")
                          : "-"}
                      </td>
                      <td>
                        {row.postId ? (postMap.get(row.postId) ?? "-") : "-"}
                      </td>
                      <td>{roleNames.join("、") || "-"}</td>
                      <td>
                        <StatusTag
                          variant={
                            row.status === "ACTIVE" ? "success" : "warning"
                          }
                          label={statusLabelMap[row.status] ?? row.status}
                        />
                      </td>
                      <td>Token版本 {row.tokenVersion}</td>
                      <td>
                        <div className="d-flex gap-2 flex-wrap">
                          <PermissionControl permission="auth:user:update">
                            <button
                              className="btn btn-light btn-sm"
                              disabled={!canEditRow}
                            >
                              编辑
                            </button>
                          </PermissionControl>
                          <PermissionControl permission="auth:user:reset-password">
                            <button
                              className="btn btn-outline-secondary btn-sm"
                              disabled={!canResetRow}
                            >
                              重置密码
                            </button>
                          </PermissionControl>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        <div className="prototype-pagination">
          <span>共 {filteredUsers.length} 条</span>
          <span>当前按按钮级权限与行级权限渲染操作</span>
        </div>
      </div>
    </div>
  );
}

export default UserPage;
