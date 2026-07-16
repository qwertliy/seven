import Taro from "@tarojs/taro";
import { useEffect, useMemo, useState } from "react";
import { Button, Checkbox, CheckboxGroup, Input, Label, Text, View } from "@tarojs/components";
import { fetchLoginChoices, loginWithCode, sendSmsCode } from "@/api/auth";
import { saveAuthSession } from "@/stores/authStore";
import type { StudentLoginArchive, StudentLoginChoice, StudentLoginChoices } from "@/types/material";
import { isValidMobilePhone, normalizePhoneInput } from "@/utils/phone";
import {
  ROUTES,
  removeStorageItem,
  setStorageText,
  STUDENT_PORTAL_SELECTED_ARCHIVE_KEY,
  STUDENT_PORTAL_SELECTED_ORDER_ID_KEY,
  redirectToHome,
  showToast,
} from "@/utils/platform";

type LoginFlowState = "idle" | "choice" | "archive";

const DEFAULT_LOGIN_CHOICES: StudentLoginChoices = {
  choices: [
    {
      code: "MATCHED_ARCHIVE",
      title: "命中报名档案",
      description: "手机号匹配到报名记录，请选择本次进入的身份或产品",
      count: 0,
      available: true,
    },
    {
      code: "UNMATCHED_ARCHIVE",
      title: "未命中报名档案",
      description: "未查询到报名记录，进入访客态（公开课程 + 留言联系教务）",
      count: 0,
      available: true,
    },
  ],
  orders: [],
  matchedCount: 0,
};

