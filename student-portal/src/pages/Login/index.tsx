import { useEffect, useState } from "react";
import { Button, Checkbox, Input, Label, Text, View } from "@tarojs/components";
import { loginWithCode, sendSmsCode } from "@/api/auth";
import { isLoggedIn, saveAuthSession } from "@/stores/authStore";
import { isValidMobilePhone, normalizePhoneInput } from "@/utils/phone";
import { ROUTES, replaceTo, showToast } from "@/utils/platform";

/** Render SMS-code login for the cross-end student portal. */
function LoginPage() {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (isLoggedIn()) {
      void replaceTo(ROUTES.materialProfile);
    }
  }, []);

  useEffect(() => {
    if (countdown <= 0) return;
    const timer = setTimeout(() => setCountdown((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [countdown]);

  /** Request an SMS code after validating the mobile phone number. */
  async function handleSendCode() {
    if (!isValidMobilePhone(phone)) {
      showToast("请输入正确的手机号");
      return;
    }
    try {
      const result = await sendSmsCode(phone);
      setCountdown(5);
      showToast(result.debug && result.code ? `测试验证码：${result.code}` : "验证码已发送");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "验证码发送失败");
    }
  }

  /** Submit the SMS login form and store the returned student session. */
  async function handleLogin() {
    if (!agreed) {
      showToast("请先阅读并同意协议");
      return;
    }
    if (!isValidMobilePhone(phone)) {
      showToast("请输入正确的手机号");
      return;
    }
    if (!code.trim()) {
      showToast("请输入验证码");
      return;
    }
    setLoading(true);
    try {
      const result = await loginWithCode(phone, code);
      saveAuthSession(result.token, result.student);
      void replaceTo(ROUTES.materialProfile);
    } catch (error) {
      showToast(error instanceof Error ? error.message : "登录失败");
    } finally {
      setLoading(false);
    }
  }

  /** Show a placeholder toast for features that are still under development. */
  function handlePending(message: string) {
    showToast(message);
  }

  return (
    <View className="login-page">
      <View className="phone-frame login-frame">
        <View className="login-hero">
          <View className="login-brand">
            <View className="login-brand-mark" />
            <Text className="login-brand-name">瀚联教育</Text>
          </View>
          <Text className="login-hero-slogan">消防培训专业机构 · 消操 | 注安 | 一消 | 应急救援员</Text>
        </View>
        <View className="login-card">
          <Text className="login-card-title">手机号登录</Text>
          <Text className="login-card-subtitle">首次登录将自动匹配您的报名档案</Text>
          <View className="login-field">
            <View className="login-field-icon phone">
              <View className="login-field-icon-phone-screen" />
              <View className="login-field-icon-phone-home" />
            </View>
            <Input
              className="login-field-input"
              value={phone}
              type="number"
              maxlength={11}
              placeholder="请输入手机号"
              onInput={(event) => setPhone(normalizePhoneInput(String(event.detail.value || "")))}
            />
          </View>
          <View className="login-field">
            <View className="login-field-icon code">
              <View className="login-field-icon-code-dot" />
            </View>
            <Input
              className="login-field-input"
              value={code}
              type="number"
              maxlength={6}
              placeholder="请输入验证码"
              onInput={(event) => setCode(String(event.detail.value || "").replace(/\D/g, "").slice(0, 6))}
            />
            <View className="login-field-divider" />
            <View
              className={`login-code-text ${countdown > 0 ? "disabled" : ""}`}
              onClick={() => {
                if (countdown > 0) return;
                void handleSendCode();
              }}
            >
              {countdown > 0 ? `${countdown}s` : "获取验证码"}
            </View>
          </View>
          <Button className="login-submit-button" loading={loading} disabled={loading} onClick={() => void handleLogin()}>
            {loading ? "登录中" : "登录"}
          </Button>
          <View className="login-divider">
            <View className="login-divider-line" />
            <Text className="login-divider-text">或</Text>
            <View className="login-divider-line" />
          </View>
          <Button className="wechat-login-button" onClick={() => handlePending("微信一键登录待开发中")}>
            <View className="wechat-login-icon" aria-hidden="true">
              <View className="wechat-login-icon-bubble wechat-login-icon-bubble-front" />
              <View className="wechat-login-icon-bubble wechat-login-icon-bubble-back" />
              <View className="wechat-login-icon-dot wechat-login-icon-dot-left" />
              <View className="wechat-login-icon-dot wechat-login-icon-dot-right" />
            </View>
            <Text className="wechat-login-text">微信一键登录（获取手机号）</Text>
          </Button>
          <Label className="agreement-row">
            <Checkbox className="agreement-checkbox" value="agree" checked={agreed} onClick={() => setAgreed((value) => !value)} />
            <Text className="agreement-text-muted">我已阅读并同意</Text>
            <Text className="agreement-link" onClick={() => handlePending("《用户协议》待开发中")}>
              《用户协议》
            </Text>
            <Text className="agreement-text-muted">和</Text>
            <Text className="agreement-link" onClick={() => handlePending("《隐私政策》待开发中")}>
              《隐私政策》
            </Text>
          </Label>
        </View>
      </View>
    </View>
  );
}

export default LoginPage;
