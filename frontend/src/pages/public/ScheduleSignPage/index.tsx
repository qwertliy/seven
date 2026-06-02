import { useEffect, useState } from "react";
import { Alert, Button, Form, Input, Result, Spin, Tag } from "antd";
import { useParams } from "react-router-dom";
import {
  fetchPublicScheduleSigning,
  submitPublicScheduleSigning,
  type PublicScheduleSignResult,
  type PublicScheduleSigning,
  type ScheduleCourseType,
} from "@/api/booking";
import { formatDate, formatDateTimeSecond, formatTime } from "@/utils/date";

const COURSE_TYPE_LABELS: Record<ScheduleCourseType, string> = {
  OFFLINE: "线下实操",
  LIVE: "直播课",
  ONE_TO_ONE: "一对一辅导",
};

type SignFormValues = {
  phone: string;
};

function studentDisplayText(result: PublicScheduleSignResult) {
  return [result.studentIndex, result.studentName, result.professionalType].filter((item) => item !== undefined && item !== null && item !== "").join("-");
}

/**
 * Render public student QR-code sign-in page for one teaching schedule.
 */
function ScheduleSignPage() {
  const { id } = useParams();
  const scheduleId = Number(id);
  const [form] = Form.useForm<SignFormValues>();
  const [schedule, setSchedule] = useState<PublicScheduleSigning | null>(null);
  const [result, setResult] = useState<PublicScheduleSignResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    async function loadSchedule() {
      if (!Number.isFinite(scheduleId) || scheduleId <= 0) {
        setError("签到链接无效");
        setLoading(false);
        return;
      }
      try {
        setSchedule(await fetchPublicScheduleSigning(scheduleId));
      } catch (err) {
        setError(err instanceof Error ? err.message : "课程信息加载失败");
      } finally {
        setLoading(false);
      }
    }
    void loadSchedule();
  }, [scheduleId]);

  async function submitSign() {
    setNotice("");
    setResult(null);
    setSubmitting(true);
    try {
      const values = await form.validateFields();
      const data = await submitPublicScheduleSigning(scheduleId, values.phone.trim());
      setResult(data);
      setSchedule(data.schedule);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "签到失败，请稍后重试");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 px-4 py-12">
        <div className="flex min-h-[320px] items-center justify-center">
          <Spin tip="正在加载课程" />
        </div>
      </div>
    );
  }

  if (error || !schedule) {
    return (
      <div className="min-h-screen bg-slate-50 px-4 py-12">
        <div className="mx-auto max-w-[520px]">
          <Alert type="error" showIcon message="签到页面不可用" description={error || "课程不存在"} />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-8">
      <main className="mx-auto max-w-[520px]">
        <section className="rounded-[8px] border border-slate-200 bg-white p-5 shadow-[0_8px_28px_rgba(15,23,42,0.08)]">
          <div className="mb-4 flex items-start justify-between gap-3">
            <div>
              <div className="text-sm text-slate-500">课程签到</div>
              <h1 className="m-0 mt-1 text-xl font-semibold text-slate-900">{schedule.courseName}</h1>
            </div>
            <Tag color="blue">{COURSE_TYPE_LABELS[schedule.courseType]}</Tag>
          </div>
          <div className="space-y-3 rounded-[8px] bg-slate-50 p-4 text-sm text-slate-700">
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">上课日期</span>
              <span className="font-medium text-slate-900">{formatDate(schedule.startTime)}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">上课时间</span>
              <span className="font-medium text-slate-900">
                {formatTime(schedule.startTime)} - {formatTime(schedule.endTime)}
              </span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">教学站点</span>
              <span className="font-medium text-slate-900">{schedule.siteName || ""}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">讲师</span>
              <span className="font-medium text-slate-900">{schedule.teacherName || ""}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">上午签到</span>
              <span className="font-medium text-slate-900">
                {formatDateTimeSecond(schedule.morningSignStartTime, "")} - {formatDateTimeSecond(schedule.morningSignEndTime, "")}
              </span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-slate-500">下午签到</span>
              <span className="font-medium text-slate-900">
                {formatDateTimeSecond(schedule.afternoonSignStartTime, "")} - {formatDateTimeSecond(schedule.afternoonSignEndTime, "")}
              </span>
            </div>
          </div>

          {result?.success ? (
            <div className="mt-5 text-center">
              {studentDisplayText(result) ? (
                <div className="mb-2 text-2xl font-semibold leading-8 text-slate-900">
                  {studentDisplayText(result)}
                </div>
              ) : null}
              <Result
                status="success"
                title="签到成功"
                subTitle="您已完成本课程签到"
                className="pb-0 pt-2"
              />
            </div>
          ) : (
            <Form form={form} layout="vertical" className="mt-5" onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                void submitSign();
              }
            }}>
              <Form.Item
                name="phone"
                label="手机号"
                rules={[
                  { required: true, message: "请输入手机号" },
                  { pattern: /^1\d{10}$/, message: "请输入11位手机号" },
                ]}
              >
                <Input inputMode="tel" maxLength={11} placeholder="请输入报名手机号" />
              </Form.Item>
              {notice ? <Alert className="mb-4" type="warning" showIcon message={notice} /> : null}
              <Button type="primary" block size="large" loading={submitting} onClick={submitSign}>
                确认签到
              </Button>
            </Form>
          )}
        </section>
      </main>
    </div>
  );
}

export default ScheduleSignPage;
