import { useEffect, useState } from "react";
import { Form, Input, InputNumber, Modal, Table, message, type TableColumnsType } from "antd";
import Select from "@/components/Select";
import {
  STUDENT_EDUCATION_OPTIONS,
  STUDENT_GENDER_OPTIONS,
  STUDENT_GENDER_LABELS,
  STUDENT_STATUS_LABELS,
  normalizeStudentGenderValue,
} from "@/constants/student";
import {
  createStudent,
  submitStudentChangeApplication,
  type StudentDetail,
  type StudentChangeApplicationItem,
  type StudentChangeDiffItem,
  type StudentListItem,
  type StudentStatus,
  type StudentUpdatePayload,
} from "@/api/students";

type StudentEditable = Partial<StudentDetail & StudentListItem> & {
  id?: number;
};

type StudentFormValues = StudentUpdatePayload;

const STUDENT_STATUS_OPTIONS: { label: string; value: StudentStatus }[] = [
  { label: "在学", value: "ACTIVE" },
  { label: "待确认", value: "PENDING" },
  { label: "已完成", value: "COMPLETED" },
  { label: "已退费", value: "REFUNDED" },
];

const EMPLOYMENT_OPTIONS = [
  { label: "在职", value: true },
  { label: "未在职", value: false },
];

const REGION_OPTIONS = [
  { label: "主城", value: "主城" },
  { label: "区县", value: "区县" },
  { label: "省外", value: "省外" },
];

const FIELD_LABELS: Partial<Record<keyof StudentUpdatePayload, string>> = {
  studentName: "学员姓名",
  phone: "联系电话",
  idCardNo: "身份证号",
  gender: "性别",
  age: "年龄",
  wechat: "微信号",
  educationLevel: "学历",
  region: "所在地区",
  nation: "民族",
  idCardAddress: "身份证地址",
  schoolName: "所在学校",
  graduationDate: "毕业时间",
  isEmployed: "是否在职",
  companyName: "工作单位",
  companyPost: "职务",
  contactAddress: "联系地址",
  studentStatus: "学员状态",
  remark: "备注",
};

function normalizePayload(values: StudentFormValues): StudentUpdatePayload {
  return {
    ...values,
    studentName: values.studentName.trim(),
    phone: values.phone.trim(),
    idCardNo: values.idCardNo.trim().toUpperCase(),
    wechat: values.wechat?.trim() || undefined,
    educationLevel: values.educationLevel?.trim() || undefined,
    region: values.region?.trim() || undefined,
    nation: values.nation?.trim() || undefined,
    idCardAddress: values.idCardAddress?.trim() || undefined,
    schoolName: values.schoolName?.trim() || undefined,
    graduationDate: values.graduationDate?.trim() || undefined,
    companyName: values.companyName?.trim() || undefined,
    companyPost: values.companyPost?.trim() || undefined,
    contactAddress: values.contactAddress?.trim() || undefined,
    remark: values.remark?.trim() || undefined,
  };
}

function normalizeComparableStudent(student: StudentEditable): StudentUpdatePayload {
  return normalizePayload({
    studentName: student.studentName || "",
    phone: student.phone || "",
    idCardNo: student.idCardNo || "",
    gender: normalizeStudentGenderValue(student.gender),
    age: student.age,
    wechat: student.wechat,
    educationLevel: student.educationLevel,
    region: student.region,
    nation: student.nation,
    householdRegion: student.householdRegion,
    idCardAddress: student.idCardAddress,
    idCardFrontFile: student.idCardFrontFile,
    idCardBackFile: student.idCardBackFile,
    schoolName: student.schoolName,
    graduationDate: student.graduationDate,
    educationCertificateFile: student.educationCertificateFile,
    isEmployed: student.isEmployed,
    companyName: student.companyName,
    companyPost: student.companyPost,
    contactAddress: student.contactAddress,
    studentStatus: student.studentStatus || "ACTIVE",
    remark: student.remark,
  });
}

function displayValue(field: keyof StudentUpdatePayload, value: unknown) {
  if (value === undefined || value === null || value === "") return "空";
  if (field === "gender") return STUDENT_GENDER_LABELS[String(value)] ?? String(value);
  if (field === "studentStatus") return STUDENT_STATUS_LABELS[String(value)] ?? String(value);
  if (field === "isEmployed") return value ? "在职" : "未在职";
  return String(value);
}

