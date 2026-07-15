import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Card, ConfigProvider, DatePicker, Empty, Form, Input, InputNumber, Modal, Pagination, Select, Space, Spin, Tag, message } from "antd";
import dayjs from "dayjs";
import {
  CalendarClock,
  CheckCircle2,
  ClipboardPenLine,
  CirclePlus,
  Trash2,
  FileDigit,
  LogIn,
  RefreshCw,
  Settings,
  ShieldAlert,
  Trophy,
  UserPlus,
} from "lucide-react";
import {
  getChromePluginMe,
  getExamScoreDetail,
  getFireLoginCredential,
  getFireRegisterCredential,
  getFireSignupProfile,
  listExamRules,
  listPendingStudents,
  loginChromePlugin,
  recordFireRegisterFillLog,
  recordFireSignupFillLog,
  registerFireOperatorPreRegistration,
  saveExamScoreDetail,
  updateFireOperatorExamArrangement,
} from "../api/chromePlugin";
import { clearTokens, getApiBaseUrl, setApiBaseUrl } from "../api/http";
import type { ExamRuleSubject, ExamScoreDetail, ExamScoreRecord, ExamScoreSubject, FillPageResponse, PendingStudent, PluginMeResponse } from "../types/chromePlugin";
import { formatDate, formatDateTime } from "../utils/date";

const CLIENT_VERSION = "0.1.0";
const EXAM_STATUS_OPTIONS = [
  { label: "待考试/待出成绩", value: "WAIT_EXAM" },
  { label: "部分科目未通过", value: "PARTIAL_FAILED" },
  { label: "全科未通过", value: "FAILED" },
  { label: "已通过", value: "PASSED" },
];
const EXAM_STATUS_TAG_COLORS: Record<string, string> = {
  WAIT_EXAM: "blue",
  PARTIAL_FAILED: "gold",
  FAILED: "red",
  PASSED: "green",
};
const EXAM_STATUS_LABELS = EXAM_STATUS_OPTIONS.reduce<Record<string, string>>((result, item) => {
  result[item.value] = item.label;
  return result;
}, {});
const MAKEUP_TYPE_LABELS: Record<string, string> = {
  NORMAL: "正考",
  MAKEUP: "补考",
  FREE_RETAKE: "免费重考",
};
const MAKEUP_TYPE_COLORS: Record<string, string> = {
  NORMAL: "blue",
  MAKEUP: "orange",
  FREE_RETAKE: "green",
};
const PASS_STATUS_OPTIONS = [
  { label: "待考试", value: "UNKNOWN" },
  { label: "通过", value: "PASSED" },
  { label: "未通过", value: "FAILED" },
  { label: "缺考", value: "ABSENT" },
];

type StudentActionKind = "login" | "register" | "signup";
type StudentResultState = {
  action: StudentActionKind;
  result: FillPageResponse;
};

type PreRegistrationFormValues = {
  preRegistrationNo: string;
  remark?: string;
};

type ExamArrangementFormValues = {
  preselectedExamTime?: dayjs.Dayjs | null;
  admissionExamTime?: dayjs.Dayjs | null;
  admissionTicketNo?: string;
  examSite?: string;
  examAddress?: string;
  paymentMethod?: string;
  remark?: string;
};

type EditableSubject = ExamScoreSubject & {
  key: string;
};

type EditableAttempt = Omit<ExamScoreRecord, "subjects"> & {
  key: string;
  subjects: EditableSubject[];
};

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

function examStatusText(student: PendingStudent) {
  const status = student.examStatus || "WAIT_EXAM";
  return student.examStatusName || EXAM_STATUS_LABELS[status] || status || "-";
}

function studentKey(student: PendingStudent) {
  return `${student.studentId}-${student.orderId}`;
}

function actionTitle(action: StudentActionKind) {
  const map: Record<StudentActionKind, string> = {
    login: "一键登录结果",
    register: "一键注册结果",
    signup: "填写报名资料结果",
  };
  return map[action];
}

function latestExamRecord(detail?: ExamScoreDetail | null) {
  const records = detail?.batches.flatMap((batch) => batch.records) || [];
  return records.sort((left, right) => (
    (right.roundNo - left.roundNo) ||
    (right.paymentNo - left.paymentNo) ||
    (right.attemptNo - left.attemptNo)
  ))[0];
}

function getMakeupTypeLabel(record: Pick<ExamScoreRecord, "makeupType" | "makeupTypeName">) {
  return record.makeupTypeName || MAKEUP_TYPE_LABELS[record.makeupType] || record.makeupType || "-";
}

