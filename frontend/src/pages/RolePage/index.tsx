import { useEffect, useMemo, useState } from "react";
import { fetchRoles, type RoleListItem } from "../../api/auth";
import PermissionControl from "../../components/auth/PermissionControl";
import PageHeader from "../../components/PageHeader";
import StatusTag from "../../components/StatusTag";
import "../../styles/common.css";
import "./index.css";

const dataScopeLabelMap: Record<string, string> = {
  ALL: "全部数据",
  DEPT: "本部门数据",
  DEPT_AND_CHILD: "本部门及子部门",
  SELF: "本人数据",
  CUSTOM: "自定义数据权限",
};

function RolePage() {
  const [nameKeyword, setNameKeyword] = useState("");
  const [codeKeyword, setCodeKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [roles, setRoles] = useState<RoleListItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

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
      if (nameKeyword && !item.name.includes(nameKeyword.trim())) {
        return false;
      }

      if (codeKeyword && !item.code.includes(codeKeyword.trim())) {
        return false;
      }

      if (statusFilter && item.status !== statusFilter) {
        return false;
      }

      return true;
    });
  }, [codeKeyword, nameKeyword, roles, statusFilter]);

  const resetFilters = () => {
    setNameKeyword("");
    setCodeKeyword("");
    setStatusFilter("");
  };

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="角色管理"
        actions={
          <PermissionControl permission="auth:role:create">
            <button className="btn btn-primary btn-sm">
              <i className="bi bi-plus-lg" /> 新增角色
            </button>
          </PermissionControl>
        }
      />

      <div className="prototype-filter-card">
        <div className="row g-3 align-items-end">
          <div className="col-md-4 col-xl-3">
            <label className="prototype-filter-label">角色名称</label>
            <input
              className="form-control form-control-sm"
              placeholder="请输入角色名称"
              value={nameKeyword}
              onChange={(event) => setNameKeyword(event.target.value)}
            />
          </div>
          <div className="col-md-4 col-xl-3">
            <label className="prototype-filter-label">角色编码</label>
            <input
              className="form-control form-control-sm"
              placeholder="请输入角色编码"
              value={codeKeyword}
              onChange={(event) => setCodeKeyword(event.target.value)}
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
                <th>角色名称</th>
                <th>角色编码</th>
                <th>数据范围</th>
                <th>状态</th>
                <th>系统角色</th>
                <th>权限数</th>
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
              ) : filteredRoles.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-4 text-muted">
                    暂无符合条件的数据
                  </td>
                </tr>
              ) : (
                filteredRoles.map((row) => (
                  <tr key={row.id}>
                    <td>{row.name}</td>
                    <td>{row.code}</td>
                    <td>{dataScopeLabelMap[row.dataScope] ?? row.dataScope}</td>
                    <td>
                      <StatusTag
                        variant={row.status === "ACTIVE" ? "success" : "warning"}
                        label={row.status === "ACTIVE" ? "启用" : "禁用"}
                      />
                    </td>
                    <td>{row.isSystem ? "是" : "否"}</td>
                    <td>{row.permissionIds.length}</td>
                    <td>
                      <div className="d-flex gap-2 flex-wrap">
                        <PermissionControl permission="auth:role:update">
                          <button className="btn btn-light btn-sm">编辑</button>
                        </PermissionControl>
                        <PermissionControl permission="auth:role:assign-permissions">
                          <button className="btn btn-outline-secondary btn-sm">
                            分配权限
                          </button>
                        </PermissionControl>
                        <PermissionControl permission="auth:role:data-scope">
                          <button className="btn btn-outline-secondary btn-sm">
                            数据权限
                          </button>
                        </PermissionControl>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export default RolePage;
