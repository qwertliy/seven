import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Text, View } from "@tarojs/components";
import { useRouter } from "@tarojs/taro";
import AppPage from "@/components/AppPage";
import type { BasicProfileDraft } from "@/components/BasicProfileForm";
import CandidatePhotoProfileSection, { type CandidatePhotoProfileDraft } from "@/components/CandidatePhotoProfileSection";
import EducationProfileSection, { type EducationProfileDraft } from "@/components/EducationProfileSection";
import HeadTeacherWechatModal from "@/components/HeadTeacherWechatModal";
import IdentityProfileSection, { type IdentityProfileDraft, validateIdentityProfileDraft } from "@/components/IdentityProfileSection";
import MaterialFieldRenderer, { fieldLabel } from "@/components/MaterialFieldRenderer";
import StudentIcon, { type StudentIconName } from "@/components/StudentIcon";
import StudentPageHeader from "@/components/StudentPageHeader";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchBasicProfile, fetchMaterialContext, saveBasicProfile, saveMaterialContext, type StudentBasicProfile } from "@/api/profile";
import type { FileAsset, MaterialContext, MaterialField, MaterialFlowRecord, MaterialSubmissionItem, MaterialValue, MaterialValues } from "@/types/material";
import {
  ROUTES,
  STUDENT_PORTAL_SELECTED_ORDER_ID_KEY,
  getStorageText,
  setStorageText,
} from "@/utils/platform";
import "./index.css";

type MaterialListItem = {
  key: string;
  title: string;
  desc: string;
  groupName: string;
  required: boolean;
  value: MaterialValue;
  field?: MaterialField;
  fields?: MaterialField[];
  kind: "identity" | "education" | "candidatePhoto" | "registrationForm";
};

type MaterialFlowDisplayRecord = MaterialFlowRecord & {
  fieldCount?: number;
  fieldNames?: string[];
  issueReasons?: string[];
  displayTitle?: string;
  approvedCount?: number;
  rejectedCount?: number;
};

function hasMaterialValue(value: MaterialValue) {
  if (typeof value === "string") return value.trim().length > 0;
  if (Array.isArray(value)) return value.length > 0;
  if (value && typeof value === "object") return Object.values(value).some((item) => item !== "" && item !== null && item !== undefined);
  return value !== null && value !== undefined;
}

function normalizeInitialValue(field: MaterialField, item?: MaterialSubmissionItem): MaterialValue {
  if (!item) return field.fieldType === "BOOLEAN" ? false : "";
  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") return item.fileItems || [];
  if (field.fieldType === "CHECKBOX") return Array.isArray(item.valueJson) ? item.valueJson as string[] : [];
  if (field.fieldType === "ADDRESS") return item.valueJson as MaterialValue ?? item.valueText ?? null;
  return item.valueText ?? item.valueJson as MaterialValue ?? null;
}

function normalizeSubmissionValue(field: MaterialField, value: MaterialValue): MaterialSubmissionItem {
  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") {
    return { fieldId: field.fieldId, fieldCode: field.fieldCode, fieldName: field.fieldName, fileItems: Array.isArray(value) ? value as FileAsset[] : [] };
  }
  if (field.fieldType === "CHECKBOX") return { fieldId: field.fieldId, fieldCode: field.fieldCode, fieldName: field.fieldName, valueJson: Array.isArray(value) ? value : [] };
  if (field.fieldType === "ADDRESS") return { fieldId: field.fieldId, fieldCode: field.fieldCode, fieldName: field.fieldName, valueJson: value };
  if (field.fieldType === "DATE") return { fieldId: field.fieldId, fieldCode: field.fieldCode, fieldName: field.fieldName, valueText: typeof value === "string" ? value.slice(0, 10) : undefined };
  if (typeof value === "string") return { fieldId: field.fieldId, fieldCode: field.fieldCode, fieldName: field.fieldName, valueText: value };
  return { fieldId: field.fieldId, fieldCode: field.fieldCode, fieldName: field.fieldName, valueJson: value };
}

function submissionMapKeyById(fieldId: number) {
  return `id:${fieldId}`;
}

function submissionMapKeyByCode(fieldCode?: string | null) {
  return fieldCode ? `code:${fieldCode}` : "";
}

function buildSubmissionMap(items: MaterialSubmissionItem[]) {
  const result = new Map<string, MaterialSubmissionItem>();
  items.forEach((item) => {
    result.set(submissionMapKeyById(item.fieldId), item);
    const codeKey = submissionMapKeyByCode(item.fieldCode);
    if (codeKey) result.set(codeKey, item);
  });
  return result;
}

function submissionForField(field: MaterialField, submissionMap: Map<string, MaterialSubmissionItem>) {
  return submissionMap.get(submissionMapKeyById(field.fieldId)) || submissionMap.get(submissionMapKeyByCode(field.fieldCode));
}

