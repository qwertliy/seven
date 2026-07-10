import { useState, type ReactNode } from "react";
import { Descriptions, Empty, Modal, Skeleton, Statistic, Tag, message } from "antd";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import StudentLearningTabs from "@/components/StudentLearningTabs";
import UserProfilePopover from "@/components/UserProfilePopover";
import OrderExamStatusButton from "@/pages/education/components/OrderExamStatusButton";
import {
  fetchStudentDetail,
  fetchStudents,
  type StudentCertificateSummary,
  type StudentDetail,
  type StudentOrderPreview,
  type StudentStatus,
} from "@/api/students";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { formatDateTime } from "@/utils/date";

type StudentProfilePopoverProps = {
  studentId?: number;
  name?: string | null;
  phone?: string | null;
  idCardNo?: string | null;
  certificateName?: string | null;
  className?: string;
  maskPhone?: boolean;
  maskIdCard?: boolean;
  hideOrderRecords?: boolean;
  trigger?: (openDetail: () => void) => ReactNode;
};

const STUDENT_STATUS_LABELS: Record<StudentStatus, string> = {
  ACTIVE: "在学",
  PENDING: "待确认",
  COMPLETED: "已完成",
  REFUNDED: "已退费",
};

const PAYMENT_STATUS_LABELS: Record<string, string> = {
  UNPAID: "未支付",
  PAID: "已支付",
  PARTIAL_PAID: "部分支付",
  PARTIAL: "部分支付",
  FREE_SERVICE: "免费服务订单",
  AUXILIARY: "辅助数据",
};

const ORDER_STATUS_LABELS: Record<string, string> = {
  DRAFT: "草稿",
  PENDING_PAY: "待支付",
  PARTIAL_PAID: "部分支付",
  PAID: "已支付",
  FREE_SERVICE: "免费服务订单",
  PENDING_EXTRA_PAYMENT: "产品变更待补款",
  REJECTED: "已驳回",
  CANCELED: "已取消",
  REFUNDING: "退款中",
  REFUNDED: "已退费",
};

const EXAM_STATUS_LABELS: Record<string, string> = {
  UNKNOWN: "待定",
  WAIT_EXAM: "待考试/待出成绩",
  PARTIAL_FAILED: "部分科目未通过",
  FAILED: "全科未通过",
  PASSED: "已通过",
};

function textOrDash(value?: string | number | boolean | null) {
  if (value === undefined || value === null || value === "") return "-";
  if (typeof value === "boolean") return value ? "是" : "否";
  return String(value);
}

function statusText(value?: string) {
  return value ? STUDENT_STATUS_LABELS[value as StudentStatus] ?? value : "-";
}

function orderStatusText(value?: string) {
  return value ? ORDER_STATUS_LABELS[value] ?? value : "-";
}

function paymentStatusText(value?: string) {
  return value ? PAYMENT_STATUS_LABELS[value] ?? value : "-";
}

function normalizeText(value?: string | null) {
  return String(value || "").trim();
}

function normalizePhone(value?: string | null) {
  return normalizeText(value).replace(/\D/g, "");
}

