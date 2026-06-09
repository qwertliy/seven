import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Checkbox, Input, Toast } from "antd-mobile";
import { ChevronLeft } from "lucide-react";
import { loginWithCode, sendSmsCode } from "@/api/auth";
import { isLoggedIn, saveAuthSession } from "@/stores/authStore";
import { isValidMobilePhone, normalizePhoneInput } from "@/utils/phone";

function LoginPage() {
  const navigate = useNavigate();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (isLoggedIn()) {
      navigate("/profile/materials", { replace: true });
    }
  }, [navigate]);

  useEffect(() => {
    if (countdown <= 0) return;
    const timer = window.setTimeout(() => setCountdown((value) => value - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [countdown]);

  async function handleSendCode() {
    if (!isValidMobilePhone(phone)) {
      Toast.show("请输入正确的手机号");
      return;
    }
    try {
      const result = await sendSmsCode(phone);
      setCountdown(60);
      Toast.show(result.debug && result.code ? `测试验证码：${result.code}` : "验证码已发送");
    } catch (error) {
      Toast.show(error instanceof Error ? error.message : "验证码发送失败");
    }
  }

  async function handleLogin() {
    if (!agreed) {
      Toast.show("请先阅读并同意协议");
      return;
    }
    if (!isValidMobilePhone(phone)) {
      Toast.show("请输入正确的手机号");
      return;
    }
    if (!code.trim()) {
      Toast.show("请输入验证码");
      return;
    }
    setLoading(true);
    try {
      const result = await loginWithCode(phone, code);
      saveAuthSession(result.token, result.student);
      navigate("/profile/materials", { replace: true });
    } catch (error) {
      Toast.show(error instanceof Error ? error.message : "登录失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-page">
      <main className="phone-frame login-frame">
        <header className="mobile-nav login-nav">
          <button className="icon-button" type="button" aria-label="返回">
            <ChevronLeft size={24} strokeWidth={2.2} />
          </button>
          <span />
          <span />
        </header>
        <section className="login-panel">
          <div className="login-eyebrow">学员端</div>
          <h1 className="login-title">验证码登录</h1>
          <p className="login-subtitle">使用报名预留手机号登录，继续完善资料和学习任务。</p>
          <div className="line-input-row">
            <Input
              value={phone}
              inputMode="numeric"
              maxLength={11}
              placeholder="请输入手机号"
              clearable
              onChange={(value) => setPhone(normalizePhoneInput(value))}
            />
          </div>
          <div className="line-input-row">
            <Input
              value={code}
              inputMode="numeric"
              maxLength={6}
              placeholder="请输入验证码"
              clearable
              onChange={(value) => setCode(value.replace(/\D/g, "").slice(0, 6))}
            />
            <button className="ghost-button" type="button" disabled={countdown > 0} onClick={() => void handleSendCode()}>
              {countdown > 0 ? `${countdown}s` : "发送验证码"}
            </button>
          </div>
          <div className="login-actions">
            <Button block loading={loading} className="primary-button" type="button" disabled={loading} onClick={() => void handleLogin()}>
              手机号登录
            </Button>
          </div>
        </section>
        <div className="agreement">
          <label className="agreement-row">
            <Checkbox checked={agreed} onChange={setAgreed} /> 我已阅读
            <a>用户协议</a>、<a>隐私政策</a>，并同意协议内容
          </label>
        </div>
      </main>
    </div>
  );
}

export default LoginPage;