/** Render the student mobile login page. */
function LoginPage() {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const [loading, setLoading] = useState(false);
  const [loginFlowState, setLoginFlowState] = useState<LoginFlowState>("idle");
  const [loginChoices, setLoginChoices] = useState<StudentLoginChoices>(DEFAULT_LOGIN_CHOICES);
  const [matchedStudentName, setMatchedStudentName] = useState("");

  useEffect(() => {
    if (countdown <= 0) return;
    const timer = setTimeout(() => setCountdown((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [countdown]);

  const matchedArchives = useMemo(() => loginChoices.orders, [loginChoices.orders]);

  /** Request an SMS code after validating the mobile phone number. */
  async function handleSendCode() {
    if (!isValidMobilePhone(phone)) {
      showToast("请输入正确的手机号");
      return;
    }
    try {
      const result = await sendSmsCode(phone);
      setCountdown(5);
      if (result.debug && result.code) {
        setCode(String(result.code).replace(/\D/g, "").slice(0, 6));
      }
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
      clearSelectedArchive();
      const result = await loginWithCode(phone, code);
      saveAuthSession(result.token, result.student);
      setMatchedStudentName(result.student.studentName || "");
      if (result.loginChoices) {
        setLoginChoices(result.loginChoices);
      }
      setLoginFlowState("archive");
      showToast(result.loginChoices?.matchedCount ? "登录成功，请选择身份" : "登录成功，暂无可用服务");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "登录失败");
    } finally {
      setLoading(false);
    }
  }

  /** Load matching archives for the current mobile phone. */
  async function handleMatchArchive() {
    if (!isValidMobilePhone(phone)) {
      showToast("请输入正确的手机号");
      return;
    }
    try {
      const result = await fetchLoginChoices(phone);
      setLoginChoices(result);
      setLoginFlowState("archive");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "档案加载失败");
    }
  }

  /** Continue into the current archive and persist the selected order id. */
  async function handleSelectArchive(archive: StudentLoginArchive) {
    setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(archive.id));
    setStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY, JSON.stringify(archive));
    const nextUrl = `${ROUTES.home}?orderId=${encodeURIComponent(String(archive.id))}`;
    void Taro.redirectTo({ url: nextUrl }).catch(() => {
      redirectToHome();
    });
  }

  /** Clear stale archive selection before resolving the latest service list. */
  function clearSelectedArchive() {
    removeStorageItem(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY);
    removeStorageItem(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY);
  }

  /** Show a placeholder toast for features that are still under development. */
  function handlePending(message: string) {
    showToast(message);
  }

  const choiceCards = loginChoices.choices.filter((item) => item.available);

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
              <Text className="iconfont icon-shouji login-field-icon-glyph" />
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
              <Text className="iconfont icon-shouquan login-field-icon-glyph" />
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
          <Button className="wechat-login-button" onClick={() => handlePending("功能待完善中")}>
            <View className="wechat-login-icon" aria-hidden="true">
              <Text className="iconfont icon-gongzhonghao wechat-login-icon-glyph" />
            </View>
            <Text className="wechat-login-text">微信一键登录（获取手机号）</Text>
          </Button>
          <CheckboxGroup onChange={(event) => setAgreed((event.detail.value || []).includes("agree"))}>
            <Label className="agreement-row">
              <Checkbox className="agreement-checkbox" value="agree" checked={agreed} />
              <Text className="agreement-text-muted">我已阅读并同意</Text>
              <Text className="agreement-link" onClick={() => handlePending("《用户协议》待开发中")}>
                《用户协议》
              </Text>
              <Text className="agreement-text-muted">和</Text>
              <Text className="agreement-link" onClick={() => handlePending("《隐私政策》待开发中")}>
                《隐私政策》
              </Text>
            </Label>
          </CheckboxGroup>
        </View>
      </View>

      {loginFlowState !== "idle" ? (
        <View className="login-sheet-mask" onClick={() => setLoginFlowState("idle")}>
          <View className="login-sheet" onClick={(event) => event.stopPropagation()}>
            <Text className="login-sheet-title">{loginChoices.matchedCount > 0 ? "选择身份" : "暂无可用服务"}</Text>
            <Text className="login-sheet-desc">
              {loginFlowState === "archive"
                ? loginChoices.matchedCount > 0
                  ? `${matchedStudentName || "学员"} · ${phone || "-"} · 匹配到 ${loginChoices.matchedCount} 个身份档案，请选择本次进入的身份`
                  : `${matchedStudentName || "学员"} · ${phone || "-"} · 暂未匹配到可用报名服务`
                : "请选择本次登录的匹配结果"}
            </Text>

            {loginFlowState === "choice" ? (
              <View className="login-choice-list">
                {choiceCards.map((choice: StudentLoginChoice) => (
                  <View
                    key={choice.code}
                    className={`login-choice-card ${choice.code === "MATCHED_ARCHIVE" ? "matched" : "unmatched"}`}
                    onClick={() => {
                      if (choice.code === "MATCHED_ARCHIVE") {
                        setLoginFlowState("archive");
                        void handleMatchArchive();
                      } else {
                        showToast("未命中报名档案，进入访客态");
                        setLoginFlowState("idle");
                      }
                    }}
                  >
                    <Text className="login-choice-index">{choice.code === "MATCHED_ARCHIVE" ? "①" : "②"}</Text>
                    <View className="login-choice-body">
                      <Text className="login-choice-title">{choice.title}</Text>
                      <Text className="login-choice-desc">{choice.description}</Text>
                    </View>
                    <Text className="login-choice-arrow">›</Text>
                  </View>
                ))}
                <Button className="login-sheet-cancel" onClick={() => setLoginFlowState("idle")}>
                  取消
                </Button>
              </View>
            ) : (
              <View className="login-archive-list">
                {matchedArchives.length ? (
                  matchedArchives.map((archive) => (
                    <View
                      key={archive.id}
                      className={`login-archive-card ${archive.isCurrent ? "current" : ""}`}
                      onClick={() => void handleSelectArchive(archive)}
                    >
                      <View className="login-archive-head">
                        <Text className="login-archive-title">{archive.certificateName || archive.productName}</Text>
                        {archive.isCurrent ? <Text className="login-archive-badge">当前</Text> : null}
                      </View>
                      <Text className="login-archive-desc">有效期至 {archive.selectionSubtitle || archive.expireAt || "待更新"}</Text>
                      <Text className="login-archive-arrow">›</Text>
                    </View>
                  ))
                ) : (
                  <View className="login-archive-empty">
                    <View className="login-archive-empty-icon">
                      <Text className="iconfont icon-fuwu login-archive-empty-glyph" />
                    </View>
                    <Text className="login-archive-empty-title">暂无可用服务</Text>
                    <Text className="login-archive-empty-desc">当前手机号没有进行中的报名服务，请联系教务确认订单状态。</Text>
                  </View>
                )}
                <Button className="login-sheet-cancel" onClick={() => setLoginFlowState("idle")}>
                  取消
                </Button>
              </View>
            )}
          </View>
        </View>
      ) : null}
    </View>
  );
}

export default LoginPage;
