import PageHeader from "../../components/PageHeader";
import "../../styles/common.css";
import "./index.css";

function PermissionPage() {
  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="权限管理"
        actions={
          <>
            <button className="btn btn-outline-secondary btn-sm">
              <i className="bi bi-person-plus" /> 新增用户
            </button>
            <button className="btn btn-primary btn-sm">
              <i className="bi bi-plus-lg" /> 新增角色
            </button>
          </>
        }
      />

      <div className="prototype-tab-nav prototype-card mb-4">
        <div className="prototype-tab-item active">角色管理</div>
        <div className="prototype-tab-item">用户管理</div>
        <div className="prototype-tab-item">数据权限</div>
      </div>

      <div className="prototype-role-card">
        <div className="prototype-role-header">
          <div>
            <div className="prototype-role-name">总经理</div>
            <div className="prototype-role-desc">
              系统最高权限，可查看和管理所有数据
            </div>
          </div>
          <div className="prototype-role-stats">
            <div>
              用户数: <strong>2</strong>
            </div>
            <div>
              权限数: <strong>全部</strong>
            </div>
          </div>
          <button className="btn btn-light btn-sm">编辑</button>
        </div>
        <div className="prototype-permission-section">
          <div className="prototype-permission-group-title">
            <i className="bi bi-check-circle-fill text-success" /> 全部权限
          </div>
          <div className="prototype-permission-list">
            {[
              "数据看板",
              "线索管理",
              "客户跟进",
              "成交管理",
              "企业档案",
              "商机管理",
              "合同管理",
              "系统设置",
            ].map((item) => (
              <span key={item} className="prototype-permission-item checked">
                <i className="bi bi-check-circle-fill" /> {item}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="prototype-role-card">
        <div className="prototype-role-header">
          <div>
            <div className="prototype-role-name">市场部主管</div>
            <div className="prototype-role-desc">
              管理本部门数据，可分配线索、审批等
            </div>
          </div>
          <div className="prototype-role-stats">
            <div>
              用户数: <strong>3</strong>
            </div>
            <div>
              权限数: <strong>18</strong>
            </div>
          </div>
          <button className="btn btn-light btn-sm">编辑</button>
        </div>
        <div className="prototype-permission-section">
          <div className="prototype-permission-group-title">
            <i className="bi bi-folder text-primary" /> C端模块
          </div>
          <div className="prototype-permission-list mb-3">
            {[
              "数据看板",
              "线索管理",
              "线索分配",
              "客户跟进",
              "成交管理",
              "合伙人管理",
            ].map((item) => (
              <span key={item} className="prototype-permission-item checked">
                <i className="bi bi-check-circle-fill" /> {item}
              </span>
            ))}
          </div>
          <div className="prototype-permission-group-title">
            <i className="bi bi-building text-purple" /> 数据权限
          </div>
          <div className="prototype-permission-list">
            <span className="prototype-permission-item checked">
              <i className="bi bi-check-circle-fill" /> 本部门数据
            </span>
            <span className="prototype-permission-item">
              <i className="bi bi-circle" /> 全部数据
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default PermissionPage;
