import { useCallback, useEffect, useRef, useState } from "react";
import { Button, Checkbox, DatePicker, Descriptions, Form, Input, InputNumber, Modal, Radio, Select, Tabs, Tag, message } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import CityCascader from "@/components/CityCascader";
import FileUploader from "@/components/FileUploader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import StatusTag from "@/components/StatusTag";
import type { COrderItem } from "@/api/crm";
import { formatRegionParts, normalizeRegionCodes } from "@/utils/region";
import {
  fetchWorkMaterialTemplates,
  fetchFireOperatorMaterials,
  fetchLifecycleMaterials,
  saveFireOperatorMaterials,
  saveLifecycleMaterials,
  type LifecycleStudent,
  type LifecycleFlowType,
  type MaterialSubmissionItemPayload,
  type WorkMaterialTemplate,
} from "@/api/educationLifecycle";
import {
  fetchStudentBasicProfile,
  runStudentEducationCertificateOcr,
  runStudentIdCardOcr,
  saveStudentBasicProfile,
  fetchStudentMaterials,
  saveStudentMaterials,
  type StudentBasicProfile,
  type StudentBasicProfilePayload,
  type StudentListItem,
} from "@/api/students";
import { sanitizeFileAssetForSubmit, sanitizeFileAssetsForSubmit, type FileAsset } from "@/api/storage";

type ModalMode = "fill" | "view";

type StudentMaterialModalProps = {
  open: boolean;
  mode: ModalMode;
  record: LifecycleStudent | StudentListItem | COrderItem | null;
  source?: "lifecycle" | "student";
  flowType?: LifecycleFlowType;
  canSave?: boolean;
  onClose: () => void;
};

type MaterialValues = Record<string, unknown>;

function fieldLabel(field: WorkMaterialTemplate["fields"][number]) {
  return field.customLabel || field.fieldName;
}

function fieldPlaceholder(field: WorkMaterialTemplate["fields"][number]) {
  return field.customPlaceholder || `请输入${fieldLabel(field)}`;
}

function requiredRule(field: WorkMaterialTemplate["fields"][number]) {
  return field.isRequired ? [{ required: true, message: `请填写${fieldLabel(field)}` }] : [];
}

function fieldOptions(field: WorkMaterialTemplate["fields"][number]) {
  return (field.options || [])
    .map((item) => ({
      label: String(item.label || "").trim(),
      value: String(item.value || item.label || "").trim(),
    }))
    .filter((item) => item.label && item.value);
}

function materialRecordCertificateName(record: LifecycleStudent | StudentListItem | COrderItem | null) {
  if (!record) return undefined;
  const values = record as Record<string, unknown>;
  return typeof values.latestCertificateName === "string"
    ? values.latestCertificateName
    : typeof values.certificateName === "string"
      ? values.certificateName
      : undefined;
}

function baseRecordText(record: LifecycleStudent | StudentListItem | COrderItem | null, field: string) {
  if (!record) return undefined;
  const values = record as Record<string, unknown>;
  const value = values[field];
  return typeof value === "string" ? value : value === null || value === undefined ? undefined : String(value);
}

function recordStudentId(record: LifecycleStudent | StudentListItem | COrderItem | null, source: "lifecycle" | "student") {
  if (!record) return undefined;
  if ("studentId" in record && typeof record.studentId === "number") return record.studentId;
  if (source === "student" && "studentNo" in record && typeof record.id === "number") return record.id;
  return undefined;
}

function recordOrderId(record: LifecycleStudent | StudentListItem | COrderItem | null, source: "lifecycle" | "student") {
  if (!record) return undefined;
  if (source === "student") {
    if ("latestOrderId" in record && typeof record.latestOrderId === "number") return record.latestOrderId;
    if ("orderNo" in record && typeof record.id === "number") return record.id;
    return undefined;
  }
  if ("orderId" in record && typeof record.orderId === "number") return record.orderId;
  if ("id" in record && typeof record.id === "number") return record.id;
  return undefined;
}

function recordStudentName(record: LifecycleStudent | StudentListItem | COrderItem | null) {
  if (!record) return undefined;
  const values = record as Record<string, unknown>;
  if (typeof values.studentName === "string" && values.studentName.trim()) return values.studentName;
  if (typeof values.customerName === "string" && values.customerName.trim()) return values.customerName;
  return undefined;
}