function buildStudentDiff(student: StudentEditable, payload: StudentUpdatePayload): StudentChangeDiffItem[] {
  const before = normalizeComparableStudent(student);
  return (Object.keys(FIELD_LABELS) as Array<keyof StudentUpdatePayload>)
    .filter((field) => FIELD_LABELS[field] && before[field] !== payload[field])
    .map((field) => ({
      field,
      fieldName: FIELD_LABELS[field] || field,
      oldValue: displayValue(field, before[field]),
      newValue: displayValue(field, payload[field]),
    }));
}

/**
 * Shared student profile edit modal for list and detail pages.
 */
function StudentFormModal({
  student,
  onClose,
  onSaved,
}: {
  student: StudentEditable;
  onClose: () => void;
  onSaved: (student: StudentDetail | StudentChangeApplicationItem) => void;
}) {
  const [form] = Form.useForm<StudentFormValues>();
  const [saving, setSaving] = useState(false);
  const [pendingPayload, setPendingPayload] = useState<StudentUpdatePayload | null>(null);
  const [pendingDiff, setPendingDiff] = useState<StudentChangeDiffItem[]>([]);
  const [changeReason, setChangeReason] = useState("");
  const isEdit = Boolean(student.id);
  const isReplacement = pendingDiff.some((item) => item.field === "phone") && pendingDiff.some((item) => item.field === "idCardNo");

  const diffColumns: TableColumnsType<StudentChangeDiffItem> = [
    { title: "字段", dataIndex: "fieldName", width: 120 },
    { title: "变更前", dataIndex: "oldValue", ellipsis: true },
    { title: "变更后", dataIndex: "newValue", ellipsis: true },
  ];

  useEffect(() => {
    form.setFieldsValue({
      studentName: student.studentName,
      phone: student.phone,
      idCardNo: student.idCardNo,
      gender: normalizeStudentGenderValue(student.gender),
      age: student.age,
      wechat: student.wechat,
      educationLevel: student.educationLevel,
      region: student.region,
      nation: student.nation,
      householdRegion: student.householdRegion,
      idCardAddress: student.idCardAddress,
      idCardFrontFile: student.idCardFrontFile,
      idCardBackFile: student.idCardBackFile,
      schoolName: student.schoolName,
      graduationDate: student.graduationDate,
      educationCertificateFile: student.educationCertificateFile,
      isEmployed: student.isEmployed,
      companyName: student.companyName,
      companyPost: student.companyPost,
      contactAddress: student.contactAddress,
      studentStatus: student.studentStatus || "ACTIVE",
      remark: student.remark,
    });
  }, [form, student]);

  async function handleSubmit() {
    await form.validateFields();
    const values = form.getFieldsValue(true) as StudentFormValues;
    setSaving(true);
    try {
      const payload = normalizePayload(values);
      if (student.id) {
        const diff = buildStudentDiff(student, payload);
        if (!diff.length) {
          message.info("未检测到变更内容");
          return;
        }
        setPendingPayload(payload);
        setPendingDiff(diff);
        setChangeReason("");
        return;
      }
      const saved = await createStudent(payload);
      message.success("学员已新增");
      onSaved(saved);
    } catch (error) {
      message.error(error instanceof Error ? error.message : isEdit ? "学员信息变更提交失败" : "学员新增失败");
    } finally {
      setSaving(false);
    }
  }

  async function handleConfirmSubmit() {
    if (!student.id || !pendingPayload) return;
    if (!changeReason.trim()) {
      message.warning("请输入申请原因");
      return;
    }
    setSaving(true);
    try {
      const saved = await submitStudentChangeApplication(student.id, {
        ...pendingPayload,
        changeReason: changeReason.trim(),
      });
      message.success("已提交审批，审批通过后生效");
      setPendingPayload(null);
      setPendingDiff([]);
      setChangeReason("");
      onSaved(saved);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "学员信息变更提交失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Modal
        open
        width={760}
        title={isEdit ? "编辑学员信息" : "新增学员"}
        okText={isEdit ? "提交审批" : "保存"}
        cancelText="取消"
        confirmLoading={saving}
        onOk={handleSubmit}
        onCancel={onClose}
      >
        <Form form={form} layout="vertical">
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item
              label="学员姓名"
              name="studentName"
              rules={[{ required: true, message: "请输入学员姓名" }, { max: 64, message: "最多64个字符" }]}
            >
              <Input placeholder="请输入学员姓名" />
            </Form.Item>
            <Form.Item
              label="联系电话"
              name="phone"
              rules={[
                { required: true, message: "请输入联系电话" },
                { pattern: /^1\d{10}$|^[0-9\-+\s]{6,32}$/, message: "请输入正确的联系电话" },
              ]}
            >
              <Input placeholder="请输入联系电话" />
            </Form.Item>
            <Form.Item
              label="身份证号"
              name="idCardNo"
              rules={[
                { required: true, message: "请输入身份证号" },
                { pattern: /(^\d{15}$)|(^\d{17}[\dXx]$)/, message: "请输入正确的身份证号" },
              ]}
            >
              <Input placeholder="请输入身份证号" />
            </Form.Item>
            <Form.Item label="微信号" name="wechat" rules={[{ max: 128, message: "最多128个字符" }]}>
              <Input placeholder="请输入微信号" />
            </Form.Item>
            <Form.Item label="性别" name="gender" rules={[{ required: true, message: "请选择性别" }]}>
              <Select options={STUDENT_GENDER_OPTIONS} searchMode="off" />
            </Form.Item>
            <Form.Item label="年龄" name="age" rules={[{ type: "number", min: 0, max: 120, message: "年龄范围为0-120" }]}>
              <InputNumber className="w-full" placeholder="请输入年龄" />
            </Form.Item>
            <Form.Item label="学员状态" name="studentStatus" rules={[{ required: true, message: "请选择学员状态" }]}>
              <Select options={STUDENT_STATUS_OPTIONS} searchMode="off" />
            </Form.Item>
            <Form.Item label="学历" name="educationLevel" rules={[{ max: 64, message: "最多64个字符" }]}>
              <Select allowClear options={STUDENT_EDUCATION_OPTIONS} placeholder="请选择学历" />
            </Form.Item>
            <Form.Item label="所在地区" name="region">
              <Select
                allowClear
                options={REGION_OPTIONS}
                placeholder="请选择所在地区"
                searchMode="off"
              />
            </Form.Item>
            <Form.Item label="民族" name="nation" rules={[{ max: 32, message: "最多32个字符" }]}>
              <Input placeholder="请输入民族" />
            </Form.Item>
            <Form.Item label="身份证地址" name="idCardAddress" rules={[{ max: 255, message: "最多255个字符" }]}>
              <Input placeholder="请输入身份证地址" />
            </Form.Item>
            <Form.Item label="所在学校" name="schoolName" rules={[{ max: 128, message: "最多128个字符" }]}>
              <Input placeholder="请输入所在学校" />
            </Form.Item>
            <Form.Item label="毕业时间" name="graduationDate" rules={[{ max: 32, message: "最多32个字符" }]}>
              <Input placeholder="请输入毕业时间，如 2026-06-30" />
            </Form.Item>
            <Form.Item label="是否在职" name="isEmployed">
              <Select
                allowClear
                options={EMPLOYMENT_OPTIONS}
                placeholder="请选择是否在职"
                searchMode="off"
              />
            </Form.Item>
            <Form.Item label="工作单位" name="companyName" rules={[{ max: 128, message: "最多128个字符" }]}>
              <Input placeholder="请输入工作单位" />
            </Form.Item>
            <Form.Item label="职务" name="companyPost" rules={[{ max: 128, message: "最多128个字符" }]}>
              <Input placeholder="请输入职务" />
            </Form.Item>
            <Form.Item label="联系地址" name="contactAddress" rules={[{ max: 255, message: "最多255个字符" }]}>
              <Input placeholder="请输入联系地址" />
            </Form.Item>
            <Form.Item
              className="md:col-span-2"
              label="备注"
              name="remark"
              rules={[{ max: 1000, message: "最多1000个字符" }]}
            >
              <Input.TextArea rows={3} placeholder="请输入备注" />
            </Form.Item>
          </div>
        </Form>
      </Modal>
      <Modal
        open={Boolean(pendingPayload)}
        width={720}
        title={isReplacement ? "确认提交学员换人审批" : "确认提交学员基础信息变更审批"}
        okText="提交审批"
        cancelText="返回修改"
        confirmLoading={saving}
        onOk={handleConfirmSubmit}
        onCancel={() => {
          setPendingPayload(null);
          setPendingDiff([]);
          setChangeReason("");
        }}
      >
        {isReplacement && (
          <div className="mb-3 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-700">
            本次同时修改联系电话和身份证号，将按“学员换人审批”提交，审批通过后才会生效。
          </div>
        )}
        <Table<StudentChangeDiffItem>
          rowKey="field"
          size="small"
          columns={diffColumns}
          dataSource={pendingDiff}
          pagination={false}
        />
        <div className="mt-4">
          <div className="mb-1 text-sm text-slate-700">申请原因</div>
          <Input.TextArea
            rows={3}
            maxLength={1000}
            showCount
            value={changeReason}
            placeholder="请输入本次变更原因"
            onChange={(event) => setChangeReason(event.target.value)}
          />
        </div>
      </Modal>
    </>
  );
}

export default StudentFormModal;
