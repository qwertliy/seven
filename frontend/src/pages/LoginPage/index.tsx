import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { login } from "../../api/auth";
import { persistAuthSession } from "../../components/auth/authStorage";
import "./index.css";

type LoginLocationState = {
  from?: string;
};

function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const redirectTo =
    (location.state as LoginLocationState | null)?.from ?? "/dashboard";

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!username.trim() || !password.trim()) {
      setErrorMessage("请输入用户名和密码");
      return;
    }

    setIsSubmitting(true);
    setErrorMessage("");

    try {
      const data = await login({
        username: username.trim(),
        password,
      });

      persistAuthSession({
        accessToken: data.token.accessToken,
        refreshToken: data.token.refreshToken,
        user: data.user,
      });

      navigate(redirectTo, { replace: true });
    } catch (error) {
      const nextMessage =
        error instanceof Error ? error.message : "登录失败，请稍后重试";
      setErrorMessage(nextMessage);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="login-shell">
      <div className="login-card card border-0">
        <div className="card-body p-4 p-md-5">
          <div className="text-center mb-4">
            <div className="prototype-login-logo">
              <i className="bi bi-mortarboard-fill" />
            </div>
            <div className="login-title">瀚联教育</div>
            <div className="login-subtitle">统一权限中心登录</div>
          </div>

          <form className="prototype-login-form" onSubmit={handleSubmit}>
            <div className="mb-3">
              <label className="form-label">用户名</label>
              <input
                className="form-control"
                placeholder="请输入用户名"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
            </div>
            <div className="mb-3">
              <label className="form-label">密码</label>
              <input
                type="password"
                className="form-control"
                placeholder="请输入密码"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </div>
            {errorMessage ? (
              <div className="prototype-form-alert">{errorMessage}</div>
            ) : null}
            <button
              type="submit"
              className="btn btn-primary w-100"
              disabled={isSubmitting}
            >
              {isSubmitting ? "登录中..." : "登录系统"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

export default LoginPage;
