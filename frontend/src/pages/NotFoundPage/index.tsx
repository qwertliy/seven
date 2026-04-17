import { Button } from "antd";
import { useNavigate } from "react-router-dom";
import "./index.css";

function NotFoundPage() {
  const navigate = useNavigate();

  return (
    <div className="prototype-empty-page">
      <div className="prototype-empty-icon">
        <i className="bi bi-exclamation-circle" />
      </div>
      <h1>404</h1>
      <p>页面不存在，请检查访问路径是否正确。</p>
      <Button type="primary" onClick={() => navigate("/dashboard")}>
        返回首页
      </Button>
    </div>
  );
}

export default NotFoundPage;
