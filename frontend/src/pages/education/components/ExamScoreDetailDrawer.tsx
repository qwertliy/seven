import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Input,
  InputNumber,
  Popconfirm,
  Space,
  Tag,
  Tooltip,
  message,
} from "antd";
import { Edit3, Plus, Save, Trash2 } from "lucide-react";
import dayjs from "dayjs";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  fetchExamScoreDetail,
  fetchExamRules,
  saveExamScoreDetail,
  type ExamScoreAttemptSavePayload,
  type ExamScoreDetail,
  type ExamScoreDetailRecord,
  type ExamScoreSavePayload,
  type ExamScoreStatus,
  type LifecycleFlowType,
  type ExamRuleSubjectPayload,
} from "@/api/educationLifecycle";
import { formatDate, formatDateTime } from "@/utils/date";

type ExamScoreDetailDrawerProps = {
  open: boolean;
  orderId?: number;
  flowType?: LifecycleFlowType;
  onClose: () => void;
  onSaved?: () => void;
};

type EditableSubject = {
  key: string;
  id?: number;
  ruleSubjectId?: number;
  subjectType?: string;
  subjectName?: string;
  passScore?: number | null;
  score?: number | null;
  passStatus: string;
  examTime?: string | null;
  examTimePeriod?: string | null;
  remark?: string;
};

type EditableAttempt = {
  key: string;
  roundNo: number;
  paymentNo: number;
  attemptNo: number;
  makeupType: string;
  subjects: EditableSubject[];
};

const STATUS_VARIANT: Record<ExamScoreStatus, "info" | "success" | "warning" | "danger"> = {
  WAIT_EXAM: "info",
  PARTIAL_FAILED: "warning",
  FAILED: "danger",
  PASSED: "success",
};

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

const FIRE_OPERATOR_NAMES = new Set(["消防设施操作员", "消防设施操作员证", "消操"]);

/** Return whether one work type name should use fire-operator exam labels. */
function isFireOperatorWorkType(workTypeName?: string | null) {
  return Boolean(workTypeName && FIRE_OPERATOR_NAMES.has(workTypeName));
}

/** Return display label for one exam attempt type. */
function getMakeupTypeLabel(record: Pick<ExamScoreDetailRecord, "makeupType" | "makeupTypeName">) {
  return record.makeupTypeName || MAKEUP_TYPE_LABELS[record.makeupType] || record.makeupType || "-";
}

/** Return whether one exam attempt is a formal exam with fixed subjects. */
function isNormalAttempt(attempt: Pick<EditableAttempt, "makeupType" | "roundNo" | "attemptNo">) {
  return (attempt.roundNo || 1) === 1 && (attempt.attemptNo || 1) === 1 ? true : attempt.makeupType === "NORMAL";
}

/** Return whether an attempt uses system-generated fixed subjects. */
function isFixedSubjectAttempt(attempt: Pick<EditableAttempt, "makeupType" | "roundNo" | "attemptNo">) {
  return isNormalAttempt(attempt) || ["MAKEUP", "FREE_RETAKE"].includes(attempt.makeupType);
}

/** Derive one subject status from score and rule pass score. */
function derivePassStatus(score?: number | null, passScore?: number | null) {
  if (score === null || score === undefined || passScore === null || passScore === undefined) return "UNKNOWN";
  return Number(score) >= Number(passScore) ? "PASSED" : "FAILED";
}

/** Return the status that should be submitted for one fixed exam subject. */
function fixedSubjectPassStatus(subject: Pick<EditableSubject, "score" | "passScore" | "passStatus">) {
  if (subject.passStatus === "ABSENT") return "ABSENT";
  return derivePassStatus(subject.score, subject.passScore);
}

/** Compare two exam attempt keys in chronological order. */
function compareAttempt(left: Pick<EditableAttempt, "roundNo" | "paymentNo" | "attemptNo">, right: Pick<EditableAttempt, "roundNo" | "paymentNo" | "attemptNo">) {
  return (left.roundNo - right.roundNo) || (left.paymentNo - right.paymentNo) || (left.attemptNo - right.attemptNo);
}