function recordOrderNo(record: LifecycleStudent | StudentListItem | COrderItem | null) {
  if (!record) return "-";
  if ("orderNo" in record && typeof record.orderNo === "string") return record.orderNo || "-";
  if ("latestOrderNo" in record && typeof record.latestOrderNo === "string") return record.latestOrderNo || "-";
  return "-";
}

function renderFieldEditor(field: WorkMaterialTemplate["fields"][number], disabled: boolean) {
  const placeholder = fieldPlaceholder(field);
  if (field.fieldType === "TEXTAREA") return <Input.TextArea rows={3} placeholder={placeholder} disabled={disabled} />;
  if (field.fieldType === "NUMBER") return <InputNumber className="w-full" placeholder={placeholder} disabled={disabled} />;
  if (field.fieldType === "DATE") return <DatePicker className="w-full" placeholder={placeholder} disabled={disabled} />;
  if (field.fieldType === "BOOLEAN") return <Checkbox disabled={disabled}>是</Checkbox>;
  if (field.fieldType === "SELECT") return <Select showSearch options={fieldOptions(field)} placeholder={placeholder} disabled={disabled} />;
  if (field.fieldType === "RADIO") return <Radio.Group options={fieldOptions(field)} disabled={disabled} />;
  if (field.fieldType === "CHECKBOX") return <Checkbox.Group options={fieldOptions(field)} disabled={disabled} />;
  if (field.fieldType === "ADDRESS") return <CityCascader placeholder={placeholder} disabled={disabled} />;
  return <Input placeholder={placeholder} disabled={disabled} />;
}

function renderMaterialFieldEditor(field: WorkMaterialTemplate["fields"][number], disabled: boolean, previewOrderId?: number) {
  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") {
    return (
      <FileUploader
        bizType="education/fire-operator/material"
        maxCount={field.fieldType === "IMAGE" ? 5 : 10}
        disabled={disabled}
        buttonText={field.fieldType === "IMAGE" ? "上传图片" : "上传文件"}
        previewBizType={previewOrderId ? "education/student-material" : undefined}
        previewBizId={previewOrderId}
      />
    );
  }
  return renderFieldEditor(field, disabled);
}

function materialValueName(fieldId: number) {
  return ["materialValues", String(fieldId)];
}

function normalizeSubmissionValue(fieldType: string, value: unknown) {
  if (fieldType === "FILE" || fieldType === "IMAGE") {
    return { fileItems: Array.isArray(value) ? sanitizeFileAssetsForSubmit(value as FileAsset[]) : [] };
  }
  if (fieldType === "CHECKBOX") return { valueJson: Array.isArray(value) ? value : [] };
  if (fieldType === "ADDRESS") {
    const codes = normalizeRegionCodes(value) ?? [];
    const names = formatRegionParts(codes);
    return { valueJson: { codes, province: names[0] || "", city: names[1] || "", district: names[2] || "" } };
  }
  if (fieldType === "DATE") {
    return value && typeof (value as Dayjs).format === "function" ? { valueText: (value as Dayjs).format("YYYY-MM-DD") } : { valueText: typeof value === "string" ? value.slice(0, 10) : undefined };
  }
  if (typeof value === "string") return { valueText: value };
  return { valueJson: value };
}

function normalizeInitialMaterialValue(fieldType: string | undefined, item: { valueText?: string | null; valueJson?: unknown; fileItems?: Array<Record<string, unknown>> }) {
  if (fieldType === "FILE" || fieldType === "IMAGE") return item.fileItems ?? [];
  if (fieldType === "ADDRESS") return normalizeRegionCodes(item.valueJson ?? item.valueText);
  if (fieldType === "DATE") {
    const rawValue = typeof item.valueText === "string" ? item.valueText : typeof item.valueJson === "string" ? item.valueJson : "";
    return rawValue ? dayjs(rawValue.slice(0, 10)) : null;
  }
  return item.valueText ?? item.valueJson ?? item.fileItems ?? null;
}

function profileStatusText(status?: string | null) {
  if (status === "SUCCESS") return "已识别";
  if (status === "FAILED") return "识别失败";
  if (status === "NOT_CONFIGURED") return "OCR未配置";
  return "未识别";
}

function educationStatusText(status?: string | null) {
  if (status === "SUCCESS") return "学历已识别";
  if (status === "FAILED") return "学历识别失败";
  if (status === "NOT_CONFIGURED") return "OCR未配置";
  return "学历未识别";
}

