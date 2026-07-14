import { useEffect, useRef, useState } from "react";
import { Input, Text, View } from "@tarojs/components";
import { validateIdCardOcr, type StudentBasicProfile } from "@/api/profile";
import ProfileImageField from "@/components/ProfileImageField";
import type { FileAsset } from "@/types/material";

export type IdentityProfileDraft = {
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardValidPeriod?: string;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
};

type IdentityProfileSectionProps = {
  profile: StudentBasicProfile;
  onChange: (profile: StudentBasicProfile) => void;
  onDraftChange: (draft: IdentityProfileDraft) => void;
  onToast: (message: string) => void;
  validationTrigger?: number;
};

function persistableFileAsset(file?: FileAsset | null): FileAsset | null {
  if (!file) return null;
  const nextFile = { ...file };
  if (nextFile.visibility === "PRIVATE" || nextFile.url?.startsWith("blob:")) {
    delete nextFile.url;
  }
  return nextFile;
}

function regionText(value?: Record<string, unknown> | null) {
  if (!value) return "";
  const parts = [value.province, value.city, value.district].filter(Boolean).map(String);
  return parts.join(" / ");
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

function ocrStatusText(status?: string | null) {
  if (status === "SUCCESS") return "已识别";
  if (status === "FAILED") return "识别失败";
  if (status === "NOT_CONFIGURED") return "OCR未配置";
  return "未识别";
}

function fileKey(file?: FileAsset | null) {
  return file?.key || "";
}

function idCardValidPeriodText(raw?: Record<string, unknown> | null) {
  const validFrom = typeof raw?.validFrom === "string" ? raw.validFrom : "";
  const validTo = typeof raw?.validTo === "string" ? raw.validTo : "";
  if (validFrom && validTo) return `${validFrom} 至 ${validTo}`;
  return validTo || validFrom;
}

export function validateIdentityProfileDraft(draft: IdentityProfileDraft) {
  const errors: string[] = [];
  if (!draft.idCardFrontFile?.key) errors.push("请上传身份证正面照片");
  if (!draft.idCardBackFile?.key) errors.push("请上传身份证反面照片");
  if (!draft.nation?.trim()) errors.push("请填写民族");
  if (!draft.idCardAddress?.trim()) errors.push("请填写身份证地址");
  return errors;
}

/** Render personal identity document fields for student profile. */
function IdentityProfileSection({ profile, onChange, onDraftChange, onToast, validationTrigger = 0 }: IdentityProfileSectionProps) {
  const [nation, setNation] = useState(profile.nation || "");
  const [householdRegion, setHouseholdRegion] = useState(regionText(profile.householdRegion));
  const [idCardAddress, setIdCardAddress] = useState(profile.idCardAddress || "");
  const [idCardValidPeriod, setIdCardValidPeriod] = useState(profile.idCardValidPeriod || idCardValidPeriodText(profile.idCardOcrRaw));
  const [frontFile, setFrontFile] = useState<FileAsset | null>(profile.idCardFrontFile || null);
  const [backFile, setBackFile] = useState<FileAsset | null>(profile.idCardBackFile || null);
  const [pendingFrontFile, setPendingFrontFile] = useState<FileAsset | null>(null);
  const [pendingBackFile, setPendingBackFile] = useState<FileAsset | null>(null);
  const [frontError, setFrontError] = useState("");
  const [backError, setBackError] = useState("");
  const [recognizing, setRecognizing] = useState(false);
  const [ocrError, setOcrError] = useState("");
  const [ocrTrigger, setOcrTrigger] = useState(0);
  const [ocrSource, setOcrSource] = useState<"front" | "back">("front");
  const lastOcrSignatureRef = useRef(`${fileKey(profile.idCardFrontFile)}|${fileKey(profile.idCardBackFile)}`);

  useEffect(() => {
    setNation(profile.nation || "");
    setHouseholdRegion(regionText(profile.householdRegion));
    setIdCardAddress(profile.idCardAddress || "");
    setIdCardValidPeriod(profile.idCardValidPeriod || idCardValidPeriodText(profile.idCardOcrRaw));
    setFrontFile(profile.idCardFrontFile || null);
    setBackFile(profile.idCardBackFile || null);
    setPendingFrontFile(null);
    setPendingBackFile(null);
    lastOcrSignatureRef.current = `${fileKey(profile.idCardFrontFile)}|${fileKey(profile.idCardBackFile)}`;
    setOcrError("");
    setFrontError("");
    setBackError("");
  }, [profile]);

  useEffect(() => {
    onDraftChange({
      nation,
      householdRegion: householdRegion ? regionPayload(householdRegion) : null,
      idCardAddress,
      idCardValidPeriod,
      idCardFrontFile: persistableFileAsset(frontFile),
      idCardBackFile: persistableFileAsset(backFile),
    });
  }, [backFile, frontFile, householdRegion, idCardAddress, idCardValidPeriod, nation, onDraftChange]);

  useEffect(() => {
    if (!pendingFrontFile && !pendingBackFile) return;
    const nextFrontFile = pendingFrontFile || frontFile;
    const nextBackFile = pendingBackFile || backFile;
    if (!ocrTrigger || (!nextFrontFile && !nextBackFile) || recognizing) return;
    const currentSignature = `${fileKey(nextFrontFile)}|${fileKey(nextBackFile)}`;
    if (currentSignature === lastOcrSignatureRef.current) return;
    lastOcrSignatureRef.current = currentSignature;
    setOcrError("");
    setRecognizing(true);
    validateIdCardOcr({ frontFile: persistableFileAsset(nextFrontFile), backFile: persistableFileAsset(nextBackFile) })
      .then((result) => {
        if (result.status !== "SUCCESS") {
          const message = result.message || "身份证识别失败，请确认照片与上传面一致";
          setOcrError(message);
          if (ocrSource === "back") setBackError(message);
          else setFrontError(message);
          return;
        }
        if (pendingFrontFile) setFrontFile(pendingFrontFile);
        if (pendingBackFile) setBackFile(pendingBackFile);
        setPendingFrontFile(null);
        setPendingBackFile(null);
        setFrontError("");
        setBackError("");
        if (result.profilePatch) {
          onChange({
            ...profile,
            ...result.profilePatch,
            idCardFrontFile: pendingFrontFile || frontFile,
            idCardBackFile: pendingBackFile || backFile,
            idCardOcrStatus: "SUCCESS",
          });
        }
        onToast(result.message || "身份证信息已自动识别");
      })
      .catch((error) => {
        const message = error instanceof Error ? error.message : "身份证识别失败";
        setOcrError(message);
        if (ocrSource === "back") setBackError(message);
        else setFrontError(message);
      })
      .finally(() => {
        setPendingFrontFile(null);
        setPendingBackFile(null);
        setRecognizing(false);
      });
  }, [backFile, frontFile, ocrSource, ocrTrigger, onChange, onToast, pendingBackFile, pendingFrontFile, profile, recognizing]);

  useEffect(() => {
    if (!validationTrigger) return;
    setFrontError(frontFile?.key ? "" : "请上传身份证正面照片");
    setBackError(backFile?.key ? "" : "请上传身份证反面照片");
  }, [backFile, frontFile, validationTrigger]);

  return (
    <View className="profile-section-card">
      <View className="profile-card-head">
        <View>
          <Text className="step-title">个人身份证件</Text>
          <Text className="profile-card-desc">身份证正反面、民族、户籍和证件地址</Text>
        </View>
        <Text className="profile-status">{recognizing ? "识别中" : ocrStatusText(profile.idCardOcrStatus)}</Text>
      </View>
      <View className="material-field-card identity-upload-card">
        <View className="material-field-head">
          <Text className="material-field-label">身份证照片</Text>
          <Text className="field-badge required">必填</Text>
        </View>
        <View className="identity-upload-row">
          <View className="identity-upload-col">
            <Text className="identity-upload-label">正面</Text>
            <ProfileImageField
              file={frontFile}
              label="上传正面"
              fieldCode="id_card_front"
              compact
              markerIcon="icon-shenfenzheng"
              markerText="人像面"
              invalid={Boolean(frontError)}
              validating={recognizing && ocrSource === "front"}
              deferPreviewUntilValidated
              onChange={(file) => {
                if (!file) {
                  setFrontFile(null);
                  setPendingFrontFile(null);
                  setFrontError("请上传身份证正面照片");
                  return;
                }
                setPendingFrontFile(file);
                setFrontError("");
                setOcrError("");
                setOcrSource("front");
                setOcrTrigger((value) => value + 1);
              }}
            />
            {frontError ? <Text className="identity-photo-error">{frontError}</Text> : null}
          </View>
          <View className="identity-upload-col">
            <Text className="identity-upload-label">反面</Text>
            <ProfileImageField
              file={backFile}
              label="上传反面"
              fieldCode="id_card_back"
              compact
              markerIcon="icon-shenfenzhengbeimian"
              markerText="国徽面"
              invalid={Boolean(backError)}
              validating={recognizing && ocrSource === "back"}
              deferPreviewUntilValidated
              onChange={(file) => {
                if (!file) {
                  setBackFile(null);
                  setPendingBackFile(null);
                  setBackError("请上传身份证反面照片");
                  return;
                }
                setPendingBackFile(file);
                setBackError("");
                setOcrError("");
                setOcrSource("back");
                setOcrTrigger((value) => value + 1);
              }}
            />
            {backError ? <Text className="identity-photo-error">{backError}</Text> : null}
          </View>
        </View>
        {ocrError ? <Text className="identity-ocr-error">{ocrError}</Text> : null}
      </View>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">民族</Text></View>
        <Input className="mobile-input" value={nation} placeholder="上传身份证后可自动识别" onInput={(event) => setNation(String(event.detail.value || ""))} />
      </View>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">户口所在地</Text></View>
        <Input className="mobile-input" value={householdRegion} placeholder="请输入省 / 市 / 区" onInput={(event) => setHouseholdRegion(String(event.detail.value || ""))} />
      </View>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">身份证地址</Text></View>
        <Input className="mobile-input" value={idCardAddress} placeholder="上传身份证后可自动识别" onInput={(event) => setIdCardAddress(String(event.detail.value || ""))} />
      </View>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">身份证件有效期</Text></View>
        <Input className="mobile-input" value={idCardValidPeriod} placeholder="例如：2024-01-01 至 2044-01-01 或 长期" onInput={(event) => setIdCardValidPeriod(String(event.detail.value || ""))} />
      </View>
    </View>
  );
}

export default IdentityProfileSection;