function isNormalAttempt(attempt: Pick<EditableAttempt, "makeupType" | "roundNo" | "attemptNo">) {
  return (attempt.roundNo || 1) === 1 && (attempt.attemptNo || 1) === 1 ? true : attempt.makeupType === "NORMAL";
}

function isFixedSubjectAttempt(attempt: Pick<EditableAttempt, "makeupType" | "roundNo" | "attemptNo">) {
  return isNormalAttempt(attempt) || ["MAKEUP", "FREE_RETAKE"].includes(attempt.makeupType);
}

function derivePassStatus(score?: number | null, passScore?: number | null) {
  if (score === null || score === undefined || passScore === null || passScore === undefined) return "UNKNOWN";
  return Number(score) >= Number(passScore) ? "PASSED" : "FAILED";
}

function fixedSubjectPassStatus(subject: Pick<EditableSubject, "score" | "passScore" | "passStatus">) {
  if (subject.passStatus === "ABSENT") return "ABSENT";
  return derivePassStatus(subject.score, subject.passScore);
}

function compareAttempt(left: Pick<EditableAttempt, "roundNo" | "paymentNo" | "attemptNo">, right: Pick<EditableAttempt, "roundNo" | "paymentNo" | "attemptNo">) {
  return (left.roundNo - right.roundNo) || (left.paymentNo - right.paymentNo) || (left.attemptNo - right.attemptNo);
}

function buildSubjectsFromOptions(attemptKey: string, options: ExamRuleSubject[], previousSubjects: EditableSubject[] = []) {
  const previousByCode = new Map(previousSubjects.map((subject) => [subject.subjectType, subject]));
  return options.map((option) => {
    const previous = previousByCode.get(option.subjectCode);
    const score = previous?.score ?? null;
    return {
      key: previous?.key || `fixed-${attemptKey}-${option.subjectCode}`,
      id: previous?.id,
      ruleSubjectId: option.id,
      subjectType: option.subjectCode,
      subjectName: option.subjectName,
      passScore: option.passScore,
      score,
      passStatus: previous?.passStatus === "ABSENT" ? "ABSENT" : derivePassStatus(score, option.passScore),
      examTime: previous?.examTime,
      examTimePeriod: previous?.examTimePeriod,
      remark: previous?.remark,
    };
  });
}

function nextAttemptType(detail: ExamScoreDetail | null, nextAttemptNo: number) {
  if (nextAttemptNo === 1) return "NORMAL";
  if (detail?.nextAction === "REAPPLY") return "NORMAL";
  if (detail?.nextAction === "FREE_RETAKE") return "FREE_RETAKE";
  return "MAKEUP";
}

function nextAttemptNumbers(attempts: EditableAttempt[], newPaidBatch = false) {
  const maxRoundNo = Math.max(...attempts.map((item) => item.roundNo), 1);
  if (newPaidBatch) {
    return { roundNo: maxRoundNo + 1, paymentNo: maxRoundNo + 1, attemptNo: 1 };
  }
  const sameRoundAttempts = attempts.filter((item) => item.roundNo === maxRoundNo);
  return {
    roundNo: maxRoundNo,
    paymentNo: maxRoundNo,
    attemptNo: Math.max(...sameRoundAttempts.map((item) => item.attemptNo), 0) + 1,
  };
}

function toEditableAttempts(detail: ExamScoreDetail | null): EditableAttempt[] {
  if (!detail) return [];
  return detail.batches.flatMap((batch) =>
    batch.records.map((record) => ({
      ...record,
      key: `${record.roundNo}-${record.paymentNo}-${record.attemptNo}`,
      subjects: record.subjects.map((subject) => ({
        ...subject,
        key: String(subject.id || `${record.roundNo}-${record.attemptNo}-${subject.subjectType}`),
        passStatus: subject.passStatus || "UNKNOWN",
      })),
    })),
  );
}

function subjectOptionsFromAttempts(attempts: EditableAttempt[]): ExamRuleSubject[] {
  const options = new Map<string, ExamRuleSubject>();
  attempts.forEach((attempt) => {
    attempt.subjects.forEach((subject) => {
      if (!subject.subjectType || !subject.subjectName) return;
      options.set(subject.subjectType, {
        id: subject.ruleSubjectId || options.size + 1,
        subjectCode: subject.subjectType,
        subjectName: subject.subjectName,
        passScore: subject.passScore,
      });
    });
  });
  return Array.from(options.values());
}