function basicProfileStatus(profile: StudentBasicProfile | null, recognizing: boolean, educationRecognizing: boolean) {
  if (recognizing || educationRecognizing) {
    return { variant: "info" as const, label: "识别中" };
  }
  if (profile?.idCardOcrStatus === "SUCCESS" && profile?.educationCertificateOcrStatus === "SUCCESS") {
    return { variant: "success" as const, label: "已识别" };
  }
  return { variant: "warning" as const, label: "未识别" };
}

function toImageItems(file?: FileAsset | null) {
  return file?.key ? [file] : [];
}

function fileKey(file?: FileAsset | null) {
  return file?.key || "";
}

function mergeFileAsset(nextFile?: FileAsset | null, currentFile?: FileAsset | null) {
  if (!nextFile && !currentFile) return null;
  if (!nextFile) return currentFile || null;
  if (!currentFile) return nextFile;
  if (nextFile.key && currentFile.key && nextFile.key === currentFile.key) {
    return {
      ...currentFile,
      ...nextFile,
      previewUrl: currentFile.previewUrl || nextFile.previewUrl,
    };
  }
  return nextFile;
}

function regionText(value?: Record<string, unknown> | null) {
  if (!value) return "";
  return [value.province, value.city, value.district].filter(Boolean).map(String).join(" / ");
}

function regionPayload(text: string) {
  const parts = text.split(/[\s/,，-]+/).filter(Boolean);
  return {
    codes: [],
    province: parts[0] || text,
    city: parts[1] || "",
    district: parts[2] || "",
    detail: text,
  };
}

function profileFromRecord(record: LifecycleStudent | StudentListItem | COrderItem | null): StudentBasicProfile | null {
  if (!record) return null;
  const values = record as Record<string, unknown>;
  return {
    id: recordStudentId(record, "student") || 0,
    studentNo: "",
    studentName: recordStudentName(record) || "",
    phone: record.phone || "",
    idCardNo: (values.idCardNo as string | null | undefined) || null,
    gender: undefined,
    age: undefined,
    nation: (values.nation as string | null | undefined) || null,
    householdRegion: (values.householdRegion as Record<string, unknown> | null | undefined) || null,
    idCardAddress: (values.idCardAddress as string | null | undefined) || null,
    idCardFrontFile: (values.idCardFrontFile as FileAsset | null | undefined) || null,
    idCardBackFile: (values.idCardBackFile as FileAsset | null | undefined) || null,
    idCardOcrStatus: (values.idCardOcrStatus as string | null | undefined) || null,
    schoolName: (values.schoolName as string | null | undefined) || null,
    graduationDate: (values.graduationDate as string | null | undefined) || null,
    educationCertificateFile: (values.educationCertificateFile as FileAsset | null | undefined) || null,
    educationCertificateOcrStatus: (values.educationCertificateOcrStatus as string | null | undefined) || null,
    wechat: (values.wechat as string | null | undefined) || null,
    educationLevel: undefined,
    region: (values.region as string | null | undefined) || null,
    isEmployed: (values.isEmployed as boolean | null | undefined) ?? null,
    companyName: undefined,
    companyPost: undefined,
    contactAddress: undefined,
    idCardOcrRaw: (values.idCardOcrRaw as Record<string, unknown> | null | undefined) || null,
    idCardOcrAt: (values.idCardOcrAt as string | null | undefined) || null,
    educationCertificateOcrRaw: (values.educationCertificateOcrRaw as Record<string, unknown> | null | undefined) || null,
    educationCertificateOcrAt: (values.educationCertificateOcrAt as string | null | undefined) || null,
  };
}

