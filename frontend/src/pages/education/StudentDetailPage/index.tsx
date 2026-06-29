import { useEffect, useState, type ReactNode } from "react";
import { Button, Empty, Progress, Space, Statistic, message } from "antd";
import {
  ArrowLeftOutlined,
  EditOutlined,
  PhoneOutlined,
} from "@ant-design/icons";
import { Link, useParams } from "react-router-dom";
import DataTable from "@/components/DataTable";
import StudentLearningTabs from "@/components/StudentLearningTabs";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import COrderStatusTag from "@/components/COrderStatusTag";
import StatusTag from "@/components/StatusTag";
import StudentFormModal from "@/pages/education/StudentFormModal";
import OrderExamStatusButton from "@/pages/education/components/OrderExamStatusButton";
import {
  fetchStudentDetail,
  type StudentCertificateSummary,
  type StudentDetail,
  type StudentOrderPreview,
  type StudentStatus,
} from "@/api/students";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDate, formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "@/pages/crm/detail.css";

type InfoItem = {
  label: string;
  value?: string | number | null;
  node?: ReactNode;
};

const STUDENT_STATUS_LABELS: Record<StudentStatus, string> = {
  ACTIVE: "在学",
  PENDING: "待确认",
  COMPLETED: "已完成",
  REFUNDED: "已退费",
};

const EXAM_STATUS_LABELS: Record<string, string> = {
  UNKNOWN: "待定",
  WAIT_EXAM: "待考试/待出成绩",
  PARTIAL_FAILED: "部分科目未通过",
  FAILED: "全科未通过",
  PASSED: "已通过",
};

const OCR_STATUS_LABELS: Record<string, string> = {
  SUCCESS: "已识别",
  FAILED: "识别失败",
  NOT_CONFIGURED: "未配置",
};

function textOrDash(value?: string | number | null) {
  if (value === undefined || value === null || value === "") return "-";
  return String(value);
}

function money(value?: number) {
  return new Intl.NumberFormat("zh-CN", {
    style: "currency",
    currency: "CNY",
    maximumFractionDigits: 0,
  }).format(value ?? 0);
}

function statusTag(status?: StudentStatus) {
  if (status === "ACTIVE") return <StatusTag variant="success" label="在学" />;
  if (status === "COMPLETED") return <StatusTag variant="info" label="已完成" />;
  return <StatusTag variant="warning" label={status ? STUDENT_STATUS_LABELS[status] : "待确认"} />;
}

function ocrStatusTag(status?: string | null) {
  if (status === "SUCCESS") return <StatusTag variant="success" label="已识别" />;
  if (status === "FAILED") return <StatusTag variant="danger" label="识别失败" />;
  if (status === "NOT_CONFIGURED") return <StatusTag variant="warning" label="未配置" />;
  return <StatusTag variant="info" label={status ? OCR_STATUS_LABELS[status] ?? status : "未识别"} />;
}

function InfoGrid({
  items,
  columns = "four",
}: {
  items: InfoItem[];
  columns?: "one" | "two" | "four";
}) {
  return (
    <div
      className={`crm-info-grid ${
        columns === "one" ? "one" : columns === "two" ? "two" : ""
      }`}
    >
      {items.map((item) => (
        <div key={item.label}>
          <div className="crm-info-label">{item.label}</div>
          <div className="crm-info-value">{item.node ?? textOrDash(item.value)}</div>
        </div>
      ))}
    </div>
  );
}

function DetailSection({
  title,
  extra,
  children,
}: {
  title: string;
  extra?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="crm-detail-section">
      <div className="crm-detail-section-header">
        <div className="crm-detail-section-title">{title}</div>
        {extra}
      </div>
      <div className="crm-detail-section-body">{children}</div>
    </section>
  );
}