function passStatusText(value: string) {
  const map: Record<string, string> = {
    UNKNOWN: "待考试",
    PASSED: "通过",
    FAILED: "未通过",
    ABSENT: "缺考",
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
  const [examStatus, setExamStatus] = useState<string | undefined>();
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState<number | null>(null);
  const [selectedStudentKey, setSelectedStudentKey] = useState<string | null>(null);
  const [studentResults, setStudentResults] = useState<Record<string, StudentResultState>>({});
  const [preRegistrationForm] = Form.useForm<PreRegistrationFormValues>();
  const [examArrangementForm] = Form.useForm<ExamArrangementFormValues>();
  const [preRegistrationOpen, setPreRegistrationOpen] = useState(false);
  const [examArrangementOpen, setExamArrangementOpen] = useState(false);
  const [scoreOpen, setScoreOpen] = useState(false);
  const [modalStudent, setModalStudent] = useState<PendingStudent | null>(null);
  const [modalSaving, setModalSaving] = useState(false);
  const [scoreLoading, setScoreLoading] = useState(false);
  const [scoreDetail, setScoreDetail] = useState<ExamScoreDetail | null>(null);
  const [scoreAttempts, setScoreAttempts] = useState<EditableAttempt[]>([]);
  const [scoreSubjectOptions, setScoreSubjectOptions] = useState<ExamRuleSubject[]>([]);

  const hasPermission = !!me?.hasPluginPermission;

  const pendingParams = useMemo(
    () => ({ page, pageSize, keyword: keyword || undefined, status, examStatus }),
    [examStatus, keyword, page, pageSize, status],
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
    setSelectedStudentKey(null);
    setStudentResults({});
  }

  function selectStudent(student: PendingStudent) {
    setSelectedStudentKey(studentKey(student));
  }

  function saveStudentResult(student: PendingStudent, action: StudentActionKind, result: FillPageResponse) {
    const key = studentKey(student);
    setSelectedStudentKey(key);
    setStudentResults((prev) => ({ ...prev, [key]: { action, result } }));
  }

  async function loadExamDetail(orderId: number) {
    return getExamScoreDetail(orderId);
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
    selectStudent(student);
    setActionLoading(student.studentId);
    try {
      const credential = await getFireLoginCredential(student.studentId);
      const result = (await sendToCurrentTab("FILL_FIRE_LOGIN", credential)) as FillPageResponse;
      saveStudentResult(student, "login", result);
      message.success("已填写账号和密码，请输入验证码后手动登录");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "一键登录失败");
    } finally {
      setActionLoading(null);
    }
  }

  async function handleRegisterStudent(student: PendingStudent) {
    selectStudent(student);
    setActionLoading(student.studentId);
    try {
      const tab = await currentFireTab();
      const credential = await getFireRegisterCredential(student.studentId);
      await ensureContentScript(tab.id!);
      const result = (await sendTabMessage(tab.id!, { type: "FILL_FIRE_REGISTER", payload: credential })) as FillPageResponse;
      saveStudentResult(student, "register", result);
      await recordFireRegisterFillLog(student.studentId, {
        targetUrl: tab.url || "https://xfhyjd.119.gov.cn/#/register",
        successFields: result.results.filter((item) => item.status === "SUCCESS").map((item) => item.label),
        skippedFields: result.results.filter((item) => item.status === "SKIPPED").map((item) => item.label),
        failedFields: result.results
          .filter((item) => item.status === "FAILED")
          .map((item) => ({ field: item.field, label: item.label, reason: item.reason || "填写失败" })),
        clientVersion: CLIENT_VERSION,
      });
      if (result.ok) {
        message.success("已填写注册信息，请核对验证码后手动提交");
      } else {
        message.warning(result.message || "注册信息填写未完全成功");
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "一键注册失败");
    } finally {
      setActionLoading(null);
    }
  }

  async function handleFillSignup(student: PendingStudent) {
    selectStudent(student);
    setActionLoading(student.studentId);
    try {
      const tab = await currentFireTab();
      const profile = await getFireSignupProfile(student.studentId);
      const target = resolveSignupFillTarget(tab.url);
      await ensureContentScript(tab.id!);
      const result = (await sendTabMessage(tab.id!, { type: target.messageType, payload: profile })) as FillPageResponse;
      saveStudentResult(student, "signup", result);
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

  async function openPreRegistrationModal(student: PendingStudent) {
    selectStudent(student);
    setModalStudent(student);
    preRegistrationForm.resetFields();
    try {
      const detail = await loadExamDetail(student.orderId);
      const preRegistrationNo = detail.batches.find((batch) => batch.preRegistrationNo)?.preRegistrationNo;
      preRegistrationForm.setFieldsValue({ preRegistrationNo: preRegistrationNo || "", remark: undefined });
    } catch {
      preRegistrationForm.setFieldsValue({ preRegistrationNo: "", remark: undefined });
    }
    setPreRegistrationOpen(true);
  }

  async function submitPreRegistration() {
    if (!modalStudent) return;
    const values = await preRegistrationForm.validateFields();
    setModalSaving(true);
    try {
      await registerFireOperatorPreRegistration(modalStudent.orderId, {
        preRegistrationNo: values.preRegistrationNo.trim(),
        remark: values.remark?.trim() || undefined,
      });
      message.success("预报名编号已登记");
      setPreRegistrationOpen(false);
      await loadStudents();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "预报名编号登记失败");
    } finally {
      setModalSaving(false);
    }
  }

  async function openExamArrangementModal(student: PendingStudent) {
    selectStudent(student);
    setModalStudent(student);
    examArrangementForm.resetFields();
    try {
      const detail = await loadExamDetail(student.orderId);
      const record = latestExamRecord(detail);
      examArrangementForm.setFieldsValue({
        preselectedExamTime: record?.preselectedExamTime ? dayjs(record.preselectedExamTime) : null,
        admissionExamTime: record?.admissionExamTime ? dayjs(record.admissionExamTime) : null,
        admissionTicketNo: record?.admissionTicketNo || undefined,
        examSite: record?.examSite || undefined,
        examAddress: record?.examAddress || undefined,
        paymentMethod: undefined,
        remark: undefined,
      });
    } catch {
      examArrangementForm.setFieldsValue({});
    }
    setExamArrangementOpen(true);
  }

  async function submitExamArrangement() {
    if (!modalStudent) return;
    const values = await examArrangementForm.validateFields();
    setModalSaving(true);
    try {
      await updateFireOperatorExamArrangement(modalStudent.orderId, {
        preselectedExamTime: values.preselectedExamTime ? values.preselectedExamTime.format("YYYY-MM-DD") : null,
        admissionExamTime: values.admissionExamTime ? values.admissionExamTime.format("YYYY-MM-DD") : null,
        admissionTicketNo: values.admissionTicketNo?.trim() || null,
        examSite: values.examSite?.trim() || null,
        examAddress: values.examAddress?.trim() || null,
        paymentMethod: values.paymentMethod?.trim() || null,
        remark: values.remark?.trim() || null,
      });
      message.success("考试时间已保存");
      setExamArrangementOpen(false);
      await loadStudents();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试时间保存失败");
    } finally {
      setModalSaving(false);
    }
  }

  async function openScoreModal(student: PendingStudent) {
    selectStudent(student);
    setModalStudent(student);
    setScoreOpen(true);
    setScoreLoading(true);
    try {
      const detail = await loadExamDetail(student.orderId);
      setScoreDetail(detail);
      const attempts = toEditableAttempts(detail);
      let subjects = subjectOptionsFromAttempts(attempts);
      if (detail.certificate.workTypeId) {
        try {
          const rules = await listExamRules({ workTypeId: detail.certificate.workTypeId, status: "ACTIVE", page: 1, pageSize: 1 });
          subjects = rules.items[0]?.subjects?.length ? rules.items[0].subjects : subjects;
        } catch {
          message.warning("考试规则加载失败，已使用当前考试记录科目");
        }
      }
      setScoreSubjectOptions(subjects);
      setScoreAttempts(syncFixedScoreSubjects(attempts, subjects));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试记录加载失败");
      setScoreDetail(null);
      setScoreAttempts([]);
      setScoreSubjectOptions([]);
    } finally {
      setScoreLoading(false);
    }
  }

  function fixedSubjectsForScoreAttempt(attempt: EditableAttempt, previousAttempts: EditableAttempt[], subjectOptions = scoreSubjectOptions) {
    if (!isFixedSubjectAttempt(attempt)) return attempt.subjects;
    if (attempt.makeupType === "MAKEUP") {
      const previousAttempt = [...previousAttempts]
        .filter((item) => compareAttempt(item, attempt) < 0)
        .sort((left, right) => compareAttempt(right, left))[0];
      const failedSubjectCodes = new Set(
        (previousAttempt?.subjects || [])
          .filter((subject) => ["FAILED", "ABSENT"].includes(fixedSubjectPassStatus(subject)))
          .map((subject) => subject.subjectType),
      );
      return buildSubjectsFromOptions(attempt.key, subjectOptions.filter((option) => failedSubjectCodes.has(option.subjectCode)), attempt.subjects);
    }
    return buildSubjectsFromOptions(attempt.key, subjectOptions, attempt.subjects);
  }

  function syncFixedScoreSubjects(items: EditableAttempt[], subjectOptions = scoreSubjectOptions) {
    return items.map((attempt) => {
      if (!isFixedSubjectAttempt(attempt)) return attempt;
      return {
        ...attempt,
        makeupType: isNormalAttempt(attempt) ? "NORMAL" : attempt.makeupType,
        subjects: fixedSubjectsForScoreAttempt(attempt, items, subjectOptions),
      };
    });
  }

  function updateScoreAttempt(attemptKey: string, patch: Partial<EditableAttempt>) {
    setScoreAttempts((previous) => previous.map((item) => (item.key === attemptKey ? { ...item, ...patch } : item)));
  }

  function updateScoreSubject(attemptKey: string, subjectKey: string, patch: Partial<EditableSubject>) {
    setScoreAttempts((previous) =>
      previous.map((attempt) =>
        attempt.key === attemptKey
          ? {
              ...attempt,
              subjects: attempt.subjects.map((subject) => (subject.key === subjectKey ? { ...subject, ...patch } : subject)),
            }
          : attempt,
      ),
    );
  }

  function selectScoreSubject(attemptKey: string, subjectKey: string, ruleSubjectId: number) {
    const option = scoreSubjectOptions.find((item) => item.id === ruleSubjectId);
    updateScoreSubject(attemptKey, subjectKey, {
      ruleSubjectId,
      subjectType: option?.subjectCode,
      subjectName: option?.subjectName,
      passScore: option?.passScore,
    });
  }

  function addScoreAttempt() {
    setScoreAttempts((previous) => {
      const maxRoundNo = Math.max(...previous.map((item) => item.roundNo), 1);
      const sameRoundAttempts = previous.filter((item) => item.roundNo === maxRoundNo);
      const nextAttemptNo = Math.max(...sameRoundAttempts.map((item) => item.attemptNo), 0) + 1;
      const numbers = nextAttemptNumbers(previous, scoreDetail?.nextAction === "REAPPLY");
      const nextMakeupType = nextAttemptType(scoreDetail, nextAttemptNo);
      const makeupType = numbers.attemptNo === 1 ? "NORMAL" : nextMakeupType;
      const nextAttempt: EditableAttempt = {
        key: `new-${Date.now()}`,
        roundNo: numbers.roundNo,
        paymentNo: numbers.paymentNo,
        attemptNo: numbers.attemptNo,
        makeupType,
        subjects: [],
      };
      return [...previous, { ...nextAttempt, subjects: fixedSubjectsForScoreAttempt(nextAttempt, previous) }];
    });
  }

  function addScoreSubject(attemptKey: string) {
    updateScoreAttempt(attemptKey, {
      subjects: [
        ...(scoreAttempts.find((item) => item.key === attemptKey)?.subjects || []),
        {
          key: `new-subject-${Date.now()}`,
          subjectType: "",
          subjectName: "",
          passStatus: "UNKNOWN",
          score: null,
        },
      ],
    });
  }

  function removeScoreAttempt(attemptKey: string) {
    setScoreAttempts((previous) => previous.filter((item) => item.key !== attemptKey));
  }

  function removeScoreSubject(attemptKey: string, subjectKey: string) {
    setScoreAttempts((previous) =>
      previous.map((attempt) =>
        attempt.key === attemptKey ? { ...attempt, subjects: attempt.subjects.filter((subject) => subject.key !== subjectKey) } : attempt,
      ),
    );
  }

  async function submitScores() {
    if (!modalStudent) return;
    setModalSaving(true);
    try {
      const normalizedAttempts = syncFixedScoreSubjects(scoreAttempts);
      await saveExamScoreDetail(modalStudent.orderId, {
        batches: normalizedAttempts.map((attempt) => ({
          roundNo: attempt.roundNo,
          paymentNo: attempt.paymentNo,
          attemptNo: attempt.attemptNo,
          makeupType: attempt.makeupType || "NORMAL",
          subjects: attempt.subjects.map((subject) => ({
            id: subject.id,
            ruleSubjectId: subject.ruleSubjectId,
            subjectType: subject.subjectType,
            subjectName: subject.subjectName,
            score: subject.passStatus === "ABSENT" ? null : subject.score,
            passStatus: isFixedSubjectAttempt(attempt) ? fixedSubjectPassStatus(subject) : subject.passStatus || "UNKNOWN",
            examTime: subject.examTime || null,
            examTimePeriod: subject.examTimePeriod || null,
            remark: subject.remark || null,
          })),
        })),
      });
      message.success("考试成绩已保存");
      setScoreOpen(false);
      await loadStudents();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试成绩保存失败");
    } finally {
      setModalSaving(false);
    }
  }

  function renderStudentResult(state?: StudentResultState) {
    if (!state) {
      return null;
    }
    return (
      <div className="student-result">
        <div className="result-title">
          <CheckCircle2 size={16} />
          <strong>{actionTitle(state.action)}</strong>
        </div>
        <p>{state.result.message}</p>
        <div className="result-list">
          {state.result.results.map((item) => (
            <div key={`${item.field}-${item.status}`} className="result-item">
              <Tag color={item.status === "SUCCESS" ? "green" : item.status === "FAILED" ? "red" : "default"}>
                {item.status === "SUCCESS" ? "成功" : item.status === "FAILED" ? "失败" : "跳过"}
              </Tag>
              <span>{item.label}</span>
              {item.reason ? <small>{item.reason}</small> : null}
            </div>
          ))}
        </div>
      </div>
    );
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
              <Input placeholder="https://bns.hlxfjy.cn" suffix={<Settings size={14} />} />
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
                <Select
                  allowClear
                  placeholder="考试状态"
                  value={examStatus}
                  onChange={(value) => {
                    setExamStatus(value);
                    setPage(1);
                  }}
                  options={EXAM_STATUS_OPTIONS}
                />
              </Space>
            </Card>

            <Spin spinning={loading}>
              <section className="student-list">
                {students.length === 0 ? (
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无待填报学员" />
                ) : (
                  students.map((student) => {
                    const key = studentKey(student);
                    const isSelected = selectedStudentKey === key;
                    return (
                    <Card
                      key={key}
                      className={`student-card${isSelected ? " student-card-selected" : ""}`}
                      size="small"
                      onClick={() => selectStudent(student)}
                    >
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
                      <div className="student-exam-line">
                        <span>{student.examBatchText || "未登记考试批次"}</span>
                        <Tag color={EXAM_STATUS_TAG_COLORS[student.examStatus || "WAIT_EXAM"] || "default"}>{examStatusText(student)}</Tag>
                      </div>
                      {student.missingFields.length ? (
                        <div className="missing-fields">
                          {student.missingFields.slice(0, 5).map((item) => (
                            <Tag key={item}>{item}</Tag>
                          ))}
                        </div>
                      ) : null}
                      <div className="student-primary-actions">
                        <Button
                          size="small"
                          color="default"
                          variant="filled"
                          icon={<UserPlus size={14} />}
                          loading={actionLoading === student.studentId}
                          onClick={() => handleRegisterStudent(student)}
                        >
                          一键注册
                        </Button>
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
                      </div>
                      <div className="student-operation-bar" onClick={(event) => event.stopPropagation()}>
                        <Button
                          size="small"
                          type="primary"
                          icon={<ClipboardPenLine size={14} />}
                          loading={actionLoading === student.studentId}
                          onClick={() => handleFillSignup(student)}
                        >
                          填写报名资料
                        </Button>
                        <Button
                          size="small"
                          color="default"
                          variant="filled"
                          icon={<FileDigit size={14} />}
                          onClick={() => openPreRegistrationModal(student)}
                        >
                          填写预报名编号
                        </Button>
                        <Button
                          size="small"
                          color="default"
                          variant="filled"
                          icon={<Trophy size={14} />}
                          onClick={() => openScoreModal(student)}
                        >
                          录入成绩
                        </Button>
                        <Button
                          size="small"
                          color="default"
                          variant="filled"
                          icon={<CalendarClock size={14} />}
                          onClick={() => openExamArrangementModal(student)}
                        >
                          录入考试时间
                        </Button>
                      </div>
                      {renderStudentResult(studentResults[key])}
                    </Card>
                    );
                  })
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

          </>
        ) : null}
        <Modal
          title="登记预报名编号"
          open={preRegistrationOpen}
          okText="保存"
          cancelText="取消"
          confirmLoading={modalSaving}
          onOk={submitPreRegistration}
          onCancel={() => setPreRegistrationOpen(false)}
          destroyOnHidden
        >
          <div className="modal-hint">仅需填写预报名编号，批次信息由系统自动计算。</div>
          <Form form={preRegistrationForm} layout="vertical" preserve={false}>
            <Form.Item
              name="preRegistrationNo"
              label="预报名编号"
              rules={[{ required: true, message: "请输入预报名编号" }, { max: 100, message: "预报名编号不能超过 100 个字符" }]}
            >
              <Input allowClear placeholder="请输入预报名编号" />
            </Form.Item>
            <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
              <Input.TextArea rows={3} placeholder="请输入备注" />
            </Form.Item>
          </Form>
        </Modal>
        <Modal
          title="维护考试时间"
          open={examArrangementOpen}
          okText="保存"
          cancelText="取消"
          confirmLoading={modalSaving}
          onOk={submitExamArrangement}
          onCancel={() => setExamArrangementOpen(false)}
          destroyOnHidden
        >
          <div className="modal-hint">准考证时间为最终考试时间；未取得准考证时间时，系统使用预选时间作为临时展示。</div>
          <Form form={examArrangementForm} layout="vertical" preserve={false}>
            <Form.Item name="preselectedExamTime" label="预选时间">
              <DatePicker className="full-width" format="YYYY-MM-DD" placeholder="选择预选日期" />
            </Form.Item>
            <Form.Item name="admissionExamTime" label="准考证时间">
              <DatePicker className="full-width" format="YYYY-MM-DD" placeholder="选择准考证日期" />
            </Form.Item>
            <Form.Item name="admissionTicketNo" label="准考证号" rules={[{ max: 100, message: "准考证号不能超过 100 个字符" }]}>
              <Input allowClear placeholder="请输入准考证号" />
            </Form.Item>
            <Form.Item name="examSite" label="考试站点" rules={[{ max: 255, message: "考试站点不能超过 255 个字符" }]}>
              <Input allowClear placeholder="请输入考试站点" />
            </Form.Item>
            <Form.Item name="examAddress" label="考试地址" rules={[{ max: 500, message: "考试地址不能超过 500 个字符" }]}>
              <Input.TextArea rows={2} placeholder="请输入考试地址" />
            </Form.Item>
            <Form.Item name="paymentMethod" label="缴费方式" rules={[{ max: 32, message: "缴费方式不能超过 32 个字符" }]}>
              <Input allowClear placeholder="请输入缴费方式" />
            </Form.Item>
            <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
              <Input.TextArea rows={3} placeholder="请输入备注" />
            </Form.Item>
          </Form>
        </Modal>
        <Modal
          title="录入考试记录"
          open={scoreOpen}
          okText="保存"
          cancelText="取消"
          width={860}
          confirmLoading={modalSaving}
          onOk={submitScores}
          onCancel={() => setScoreOpen(false)}
          destroyOnHidden
        >
          <Spin spinning={scoreLoading}>
            {scoreDetail ? (
              <div className="score-editor">
                <div className="modal-hint">
                  <strong>{scoreDetail.student.name}</strong> / {scoreDetail.order.orderNo} / {scoreDetail.examStatusName}
                  {scoreDetail.nextActionName ? <span> / 下一步：{scoreDetail.nextActionName}</span> : null}
                </div>
                <div className="score-toolbar">
                  <Button size="small" icon={<CirclePlus size={14} />} onClick={addScoreAttempt}>
                    新增考试
                  </Button>
                  <span>{scoreDetail.certificate.workTypeName || scoreDetail.certificate.certificateName || "未关联工种"}</span>
                </div>
                {scoreAttempts.length === 0 ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无可编辑考试记录" /> : null}
                {scoreAttempts.map((attempt, attemptIndex) => {
                  const fixedAttempt = isFixedSubjectAttempt(attempt);
                  return (
                    <section key={attempt.key} className="score-record">
                      <div className="score-record-title">
                        <div className="score-record-heading">
                          <strong>第 {attempt.roundNo} 批次 · 第 {attempt.attemptNo} 次考试</strong>
                          <Tag color={MAKEUP_TYPE_COLORS[isNormalAttempt(attempt) ? "NORMAL" : attempt.makeupType] || "default"}>
                            {MAKEUP_TYPE_LABELS[isNormalAttempt(attempt) ? "NORMAL" : attempt.makeupType] || getMakeupTypeLabel(attempt)}
                          </Tag>
                          <Tag color="default">第 {attempt.paymentNo} 次缴费</Tag>
                          {attempt.preRegistrationNo ? <Tag color="default">预报名编号：{attempt.preRegistrationNo}</Tag> : null}
                        </div>
                        <div className="score-record-actions">
                          {!fixedAttempt ? (
                            <Button size="small" icon={<CirclePlus size={14} />} onClick={() => addScoreSubject(attempt.key)}>
                              新增科目
                            </Button>
                          ) : null}
                          {!fixedAttempt ? (
                            <Button size="small" danger icon={<Trash2 size={14} />} onClick={() => removeScoreAttempt(attempt.key)} />
                          ) : null}
                        </div>
                      </div>
                      <div className="score-record-tags">
                        {attempt.preselectedExamTime ? <Tag color="processing">预选时间：{formatDate(attempt.preselectedExamTime)}</Tag> : null}
                        {attempt.admissionExamTime ? <Tag color="green">准考证时间：{formatDate(attempt.admissionExamTime)}（最终）</Tag> : null}
                        {attempt.isShortlisted ? <Tag color="success">已入围</Tag> : null}
                        {attempt.isFreeRetake ? <Tag color="success">双科未过免费补考</Tag> : null}
                        {attempt.nextActionName ? <Tag color="blue">下一步：{attempt.nextActionName}</Tag> : null}
                      </div>
                      {attempt.subjects.length === 0 ? (
                        <div className="score-empty-subject">暂无可编辑科目</div>
                      ) : (
                        attempt.subjects.map((subject) => {
                          const displayStatus = fixedAttempt ? fixedSubjectPassStatus(subject) : subject.passStatus || "UNKNOWN";
                          return (
                            <div key={subject.key} className="score-subject-row">
                              {fixedAttempt ? (
                                <div className="score-subject-name">
                                  <strong>{subject.subjectName || "未命名科目"}</strong>
                                  <span>及格分：{subject.passScore ?? "-"}</span>
                                </div>
                              ) : (
                                <Select
                                  className="full-width"
                                  allowClear
                                  placeholder="考试科目"
                                  value={subject.ruleSubjectId}
                                  options={scoreSubjectOptions.map((option) => ({ label: option.subjectName, value: option.id }))}
                                  onChange={(value) => {
                                    if (value) {
                                      selectScoreSubject(attempt.key, subject.key, value);
                                    } else {
                                      updateScoreSubject(attempt.key, subject.key, { ruleSubjectId: undefined, subjectType: undefined, subjectName: undefined });
                                    }
                                  }}
                                />
                              )}
                              {!fixedAttempt ? (
                                <Input
                                  placeholder="科目名称"
                                  value={subject.subjectName}
                                  onChange={(event) => updateScoreSubject(attempt.key, subject.key, { subjectName: event.target.value })}
                                />
                              ) : null}
                              <DatePicker
                                className="full-width"
                                placeholder="考试日期"
                                value={subject.examTime ? dayjs(subject.examTime) : null}
                                onChange={(value) => updateScoreSubject(attempt.key, subject.key, { examTime: value?.format("YYYY-MM-DD") || null })}
                              />
                              <InputNumber
                                className="full-width"
                                min={0}
                                max={1000}
                                precision={2}
                                placeholder="成绩"
                                disabled={subject.passStatus === "ABSENT"}
                                value={subject.score}
                                onChange={(value) =>
                                  updateScoreSubject(attempt.key, subject.key, {
                                    score: value,
                                    passStatus: fixedAttempt ? derivePassStatus(value, subject.passScore) : subject.passStatus,
                                  })
                                }
                              />
                              <Select
                                value={displayStatus}
                                options={PASS_STATUS_OPTIONS}
                                onChange={(value) =>
                                  updateScoreSubject(attempt.key, subject.key, {
                                    passStatus: value,
                                    score: value === "ABSENT" ? null : subject.score,
                                  })
                                }
                              />
                              <span className="score-status-text">{passStatusText(displayStatus)}</span>
                              {!fixedAttempt ? (
                                <Button size="small" danger icon={<Trash2 size={14} />} onClick={() => removeScoreSubject(attempt.key, subject.key)} />
                              ) : null}
                            </div>
                          );
                        })
                      )}
                    </section>
                  );
                })}
              </div>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无考试记录" />
            )}
          </Spin>
        </Modal>
      </main>
    </ConfigProvider>
  );
}