function BasicProfileTab({
  open,
  studentId,
  previewOrderId,
  initialProfile,
  refreshToken,
  onProfileChange,
  saving,
  canSave,
  onSaved,
  onToast,
}: {
  open: boolean;
  studentId: number;
  previewOrderId?: number;
  initialProfile: StudentBasicProfile | null;
  refreshToken: number;
  onProfileChange: (profile: StudentBasicProfile) => void;
  saving: boolean;
  canSave: boolean;
  onSaved: (profile: StudentBasicProfile) => Promise<void>;
  onToast: (message: string) => void;
}) {
  const [profile, setProfile] = useState<StudentBasicProfile | null>(initialProfile);
  const [nation, setNation] = useState("");
  const [householdRegion, setHouseholdRegion] = useState("");
  const [idCardAddress, setIdCardAddress] = useState("");
  const [frontFile, setFrontFile] = useState<FileAsset | null>(null);
  const [backFile, setBackFile] = useState<FileAsset | null>(null);
  const [schoolName, setSchoolName] = useState("");
  const [graduationDate, setGraduationDate] = useState("");
  const [educationCertificateFile, setEducationCertificateFile] = useState<FileAsset | null>(null);
  const [recognizing, setRecognizing] = useState(false);
  const [educationRecognizing, setEducationRecognizing] = useState(false);
  const lastOcrPairRef = useRef(fileKey(initialProfile?.idCardFrontFile || null));
  const lastEducationOcrFileRef = useRef(fileKey(initialProfile?.educationCertificateFile || null));
  const draftTouchedRef = useRef(false);
  const initialProfileSyncKeyRef = useRef("");
  const frontFileRef = useRef<FileAsset | null>(frontFile);
  const backFileRef = useRef<FileAsset | null>(backFile);
  const educationCertificateFileRef = useRef<FileAsset | null>(educationCertificateFile);
  const profileStatus = basicProfileStatus(profile, recognizing, educationRecognizing);

  function markDraftTouched() {
    draftTouchedRef.current = true;
  }

  useEffect(() => {
    frontFileRef.current = frontFile;
  }, [frontFile]);

  useEffect(() => {
    backFileRef.current = backFile;
  }, [backFile]);

  useEffect(() => {
    educationCertificateFileRef.current = educationCertificateFile;
  }, [educationCertificateFile]);

  const syncProfile = useCallback((nextProfile: StudentBasicProfile) => {
    const mergedProfile = {
      ...nextProfile,
      idCardFrontFile: mergeFileAsset(nextProfile.idCardFrontFile || null, frontFileRef.current),
      idCardBackFile: mergeFileAsset(nextProfile.idCardBackFile || null, backFileRef.current),
      educationCertificateFile: mergeFileAsset(nextProfile.educationCertificateFile || null, educationCertificateFileRef.current),
    };
    setProfile(mergedProfile);
    setNation(mergedProfile.nation || "");
    setHouseholdRegion(regionText(mergedProfile.householdRegion || null));
    setIdCardAddress(mergedProfile.idCardAddress || "");
    setFrontFile(mergedProfile.idCardFrontFile || null);
    setBackFile(mergedProfile.idCardBackFile || null);
    setSchoolName(mergedProfile.schoolName || "");
    setGraduationDate(mergedProfile.graduationDate || "");
    setEducationCertificateFile(mergedProfile.educationCertificateFile || null);
    onProfileChange(mergedProfile);
  }, [onProfileChange]);

  useEffect(() => {
    if (!open) return;
    draftTouchedRef.current = false;
    initialProfileSyncKeyRef.current = "";
  }, [open]);

  useEffect(() => {
    if (!initialProfile) return;
    if (draftTouchedRef.current && refreshToken === 0) return;
    const syncKey = [
      initialProfile.id,
      initialProfile.idCardOcrAt || "",
      initialProfile.educationCertificateOcrAt || "",
      initialProfile.idCardFrontFile?.key || "",
      initialProfile.idCardBackFile?.key || "",
      initialProfile.educationCertificateFile?.key || "",
    ].join("|");
    if (syncKey === initialProfileSyncKeyRef.current) return;
    initialProfileSyncKeyRef.current = syncKey;
    syncProfile(initialProfile);
    lastOcrPairRef.current = fileKey(initialProfile.idCardFrontFile || null);
    lastEducationOcrFileRef.current = fileKey(initialProfile.educationCertificateFile || null);
    draftTouchedRef.current = false;
  }, [initialProfile, refreshToken, syncProfile]);

  useEffect(() => {
    if (!frontFile || recognizing) return;
    const currentFrontKey = fileKey(frontFile);
    if (currentFrontKey === lastOcrPairRef.current) return;
    lastOcrPairRef.current = currentFrontKey;
    setRecognizing(true);
    runStudentIdCardOcr(studentId, { frontFile })
      .then((result) => {
        syncProfile(result.profile);
        onToast(result.message || "身份证信息已自动识别");
      })
      .catch((error) => {
        lastOcrPairRef.current = "";
        onToast(error instanceof Error ? error.message : "身份证识别失败");
      })
      .finally(() => setRecognizing(false));
  }, [frontFile, onToast, recognizing, studentId, syncProfile]);

  useEffect(() => {
    if (!educationCertificateFile || educationRecognizing) return;
    const currentFileKey = fileKey(educationCertificateFile);
    if (!currentFileKey || currentFileKey === lastEducationOcrFileRef.current) return;
    lastEducationOcrFileRef.current = currentFileKey;
    setEducationRecognizing(true);
    runStudentEducationCertificateOcr(studentId, { file: educationCertificateFile })
      .then((result) => {
        syncProfile(result.profile);
        onToast(result.message || "学历证明信息已自动识别");
      })
      .catch((error) => {
        lastEducationOcrFileRef.current = "";
        onToast(error instanceof Error ? error.message : "学历证明识别失败");
      })
      .finally(() => setEducationRecognizing(false));
  }, [educationCertificateFile, educationRecognizing, onToast, studentId, syncProfile]);

  async function handleSave() {
    if (!canSave) {
      message.warning("当前数据无保存权限");
      return;
    }
    const nextProfile = profile
      ? {
          ...profile,
          nation,
          householdRegion:
            householdRegion
              ? (profile.householdRegion && householdRegion === regionText(profile.householdRegion)
                ? profile.householdRegion
                : regionPayload(householdRegion))
              : null,
          idCardAddress,
          idCardFrontFile: frontFile,
          idCardBackFile: backFile,
          schoolName,
          graduationDate,
          educationCertificateFile,
        }
      : null;
    if (!nextProfile) return;
    await onSaved(nextProfile);
  }

  return (
    <div className="space-y-4">
      <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="text-base font-semibold text-slate-900">基础资料</div>
            <div className="mt-1 text-sm text-slate-500">
            <StudentProfilePopover
              studentId={studentId}
              name={profile?.studentName}
              phone={profile?.phone}
              idCardNo={profile?.idCardNo}
            />
            </div>
          </div>
          <StatusTag
            variant={profileStatus.variant}
            label={profileStatus.label}
          />
        </div>
        <Descriptions size="small" bordered column={2} className="mt-3">
          <Descriptions.Item label="身份证号">{profile?.idCardNo || "-"}</Descriptions.Item>
          <Descriptions.Item label="年龄">{profile?.age ?? "-"}</Descriptions.Item>
          <Descriptions.Item label="身份证OCR">{profileStatusText(profile?.idCardOcrStatus)}</Descriptions.Item>
          <Descriptions.Item label="学历证明OCR">{educationStatusText(profile?.educationCertificateOcrStatus)}</Descriptions.Item>
        </Descriptions>
      </section>

      <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4">
        <div className="mb-2 flex items-center justify-between gap-3">
          <span className="text-sm font-medium text-slate-800">身份证正面</span>
          <StatusTag
            variant={recognizing ? "info" : profile?.idCardOcrStatus === "SUCCESS" ? "success" : profile?.idCardOcrStatus === "FAILED" ? "danger" : "warning"}
            label={recognizing ? "识别中" : profileStatusText(profile?.idCardOcrStatus)}
          />
        </div>
        <FileUploader
          bizType="education/id-card-front"
          maxCount={1}
          value={toImageItems(frontFile)}
          accept="image/*"
          buttonText="上传身份证正面"
          previewBizType={previewOrderId ? "education/student-material" : undefined}
          previewBizId={previewOrderId}
          onChange={(files) => {
            markDraftTouched();
            setFrontFile(files[0] || null);
          }}
        />
      </section>

      <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4">
        <div className="mb-2 flex items-center justify-between gap-3">
          <span className="text-sm font-medium text-slate-800">身份证反面</span>
          <span className="text-xs text-slate-400">仅上传</span>
        </div>
        <FileUploader
          bizType="education/id-card-back"
          maxCount={1}
          value={toImageItems(backFile)}
          accept="image/*"
          buttonText="上传身份证反面"
          previewBizType={previewOrderId ? "education/student-material" : undefined}
          previewBizId={previewOrderId}
          onChange={(files) => {
            markDraftTouched();
            setBackFile(files[0] || null);
          }}
        />
      </section>

      <p className="text-xs text-slate-500">上传身份证正面后会自动识别，识别结果仍可手动修正。</p>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <Form.Item label="民族" className="mb-0">
          <Input value={nation} placeholder="上传身份证后可自动识别" onChange={(event) => {
            markDraftTouched();
            setNation(event.target.value);
          }} />
        </Form.Item>
        <Form.Item label="户口所在地" className="mb-0">
          <Input value={householdRegion} placeholder="请输入省 / 市 / 区" onChange={(event) => {
            markDraftTouched();
            setHouseholdRegion(event.target.value);
          }} />
        </Form.Item>
        <Form.Item label="身份证地址" className="mb-0 md:col-span-2">
          <Input value={idCardAddress} placeholder="上传身份证后可自动识别" onChange={(event) => {
            markDraftTouched();
            setIdCardAddress(event.target.value);
          }} />
        </Form.Item>
      </div>

      <section className="rounded-[8px] border border-slate-200 bg-white px-4 py-4">
        <div className="mb-2 flex items-center justify-between gap-3">
          <span className="text-sm font-medium text-slate-800">学历证明附件</span>
          <StatusTag
            variant={educationRecognizing ? "info" : profile?.educationCertificateOcrStatus === "SUCCESS" ? "success" : profile?.educationCertificateOcrStatus === "FAILED" ? "danger" : "warning"}
            label={educationRecognizing ? "识别中" : educationStatusText(profile?.educationCertificateOcrStatus)}
          />
        </div>
        <FileUploader
          bizType="education/education-certificate"
          maxCount={1}
          value={toImageItems(educationCertificateFile)}
          accept="image/*"
          buttonText="上传学历证明"
          previewBizType={previewOrderId ? "education/student-material" : undefined}
          previewBizId={previewOrderId}
          onChange={(files) => {
            markDraftTouched();
            setEducationCertificateFile(files[0] || null);
          }}
        />
      </section>

      <p className="text-xs text-slate-500">上传学历证明后会自动识别并填充所在学校和毕业时间，识别结果仍可手动修正。</p>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <Form.Item label="所在学校" className="mb-0">
          <Input value={schoolName} placeholder="上传学历证明后可自动识别" onChange={(event) => {
            markDraftTouched();
            setSchoolName(event.target.value);
          }} />
        </Form.Item>
        <Form.Item label="毕业时间" className="mb-0">
          <DatePicker
            value={graduationDate ? dayjs(graduationDate) : null}
            onChange={(value) => {
              markDraftTouched();
              setGraduationDate(value ? value.format("YYYY-MM-DD") : "");
            }}
            className="w-full"
          />
        </Form.Item>
      </div>

      {canSave ? (
        <div className="flex justify-end">
          <Button type="primary" loading={saving} onClick={() => void handleSave()}>保存基础资料</Button>
        </div>
      ) : null}
    </div>
  );
}

