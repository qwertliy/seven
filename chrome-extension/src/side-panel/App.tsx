import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Card, ConfigProvider, Empty, Form, Input, Pagination, Select, Space, Spin, Tag, message } from "antd";
import { CheckCircle2, ClipboardPenLine, LogIn, RefreshCw, Settings, ShieldAlert } from "lucide-react";
import {
  getChromePluginMe,
  getFireLoginCredential,
  getFireSignupProfile,
  listPendingStudents,
  loginChromePlugin,
  recordFireSignupFillLog,
} from "../api/chromePlugin";
import { clearTokens, getApiBaseUrl, setApiBaseUrl } from "../api/http";
import type { FillPageResponse, PendingStudent, PluginMeResponse } from "../types/chromePlugin";
import { formatDateTime } from "../utils/date";

const CLIENT_VERSION = "0.1.0";

function statusText(value: string) {
  const map: Record<string, string> = {
    PENDING: "待完善",
    READY: "可填报",
    REVIEWING: "审核中",
    APPROVED: "已通过",
    REJECTED: "已驳回",
  };
  return map[value] || value || "-";
}

async function currentFireTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    throw new Error("未找到当前浏览器标签页");
  }
  if (!tab.url?.startsWith("https://xfhyjd.119.gov.cn/")) {
    throw new Error("请先切换到消防职业技能鉴定考试网页面");
  }
  return tab;
}

function resolveSignupFillTarget(tabUrl?: string) {
  if (tabUrl?.includes("/signup/baseInformation")) {
    return {
      messageType: "FILL_FIRE_SIGNUP_PROFILE",
      targetUrl: "https://xfhyjd.119.gov.cn/#/signup/baseInformation",
      actionName: "基础信息",
    };
  }
  return {
    messageType: "FILL_FIRE_SIGNUP_MATERIALS",
    targetUrl: tabUrl || "https://xfhyjd.119.gov.cn/#/signup",
    actionName: "报名资料上传",
  };
}

function pingContentScript(tabId: number): Promise<boolean> {
  return new Promise((resolve) => {
    chrome.tabs.sendMessage(tabId, { type: "PING_CONTENT_SCRIPT" }, () => {
      // 必须读取 lastError，否则 Chrome 会将其打印到控制台
      const err = chrome.runtime.lastError;
      resolve(!err);
    });
  });
}

function sendTabMessage<T = unknown>(tabId: number, messagePayload: unknown): Promise<T> {
  return new Promise((resolve, reject) => {
    chrome.tabs.sendMessage(tabId, messagePayload, (response) => {
      const err = chrome.runtime.lastError;
      if (err) {
        reject(new Error(err.message));
        return;
      }
      resolve(response as T);
    });
  });
}

async function ensureContentScript(tabId: number) {
  if (await pingContentScript(tabId)) return;
  await chrome.scripting.executeScript({ target: { tabId }, files: ["content/index.js"] });
  await new Promise((resolve) => window.setTimeout(resolve, 120));
  if (!await pingContentScript(tabId)) throw new Error("Content script 注入后仍无响应");
}

