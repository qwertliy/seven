import { useEffect, useState } from "react";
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
import { DeleteOutlined, EditOutlined, PlusOutlined, SaveOutlined } from "@ant-design/icons";
import dayjs from "dayjs";
import DataTable from "@/components/DataTable";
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
  type ExamScoreStatus,
  type ExamRuleSubjectPayload,
} from "@/api/educationLifecycle";
import { formatDate, formatDateTime } from "@/utils/date";

type ExamScoreDetailDrawerProps = {
  open: boolean;
  orderId?: number;
  onClose: () => void;
  onSaved?: () => void;
};

type EditableSubject = {
  key: string;
  id?: number;
  ruleSubjectId?: number;
  subjectType?: string;
  subjectName?: string;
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
  RETAKE: "重考",
};

const MAKEUP_TYPE_COLORS: Record<string, string> = {
  NORMAL: "blue",
  MAKEUP: "orange",
  FREE_RETAKE: "green",
  RETAKE: "purple",
};

const MAKEUP_TYPE_OPTIONS = [
  { label: "正考", value: "NORMAL" },
  { label: "补考", value: "MAKEUP" },
  { label: "免费重考", value: "FREE_RETAKE" },
  { label: "重考", value: "RETAKE" },
];

const PASS_STATUS_OPTIONS = [
  { label: "待考试", value: "UNKNOWN" },
  { label: "通过", value: "PASSED" },
  { label: "未通过", value: "FAILED" },
  { label: "缺考", value: "ABSENT" },
];

/** Return display label for one exam attempt type. */
function getMakeupTypeLabel(record: Pick<ExamScoreDetailRecord, "makeupType" | "makeupTypeName">) {
  return record.makeupTypeName || MAKEUP_TYPE_LABELS[record.makeupType] || record.makeupType || "-";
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
        score: subject.score,
        passStatus: subject.passStatus || "UNKNOWN",
        examTime: subject.examTime,
        examTimePeriod: subject.examTimePeriod,
      })),
    })),
  );
}