function MaterialTab({
  record,
  mode,
  source,
  flowType,
  template,
  setTemplate,
  saving,
  canSave,
  onSubmit,
}: {
  record: LifecycleStudent | StudentListItem | COrderItem | null;
  mode: ModalMode;
  source: "lifecycle" | "student";
  flowType: LifecycleFlowType;
  template: WorkMaterialTemplate | null;
  setTemplate: (template: WorkMaterialTemplate | null) => void;
  saving: boolean;
  canSave: boolean;
  onSubmit: (items: MaterialSubmissionItemPayload[]) => Promise<void>;
}) {
  const [form] = Form.useForm<MaterialValues>();
  const [loading, setLoading] = useState(false);
  const templateFields = template?.fields || [];
  const previewOrderId = recordOrderId(record, source);

  useEffect(() => {
    if (!record) return;
    form.resetFields();
    form.setFieldsValue({ materialValues: {} });
  }, [form, record]);

  useEffect(() => {
    let cancelled = false;
    async function loadTemplate() {
      if (!record || source === "student") return;
      try {
        const result = await fetchWorkMaterialTemplates({
          workTypeId: "workTypeId" in record ? record.workTypeId : undefined,
          status: "ACTIVE",
          page: 1,
          pageSize: 10,
        });
        if (!cancelled) setTemplate(result.items[0] || null);
      } catch (error) {
        if (!cancelled) message.error(error instanceof Error ? error.message : "资料模板加载失败");
      }
    }
    void loadTemplate();
    return () => {
      cancelled = true;
    };
  }, [record, setTemplate, source]);

  useEffect(() => {
    let cancelled = false;
    async function loadMaterials() {
      if (!record) return;
      const studentId = source === "student" ? recordStudentId(record, source) : undefined;
      if (source === "student" && !studentId) {
        message.error("未找到学员信息");
        return;
      }
      setLoading(true);
      try {
        const result =
          source === "student"
            ? await fetchStudentMaterials(studentId || 0, recordOrderId(record, source))
            : flowType === "FIRE_OPERATOR"
              ? await fetchFireOperatorMaterials(record.id)
              : await fetchLifecycleMaterials(record.id);
        if (cancelled) return;
        const initialValues: Record<string, unknown> = {};
        const fields = result.template?.fields || template?.fields || [];
        const fieldTypeById = new Map(fields.map((field) => [field.fieldId, field.fieldType]));
        (result.items || []).forEach((item) => {
          initialValues[String(item.fieldId)] = normalizeInitialMaterialValue(fieldTypeById.get(item.fieldId), item);
        });
        form.setFieldsValue({ materialValues: initialValues });
        if (result.template) setTemplate(result.template);
      } catch (error) {
        if (!cancelled) message.error(error instanceof Error ? error.message : "资料详情加载失败");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void loadMaterials();
    return () => {
      cancelled = true;
    };
  }, [flowType, form, record, source]);

  async function submit() {
    if (!canSave) {
      message.warning("当前数据无保存权限");
      return;
    }
    if (!record || !template) {
      message.warning("当前没有可保存的资料模板");
      return;
    }
    const values = await form.validateFields();
    const items: MaterialSubmissionItemPayload[] = templateFields.map((field) => ({
      fieldId: field.fieldId,
      ...normalizeSubmissionValue(field.fieldType, values.materialValues?.[String(field.fieldId)]),
    }));
    await onSubmit(items);
  }

  return (
    <div className="space-y-4">
      {template ? (
        <Form form={form} layout="vertical">
          <div className="space-y-4">
            {templateFields.map((field) => (
              <div key={field.fieldId} className="rounded-[8px] border border-slate-200 bg-white px-4 py-4">
                <div className="mb-2 flex items-center gap-2">
                  <span className="text-sm font-medium text-slate-800">{fieldLabel(field)}</span>
                  {field.isRequired ? <Tag color="blue">必填</Tag> : null}
                </div>
                <Form.Item name={materialValueName(field.fieldId)} rules={requiredRule(field)} className="mb-0" valuePropName={field.fieldType === "BOOLEAN" ? "checked" : "value"}>
                  {renderMaterialFieldEditor(field, mode !== "fill", previewOrderId)}
                </Form.Item>
                {field.customHelpText ? <div className="mt-2 text-xs text-slate-400">{field.customHelpText}</div> : null}
              </div>
            ))}
          </div>
        </Form>
      ) : (
        <div className="rounded-[8px] border border-dashed border-slate-200 px-4 py-6 text-center text-sm text-slate-400">当前工种暂未配置资料模板</div>
      )}
      {canSave ? (
        <div className="flex justify-end">
          <Button type="primary" loading={saving || loading} onClick={() => void submit()}>保存报名资料</Button>
        </div>
      ) : null}
    </div>
  );
}

/** Render a modal with basic profile and material tabs. */
function StudentMaterialModal({ open, mode, record, source = "lifecycle", flowType = "FIRE_OPERATOR", canSave, onClose }: StudentMaterialModalProps) {
  const [activeKey, setActiveKey] = useState<"basic" | "material">("basic");
  const [profile, setProfile] = useState<StudentBasicProfile | null>(record ? profileFromRecord(record) : null);
  const [template, setTemplate] = useState<WorkMaterialTemplate | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingMaterial, setSavingMaterial] = useState(false);
  const [profileRefreshToken, setProfileRefreshToken] = useState(0);
  const allowSave = mode === "fill" && canSave !== false;

  async function reloadBasicProfile(studentId: number) {
    const refreshed = await fetchStudentBasicProfile(studentId);
    setProfile(refreshed);
    setProfileRefreshToken((value) => value + 1);
    return refreshed;
  }

  useEffect(() => {
    if (!open || !record) return;
    setActiveKey("basic");
    setProfile(profileFromRecord(record));
    setTemplate(null);
    setProfileRefreshToken(0);
    const studentId = recordStudentId(record, source);
    if (!studentId) {
      message.error("未找到学员信息");
      return;
    }
    void reloadBasicProfile(studentId).catch((error) => message.error(error instanceof Error ? error.message : "基础资料加载失败"));
  }, [open, record]);

  async function saveBasic(nextProfile: StudentBasicProfile) {
    if (!allowSave) {
      message.warning("当前数据无保存权限");
      return;
    }
    if (!record) return;
    setSavingProfile(true);
    try {
      const studentId = recordStudentId(record, source);
      if (!studentId) {
        throw new Error("未找到学员信息");
      }
      const payload: StudentBasicProfilePayload = {
        nation: nextProfile.nation || undefined,
        householdRegion: nextProfile.householdRegion || null,
        idCardAddress: nextProfile.idCardAddress || undefined,
        idCardFrontFile: sanitizeFileAssetForSubmit(nextProfile.idCardFrontFile),
        idCardBackFile: sanitizeFileAssetForSubmit(nextProfile.idCardBackFile),
        schoolName: nextProfile.schoolName || undefined,
        graduationDate: nextProfile.graduationDate || undefined,
        educationCertificateFile: sanitizeFileAssetForSubmit(nextProfile.educationCertificateFile),
      };
      await saveStudentBasicProfile(studentId, payload);
      await reloadBasicProfile(studentId);
      message.success("基础资料已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "基础资料保存失败");
    } finally {
      setSavingProfile(false);
    }
  }

  async function saveMaterial(items: MaterialSubmissionItemPayload[]) {
    if (!allowSave) {
      message.warning("当前数据无保存权限");
      return;
    }
    if (!record) return;
    setSavingMaterial(true);
    try {
      if (source === "student") {
        const studentId = recordStudentId(record, source);
        if (!studentId) {
          throw new Error("未找到学员信息");
        }
        await saveStudentMaterials(studentId, { items }, recordOrderId(record, source));
      } else if (flowType === "FIRE_OPERATOR") {
        await saveFireOperatorMaterials(record.id, { items });
      } else {
        await saveLifecycleMaterials(record.id, { items });
      }
      message.success("报名资料已保存");
      onClose();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "报名资料保存失败");
    } finally {
      setSavingMaterial(false);
    }
  }

  return (
    <Modal
      open={open}
      width={1040}
      title={mode === "fill" ? "填写学员资料" : "查看学员资料"}
      onCancel={onClose}
      footer={null}
      destroyOnHidden
    >
      <div className="space-y-4">
        <Descriptions size="small" bordered column={2}>
          <Descriptions.Item label="学员姓名">
            <StudentProfilePopover
              studentId={recordStudentId(record, source)}
              name={recordStudentName(record)}
              phone={baseRecordText(record, "phone")}
              idCardNo={baseRecordText(record, "idCardNo")}
              certificateName={materialRecordCertificateName(record)}
            />
          </Descriptions.Item>
          <Descriptions.Item label="手机号">{baseRecordText(record, "phone") || "-"}</Descriptions.Item>
          <Descriptions.Item label="身份证号">{baseRecordText(record, "idCardNo") || "-"}</Descriptions.Item>
          <Descriptions.Item label="订单编号">
            {recordOrderNo(record)}
          </Descriptions.Item>
          <Descriptions.Item label="当前节点">{record && "currentNodeName" in record ? (record as LifecycleStudent).currentNodeName : "-"}</Descriptions.Item>
          <Descriptions.Item label="工种">{record && "workTypeName" in record ? (record as LifecycleStudent).workTypeName : "-"}</Descriptions.Item>
        </Descriptions>

        <Tabs
          activeKey={activeKey}
          onChange={(key) => setActiveKey(key as "basic" | "material")}
          items={[
            {
              key: "basic",
              label: "学员基础资料",
              children: (
                <BasicProfileTab
                  open={open}
                  studentId={record ? ("studentId" in record ? record.studentId : record.id) : 0}
                  previewOrderId={recordOrderId(record, source)}
                  initialProfile={profile}
                  refreshToken={profileRefreshToken}
                  onProfileChange={setProfile}
                  saving={savingProfile}
                  canSave={allowSave}
                  onSaved={saveBasic}
                  onToast={(text) => message.info(text)}
                />
              ),
            },
            {
              key: "material",
              label: "报名资料",
              children: (
                <MaterialTab
                  record={record}
                  mode={mode}
                  source={source}
                  flowType={flowType}
                  template={template}
                  setTemplate={setTemplate}
                  saving={savingMaterial}
                  canSave={allowSave}
                  onSubmit={saveMaterial}
                />
              ),
            },
          ]}
        />
      </div>
    </Modal>
  );
}

export default StudentMaterialModal;