export default function App() {
  const [form] = Form.useForm();
  const [loginForm] = Form.useForm();
  const [apiBaseUrlValue, setApiBaseUrlValue] = useState("");
  const [me, setMe] = useState<PluginMeResponse | null>(null);
  const [students, setStudents] = useState<PendingStudent[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string | undefined>();
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState<number | null>(null);
  const [lastResult, setLastResult] = useState<FillPageResponse | null>(null);

  const hasPermission = !!me?.hasPluginPermission;

  const pendingParams = useMemo(
    () => ({ page, pageSize, keyword: keyword || undefined, status }),
    [keyword, page, pageSize, status],
  );

  async function loadMe() {
    try {
      const data = await getChromePluginMe();
      setMe(data);
    } catch {
      setMe(null);
    }
  }

  async function loadStudents() {
    if (!hasPermission) {
      return;
    }
    setLoading(true);
    try {
      const data = await listPendingStudents(pendingParams);
      setStudents(data.items);
      setTotal(data.total);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载学员失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    getApiBaseUrl().then((value) => {
      setApiBaseUrlValue(value);
      form.setFieldsValue({ apiBaseUrl: value });
    });
    loadMe();
  }, [form]);

  useEffect(() => {
    loadStudents();
  }, [hasPermission, pendingParams]);

  async function handleSaveApiBaseUrl() {
    const values = await form.validateFields();
    await setApiBaseUrl(values.apiBaseUrl);
    setApiBaseUrlValue(values.apiBaseUrl);
    message.success("后端地址已保存");
  }

  async function handleLogin(values: { username: string; password: string }) {
    setLoading(true);
    try {
      const data = await loginChromePlugin(values);
      setMe({
        user: data.user,
        hasPluginPermission: data.hasPluginPermission,
        permissions: data.permissions,
      });
      loginForm.resetFields();
      if (data.hasPluginPermission) {
        message.success("登录成功");
      } else {
        message.warning("登录成功，但暂无 Chrome 插件权限");
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "登录失败");
    } finally {
      setLoading(false);
    }
  }

  async function handleLogout() {
    await clearTokens();
    setMe(null);
    setStudents([]);
    setLastResult(null);
  }

  async function sendToCurrentTab(type: string, payload: unknown) {
    const tab = await currentFireTab();
    await ensureContentScript(tab.id!);
    try {
      return await sendTabMessage(tab.id!, { type, payload });
    } catch (error) {
      const messageText = error instanceof Error ? error.message : String(error || "");
      if (messageText.includes("Receiving end does not exist")) {
        await ensureContentScript(tab.id!);
        return await sendTabMessage(tab.id!, { type, payload });
      }
      throw error;
    }
  }

  async function handleLoginStudent(student: PendingStudent) {
    setActionLoading(student.studentId);
    try {
      const credential = await getFireLoginCredential(student.studentId);
      await sendToCurrentTab("FILL_FIRE_LOGIN", credential);
      message.success("已填写账号和密码，请输入验证码后手动登录");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "一键登录失败");
    } finally {
      setActionLoading(null);
    }
  }

  async function handleFillSignup(student: PendingStudent) {
    setActionLoading(student.studentId);
    try {
      const tab = await currentFireTab();
      const profile = await getFireSignupProfile(student.studentId);
      const target = resolveSignupFillTarget(tab.url);
      await ensureContentScript(tab.id!);
      const result = (await sendTabMessage(tab.id!, { type: target.messageType, payload: profile })) as FillPageResponse;
      setLastResult(result);
      await recordFireSignupFillLog(student.studentId, {
        targetUrl: target.targetUrl,
        successFields: result.results.filter((item) => item.status === "SUCCESS").map((item) => item.label),
        skippedFields: result.results.filter((item) => item.status === "SKIPPED").map((item) => item.label),
        failedFields: result.results
          .filter((item) => item.status === "FAILED")
          .map((item) => ({ field: item.field, label: item.label, reason: item.reason || "填写失败" })),
        clientVersion: CLIENT_VERSION,
      });
      if (result.ok) {
        message.success(`${target.actionName}：${result.message}`);
      } else {
        message.warning(`${target.actionName}：${result.message}`);
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "填写报名资料失败");
    } finally {
      setActionLoading(null);
    }
  }

  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: "#166534",
          borderRadius: 8,
          fontFamily: "ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
        },
      }}
    >
      <main className="plugin-shell">
        <section className="plugin-header">
          <div>
            <div className="eyebrow">教务工具</div>
            <h1>消防报名助手</h1>
          </div>
          <Button icon={<RefreshCw size={15} />} onClick={loadStudents} disabled={!hasPermission} />
        </section>

        <Card className="tool-card" size="small">
          <Form form={form} layout="vertical">
            <Form.Item label="后端地址" name="apiBaseUrl" rules={[{ required: true, message: "请输入后端地址" }]}>
              <Input placeholder="http://127.0.0.1:8000" suffix={<Settings size={14} />} />
            </Form.Item>
            <Button block onClick={handleSaveApiBaseUrl}>
              保存地址
            </Button>
          </Form>
          {apiBaseUrlValue ? <div className="muted-line">当前地址：{apiBaseUrlValue}</div> : null}
        </Card>

        {!me ? (
          <Card className="tool-card" size="small">
            <Form form={loginForm} layout="vertical" onFinish={handleLogin}>
              <Form.Item label="账号" name="username" rules={[{ required: true, message: "请输入账号" }]}>
                <Input autoComplete="username" />
              </Form.Item>
              <Form.Item label="密码" name="password" rules={[{ required: true, message: "请输入密码" }]}>
                <Input.Password autoComplete="current-password" />
              </Form.Item>
              <Button type="primary" htmlType="submit" block loading={loading} icon={<LogIn size={15} />}>
                登录插件
              </Button>
            </Form>
          </Card>
        ) : (
          <Card className="user-card" size="small">
            <div>
              <strong>{me.user.name}</strong>
              <span>{me.user.mobile || me.user.username}</span>
            </div>
            <Button size="small" onClick={handleLogout}>
              退出
            </Button>
          </Card>
        )}

        {me && !hasPermission ? (
          <Alert
            type="warning"
            showIcon
            icon={<ShieldAlert size={16} />}
            message="暂无 Chrome 插件使用权限"
            description="请联系管理员在教务模块下开通 Chrome插件 权限。"
          />
        ) : null}

        {hasPermission ? (
          <>
            <Card className="tool-card" size="small">
              <Space direction="vertical" size={8} className="full-width">
                <Input.Search
                  placeholder="搜索姓名、手机号、身份证、订单"
                  allowClear
                  enterButton="搜索"
                  onSearch={(value) => {
                    setKeyword(value.trim());
                    setPage(1);
                  }}
                />
                <Select
                  allowClear
                  placeholder="填报状态"
                  value={status}
                  onChange={(value) => {
                    setStatus(value);
                    setPage(1);
                  }}
                  options={[
                    { label: "待完善", value: "PENDING" },
                    { label: "审核中", value: "REVIEWING" },
                    { label: "已通过", value: "APPROVED" },
                    { label: "已驳回", value: "REJECTED" },
                  ]}
                />
              </Space>
            </Card>

            <Spin spinning={loading}>
              <section className="student-list">
                {students.length === 0 ? (
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无待填报学员" />
                ) : (
                  students.map((student) => (
                    <Card key={`${student.studentId}-${student.orderId}`} className="student-card" size="small">
                      <div className="student-top">
                        <div>
                          <strong>{student.studentName}</strong>
                          <span>{student.mobileMasked || "-"}</span>
                        </div>
                        <Tag color={student.signupStatus === "READY" ? "green" : "gold"}>{statusText(student.signupStatus)}</Tag>
                      </div>
                      <div className="student-meta">
                        <span>{student.courseName || student.certificateName || "未关联课程"}</span>
                        <span>{student.idCardNoMasked || "未维护身份证"}</span>
                        <span>{formatDateTime(student.lastUpdatedAt)}</span>
                      </div>
                      {student.missingFields.length ? (
                        <div className="missing-fields">
                          {student.missingFields.slice(0, 5).map((item) => (
                            <Tag key={item}>{item}</Tag>
                          ))}
                        </div>
                      ) : null}
                      <div className="student-actions">
                        <Button
                          size="small"
                          color="default"
                          variant="filled"
                          icon={<LogIn size={14} />}
                          loading={actionLoading === student.studentId}
                          onClick={() => handleLoginStudent(student)}
                        >
                          一键登录
                        </Button>
                        <Button
                          size="small"
                          type="primary"
                          icon={<ClipboardPenLine size={14} />}
                          loading={actionLoading === student.studentId}
                          onClick={() => handleFillSignup(student)}
                        >
                          填写报名资料
                        </Button>
                      </div>
                    </Card>
                  ))
                )}
              </section>
            </Spin>

            <Pagination
              size="small"
              current={page}
              pageSize={pageSize}
              total={total}
              showSizeChanger={false}
              onChange={(nextPage, nextPageSize) => {
                setPage(nextPage);
                setPageSize(nextPageSize);
              }}
            />

            {lastResult ? (
              <Card className="tool-card result-card" size="small">
                <div className="result-title">
                  <CheckCircle2 size={16} />
                  <strong>最近填充结果</strong>
                </div>
                <p>{lastResult.message}</p>
                <div className="result-list">
                  {lastResult.results.map((item) => (
                    <div key={`${item.field}-${item.status}`} className="result-item">
                      <Tag color={item.status === "SUCCESS" ? "green" : item.status === "FAILED" ? "red" : "default"}>
                        {item.status === "SUCCESS" ? "成功" : item.status === "FAILED" ? "失败" : "跳过"}
                      </Tag>
                      <span>{item.label}</span>
                      {item.reason ? <small>{item.reason}</small> : null}
                    </div>
                  ))}
                </div>
              </Card>
            ) : null}
          </>
        ) : null}
      </main>
    </ConfigProvider>
  );
}
