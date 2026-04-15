import { Link } from "react-router-dom";
import "./index.css";

function NotFoundPage() {
  return (
    <div className="prototype-empty-page">
      <div className="prototype-empty-icon">
        <i className="bi bi-exclamation-circle" />
      </div>
      <h1>404</h1>
      <p>页面不存在，请检查访问路径是否正确。</p>
      <Link to="/dashboard" className="btn btn-primary">
        返回首页
      </Link>
    </div>
  );
}

export default NotFoundPage;