function OrderRecordList({ orders }: { orders: StudentOrderPreview[] }) {
  if (!orders.length) return <Empty description="暂无订单记录" />;
  return (
    <div className="space-y-3">
      {orders.slice(0, 6).map((order) => (
        <div key={order.id} className="border-b border-slate-100 pb-3 last:border-b-0">
          <div className="flex items-center justify-between gap-3">
            <span className="min-w-0 truncate text-[13px] text-slate-800">{order.productName || "-"}</span>
            <span className="font-semibold text-emerald-600">{money(order.paidAmount)}</span>
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {formatDateTime(order.createdAt)}
          </div>
          <div className="mt-2">
            <COrderStatusTag
              status={order.status}
              orderEffectStatus={order.orderEffectStatus}
              orderEffectReason={order.orderEffectReason}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function CertificateList({ certificates }: { certificates: StudentCertificateSummary[] }) {
  if (!certificates.length) {
    return (
      <div className="py-3">
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无证书" />
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {certificates.map((item) => (
        <div key={item.certificateId} className="rounded-[8px] bg-slate-50 px-3 py-3">
          <div className="font-medium text-slate-800">{item.certificateName || "-"}</div>
          <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            <span>订单数：{item.orderCount}</span>
            <span>科考：{EXAM_STATUS_LABELS[item.latestExamStatus || ""] ?? item.latestExamStatus ?? "-"}</span>
            <span>证书编号：{item.certificateNumber || "-"}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

/**
 * Render education student detail page based on the P0 student-detail prototype.
 */
function StudentDetailPage() {
  const { user } = useAuth();
  const { id } = useParams();
  const [detail, setDetail] = useState<StudentDetail | null>(null);
  const [editing, setEditing] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    fetchStudentDetail(Number(id))
      .then(setDetail)
      .catch((error) => {
        message.error(error instanceof Error ? error.message : "加载学员详情失败");
      })
      .finally(() => setLoading(false));
  }, [id]);

  const avatarText = detail?.studentName?.slice(0, 1) || "学";
  const canEditByScope = Boolean(
    user &&
      detail &&
      [detail.ownerId, detail.sourceOwnerId, detail.recruiterId, ...detail.orders.map((order) => order.teacherId)].some(
        (value) => typeof value === "number" && value === user.id,
      ),
  );

  return (
    <div className="prototype-page-shell">
      <div className="prototype-page-header">
        <div className="prototype-page-title">
          <Link className="text-slate-500 no-underline" to="/education/students">
            <ArrowLeftOutlined /> 返回列表
          </Link>
          <span className="mx-3 text-slate-300">|</span>
          <span>学员详情</span>
        </div>
        <div className="prototype-page-actions">
          <Space>
            <Button icon={<PhoneOutlined />}>联系学员</Button>
            {canEditByScope ? (
            <PermissionControl permission="education:student:update">
              <Button type="primary" icon={<EditOutlined />} onClick={() => setEditing(true)}>
                编辑并提交审批
              </Button>
            </PermissionControl>
            ) : null}
          </Space>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(320px,1fr)]">
        <div>
          <DetailSection title="基本信息">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-[96px_minmax(0,1fr)]">
              <div className="text-center">
                <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-[#4a90e2] text-2xl font-semibold text-white">
                  {avatarText}
                </div>
                <div className="mt-2 text-xs text-slate-500">ID: {detail?.studentNo || "-"}</div>
              </div>
              <InfoGrid
                items={[
                  { label: "学员姓名", value: detail?.studentName },
                  { label: "联系电话", value: detail?.phone },
                  { label: "身份证号", value: detail?.idCardNo },
                  { label: "微信号", value: detail?.wechat },
                  { label: "学员状态", node: statusTag(detail?.studentStatus) },
                  { label: "性别", value: detail?.gender ? STUDENT_GENDER_LABELS[String(detail.gender)] ?? detail.gender : "-" },
                  { label: "年龄", value: detail?.age ? `${detail.age}岁` : "-" },
                  { label: "所在地区", value: detail?.region },
                  { label: "民族", value: detail?.nation },
                  { label: "身份证地址", value: detail?.idCardAddress },
                  { label: "身份证OCR", node: ocrStatusTag(detail?.idCardOcrStatus) },
                  { label: "身份证识别时间", value: formatDateTime(detail?.idCardOcrAt) },
                  { label: "所在学校", value: detail?.schoolName },
                  { label: "毕业时间", value: formatDate(detail?.graduationDate) },
                  { label: "学历证明OCR", node: ocrStatusTag(detail?.educationCertificateOcrStatus) },
                  { label: "学历识别时间", value: formatDateTime(detail?.educationCertificateOcrAt) },
                  { label: "是否在职", value: detail?.isEmployed === undefined || detail?.isEmployed === null ? "-" : detail.isEmployed ? "是" : "否" },
                  { label: "工作单位", value: detail?.companyName },
                  { label: "职务", value: detail?.companyPost },
                  { label: "联系地址", value: detail?.contactAddress },
                  { label: "负责人", value: detail?.ownerName || detail?.sourceOwnerName },
                  { label: "招生老师", value: detail?.recruiterName },
                ]}
              />
            </div>
          </DetailSection>

          <DetailSection title="学习情况">
            <StudentLearningTabs certificates={detail?.learningCertificates ?? []} loading={loading} />
          </DetailSection>

          <DetailSection title="订单明细">
            <DataTable<StudentOrderPreview>
              rowKey="id"
              loading={loading}
              columns={[
                {
                  title: "产品/证书",
                  dataIndex: "productName",
                  width: 260,
                  render: (value, record) => (
                    <div>
                      <div className="font-medium text-slate-800">{value || "-"}</div>
                      <div className="text-xs text-slate-400">{record.certificateName || "-"}</div>
                    </div>
                  ),
                },
                {
                  title: "订单号",
                  dataIndex: "orderNo",
                  width: 170,
                },
                {
                  title: "金额",
                  dataIndex: "amount",
                  width: 140,
                  render: (value, record) => `${money(record.paidAmount)} / ${money(value)}`,
                },
                {
                  title: "订单状态",
                  dataIndex: "status",
                  width: 110,
                  render: (_, record) => (
                    <COrderStatusTag
                      status={record.status}
                      orderEffectStatus={record.orderEffectStatus}
                      orderEffectReason={record.orderEffectReason}
                    />
                  ),
                },
                {
                  title: "考试状态",
                  dataIndex: "examStatus",
                  width: 150,
                  render: (_, record) => <OrderExamStatusButton orderId={record.id} examStatus={record.examStatus} examNextAction={record.examNextAction} />,
                },
                {
                  title: "教务老师",
                  dataIndex: "teacherName",
                  width: 140,
                  render: (_, record) => <UserProfilePopover userId={record.teacherId} name={record.teacherName || "未分配"} />,
                },
                {
                  title: "报名时间",
                  dataIndex: "createdAt",
                  width: 170,
                  render: (value) => formatDateTime(value),
                },
              ]}
              dataSource={detail?.orders ?? []}
              pagination={false}
            />
          </DetailSection>
        </div>

        <div>
          <DetailSection title="学习统计">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-[8px] bg-slate-50 p-3 text-center">
                <Statistic title="学习天数" value={detail?.learningStats.learningDays ?? 0} />
              </div>
              <div className="rounded-[8px] bg-slate-50 p-3 text-center">
                <Statistic title="学习课时" value={detail?.learningStats.lessonHours ?? detail?.learningStats.studiedLessons ?? 0} />
              </div>
              <div className="rounded-[8px] bg-slate-50 p-3 text-center">
                <Statistic title="学习时长" value={detail?.learningStats.learningDurationHours ?? 0} suffix="h" />
              </div>
              <div className="rounded-[8px] bg-slate-50 p-3 text-center">
                <Statistic title="复看次数" value={detail?.learningStats.reviewCount ?? 0} />
              </div>
            </div>
            <div className="mt-4 rounded-[8px] bg-slate-50 p-3">
              <div className="mb-2 text-xs text-slate-500">整体进度</div>
              <Progress percent={Math.min(100, detail?.learningStats.progressPercent ?? 0)} size="small" />
            </div>
          </DetailSection>

          <DetailSection title="订单记录">
            <OrderRecordList orders={detail?.orders ?? []} />
          </DetailSection>

          <DetailSection title="证书信息">
            <CertificateList certificates={detail?.certificates ?? []} />
          </DetailSection>

          <DetailSection title="账号信息">
            <InfoGrid
              columns="one"
              items={[
                { label: "注册时间", value: formatDateTime(detail?.firstEnrolledAt) },
                { label: "注册来源", value: detail?.sourceDetail || detail?.sourceType },
                { label: "最近报名", value: formatDateTime(detail?.lastEnrolledAt) },
                { label: "推荐人", value: "-" },
              ]}
            />
          </DetailSection>
        </div>
      </div>

      {detail && editing ? (
        <StudentFormModal
          student={detail}
          onClose={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            fetchStudentDetail(detail.id)
              .then(setDetail)
              .catch((error) => {
                message.error(error instanceof Error ? error.message : "刷新学员详情失败");
              });
          }}
        />
      ) : null}
    </div>
  );
}

export default StudentDetailPage;