/** Render a reusable exam score detail drawer with optional edit mode. */
function ExamScoreDetailDrawer({ open, orderId, onClose, onSaved }: ExamScoreDetailDrawerProps) {
  const [detail, setDetail] = useState<ExamScoreDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [attempts, setAttempts] = useState<EditableAttempt[]>([]);
  const [subjectOptions, setSubjectOptions] = useState<Array<{ label: string; value: number; subjectCode: string; subjectName: string }>>([]);

  const loadDetail = async () => {
    if (!orderId) return;
    setLoading(true);
    try {
      const data = await fetchExamScoreDetail(orderId);
      setDetail(data);
      setAttempts(toEditableAttempts(data));
      if (data.certificate.workTypeId) {
        const rules = await fetchExamRules({ workTypeId: data.certificate.workTypeId, status: "ACTIVE", page: 1, pageSize: 1 });
        const activeRule = rules.items[0];
        setSubjectOptions(
          (activeRule?.subjects || []).map((subject: ExamRuleSubjectPayload & { id: number }) => ({
            label: subject.subjectName,
            value: subject.id,
            subjectCode: subject.subjectCode,
            subjectName: subject.subjectName,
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
  };

  useEffect(() => {
    if (!open) return;
    setDetail(null);
    setEditing(false);
    void loadDetail();
  }, [open, orderId]);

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
    });
  };

  const addAttempt = () => {
    const maxRoundNo = Math.max(...attempts.map((item) => item.roundNo), 1);
    const sameRoundAttempts = attempts.filter((item) => item.roundNo === maxRoundNo);
    const nextAttemptNo = Math.max(...sameRoundAttempts.map((item) => item.attemptNo), 0) + 1;
    setAttempts((previous) => [
      ...previous,
      {
        key: `new-${Date.now()}`,
        roundNo: maxRoundNo,
        paymentNo: maxRoundNo,
        attemptNo: nextAttemptNo,
        makeupType: nextAttemptNo === 1 ? "NORMAL" : "MAKEUP",
        subjects: [],
      },
    ]);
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
    const payload: { batches: ExamScoreAttemptSavePayload[] } = {
      batches: attempts.map((attempt) => ({
        roundNo: attempt.roundNo,
        paymentNo: attempt.paymentNo,
        attemptNo: attempt.attemptNo,
        makeupType: attempt.makeupType,
        subjects: attempt.subjects.map((subject) => ({
          id: subject.id,
          ruleSubjectId: subject.ruleSubjectId,
          subjectType: subject.subjectType,
          subjectName: subject.subjectName,
          score: subject.score,
          passStatus: subject.passStatus,
          examTime: subject.examTime,
          examTimePeriod: subject.examTimePeriod,
          remark: subject.remark,
        })),
      })),
    };
    setSaving(true);
    try {
      const saved = await saveExamScoreDetail(orderId, payload);
      setDetail(saved);
      setAttempts(toEditableAttempts(saved));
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
              <Button onClick={() => { setAttempts(toEditableAttempts(detail)); setEditing(false); }}>取消</Button>
              <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={submit}>保存</Button>
            </>
          ) : (
            <PermissionControl permission="education:exam-score:update">
              <Button icon={<EditOutlined />} onClick={() => setEditing(true)}>编辑</Button>
            </PermissionControl>
          )}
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
            <Descriptions.Item label="身份证">{detail.student.idCardNo || "-"}</Descriptions.Item>
            <Descriptions.Item label="证书">{detail.certificate.certificateName || "-"}</Descriptions.Item>
            <Descriptions.Item label="考试批次">第 {detail.roundNo} 批次</Descriptions.Item>
            <Descriptions.Item label="第几次缴费">第 {detail.paymentNo} 次</Descriptions.Item>
            <Descriptions.Item label="预报名编号">{detail.batches?.find((batch) => batch.preRegistrationNo)?.preRegistrationNo || "-"}</Descriptions.Item>
            <Descriptions.Item label="当前状态">
              <StatusTag variant={STATUS_VARIANT[detail.examStatus] || "info"} label={detail.examStatusName} />
            </Descriptions.Item>
            <Descriptions.Item label="下一步">{detail.nextActionName || "-"}</Descriptions.Item>
            <Descriptions.Item label="最近同步">{formatDateTime(detail.lastSyncedAt)}</Descriptions.Item>
          </Descriptions>

          <div>
            <div className="mb-3 flex items-center justify-between">
              <div className="text-base font-semibold text-slate-900">考试记录</div>
              {editing ? <Button size="small" icon={<PlusOutlined />} onClick={addAttempt}>新增考试</Button> : null}
            </div>
            {editing ? (
              <div className="space-y-4">
                {attempts.map((attempt) => (
                  <section key={attempt.key} className="rounded border border-slate-200 bg-white">
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
                      <Space wrap>
                        <InputNumber min={1} precision={0} value={attempt.roundNo} addonBefore="批次" onChange={(value) => updateAttempt(attempt.key, { roundNo: value || 1, paymentNo: value || 1 })} />
                        <InputNumber min={1} precision={0} value={attempt.attemptNo} addonBefore="次数" onChange={(value) => updateAttempt(attempt.key, { attemptNo: value || 1 })} />
                        <InputNumber min={1} precision={0} value={attempt.paymentNo} addonBefore="缴费" onChange={(value) => updateAttempt(attempt.key, { paymentNo: value || 1 })} />
                        <Select className="w-32" options={MAKEUP_TYPE_OPTIONS} value={attempt.makeupType} onChange={(value) => updateAttempt(attempt.key, { makeupType: value })} />
                      </Space>
                      <Space>
                        <Button size="small" icon={<PlusOutlined />} onClick={() => addSubject(attempt.key)}>新增科目</Button>
                        <Popconfirm title="确认删除本次考试？" onConfirm={() => removeAttempt(attempt.key)}>
                          <Button size="small" danger icon={<DeleteOutlined />} />
                        </Popconfirm>
                      </Space>
                    </div>
                    <div className="space-y-3 p-4">
                      {attempt.subjects.map((subject) => (
                        <div key={subject.key} className="grid grid-cols-1 gap-3 rounded border border-slate-100 bg-slate-50 p-3 md:grid-cols-6">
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
                          <Input placeholder="科目名称" value={subject.subjectName} onChange={(event) => updateSubject(attempt.key, subject.key, { subjectName: event.target.value })} />
                          <DatePicker className="w-full" value={subject.examTime ? dayjs(subject.examTime) : null} onChange={(value) => updateSubject(attempt.key, subject.key, { examTime: value?.toISOString() || null })} />
                          <InputNumber className="w-full" min={0} max={1000} precision={2} placeholder="成绩" value={subject.score} onChange={(value) => updateSubject(attempt.key, subject.key, { score: value })} />
                          <Select options={PASS_STATUS_OPTIONS} value={subject.passStatus} onChange={(value) => updateSubject(attempt.key, subject.key, { passStatus: value })} />
                          <Button danger icon={<DeleteOutlined />} onClick={() => removeSubject(attempt.key, subject.key)}>删除</Button>
                        </div>
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            ) : detail.batches?.length ? (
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
                              { title: "成绩", dataIndex: "score", width: 100, render: (value) => value ?? "待考" },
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
