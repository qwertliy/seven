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

  async function handleSendCode() {
    if (!isValidMobilePhone(phone)) {
      showToast("请输入正确的手机号");
      return;
    }
    try {
      const result = await sendSmsCode(phone);
      setCountdown(60);
      showToast(result.debug && result.code ? `测试验证码：${result.code}` : "验证码已发送");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "验证码发送失败");
    }
  }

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

  return (
    <View className="login-page">
      <View className="phone-frame login-frame">
        <View className="mobile-nav login-nav">
          <Button className="icon-button" aria-label="返回">
            <Text className="icon-text">‹</Text>
          </Button>
          <Text />
          <Text />
        </View>
        <View className="login-panel">
          <Text className="login-eyebrow">学员端</Text>
          <Text className="login-title">验证码登录</Text>
          <Text className="login-subtitle">使用报名预留手机号登录，继续完善资料和学习任务。</Text>
          <View className="line-input-row">
            <Input
              className="mobile-input"
              value={phone}
              type="number"
              maxlength={11}
              placeholder="请输入手机号"
              onInput={(event) => setPhone(normalizePhoneInput(String(event.detail.value || "")))}
            />
          </View>
          <View className="line-input-row">
            <Input
              className="mobile-input"
              value={code}
              type="number"
              maxlength={6}
              placeholder="请输入验证码"
              onInput={(event) => setCode(String(event.detail.value || "").replace(/\D/g, "").slice(0, 6))}
            />
            <Button className="ghost-button" disabled={countdown > 0} onClick={() => void handleSendCode()}>
              {countdown > 0 ? `${countdown}s` : "发送验证码"}
            </Button>
          </View>
          <View className="login-actions">
            <Button className="primary-button" loading={loading} disabled={loading} onClick={() => void handleLogin()}>
              {loading ? "登录中" : "手机号登录"}
            </Button>
          </View>
        </View>
        <View className="agreement">
          <Label className="agreement-row">
            <Checkbox className="agreement-checkbox" value="agree" checked={agreed} onClick={() => setAgreed((value) => !value)} /> 我已阅读
            <Text className="agreement-link">用户协议</Text>、<Text className="agreement-link">隐私政策</Text>，并同意协议内容
          </Label>
        </View>
      </View>
    </View>
  );
}

export default LoginPage;