/** Return fixed-subject rows for a new or existing attempt. */
function buildSubjectsFromOptions(
  attemptKey: string,
  options: Array<{ label: string; value: number; subjectCode: string; subjectName: string; passScore?: number | null }>,
  previousSubjects: EditableSubject[] = [],
) {
  const previousByCode = new Map(previousSubjects.map((subject) => [subject.subjectType, subject]));
  return options.map((option) => {
    const previous = previousByCode.get(option.subjectCode);
    const score = previous?.score ?? null;
    return {
      key: previous?.key || `fixed-${attemptKey}-${option.subjectCode}`,
      id: previous?.id,
      ruleSubjectId: option.value,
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

/** Return the default exam type for the next attempt from the current lifecycle action. */
function nextAttemptType(detail: ExamScoreDetail | null, nextAttemptNo: number) {
  if (nextAttemptNo === 1) return "NORMAL";
  if (detail?.nextAction === "REAPPLY") return "NORMAL";
  if (detail?.nextAction === "FREE_RETAKE") return "FREE_RETAKE";
  return "MAKEUP";
}

/** Return the next editable attempt numbers for the selected business exam type. */
function nextAttemptNumbers(attempts: EditableAttempt[], newPaidBatch = false) {
  const maxRoundNo = Math.max(...attempts.map((item) => item.roundNo), 1);
  if (newPaidBatch) {
    return {
      roundNo: maxRoundNo + 1,
      paymentNo: maxRoundNo + 1,
      attemptNo: 1,
    };
  }
  const sameRoundAttempts = attempts.filter((item) => item.roundNo === maxRoundNo);
  return {
    roundNo: maxRoundNo,
    paymentNo: maxRoundNo,
    attemptNo: Math.max(...sameRoundAttempts.map((item) => item.attemptNo), 0) + 1,
  };
}

/** Return whether the preselected and admission-ticket exam times differ. */
function hasExamTimeMismatch(record: Pick<ExamScoreDetailRecord, "preselectedExamTime" | "admissionExamTime">) {
  return Boolean(record.preselectedExamTime && record.admissionExamTime && record.preselectedExamTime !== record.admissionExamTime);
}

/** Convert server detail into editable attempt rows. */
function toEditableAttempts(detail: ExamScoreDetail | null): EditableAttempt[] {
  if (!detail) return [];
  return detail.batches.flatMap((batch) =>
    batch.records.map((record) => ({
      key: `${record.roundNo}-${record.paymentNo}-${record.attemptNo}`,
      roundNo: record.roundNo,
      paymentNo: record.paymentNo,
      attemptNo: record.attemptNo,
      makeupType: record.makeupType || "NORMAL",
      subjects: record.subjects.map((subject) => ({
        key: String(subject.id || `${record.roundNo}-${record.attemptNo}-${subject.subjectType}`),
        id: subject.id,
        ruleSubjectId: subject.ruleSubjectId,
        subjectType: subject.subjectType,
        subjectName: subject.subjectName,
        passScore: subject.passScore,
        score: subject.score,
        passStatus: subject.passStatus || "UNKNOWN",
        examTime: subject.examTime,
        examTimePeriod: subject.examTimePeriod,
      })),
    })),
  );
}

/** Return generic work type exam records in stable chronological order. */
function getGenericExamRecords(detail: ExamScoreDetail) {
  return detail.batches
    .flatMap((batch) => batch.records)
    .sort((left, right) => compareAttempt(left, right));
}

/** Render a reusable exam score detail drawer with optional edit mode. */
function ExamScoreDetailDrawer({ open, orderId, flowType, onClose, onSaved }: ExamScoreDetailDrawerProps) {
  const [detail, setDetail] = useState<ExamScoreDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [attempts, setAttempts] = useState<EditableAttempt[]>([]);
  const [deletedAttempts, setDeletedAttempts] = useState<Array<{ roundNo: number; paymentNo: number; attemptNo: number }>>([]);
  const [subjectOptions, setSubjectOptions] = useState<Array<{ label: string; value: number; subjectCode: string; subjectName: string; passScore?: number | null }>>([]);
  const isFireOperator = flowType ? flowType === "FIRE_OPERATOR" : isFireOperatorWorkType(detail?.certificate.workTypeName);
  const genericExamRecords = useMemo(() => (detail && !isFireOperator ? getGenericExamRecords(detail) : []), [detail, isFireOperator]);
  const canEditByScope = Boolean(detail?.canUpdate);

  const loadDetail = useCallback(async () => {
    if (!orderId) return;
    setLoading(true);
    try {
      const data = await fetchExamScoreDetail(orderId);
      setDetail(data);
      setAttempts(toEditableAttempts(data));
      setDeletedAttempts([]);
      if (data.certificate.workTypeId) {
        const rules = await fetchExamRules({ workTypeId: data.certificate.workTypeId, status: "ACTIVE", page: 1, pageSize: 1 });
        const activeRule = rules.items[0];
        setSubjectOptions(
          (activeRule?.subjects || []).map((subject: ExamRuleSubjectPayload & { id: number }) => ({
            label: subject.subjectName,
            value: subject.id,
            subjectCode: subject.subjectCode,
            subjectName: subject.subjectName,
            passScore: subject.passScore,
          })),
        );
      } else {
        setSubjectOptions([]);
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试信息加载失败");
    } finally {
      setLoading(false);
    }
  }, [orderId]);

  const fixedSubjectsForAttempt = useCallback(
    (attempt: EditableAttempt, previousAttempts: EditableAttempt[]) => {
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
        const makeupOptions = subjectOptions.filter((option) => failedSubjectCodes.has(option.subjectCode));
        return buildSubjectsFromOptions(attempt.key, makeupOptions, attempt.subjects);
      }
      return buildSubjectsFromOptions(attempt.key, subjectOptions, attempt.subjects);
    },
    [subjectOptions],
  );

  const syncFixedSubjects = useCallback(
    (items: EditableAttempt[]) =>
      items.map((attempt) => {
        if (!isFixedSubjectAttempt(attempt)) return attempt;
        return {
          ...attempt,
          makeupType: isNormalAttempt(attempt) ? "NORMAL" : attempt.makeupType,
          subjects: fixedSubjectsForAttempt(attempt, items),
        };
      }),
    [fixedSubjectsForAttempt],
  );

  useEffect(() => {
    if (!open) return;
    setDetail(null);
    setEditing(false);
    setDeletedAttempts([]);
    void loadDetail();
  }, [open, loadDetail]);

  useEffect(() => {
    if (!editing || subjectOptions.length === 0) return;
    setAttempts((previous) => syncFixedSubjects(previous));
  }, [editing, subjectOptions, syncFixedSubjects]);

  const updateAttempt = (key: string, patch: Partial<EditableAttempt>) => {
    setAttempts((previous) => previous.map((item) => (item.key === key ? { ...item, ...patch } : item)));
  };

  const updateSubject = (attemptKey: string, subjectKey: string, patch: Partial<EditableSubject>) => {
    setAttempts((previous) =>
      previous.map((attempt) =>
        attempt.key === attemptKey
          ? {
              ...attempt,
              subjects: attempt.subjects.map((subject) => (subject.key === subjectKey ? { ...subject, ...patch } : subject)),
            }
          : attempt,
      ),
    );
  };

  const selectSubject = (attemptKey: string, subjectKey: string, ruleSubjectId: number) => {
    const option = subjectOptions.find((item) => item.value === ruleSubjectId);
    updateSubject(attemptKey, subjectKey, {
      ruleSubjectId,
      subjectType: option?.subjectCode,
      subjectName: option?.subjectName,
      passScore: option?.passScore,
    });
  };

  const addAttempt = () => {
    setAttempts((previous) => {
      const maxRoundNo = Math.max(...previous.map((item) => item.roundNo), 1);
      const sameRoundAttempts = previous.filter((item) => item.roundNo === maxRoundNo);
      const nextAttemptNo = Math.max(...sameRoundAttempts.map((item) => item.attemptNo), 0) + 1;
      const nextMakeupType = nextAttemptType(detail, nextAttemptNo);
      const numbers = nextAttemptNumbers(previous, detail?.nextAction === "REAPPLY");
      const makeupType = numbers.attemptNo === 1 ? "NORMAL" : nextMakeupType;
      const nextAttempt = {
        key: `new-${Date.now()}`,
        roundNo: numbers.roundNo,
        paymentNo: numbers.paymentNo,
        attemptNo: numbers.attemptNo,
        makeupType,
        subjects: [],
      };
      return [...previous, { ...nextAttempt, subjects: fixedSubjectsForAttempt(nextAttempt, previous) }];
    });
  };

  const addSubject = (attemptKey: string) => {
    updateAttempt(attemptKey, {
      subjects: [
        ...(attempts.find((item) => item.key === attemptKey)?.subjects || []),
        {
          key: `new-subject-${Date.now()}`,
          subjectType: "",
          subjectName: "",
          passStatus: "UNKNOWN",
          score: null,
        },
      ],
    });
  };

  const removeAttempt = (attemptKey: string) => {
    const target = attempts.find((item) => item.key === attemptKey);
    if (target && !target.key.startsWith("new-")) {
      setDeletedAttempts((items) => {
        const exists = items.some(
          (item) =>
            item.roundNo === target.roundNo &&
            item.paymentNo === target.paymentNo &&
            item.attemptNo === target.attemptNo,
        );
        return exists
          ? items
          : [
              ...items,
              {
                roundNo: target.roundNo,
                paymentNo: target.paymentNo,
                attemptNo: target.attemptNo,
              },
            ];
      });
    }
    setAttempts((previous) => previous.filter((item) => item.key !== attemptKey));
  };

  const removeSubject = (attemptKey: string, subjectKey: string) => {
    setAttempts((previous) =>
      previous.map((attempt) =>
        attempt.key === attemptKey
          ? { ...attempt, subjects: attempt.subjects.filter((subject) => subject.key !== subjectKey) }
          : attempt,
      ),
    );
  };

  const submit = async () => {
    if (!orderId) return;
    const normalizedAttempts = syncFixedSubjects(attempts);
    const payload: ExamScoreSavePayload = {
      batches: normalizedAttempts.map((attempt) => ({
        roundNo: attempt.roundNo,
        paymentNo: attempt.paymentNo,
        attemptNo: attempt.attemptNo,
        makeupType: attempt.makeupType,
        subjects: attempt.subjects.map((subject) => ({
          id: subject.id,
          ruleSubjectId: subject.ruleSubjectId,
          subjectType: subject.subjectType,
          subjectName: subject.subjectName,
          score: subject.passStatus === "ABSENT" ? null : subject.score,
          passStatus: isFixedSubjectAttempt(attempt) ? fixedSubjectPassStatus(subject) : subject.passStatus,
          examTime: subject.examTime,
          examTimePeriod: subject.examTimePeriod,
          remark: subject.remark,
        })),
      })),
    };
    if (deletedAttempts.length) {
      payload.deletedAttempts = deletedAttempts;
    }
    setSaving(true);
    try {
      const saved = await saveExamScoreDetail(orderId, payload);
      setDetail(saved);
      setAttempts(toEditableAttempts(saved));
      setDeletedAttempts([]);
      setEditing(false);
      message.success("考试信息已保存");
      onSaved?.();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试信息保存失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Drawer
      title="考试信息"
      open={open}
      onClose={onClose}
      width={960}
      destroyOnClose
          extra={
        <Space>
          {editing ? (
            <>
              <Button onClick={() => { setAttempts(toEditableAttempts(detail)); setDeletedAttempts([]); setEditing(false); }}>取消</Button>
              <Button type="primary" icon={<Save size={16} />} loading={saving} onClick={submit}>保存</Button>
            </>
          ) : canEditByScope ? (
              <PermissionControl permission="education:exam-score:update">
                <Button icon={<Edit3 size={16} />} onClick={() => setEditing(true)}>编辑</Button>
              </PermissionControl>
          ) : null}
        </Space>
      }
    >
      {loading ? (
        <div className="py-10 text-center text-slate-500">加载中...</div>
      ) : detail ? (
        <div className="space-y-5">
          <Descriptions bordered size="small" column={2}>
            <Descriptions.Item label="姓名">{detail.student.name}</Descriptions.Item>
            <Descriptions.Item label="电话">{detail.student.phone || "-"}</Descriptions.Item>
            <Descriptions.Item label="身份证">
              <MaskedCopyText
                value={detail.student.idCardNo}
                masked
                maskType="idCard"
                tooltipTitle="点击复制身份证号"
                copySuccessMessage="身份证号已复制"
                copyErrorMessage="复制身份证号失败"
              />
            </Descriptions.Item>
            <Descriptions.Item label="证书">{detail.certificate.certificateName || "-"}</Descriptions.Item>
            {isFireOperator ? <Descriptions.Item label="考试批次">第 {detail.roundNo} 批次</Descriptions.Item> : null}
            {isFireOperator ? <Descriptions.Item label="第几次缴费">第 {detail.paymentNo} 次</Descriptions.Item> : null}
            {isFireOperator ? <Descriptions.Item label="预报名编号">{detail.batches?.find((batch) => batch.preRegistrationNo)?.preRegistrationNo || "-"}</Descriptions.Item> : null}
            <Descriptions.Item label="当前状态">
              <StatusTag variant={STATUS_VARIANT[detail.examStatus] || "info"} label={detail.examStatusName} />
            </Descriptions.Item>
            {isFireOperator ? <Descriptions.Item label="下一步">{detail.nextActionName || "-"}</Descriptions.Item> : null}
            <Descriptions.Item label="最近同步">{formatDateTime(detail.lastSyncedAt)}</Descriptions.Item>
          </Descriptions>

          <div>
            <div className="mb-3 flex items-center justify-between">
              <div className="text-base font-semibold text-slate-900">{isFireOperator ? "考试记录" : "考试成绩历史"}</div>
              {editing && canEditByScope ? (
                <PermissionControl permission="education:exam-score:update">
                  <Button size="small" icon={<Plus size={16} />} onClick={addAttempt}>新增考试</Button>
                </PermissionControl>
              ) : null}
            </div>
            {editing ? (
              <div className="space-y-4">
                {attempts.map((attempt, attemptIndex) => (
                  <section key={attempt.key} className="rounded border border-slate-200 bg-white">
                    {isFireOperator ? (
                      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
                        <Space wrap>
                          <InputNumber disabled min={1} precision={0} value={attempt.roundNo} addonBefore="批次" />
                          <InputNumber disabled min={1} precision={0} value={attempt.attemptNo} addonBefore="次数" />
                          <InputNumber disabled min={1} precision={0} value={attempt.paymentNo} addonBefore="缴费" />
                          <Tag color={MAKEUP_TYPE_COLORS[isNormalAttempt(attempt) ? "NORMAL" : attempt.makeupType] || "default"}>
                            {MAKEUP_TYPE_LABELS[isNormalAttempt(attempt) ? "NORMAL" : attempt.makeupType] || attempt.makeupType}
                          </Tag>
                        </Space>
                        <Space>
                          {isFixedSubjectAttempt(attempt) ? null : (
                            <PermissionControl permission="education:exam-score:update">
                              <Button size="small" icon={<Plus size={16} />} onClick={() => addSubject(attempt.key)}>新增科目</Button>
                            </PermissionControl>
                          )}
                          <PermissionControl permission="education:exam-score:update">
                            <Popconfirm title="确认删除本次考试？" onConfirm={() => removeAttempt(attempt.key)}>
                              <Button size="small" danger icon={<Trash2 size={16} />} />
                            </Popconfirm>
                          </PermissionControl>
                        </Space>
                      </div>
                    ) : (
                      <div className="border-b border-slate-100 px-4 py-3">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <span className="font-medium text-slate-900">第 {attemptIndex + 1} 次考试</span>
                          <Space>
                            <PermissionControl permission="education:exam-score:update">
                              <Button size="small" icon={<Plus size={16} />} onClick={() => addSubject(attempt.key)}>新增科目</Button>
                            </PermissionControl>
                            <PermissionControl permission="education:exam-score:update">
                              <Popconfirm title="确认删除本次考试？" onConfirm={() => removeAttempt(attempt.key)}>
                                <Button size="small" danger icon={<Trash2 size={16} />} />
                              </Popconfirm>
                            </PermissionControl>
                          </Space>
                        </div>
                      </div>
                    )}
                    <div className="space-y-3 p-4">
                      {attempt.subjects.map((subject) => (
                        <div key={subject.key} className="grid grid-cols-1 gap-3 rounded border border-slate-100 bg-slate-50 p-3 md:grid-cols-6">
                          {isFixedSubjectAttempt(attempt) ? (
                            <div className="flex min-h-8 items-center rounded border border-slate-200 bg-white px-3 text-sm text-slate-700">{subject.subjectName || "-"}</div>
                          ) : (
                            <Select<number>
                              allowClear
                              placeholder="考试科目"
                              options={subjectOptions}
                              value={subject.ruleSubjectId}
                              onChange={(value) => {
                                if (value) {
                                  selectSubject(attempt.key, subject.key, value);
                                } else {
                                  updateSubject(attempt.key, subject.key, { ruleSubjectId: undefined });
                                }
                              }}
                            />
                          )}
                          {isFixedSubjectAttempt(attempt) ? (
                            <div className="flex min-h-8 items-center rounded border border-slate-200 bg-white px-3 text-sm text-slate-500">及格分：{subject.passScore ?? "-"}</div>
                          ) : (
                            <Input placeholder="科目名称" value={subject.subjectName} onChange={(event) => updateSubject(attempt.key, subject.key, { subjectName: event.target.value })} />
                          )}
                          <DatePicker className="w-full" value={subject.examTime ? dayjs(subject.examTime) : null} onChange={(value) => updateSubject(attempt.key, subject.key, { examTime: value?.toISOString() || null })} />
                          <InputNumber
                            className="w-full"
                            min={0}
                            max={1000}
                            precision={2}
                            placeholder="成绩"
                            disabled={subject.passStatus === "ABSENT"}
                            value={subject.score}
                            onChange={(value) =>
                              updateSubject(attempt.key, subject.key, {
                                score: value,
                                passStatus: isFixedSubjectAttempt(attempt) ? derivePassStatus(value, subject.passScore) : subject.passStatus,
                              })
                            }
                          />
                          <Select
                            options={PASS_STATUS_OPTIONS}
                            value={isFixedSubjectAttempt(attempt) ? fixedSubjectPassStatus(subject) : subject.passStatus}
                            onChange={(value) =>
                              updateSubject(attempt.key, subject.key, {
                                passStatus: value,
                                score: value === "ABSENT" ? null : subject.score,
                              })
                            }
                          />
                          {isFixedSubjectAttempt(attempt) ? null : (
                            <PermissionControl permission="education:exam-score:update">
                              <Button danger icon={<Trash2 size={16} />} onClick={() => removeSubject(attempt.key, subject.key)}>删除</Button>
                            </PermissionControl>
                          )}
                        </div>
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            ) : !isFireOperator && genericExamRecords.length ? (
              <div className="space-y-4">
                {genericExamRecords.map((record, recordIndex) => (
                  <section key={`${record.roundNo}-${record.paymentNo}-${record.attemptNo}`} className="rounded border border-slate-200 bg-white">
                    <div className="border-b border-slate-100 px-4 py-3">
                      <span className="text-base font-semibold text-slate-900">第 {recordIndex + 1} 次考试</span>
                    </div>
                    <div className="p-4">
                      <DataTable
                        rowKey={(subject) => `${record.roundNo}-${record.paymentNo}-${record.attemptNo}-${subject.id || subject.subjectType}`}
                        size="small"
                        pagination={false}
                        columns={[
                          { title: "科目", dataIndex: "subjectName", width: 120 },
                          { title: "考试时间", dataIndex: "examTime", width: 140, render: (value) => formatDate(value) },
                          { title: "时间段", dataIndex: "examTimePeriod", width: 100, render: (value) => value || "-" },
                          { title: "成绩", dataIndex: "score", width: 100, render: (value, subject) => subject.passStatus === "ABSENT" ? "缺考" : value ?? "待考" },
                          { title: "结果", dataIndex: "passStatusName", width: 120 },
                          { title: "同步时间", dataIndex: "syncedAt", width: 170, render: (value) => formatDateTime(value) },
                        ]}
                        dataSource={record.subjects}
                      />
                    </div>
                  </section>
                ))}
              </div>
            ) : isFireOperator && detail.batches?.length ? (
              <div className="space-y-4">
                {detail.batches.map((batch) => (
                  <section key={`${batch.roundNo}-${batch.paymentNo}`} className="rounded border border-slate-200 bg-white">
                    <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-3">
                      <span className="text-base font-semibold text-slate-900">第 {batch.roundNo} 批次考试</span>
                      <Tag color="blue">第 {batch.paymentNo} 次缴费</Tag>
                      {batch.preRegistrationNo ? <Tag color="default">预报名编号：{batch.preRegistrationNo}</Tag> : null}
                    </div>
                    <div className="space-y-3 p-4">
                      {batch.records.map((record) => (
                        <div key={`${record.roundNo}-${record.paymentNo}-${record.attemptNo}`} className="rounded border border-slate-100 bg-slate-50 p-3">
                          <div className="mb-3 flex flex-wrap items-center gap-2">
                            <span className="font-medium text-slate-900">第 {record.attemptNo} 次考试</span>
                            <Tag color={MAKEUP_TYPE_COLORS[record.makeupType] || "default"}>{getMakeupTypeLabel(record)}</Tag>
                            {record.preRegistrationNo ? <Tag color="default">预报名编号：{record.preRegistrationNo}</Tag> : null}
                            {record.isShortlisted ? <Tag color="success">已入围</Tag> : null}
                            {record.preselectedExamTime ? <Tag color="processing">预选时间：{formatDate(record.preselectedExamTime)}</Tag> : null}
                            {record.admissionExamTime ? <Tag color="green">准考证时间：{formatDate(record.admissionExamTime)}（最终）</Tag> : null}
                            {hasExamTimeMismatch(record) ? (
                              <Tooltip title={`预选时间：${formatDate(record.preselectedExamTime)}；准考证时间：${formatDate(record.admissionExamTime)}。最终以准考证时间为准。`}>
                                <Tag color="warning">时间变更</Tag>
                              </Tooltip>
                            ) : null}
                            {record.isFreeRetake ? <Tag color="success">双科未过免费补考</Tag> : null}
                            {record.nextActionName ? <Tag color="blue">下一步：{record.nextActionName}</Tag> : null}
                          </div>
                          <DataTable
                            rowKey="id"
                            size="small"
                            pagination={false}
                            columns={[
                              { title: "科目", dataIndex: "subjectName", width: 120 },
                              { title: "考试时间", dataIndex: "examTime", width: 140, render: (value) => formatDate(value) },
                              { title: "时间段", dataIndex: "examTimePeriod", width: 100, render: (value) => value || "-" },
                              { title: "成绩", dataIndex: "score", width: 100, render: (value, subject) => subject.passStatus === "ABSENT" ? "缺考" : value ?? "待考" },
                              { title: "结果", dataIndex: "passStatusName", width: 120 },
                              { title: "同步时间", dataIndex: "syncedAt", width: 170, render: (value) => formatDateTime(value) },
                            ]}
                            dataSource={record.subjects}
                          />
                        </div>
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            ) : (
              <div className="rounded border border-dashed border-slate-200 py-10 text-center text-slate-400">暂无考试记录</div>
            )}
          </div>
        </div>
      ) : null}
    </Drawer>
  );
}

export default ExamScoreDetailDrawer;
