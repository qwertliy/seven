import { Link, useNavigate } from "react-router-dom";
import { clearAuthSession } from "../../components/auth/authStorage";
import "./index.css";

function ForbiddenPage() {
  const navigate = useNavigate();

  const handleRelogin = () => {
    clearAuthSession();
    navigate("/login", { replace: true });
  };

  return (
    <div className="prototype-empty-page">
      <div className="prototype-empty-icon">
        <i className="bi bi-shield-lock" />
      </div>
      <h1>403</h1>
      <p>当前账号暂未开通该页面访问权限，请联系管理员处理。</p>
      <div className="d-flex gap-2">
        <Link to="/dashboard" className="btn btn-primary">
          返回首页
        </Link>
        <button
          type="button"
          className="btn btn-outline-secondary"
          onClick={handleRelogin}
        >
          重新登录
        </button>
      </div>
    </div>
  );
}

export default ForbiddenPage;
