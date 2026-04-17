import { Button, Space } from "antd";
import { useNavigate } from "react-router-dom";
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
      <Space size={12} wrap>
        <Button type="primary" onClick={() => navigate("/dashboard")}>
          返回首页
        </Button>
        <Button onClick={handleRelogin}>重新登录</Button>
      </Space>
    </div>
  );
}

export default ForbiddenPage;
