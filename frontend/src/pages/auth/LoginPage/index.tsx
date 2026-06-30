import { useState } from "react";
import { Alert, Button, Card, Form, Input } from "antd";
import { useLocation, useNavigate } from "react-router-dom";
import { login } from "@/api/auth";
import { persistAuthSession } from "@/components/auth/authStorage";
import { resolveAuthorizedRedirect } from "@/components/auth/defaultRoute";
import "./index.css";

type LoginLocationState = { from?: string };

type LoginFormValues = { username: string; password: string };

function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [form] = Form.useForm<LoginFormValues>();
  const [errorMessage, setErrorMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (values: LoginFormValues) => {
    const username = values.username.trim();
    const password = values.password;

    if (!username || !password.trim()) {
      setErrorMessage("请输入用户名和密码");
      return;
    }

    setIsSubmitting(true);
    setErrorMessage("");

    try {
      const data = await login({ username, password });

      persistAuthSession({
        accessToken: data.token.accessToken,
        refreshToken: data.token.refreshToken,
        user: data.user,
      });

      const redirectTo = resolveAuthorizedRedirect(
        data.user,
        (location.state as LoginLocationState | null)?.from,
      );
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
      <Card className="login-card" bordered={false}>
        <div className="text-center mb-4">
          <div className="prototype-login-logo">
            <i className="bi bi-mortarboard-fill" />
          </div>
          <div className="login-title">锦辉教育平台</div>
          <div className="login-subtitle">统一权限中心登录</div>
        </div>

        <Form<LoginFormValues>
          form={form}
          layout="vertical"
          className="prototype-login-form"
          onFinish={handleSubmit}
          autoComplete="off"
        >
          <Form.Item
            label="用户名"
            name="username"
            rules={[{ required: true, message: "请输入用户名" }]}
          >
            <Input
              placeholder="请输入用户名"
              onChange={() => errorMessage && setErrorMessage("")}
            />
          </Form.Item>
          <Form.Item
            label="密码"
            name="password"
            rules={[{ required: true, message: "请输入密码" }]}
          >
            <Input.Password
              placeholder="请输入密码"
              onChange={() => errorMessage && setErrorMessage("")}
            />
          </Form.Item>
          {errorMessage ? (
            <Alert
              className="mb-3"
              type="error"
              message={errorMessage}
              showIcon
            />
          ) : null}
          <Button
            type="primary"
            htmlType="submit"
            block
            size="large"
            loading={isSubmitting}
          >
            {isSubmitting ? "登录中..." : "登录系统"}
          </Button>
        </Form>
      </Card>
    </div>
  );
}

export default LoginPage;