function CertificateList({ certificates, hideOrderCount = false }: { certificates: StudentCertificateSummary[]; hideOrderCount?: boolean }) {
  if (!certificates.length) return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无证书信息" />;
  return (
    <div className="space-y-2">
      {certificates.map((item) => (
        <div key={item.certificateId} className="rounded-md border border-slate-100 bg-slate-50 px-3 py-2">
          <div className="font-medium text-slate-800">{item.certificateName || "-"}</div>
          <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            {!hideOrderCount ? <span>订单数：{item.orderCount}</span> : null}
            <span>考试：{item.latestExamStatus ? EXAM_STATUS_LABELS[item.latestExamStatus] ?? item.latestExamStatus : "-"}</span>
            <span>证书编号：{item.certificateNumber || "-"}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

/**
 * Display a student identity chip and open a shared detail modal on name click.
 */
function StudentProfilePopover({
  studentId,
  name,
  phone,
  idCardNo,
  certificateName,
  className,
  maskPhone = false,
  maskIdCard = false,
  hideOrderRecords = false,
  trigger,
}: StudentProfilePopoverProps) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<StudentDetail | null>(null);

  async function openDetail() {
    setOpen(true);
    if (detail) return;
    setLoading(true);
    try {
      const resolvedStudentId = studentId || await resolveStudentIdBySnapshot();
      if (!resolvedStudentId) return;
      setDetail(await fetchStudentDetail(resolvedStudentId));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "学员信息加载失败");
    } finally {
      setLoading(false);
    }
  }

  async function resolveStudentIdBySnapshot() {
    const keyword = normalizePhone(phone) || normalizeText(name);
    if (!keyword) return undefined;
    try {
      const response = await fetchStudents({ keyword, page: 1, pageSize: 10 });
      const snapshotPhone = normalizePhone(phone);
      const snapshotName = normalizeText(name);
      const matchedItems = response.items.filter((item) => {
        const phoneMatched = snapshotPhone && normalizePhone(item.phone) === snapshotPhone;
        const nameMatched = snapshotName && normalizeText(item.studentName) === snapshotName;
        return phoneMatched || (!snapshotPhone && nameMatched);
      });
      const exactMatchedItems = snapshotPhone && snapshotName
        ? matchedItems.filter((item) => normalizeText(item.studentName) === snapshotName)
        : matchedItems;
      const candidates = exactMatchedItems.length ? exactMatchedItems : matchedItems;
      return candidates.length === 1 ? candidates[0].id : undefined;
    } catch {
      return undefined;
    }
  }

  const displayName = detail?.studentName || name || "未知学员";
  const rawPhone = detail?.phone || phone || "";
  const displayIdCardNo = detail?.idCardNo || idCardNo || "-";
  const displayCertificateName = detail?.latestCertificateName || certificateName || "-";
  const displayStudentId = detail?.id || studentId || "-";

  return (
    <>
      {trigger ? (
        trigger(openDetail)
      ) : (
        <div className={`flex flex-col items-start leading-6 ${className || ""}`}>
          <button
            type="button"
            className="prototype-link border-0 bg-transparent p-0 text-left font-medium"
            onClick={openDetail}
          >
            {displayName}
          </button>
          <div className="text-xs text-slate-500">
            <MaskedCopyText
              value={rawPhone}
              masked={maskPhone}
              maskType="phone"
              tooltipTitle="点击复制手机号"
              copySuccessMessage="手机号已复制"
              copyErrorMessage="复制手机号失败"
            />
          </div>
        </div>
      )}

      <Modal
        open={open}
        title="学员信息"
        width={1180}
        footer={null}
        destroyOnClose
        onCancel={() => setOpen(false)}
      >
        {loading ? (
          <Skeleton active paragraph={{ rows: 8 }} />
        ) : (
          <div className="space-y-4">
            <div className="rounded-md bg-slate-50 px-4 py-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="text-lg font-semibold text-slate-900">{displayName}</div>
                  <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-500">
                    <span>学员ID：{displayStudentId}</span>
                    <MaskedCopyText
                      value={rawPhone}
                      masked={maskPhone}
                      maskType="phone"
                      prefix="电话："
                      tooltipTitle="点击复制手机号"
                      copySuccessMessage="手机号已复制"
                      copyErrorMessage="复制手机号失败"
                    />
                    <MaskedCopyText
                      value={displayIdCardNo === "-" ? "" : displayIdCardNo}
                      masked={maskIdCard}
                      maskType="idCard"
                      prefix="身份证："
                      tooltipTitle="点击复制身份证号"
                      copySuccessMessage="身份证号已复制"
                      copyErrorMessage="复制身份证号失败"
                    />
                    <span>证书：{displayCertificateName}</span>
                  </div>
                </div>
                <Tag color="blue">{statusText(detail?.studentStatus)}</Tag>
              </div>
            </div>

            <Descriptions bordered size="small" column={{ xs: 1, sm: 2, md: 3 }}>
              <Descriptions.Item label="学员ID">{textOrDash(displayStudentId)}</Descriptions.Item>
              <Descriptions.Item label="学员编号">{textOrDash(detail?.studentNo)}</Descriptions.Item>
              <Descriptions.Item label="性别">{detail?.gender ? STUDENT_GENDER_LABELS[String(detail.gender)] ?? detail.gender : "-"}</Descriptions.Item>
              <Descriptions.Item label="年龄">{detail?.age ? `${detail.age}岁` : "-"}</Descriptions.Item>
              <Descriptions.Item label="微信号">{textOrDash(detail?.wechat)}</Descriptions.Item>
              <Descriptions.Item label="学历">{textOrDash(detail?.educationLevel)}</Descriptions.Item>
              <Descriptions.Item label="所在地区">{textOrDash(detail?.region)}</Descriptions.Item>
              <Descriptions.Item label="是否在职">{textOrDash(detail?.isEmployed)}</Descriptions.Item>
              <Descriptions.Item label="工作单位">{textOrDash(detail?.companyName)}</Descriptions.Item>
              <Descriptions.Item label="职务">{textOrDash(detail?.companyPost)}</Descriptions.Item>
              <Descriptions.Item label="联系地址" span={3}>{textOrDash(detail?.contactAddress)}</Descriptions.Item>
              <Descriptions.Item label="负责人">
                <UserProfilePopover userId={detail?.ownerId || detail?.sourceOwnerId} name={detail?.ownerName || detail?.sourceOwnerName || "-"} />
              </Descriptions.Item>
              <Descriptions.Item label="招生老师">{textOrDash(detail?.recruiterName)}</Descriptions.Item>
              <Descriptions.Item label="来源">{textOrDash(detail?.sourceDetail || detail?.sourceType)}</Descriptions.Item>
            </Descriptions>

            <div className={`grid grid-cols-1 gap-3 ${hideOrderRecords ? "md:grid-cols-3" : "md:grid-cols-4"}`}>
              {!hideOrderRecords ? (
                <div className="rounded-md bg-slate-50 p-3 text-center">
                  <Statistic title="订单数" value={detail?.orderCount ?? 0} />
                </div>
              ) : null}
              <div className="rounded-md bg-slate-50 p-3 text-center">
                <Statistic title="学习天数" value={detail?.learningStats.learningDays ?? 0} />
              </div>
              <div className="rounded-md bg-slate-50 p-3 text-center">
                <Statistic title="学习课时" value={detail?.learningStats.lessonHours ?? 0} />
              </div>
              <div className="rounded-md bg-slate-50 p-3 text-center">
                <Statistic title="学习时长" value={detail?.learningStats.learningDurationHours ?? 0} suffix="h" />
              </div>
            </div>

            <section>
              <div className="mb-2 font-semibold text-slate-900">学习情况</div>
              <StudentLearningTabs certificates={detail?.learningCertificates ?? []} loading={loading} compact />
            </section>

            <section>
              <div className="mb-2 font-semibold text-slate-900">证书信息</div>
              <CertificateList certificates={detail?.certificates ?? []} hideOrderCount={hideOrderRecords} />
            </section>

            {!hideOrderRecords ? (
              <section>
                <div className="mb-2 font-semibold text-slate-900">订单记录</div>
                <DataTable<StudentOrderPreview>
                  rowKey="id"
                  size="small"
                  pagination={false}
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
                    { title: "订单号", dataIndex: "orderNo", width: 170 },
                    { title: "支付状态", dataIndex: "paymentStatus", width: 110, render: paymentStatusText },
                    { title: "订单状态", dataIndex: "status", width: 110, render: orderStatusText },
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
                    { title: "报名时间", dataIndex: "createdAt", width: 170, render: formatDateTime },
                  ]}
                  dataSource={detail?.orders ?? []}
                />
              </section>
            ) : null}
          </div>
        )}
      </Modal>
    </>
  );
}

export default StudentProfilePopover;
