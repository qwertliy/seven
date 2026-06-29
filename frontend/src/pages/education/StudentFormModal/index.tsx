import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Table, message } from "antd";
import Select from "@/components/Select";
import {
  STUDENT_EDUCATION_OPTIONS,
  STUDENT_GENDER_OPTIONS,
  normalizeStudentGenderValue,
} from "@/constants/student";
import {
  submitStudentChangeApplication,
  type StudentChangeApplicationItem,
  type StudentChangeApplicationPayload,
  type StudentDetail,
  type StudentListItem,
  type StudentStatus,
} from "@/api/students";

type StudentEditable = Partial<StudentDetail & StudentListItem> & { id?: number };
type StudentFormValues = StudentChangeApplicationPayload;
type StudentChangeDiffItem = {
  field: string;
  fieldName: string;
  oldValue: string;
  newValue: string;
};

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

function normalizePayload(values: StudentFormValues): StudentChangeApplicationPayload {
  return {
    ...values,
    changeReason: values.changeReason.trim(),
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

function getStudentSnapshot(student: StudentEditable) {
  return {
    student_name: student.studentName || "",
    phone: student.phone || "",
    id_card_no: student.idCardNo || "",
    gender: normalizeStudentGenderValue(student.gender),
    age: student.age,
    wechat: student.wechat,
    education_level: student.educationLevel,
    region: student.region,
    nation: student.nation,
    household_region: student.householdRegion || null,
    id_card_address: student.idCardAddress,
    id_card_front_file: student.idCardFrontFile || null,
    id_card_back_file: student.idCardBackFile || null,
    school_name: student.schoolName,
    graduation_date: student.graduationDate,
    education_certificate_file: student.educationCertificateFile || null,
    is_employed: student.isEmployed,
    company_name: student.companyName,
    company_post: student.companyPost,
    contact_address: student.contactAddress,
    student_status: student.studentStatus || "ACTIVE",
    remark: student.remark,
  };
}

function renderValue(value: unknown) {
  if (value === undefined || value === null || value === "") {
    return "空";
  }
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

function buildDiff(before: Record<string, unknown>, after: Record<string, unknown>) {
  const fieldLabels: Record<string, string> = {
    student_name: "姓名",
    phone: "手机号",
    id_card_no: "身份证号",
    gender: "性别",
    age: "年龄",
    wechat: "微信",
    education_level: "学历",
    region: "地区",
    nation: "民族",
    household_region: "户口所在地",
    id_card_address: "身份证地址",
    id_card_front_file: "身份证正面",
    id_card_back_file: "身份证反面",
    school_name: "所在学校",
    graduation_date: "毕业时间",
    education_certificate_file: "学历证明附件",
    is_employed: "是否在职",
    company_name: "公司名称",
    company_post: "岗位",
    contact_address: "联系地址",
    student_status: "学员状态",
    remark: "备注",
  };
  return Object.keys(fieldLabels)
    .filter((key) => renderValue(before[key]) !== renderValue(after[key]))
    .map((key) => ({
      field: key,
      fieldName: fieldLabels[key],
      oldValue: renderValue(before[key]),
      newValue: renderValue(after[key]),
    }));
}

/** 学员变更申请弹窗。 */
function StudentFormModal({
  student,
  onClose,
  onSaved,
}: {
  student: StudentEditable;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<StudentFormValues>();
  const [saving, setSaving] = useState(false);
  const [preview, setPreview] = useState<StudentChangeApplicationItem | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);

  useEffect(() => {
    form.setFieldsValue({
      changeReason: "",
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

  const previewColumns = useMemo(
    () => [
      { title: "字段", dataIndex: "fieldName", width: 160 },
      { title: "变更前", dataIndex: "oldValue", width: 240 },
      { title: "变更后", dataIndex: "newValue", width: 240 },
    ],
    [],
  );

  async function handlePreview() {
    await form.validateFields();
    const values = normalizePayload(form.getFieldsValue(true) as StudentFormValues);
    if (!student.id) {
      message.error("当前仅支持已有学员发起变更审批");
      return;
    }
    const before = getStudentSnapshot(student);
    const after = {
      ...before,
      student_name: values.studentName,
      phone: values.phone,
      id_card_no: values.idCardNo,
      gender: values.gender,
      age: values.age,
      wechat: values.wechat || undefined,
      education_level: values.educationLevel || undefined,
      region: values.region || undefined,
      nation: values.nation || undefined,
      household_region: values.householdRegion || null,
      id_card_address: values.idCardAddress || undefined,
      id_card_front_file: values.idCardFrontFile || null,
      id_card_back_file: values.idCardBackFile || null,
      school_name: values.schoolName || undefined,
      graduation_date: values.graduationDate || undefined,
      education_certificate_file: values.educationCertificateFile || null,
      is_employed: values.isEmployed,
      company_name: values.companyName || undefined,
      company_post: values.companyPost || undefined,
      contact_address: values.contactAddress || undefined,
      student_status: values.studentStatus,
      remark: values.remark || undefined,
    };
    const diffItems = buildDiff(before, after);
    if (!diffItems.length) {
      message.warning("未检测到变更内容");
      return;
    }
    setPreview({
      id: 0,
      applicationNo: "",
      studentId: student.id,
      applicationType: "BASIC_INFO_CHANGE",
      approvalStatus: "PENDING_APPROVAL",
      beforeSnapshot: before,
      afterSnapshot: after,
      diffItems,
      changeReason: values.changeReason,
      createdAt: "",
      updatedAt: "",
    });
    setPreviewOpen(true);
  }

  async function handleSubmit() {
    if (!student.id || !preview) return;
    setSaving(true);
    try {
      const values = normalizePayload(form.getFieldsValue(true) as StudentFormValues);
      await submitStudentChangeApplication(student.id, values);
      message.success("学员变更审批已提交");
      onSaved();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "学员变更审批提交失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Modal
        open
        width={960}
        title="编辑学员信息"
        okText="预览差异"
        cancelText="取消"
        onOk={() => void handlePreview()}
        onCancel={onClose}
      >
        <Form form={form} layout="vertical">
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <Form.Item className="md:col-span-2" label="变更原因" name="changeReason" rules={[{ required: true, message: "请输入变更原因" }, { max: 1000, message: "最多1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入变更原因" />
          </Form.Item>
          <Form.Item label="学员姓名" name="studentName" rules={[{ required: true, message: "请输入学员姓名" }, { max: 64, message: "最多64个字符" }]}>
            <Input placeholder="请输入学员姓名" />
          </Form.Item>
          <Form.Item label="联系电话" name="phone" rules={[{ required: true, message: "请输入联系电话" }, { pattern: /^1\d{10}$|^[0-9\-+\s]{6,32}$/, message: "请输入正确的联系电话" }]}>
            <Input placeholder="请输入联系电话" />
          </Form.Item>
          <Form.Item label="身份证号" name="idCardNo" rules={[{ required: true, message: "请输入身份证号" }, { pattern: /(^\d{15}$)|(^\d{17}[\dXx]$)/, message: "请输入正确的身份证号" }]}>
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
            <Select allowClear options={REGION_OPTIONS} placeholder="请选择所在地区" searchMode="off" />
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
            <Select allowClear options={EMPLOYMENT_OPTIONS} placeholder="请选择是否在职" searchMode="off" />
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
          <Form.Item className="md:col-span-2" label="备注" name="remark" rules={[{ max: 1000, message: "最多1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
          </div>
        </Form>
      </Modal>

      <Modal
        open={previewOpen}
        width={920}
        title="提交前对比"
        okText="确认提交"
        cancelText="返回编辑"
        confirmLoading={saving}
        onOk={() => void handleSubmit()}
        onCancel={() => setPreviewOpen(false)}
      >
        {preview?.diffItems?.length ? (
          <Table<StudentChangeDiffItem>
            rowKey={(record) => record.field}
            size="small"
            pagination={false}
            columns={previewColumns}
            dataSource={preview.diffItems}
          />
        ) : null}
      </Modal>
    </>
  );
}

export default StudentFormModal;