function fieldIconName(item: MaterialListItem): StudentIconName {
  if (item.kind === "identity") return "identity";
  if (item.kind === "education") return "education";
  if (item.kind === "candidatePhoto") return "photo";
  if (item.kind === "registrationForm") return "form";
  if (item.field?.fieldType === "IMAGE") return "image";
  if (item.field?.fieldType === "FILE") return "file";
  if (item.field?.fieldType === "DATE") return "date";
  return "material";
}

function maskIdCardNo(value?: string | null) {
  const text = String(value || "").trim();
  if (text.length <= 8) return text || "-";
  return `${text.slice(0, 4)}**********${text.slice(-4)}`;
}

function lastValidPeriod(value?: string | null) {
  const text = String(value || "").trim();
  if (!text) return "-";
  const parts = text.split(/\s*(?:至|到|~|—|–|\s-\s)\s*/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : text;
}

function identityCardDesc(profile: StudentBasicProfile | null, done: boolean) {
  if (!done || !profile) return "请补充身份证正反面信息";
  return `身份证: ${maskIdCardNo(profile.idCardNo)} 有效期:${lastValidPeriod(profile.idCardValidPeriod)}`;
}

function identityComplete(profile: StudentBasicProfile | null) {
  if (!profile) return false;
  return Boolean(profile.nation && profile.idCardAddress && profile.idCardFrontFile && profile.idCardBackFile);
}

function educationComplete(profile: StudentBasicProfile | null) {
  if (!profile) return false;
  return Boolean(profile.educationCertificateFile && profile.schoolName && profile.graduationDate);
}

function candidatePhotoComplete(profile: StudentBasicProfile | null) {
  if (!profile) return false;
  return Boolean(profile.candidatePhotoFile);
}

function templateRequiredFields(fields: MaterialField[]) {
  return fields.filter((field) => field.allowStudentFill !== false && field.isRequired);
}

function templateFilledCount(fields: MaterialField[], values: MaterialValues) {
  return templateRequiredFields(fields).filter((field) => hasMaterialValue(values[String(field.fieldId)])).length;
}

function templateComplete(fields: MaterialField[], values: MaterialValues) {
  const requiredFields = templateRequiredFields(fields);
  return requiredFields.length ? templateFilledCount(fields, values) >= requiredFields.length : fields.length > 0;
}

function registrationFormDesc(fields: MaterialField[], values: MaterialValues) {
  const requiredFields = templateRequiredFields(fields);
  if (!fields.length) return "当前工种暂未配置可填写的资料模板";
  if (!requiredFields.length) return `共 ${fields.length} 项资料，可按需补充`;
  const filled = templateFilledCount(fields, values);
  return filled >= requiredFields.length
    ? `必填项已完成，共 ${fields.length} 项资料`
    : `已完成 ${filled}/${requiredFields.length} 个必填项，共 ${fields.length} 项资料`;
}

function completionText(filled: number, total: number) {
  if (!total) return "暂无必填资料";
  if (filled >= total) return "必填资料已全部填写，提交后等待教务审核。";
  return `还有 ${total - filled} 项必填资料待补充，请尽快处理。`;
}

function itemReviewState(
  item: MaterialListItem,
  submissionMap: Map<string, MaterialSubmissionItem>,
  migratedReview?: MaterialContext["migratedReview"],
  materialStatus?: string,
) {
  if (item.kind === "education") {
    const educationReview = migratedReview?.education;
    if (educationReview?.reviewStatus === "REJECTED") return "rejected";
    if (educationReview?.reviewStatus === "APPROVED") return "approved";
    if (hasMaterialValue(item.value)) return "pendingReview";
  }
  if (item.fields?.length) {
    const submissions = item.fields.map((field) => submissionForField(field, submissionMap)).filter(Boolean) as MaterialSubmissionItem[];
    if (submissions.some((submission) => submission.reviewStatus === "REJECTED")) return "rejected";
    const reviewFields = item.fields.filter((field) => field.needReview);
    const reviewSubmissions = reviewFields.map((field) => submissionForField(field, submissionMap)).filter(Boolean) as MaterialSubmissionItem[];
    if (reviewSubmissions.length && reviewSubmissions.every((submission) => submission.reviewStatus === "APPROVED")) return "approved";
  }
  if (item.kind === "registrationForm" && materialStatus === "REJECTED") return "rejected";
  if (item.kind !== "registrationForm") return hasMaterialValue(item.value) ? "pendingReview" : "todo";
  return hasMaterialValue(item.value) ? "pendingReview" : "todo";
}

function materialStatusMeta(state: string, required: boolean) {
  if (state === "rejected") return { text: "已驳回", className: "rejected" };
  if (state === "approved") return { text: "已通过", className: "pass" };
  if (state === "pendingReview") return { text: "待审核", className: "pending" };
  return required ? { text: "待提交", className: "pending" } : { text: "可补充", className: "optional" };
}

function itemIssueReasons(
  item: MaterialListItem,
  submissionMap: Map<string, MaterialSubmissionItem>,
  migratedReview?: MaterialContext["migratedReview"],
) {
  if (item.kind === "education") {
    return (migratedReview?.education?.issueReasons || [])
      .map((reason) => reason.issueReason ? `${reason.fieldName || "学历资料"}：${reason.issueReason}` : "")
      .filter(Boolean);
  }
  if (!item.fields?.length) return [];
  return item.fields
    .map((field) => {
      const submission = submissionForField(field, submissionMap);
      return submission?.reviewStatus === "REJECTED" && submission.issueReason
        ? `${fieldLabel(field)}：${submission.issueReason}`
        : "";
    })
    .filter(Boolean);
}

function itemDescription(
  item: MaterialListItem,
  state: string,
  submissionMap: Map<string, MaterialSubmissionItem>,
  migratedReview?: MaterialContext["migratedReview"],
) {
  if (state !== "rejected") return item.desc;
  const reasons = itemIssueReasons(item, submissionMap, migratedReview);
  return reasons.length ? reasons.join("；") : "资料审核未通过，请按审核意见修改后重新提交";
}

function formatFlowTime(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const pad = (num: number) => String(num).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function flowTimeValue(value?: string | null) {
  if (!value) return 0;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 0 : date.getTime();
}

function flowRecordTone(record: MaterialFlowRecord) {
  if (record.toStatus === "REJECTED" || record.actionType === "REJECTED") return "rejected";
  if (record.toStatus === "APPROVED" || record.actionType === "APPROVED") return "approved";
  return "pending";
}

function flowRecordTitle(record: MaterialFlowDisplayRecord) {
  if (record.displayTitle) return record.displayTitle;
  if (record.actionType === "SUBMITTED") return record.fieldName ? `${record.fieldName}已提交` : "资料已提交";
  if (record.actionType === "APPROVED") return record.fieldName ? `${record.fieldName}已通过` : "资料已通过";
  if (record.actionType === "REJECTED") return record.fieldName ? `${record.fieldName}已驳回` : "资料已驳回";
  return record.actionText || record.statusText || "状态已更新";
}

function flowRecordDesc(record: MaterialFlowDisplayRecord) {
  if (record.issueReasons?.length) {
    const visibleReasons = record.issueReasons.slice(0, 2).join("；");
    return record.issueReasons.length > 2 ? `问题说明：${visibleReasons}；等 ${record.issueReasons.length} 项` : `问题说明：${visibleReasons}`;
  }
  if (record.issueReason) return `问题说明：${record.issueReason}`;
  if (record.actionType === "SUBMITTED") return record.fieldCount && record.fieldCount > 1 ? `已提交 ${record.fieldCount} 项资料，等待教务复核。` : "资料已保存，等待教务复核。";
  if (record.actionType === "APPROVED") return record.fieldCount && record.fieldCount > 1 ? `教务已复核通过 ${record.fieldCount} 项资料。` : "教务已完成复核。";
  if (record.actionType === "REJECTED") return "资料审核未通过，请按问题说明修改后重新保存。";
  return record.statusText || "";
}

function flowRecordBadge(record: MaterialFlowDisplayRecord) {
  const tone = flowRecordTone(record);
  if (tone === "rejected") return "已驳回";
  if (tone === "approved") return "已通过";
  return "待审核";
}

function currentHistoryTone(state: string) {
  if (state === "rejected") return "rejected";
  if (state === "approved") return "approved";
  return "pending";
}

function currentHistoryTitle(item: MaterialListItem, state: string) {
  if (state === "rejected") return `${item.title}已驳回`;
  if (state === "approved") return `${item.title}已通过`;
  if (state === "pendingReview") return `${item.title}待审核`;
  return item.required ? `${item.title}待提交` : `${item.title}可补充`;
}

function currentHistoryDesc(
  item: MaterialListItem,
  state: string,
  submissionMap: Map<string, MaterialSubmissionItem>,
  migratedReview?: MaterialContext["migratedReview"],
) {
  if (state === "rejected") return itemDescription(item, state, submissionMap, migratedReview);
  if (state === "approved") return "教务已复核通过，可按需继续修改资料。";
  if (state === "pendingReview") return "资料已保存，等待教务复核。";
  return item.required ? "请按要求补充并保存资料，保存后进入教务复核。" : "该项为选填资料，可按需补充。";
}

function sortFlowRecords<T extends MaterialFlowRecord>(records: T[]) {
  return [...records].sort((left, right) => flowTimeValue(right.createdAt) - flowTimeValue(left.createdAt) || (right.id || 0) - (left.id || 0));
}

function isReviewFlowRecord(record: MaterialFlowRecord) {
  return record.actionType === "APPROVED"
    || record.actionType === "REJECTED"
    || record.toStatus === "APPROVED"
    || record.toStatus === "REJECTED";
}

function compactFlowRecords(records: MaterialFlowRecord[], title: string): MaterialFlowDisplayRecord[] {
  const grouped = new Map<string, MaterialFlowDisplayRecord>();
  sortFlowRecords(records).forEach((record) => {
    const minuteKey = formatFlowTime(record.createdAt);
    const batchAction = isReviewFlowRecord(record) ? "REVIEW" : record.actionType;
    const key = `${batchAction}|${minuteKey}|${record.operatorType || ""}|${record.operatorId || ""}`;
    const existing = grouped.get(key);
    const reason = record.issueReason ? `${record.fieldName || "资料"}：${record.issueReason}` : "";
    const rejected = record.toStatus === "REJECTED" || record.actionType === "REJECTED";
    const approved = record.toStatus === "APPROVED" || record.actionType === "APPROVED";
    if (!existing) {
      const actionType = rejected ? "REJECTED" : approved ? "APPROVED" : record.actionType;
      grouped.set(key, {
        ...record,
        actionType,
        toStatus: rejected ? "REJECTED" : approved ? "APPROVED" : record.toStatus,
        statusText: rejected ? "已驳回" : approved ? "已通过" : record.statusText,
        displayTitle: `${title}${record.actionType === "SUBMITTED" ? "已提交" : actionType === "APPROVED" ? "已通过" : actionType === "REJECTED" ? "已驳回" : "状态已更新"}`,
        fieldCount: 1,
        fieldNames: record.fieldName ? [record.fieldName] : [],
        issueReasons: reason ? [reason] : [],
        approvedCount: approved ? 1 : 0,
        rejectedCount: rejected ? 1 : 0,
      });
      return;
    }
    existing.fieldCount = (existing.fieldCount || 1) + 1;
    existing.approvedCount = (existing.approvedCount || 0) + (approved ? 1 : 0);
    existing.rejectedCount = (existing.rejectedCount || 0) + (rejected ? 1 : 0);
    if (rejected) {
      existing.actionType = "REJECTED";
      existing.toStatus = "REJECTED";
      existing.statusText = "已驳回";
      existing.displayTitle = `${title}已驳回`;
    }
    if (record.fieldName && !existing.fieldNames?.includes(record.fieldName)) {
      existing.fieldNames = [...(existing.fieldNames || []), record.fieldName];
    }
    if (reason && !existing.issueReasons?.includes(reason)) {
      existing.issueReasons = [...(existing.issueReasons || []), reason];
    }
  });
  return sortFlowRecords(Array.from(grouped.values()));
}

function itemFlowRecords(item: MaterialListItem, flowRecords: MaterialFlowRecord[]): MaterialFlowDisplayRecord[] {
  if (item.kind === "identity") return sortFlowRecords(flowRecords.filter((record) => record.fieldCode === "identity"));
  if (item.kind === "education") return sortFlowRecords(flowRecords.filter((record) => record.fieldCode === "education"));
  if (item.kind === "candidatePhoto") return sortFlowRecords(flowRecords.filter((record) => record.fieldCode === "candidate_photo"));
  const fieldIds = new Set((item.fields || []).map((field) => field.fieldId));
  const fieldCodes = new Set((item.fields || []).map((field) => field.fieldCode).filter(Boolean));
  const matched = flowRecords.filter((record) => (record.fieldId ? fieldIds.has(record.fieldId) : false) || (record.fieldCode ? fieldCodes.has(record.fieldCode) : false));
  return compactFlowRecords(matched, item.title);
}

function basicDraftFromProfile(profile: StudentBasicProfile | null): BasicProfileDraft {
  if (!profile) return {};
  return {
    nation: profile.nation || "",
    householdRegion: profile.householdRegion || null,
    idCardAddress: profile.idCardAddress || "",
    idCardValidPeriod: profile.idCardValidPeriod || "",
    idCardFrontFile: profile.idCardFrontFile || null,
    idCardBackFile: profile.idCardBackFile || null,
    idCardOcrStatus: profile.idCardOcrStatus || null,
    schoolName: profile.schoolName || "",
    graduationDate: profile.graduationDate || "",
    educationCertificateFile: profile.educationCertificateFile || null,
    educationCertificateOcrStatus: profile.educationCertificateOcrStatus || null,
    candidatePhotoFile: profile.candidatePhotoFile || null,
  };
}

function identitySavePayload(draft: BasicProfileDraft): BasicProfileDraft {
  return {
    nation: draft.nation,
    householdRegion: draft.householdRegion,
    idCardAddress: draft.idCardAddress,
    idCardValidPeriod: draft.idCardValidPeriod,
    idCardFrontFile: draft.idCardFrontFile,
    idCardBackFile: draft.idCardBackFile,
    idCardOcrStatus: draft.idCardOcrStatus,
  };
}

function educationSavePayload(draft: BasicProfileDraft): BasicProfileDraft {
  return {
    schoolName: draft.schoolName,
    graduationDate: draft.graduationDate,
    educationCertificateFile: draft.educationCertificateFile,
    educationCertificateOcrStatus: draft.educationCertificateOcrStatus,
  };
}

function candidatePhotoSavePayload(draft: BasicProfileDraft): BasicProfileDraft {
  return {
    candidatePhotoFile: draft.candidatePhotoFile,
  };
}

/** Render the redesigned student material collection page. */
function MaterialCollectionPage() {
  const router = useRouter();
  const [context, setContext] = useState<MaterialContext | null>(null);
  const [profile, setProfile] = useState<StudentBasicProfile | null>(null);
  const [selectedOrderId, setSelectedOrderId] = useState<number | undefined>(undefined);
  const [values, setValues] = useState<MaterialValues>({});
  const [identityDraft, setIdentityDraft] = useState<IdentityProfileDraft>({});
  const [educationDraft, setEducationDraft] = useState<EducationProfileDraft>({});
  const [candidatePhotoDraft, setCandidatePhotoDraft] = useState<CandidatePhotoProfileDraft>({});
  const [activeKey, setActiveKey] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [toast, setToast] = useState("");
  const [wechatModalOpen, setWechatModalOpen] = useState(false);
  const [identityValidationTrigger, setIdentityValidationTrigger] = useState(0);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 2600);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    const queryOrderId = router.params.orderId ? Number(router.params.orderId) : NaN;
    const storageOrderId = Number(getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY) || "");
    const nextSelectedOrderId = Number.isFinite(queryOrderId) && queryOrderId > 0 ? queryOrderId : Number.isFinite(storageOrderId) && storageOrderId > 0 ? storageOrderId : undefined;
    setSelectedOrderId(nextSelectedOrderId);
    Promise.all([fetchBasicProfile(), fetchMaterialContext(nextSelectedOrderId)])
      .then(([basicProfile, materialContext]) => {
        const fields = materialContext.template?.fields || [];
        const submissionMap = buildSubmissionMap(materialContext.items || []);
        setProfile(basicProfile);
        setContext(materialContext);
        setValues(fields.reduce<MaterialValues>((result, field) => {
          result[String(field.fieldId)] = normalizeInitialValue(field, submissionForField(field, submissionMap));
          return result;
        }, {}));
        const qrCodeUrl = materialContext.order?.headTeacher?.wechatQrCodeUrl;
        const orderId = materialContext.order?.id;
        const storageKey = orderId ? `student-portal-head-teacher-wechat:${orderId}` : "";
        if (qrCodeUrl && storageKey && getStorageText(storageKey) !== "shown") {
          setWechatModalOpen(true);
          setStorageText(storageKey, "shown");
        }
      })
      .catch((error) => setToast(error instanceof Error ? error.message : "资料加载失败"))
      .finally(() => setLoading(false));
  }, []);

  const fields = context?.template?.fields || [];
  const sortedFields = useMemo(() => [...fields].sort((left, right) => (left.sort || 0) - (right.sort || 0) || left.fieldId - right.fieldId), [fields]);
  const submissionMap = useMemo(
    () => buildSubmissionMap(context?.items || []),
    [context?.items],
  );
  const identityDone = identityComplete(profile);
  const educationDone = educationComplete(profile);
  const candidatePhotoDone = candidatePhotoComplete(profile);
  const materialItems = useMemo<MaterialListItem[]>(() => {
    const items: MaterialListItem[] = profile ? [
      {
        key: "identity",
        title: "身份证件认证",
        desc: identityCardDesc(profile, identityDone),
        groupName: "基础资料",
        required: true,
        value: identityDone,
        kind: "identity",
      },
      {
        key: "education",
        title: "学历证明",
        desc: educationDone ? "学历证明、所在学校和毕业时间已补充" : "请补充学历证明、所在学校和毕业时间",
        groupName: "基础资料",
        required: true,
        value: educationDone,
        kind: "education",
      },
      {
        key: "candidatePhoto",
        title: "二寸白底证件照",
        desc: candidatePhotoDone ? "二寸白底证件照已上传" : "请上传二寸白底证件照",
        groupName: "基础资料",
        required: true,
        value: candidatePhotoDone,
        kind: "candidatePhoto",
      },
    ] : [];
    const fillableFields = sortedFields.filter((field) => field.allowStudentFill !== false);
    if (fillableFields.length) {
      items.push({
        key: "registrationForm",
        title: "报名登记表",
        desc: registrationFormDesc(fillableFields, values),
        groupName: "报名资料",
        required: templateRequiredFields(fillableFields).length > 0,
        value: templateComplete(fillableFields, values),
        fields: fillableFields,
        kind: "registrationForm",
      });
    }
    return items;
  }, [candidatePhotoDone, educationDone, identityDone, profile, sortedFields, values]);
  const groupedItems = useMemo(() => {
    const grouped = new Map<string, MaterialListItem[]>();
    materialItems.forEach((item) => grouped.set(item.groupName, [...(grouped.get(item.groupName) || []), item]));
    return Array.from(grouped.entries()).map(([groupName, items]) => ({ groupName, items }));
  }, [materialItems]);
  const requiredItems = materialItems.filter((item) => item.required);
  const requiredTotal = requiredItems.length;
  const requiredFilled = requiredItems.filter((item) => item.kind === "identity"
    ? identityDone
    : item.kind === "education"
      ? educationDone
      : item.kind === "candidatePhoto"
        ? candidatePhotoDone
        : Boolean(item.fields && templateComplete(item.fields, values))).length;
  const percent = requiredTotal ? Math.round((requiredFilled / requiredTotal) * 100) : 0;
  const activeItem = materialItems.find((item) => item.key === activeKey) || null;
  const activeReviewState = activeItem ? itemReviewState(activeItem, submissionMap, context?.migratedReview, context?.materialStatus) : "todo";
  const activeStatusMeta = activeItem ? materialStatusMeta(activeReviewState, activeItem.required) : { text: "", className: "pending" };
  const activeFlowRecords = activeItem ? itemFlowRecords(activeItem, context?.flowRecords || []) : [];

  const basicDraft = useMemo<BasicProfileDraft>(() => ({ ...basicDraftFromProfile(profile), ...identityDraft, ...educationDraft, ...candidatePhotoDraft }), [candidatePhotoDraft, educationDraft, identityDraft, profile]);

  const handleIdentityDraftChange = useCallback((draft: IdentityProfileDraft) => {
    setIdentityDraft(draft);
  }, []);

  const handleEducationDraftChange = useCallback((draft: EducationProfileDraft) => {
    setEducationDraft(draft);
  }, []);

  const handleCandidatePhotoDraftChange = useCallback((draft: CandidatePhotoProfileDraft) => {
    setCandidatePhotoDraft(draft);
  }, []);

  function updateValue(field: MaterialField, value: MaterialValue) {
    setValues((previous) => ({ ...previous, [String(field.fieldId)]: value }));
  }

  function buildAllItems() {
    return sortedFields
      .filter((field) => field.allowStudentFill !== false)
      .map((field) => normalizeSubmissionValue(field, values[String(field.fieldId)]));
  }

  async function saveActiveItem() {
    if (!activeItem || !context) return;
    const activeOrderId = context.order?.id || selectedOrderId;
    if (uploading) {
      setToast("文件正在上传，请稍候");
      return;
    }
    if (activeItem.kind === "identity") {
      const identityErrors = validateIdentityProfileDraft(basicDraft);
      if (identityErrors.length) {
        setIdentityValidationTrigger((value) => value + 1);
        setToast(identityErrors[0]);
        return;
      }
    }
    if (activeItem.kind === "education") {
      if (!educationDraft.educationCertificateFile?.key) {
        setToast("请上传学历证明附件");
        return;
      }
      if (!educationDraft.schoolName?.trim()) {
        setToast("请填写所在学校");
        return;
      }
      if (!educationDraft.graduationDate?.trim()) {
        setToast("请选择毕业时间");
        return;
      }
    }
    if (activeItem.kind === "candidatePhoto" && !basicDraft.candidatePhotoFile?.key) {
      setToast("请上传二寸白底证件照");
      return;
    }
    if (activeItem.kind === "registrationForm") {
      const missingField = (activeItem.fields || []).find((field) => field.isRequired && !hasMaterialValue(values[String(field.fieldId)]));
      if (missingField) {
        setToast(`请补充${fieldLabel(missingField)}`);
        return;
      }
    }
    if (activeItem.required && activeItem.kind === "registrationForm" && !hasMaterialValue(activeItem.value)) {
      setToast(`请补充${activeItem.title}`);
      return;
    }
    setSaving(true);
    try {
      if (activeItem.kind === "identity" || activeItem.kind === "education" || activeItem.kind === "candidatePhoto") {
        if (!profile) {
          setToast("基础资料还未加载完成");
          return;
        }
        const savedProfile = await saveBasicProfile(
          activeItem.kind === "identity"
            ? identitySavePayload(basicDraft)
            : activeItem.kind === "education"
              ? educationSavePayload(basicDraft)
              : candidatePhotoSavePayload(basicDraft),
          activeOrderId,
        );
        setProfile(savedProfile);
      } else {
        await saveMaterialContext(buildAllItems(), activeOrderId);
      }
      const refreshedContext = await fetchMaterialContext(activeOrderId);
      setContext(refreshedContext);
      setToast("资料已保存");
      setActiveKey("");
    } catch (error) {
      setToast(error instanceof Error ? error.message : "资料保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppPage className="material-collection-page" showBack={false} title="资料收集">
      <Toast message={toast} />
      <HeadTeacherWechatModal open={wechatModalOpen} teacher={context?.order?.headTeacher} onClose={() => setWechatModalOpen(false)} />
      <View className="material-collection-hero">
        <StudentPageHeader title="资料收集" backFallbackUrl={ROUTES.studentService} />
        <View className="material-collection-head">
          <Text className="material-collection-student">
            <StudentIcon name="user" className="material-collection-student-icon" />
            {context?.student?.studentName || profile?.studentName || "学员"} · {context?.order?.certificateName || context?.order?.productName || "报名资料"}
          </Text>
          <View className="material-progress-card">
            <View className="material-progress-row">
              <Text className="material-progress-label">资料完成进度</Text>
              <Text className="material-progress-count">已完成 <Text className="material-progress-strong">{requiredFilled}</Text>/共 {requiredTotal}</Text>
            </View>
            <View className="material-progress-track"><View className="material-progress-fill" style={{ width: `${percent}%` }} /></View>
            <Text className="material-progress-hint">{completionText(requiredFilled, requiredTotal)}</Text>
          </View>
        </View>
      </View>
      <View className="material-collection-shell">
        {loading ? (
          <View className="material-collection-state">
            <Text className="step-title">正在加载报名资料</Text>
            <Text className="state-desc">正在读取后台配置的资料表单</Text>
          </View>
        ) : context ? (
          <>
            {groupedItems.map((group) => (
              <View className="material-doc-group" key={group.groupName}>
                <View className="material-doc-group-head">
                  <Text className="material-doc-group-title">{group.groupName}</Text>
                  <Text className="material-doc-group-tag">{group.items.length} 项</Text>
                </View>
                {group.items.map((item) => {
                  const state = itemReviewState(item, submissionMap, context?.migratedReview, context?.materialStatus);
                  const statusMeta = materialStatusMeta(state, item.required);
                  const description = itemDescription(item, state, submissionMap, context?.migratedReview);
                  return (
                    <View className="material-doc-item" key={item.key} onClick={() => setActiveKey(item.key)}>
                      <View className={`material-doc-thumb ${statusMeta.className}`}>
                        <StudentIcon name={fieldIconName(item)} className="material-doc-icon" />
                      </View>
                      <View className="material-doc-body">
                        <View className="material-doc-name-row">
                          <View className="material-doc-title-main">
                            <Text className="material-doc-name">{item.title}</Text>
                            {item.required ? <Text className="material-doc-required">*</Text> : <Text className="material-doc-optional">选填</Text>}
                          </View>
                          <Text className={`material-doc-status ${statusMeta.className}`}>{statusMeta.text}</Text>
                        </View>
                        <Text className={`material-doc-desc ${state === "rejected" ? "rejected" : ""}`}>{description}</Text>
                      </View>
                      <View className="material-doc-side">
                        <Text className="material-doc-arrow">›</Text>
                      </View>
                    </View>
                  );
                })}
              </View>
            ))}
            <View className="material-collection-tip">资料仅本人可见，敏感信息已脱敏展示。提交后由教务复核，审核结果以后台处理为准。</View>
          </>
        ) : (
          <View className="material-collection-state">
            <Text className="step-title">暂未找到资料表单</Text>
            <Text className="state-desc">当前学员暂未匹配到可填写的报名资料。</Text>
          </View>
        )}
      </View>
      <StudentTabBar active="service" />
      {activeItem ? (
        <View className="material-detail-layer">
          <View className="material-detail-panel">
            <View className="material-detail-nav">
              <StudentPageHeader title={activeItem.title} onBack={() => setActiveKey("")} />
            </View>
            <View className="material-detail-body">
              <View className="material-detail-result">
                <Text className={`material-detail-result-text ${activeStatusMeta.className}`}>
                  {activeReviewState === "rejected"
                    ? "已驳回 · 请按问题说明补充后重新保存"
                    : activeReviewState === "approved"
                      ? "已通过 · 可继续修改资料"
                      : activeReviewState === "pendingReview"
                        ? "待审核 · 资料已保存，等待教务复核"
                        : activeItem.kind === "identity"
                          ? identityDone ? "待审核 · 可继续修改身份证件信息" : "待补充 · 请完善身份证件信息"
                          : activeItem.kind === "education"
                            ? educationDone ? "待审核 · 可继续修改学历证明" : "待补充 · 请完善学历证明"
                            : activeItem.kind === "candidatePhoto"
                              ? candidatePhotoDone ? "待审核 · 可继续修改证件照" : "待补充 · 请完善证件照"
                              : "待提交 · 请按要求填写或上传"}
                </Text>
              </View>
              <View className="material-detail-section">
                <Text className="material-detail-section-title">提交要求</Text>
                <View className="material-require-list">
                  <Text className="material-require-item">内容真实准确，图片或附件需清晰完整。</Text>
                  <Text className="material-require-item">带星号项目为必填，提交后由教务人工复核。</Text>
                  {activeItem.kind === "registrationForm" ? <Text className="material-require-item">请按后台配置的报名登记表逐项填写。</Text> : null}
                </View>
              </View>
              <View className="material-detail-section">
                <Text className="material-detail-section-title">{activeItem.kind === "identity" ? "身份证件信息" : activeItem.kind === "education" ? "学历证明" : activeItem.kind === "candidatePhoto" ? "二寸白底证件照" : "报名登记表"}</Text>
                {activeItem.kind === "identity" && profile ? (
                  <IdentityProfileSection profile={profile} onChange={setProfile} onDraftChange={handleIdentityDraftChange} onToast={setToast} validationTrigger={identityValidationTrigger} />
                ) : activeItem.kind === "education" && profile ? (
                  <EducationProfileSection profile={profile} onChange={setProfile} onDraftChange={handleEducationDraftChange} onToast={setToast} />
                ) : activeItem.kind === "candidatePhoto" && profile ? (
                  <CandidatePhotoProfileSection profile={profile} onChange={setProfile} onDraftChange={handleCandidatePhotoDraftChange} onToast={setToast} />
                ) : activeItem.fields ? (
                  <>
                    {activeItem.fields.map((field) => {
                      const submission = submissionForField(field, submissionMap);
                      const issueReason = submission?.reviewStatus === "REJECTED" ? submission.issueReason : "";
                      return (
                        <View className={`material-detail-field-card ${issueReason ? "invalid" : ""}`} key={field.fieldId}>
                          <View className="material-field-head">
                            <Text className="material-field-label">{fieldLabel(field)}</Text>
                            <View className="field-badges">
                              {issueReason ? <Text className="field-badge danger">需修改</Text> : null}
                              {field.isRequired ? <Text className="field-badge required">必填</Text> : <Text className="field-badge muted">选填</Text>}
                            </View>
                          </View>
                          {field.customHelpText ? <Text className="material-field-help">{field.customHelpText}</Text> : null}
                          <MaterialFieldRenderer
                            field={field}
                            value={values[String(field.fieldId)]}
                            onChange={(value) => updateValue(field, value)}
                            onBusyChange={setUploading}
                          />
                          {issueReason ? <Text className="material-field-error">{issueReason}</Text> : null}
                        </View>
                      );
                    })}
                  </>
                ) : null}
              </View>
              <View className="material-detail-section">
                <Text className="material-detail-section-title">处理记录</Text>
                <View className={`material-history-current-card ${currentHistoryTone(activeReviewState)}`}>
                  <View className="material-history-current-head">
                    <Text className={`material-history-current-tag ${currentHistoryTone(activeReviewState)}`}>当前</Text>
                    <Text className={`material-history-current-status ${currentHistoryTone(activeReviewState)}`}>
                      {currentHistoryTitle(activeItem, activeReviewState)}
                    </Text>
                  </View>
                  <Text className="material-history-current-desc">
                    {currentHistoryDesc(activeItem, activeReviewState, submissionMap, context?.migratedReview)}
                  </Text>
                </View>
                {activeFlowRecords.length ? (
                  <View className="material-history-list">
                    {activeFlowRecords.map((record, index) => {
                      const tone = flowRecordTone(record);
                      return (
                        <View className="material-history-item" key={record.id}>
                          <View className="material-history-mark">
                            <Text className={`material-history-dot ${tone}`} />
                            {index < activeFlowRecords.length - 1 ? <Text className="material-history-line" /> : null}
                          </View>
                          <View className="material-history-body">
                            <View className="material-history-title-row">
                              <Text className="material-history-status">{flowRecordTitle(record)}</Text>
                              <Text className={`material-history-ver ${tone}`}>{flowRecordBadge(record)}</Text>
                            </View>
                            <Text className="material-history-time">{formatFlowTime(record.createdAt)}</Text>
                            <Text className="material-history-desc">{flowRecordDesc(record)}</Text>
                          </View>
                        </View>
                      );
                    })}
                  </View>
                ) : (
                  <View className="material-history-empty">
                    <Text className="material-history-status">{activeItem.kind === "identity" ? (identityDone ? "已补充" : "待补充") : activeItem.kind === "education" ? (educationDone ? "已补充" : "待补充") : activeItem.kind === "candidatePhoto" ? (candidatePhotoDone ? "已补充" : "待补充") : activeItem.fields && templateComplete(activeItem.fields, values) ? "已填写" : "待提交"}</Text>
                    <Text className="material-history-desc">{activeReviewState === "rejected" ? "资料审核未通过，请根据问题说明修改后重新保存。" : "保存后由教务在后台复核，审核通过后状态会更新。"}</Text>
                  </View>
                )}
              </View>
            </View>
            <View className="material-detail-footer">
              <Button className={`primary-button material-detail-save-button ${activeItem.kind === "identity" ? "identity" : ""}`} disabled={saving || uploading} onClick={() => void saveActiveItem()}>
                {uploading ? "文件上传中" : saving ? "保存中" : "保存本项资料"}
              </Button>
            </View>
          </View>
        </View>
      ) : null}
    </AppPage>
  );
}

export default MaterialCollectionPage;
