import { useEffect, useRef, useState } from "react";
import Taro from "@tarojs/taro";
import { Button, Image, Input, Picker, Text, View } from "@tarojs/components";
import { runEducationCertificateOcr, runIdCardOcr, type StudentBasicProfile } from "@/api/profile";
import { fetchFileAccessUrl, uploadFileToQiniu, type LocalUploadFile } from "@/api/storage";
import { formatDate } from "@/utils/date";
import type { FileAsset } from "@/types/material";
import { previewImage, showToast } from "@/utils/platform";

export type BasicProfileDraft = {
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: FileAsset | null;
};

type BasicProfileFormProps = {
  profile: StudentBasicProfile;
  onChange: (profile: StudentBasicProfile) => void;
  onDraftChange: (draft: BasicProfileDraft) => void;
  onToast: (message: string) => void;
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

function educationOcrStatusText(status?: string | null) {
  if (status === "SUCCESS") return "学历已识别";
  if (status === "FAILED") return "学历识别失败";
  if (status === "NOT_CONFIGURED") return "OCR未配置";
  return "学历未识别";
}

function filePairKey(frontFile?: FileAsset | null, backFile?: FileAsset | null) {
  return `${frontFile?.key || ""}|${backFile?.key || ""}`;
}

function fileKey(file?: FileAsset | null) {
  return file?.key || "";
}

function withPreviewUrl(file: FileAsset | null, url?: string) {
  if (!file) return null;
  return url ? { ...file, url } : file;
}

function dateValue(value?: string | null) {
  if (!value) return null;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

function uploadFileName(path: string, fallback: string) {
  return path.split("/").pop() || fallback;
}

async function chooseOneImage(fieldCode: "id_card_front" | "id_card_back" | "education_certificate"): Promise<{
  localFile: LocalUploadFile;
  asset: FileAsset;
}> {
  const result = await Taro.chooseImage({
    count: 1,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
  });
  const tempFile = (result.tempFiles?.[0] || {}) as { path?: string; tempFilePath?: string; size?: number; type?: string; originalFileObj?: File };
  const path = tempFile.path || tempFile.tempFilePath || result.tempFilePaths[0];
  const localFile = {
    path,
    name: tempFile.originalFileObj?.name || uploadFileName(path, `${fieldCode}.jpg`),
    size: tempFile.size,
    type: tempFile.type || tempFile.originalFileObj?.type || "image/*",
  };
  const uploaded = await uploadFileToQiniu(localFile, fieldCode);
  return {
    localFile,
    asset: { ...uploaded, url: uploaded.url || localFile.path },
  };
}

type ProfileImageFieldProps = {
  file: FileAsset | null;
  label: string;
  fieldCode: "id_card_front" | "id_card_back" | "education_certificate";
  onChange: (file: FileAsset | null) => void;
};

/** Render one profile image upload tile backed by Qiniu. */
function ProfileImageField({ file, label, fieldCode, onChange }: ProfileImageFieldProps) {
  const [uploading, setUploading] = useState(false);

  async function handleChoose() {
    if (uploading) return;
    setUploading(true);
    try {
      const result = await chooseOneImage(fieldCode);
      onChange(result.asset);
    } catch (error) {
      if (String((error as { errMsg?: string })?.errMsg || "").includes("cancel")) return;
      showToast(error instanceof Error ? error.message : "图片上传失败");
    } finally {
      setUploading(false);
    }
  }

  return (
    <View className="profile-image-field">
      {file?.url ? (
        <View className="profile-image-preview">
          <Image src={file.url} mode="aspectFill" onClick={() => previewImage(file.url || "")} />
          <Button className="image-upload-remove" onClick={() => onChange(null)}>×</Button>
        </View>
      ) : (
        <Button className="image-upload-add single" onClick={() => void handleChoose()}>
          <Text className="upload-plus">+</Text>
          <Text>{uploading ? "上传中" : label}</Text>
        </Button>
      )}
    </View>
  );
}

/** Render student-owned basic identity profile form. */
function BasicProfileForm({ profile, onChange, onDraftChange, onToast }: BasicProfileFormProps) {
  const [nation, setNation] = useState(profile.nation || "");
  const [householdRegion, setHouseholdRegion] = useState(regionText(profile.householdRegion));
  const [idCardAddress, setIdCardAddress] = useState(profile.idCardAddress || "");
  const [frontFile, setFrontFile] = useState<FileAsset | null>(profile.idCardFrontFile || null);
  const [backFile, setBackFile] = useState<FileAsset | null>(profile.idCardBackFile || null);
  const [schoolName, setSchoolName] = useState(profile.schoolName || "");
  const [graduationDate, setGraduationDate] = useState(profile.graduationDate || "");
  const [educationCertificateFile, setEducationCertificateFile] = useState<FileAsset | null>(profile.educationCertificateFile || null);
  const [recognizing, setRecognizing] = useState(false);
  const [recognizingEducation, setRecognizingEducation] = useState(false);
  const [ocrTrigger, setOcrTrigger] = useState(0);
  const [educationOcrTrigger, setEducationOcrTrigger] = useState(0);
  const lastOcrPairRef = useRef(filePairKey(profile.idCardFrontFile, profile.idCardBackFile));
  const lastEducationOcrFileRef = useRef(fileKey(profile.educationCertificateFile));

  useEffect(() => {
    let canceled = false;
    async function resolvePreview(file: FileAsset | null, setter: (file: FileAsset | null) => void, fieldCode: string) {
      if (!file?.key || file.url) return;
      try {
        const result = await fetchFileAccessUrl({ key: file.key, fieldCode, expiresSeconds: 600 });
        if (!canceled) setter(withPreviewUrl(file, result.url));
      } catch {
        if (!canceled) setter(file);
      }
    }
    void resolvePreview(frontFile, setFrontFile, "id_card_front");
    void resolvePreview(backFile, setBackFile, "id_card_back");
    void resolvePreview(educationCertificateFile, setEducationCertificateFile, "education_certificate");
    return () => {
      canceled = true;
    };
  }, [backFile, educationCertificateFile, frontFile]);

  useEffect(() => {
    setNation(profile.nation || "");
    setHouseholdRegion(regionText(profile.householdRegion));
    setIdCardAddress(profile.idCardAddress || "");
    setFrontFile(profile.idCardFrontFile || null);
    setBackFile(profile.idCardBackFile || null);
    setSchoolName(profile.schoolName || "");
    setGraduationDate(profile.graduationDate || "");
    setEducationCertificateFile(profile.educationCertificateFile || null);
    lastOcrPairRef.current = filePairKey(profile.idCardFrontFile, profile.idCardBackFile);
    lastEducationOcrFileRef.current = fileKey(profile.educationCertificateFile);
  }, [profile]);

  useEffect(() => {
    onDraftChange({
      nation,
      householdRegion: householdRegion ? regionPayload(householdRegion) : null,
      idCardAddress,
      idCardFrontFile: persistableFileAsset(frontFile),
      idCardBackFile: persistableFileAsset(backFile),
      schoolName,
      graduationDate,
      educationCertificateFile: persistableFileAsset(educationCertificateFile),
    });
  }, [backFile, educationCertificateFile, frontFile, graduationDate, householdRegion, idCardAddress, nation, onDraftChange, schoolName]);

  useEffect(() => {
    if (!ocrTrigger || !frontFile || recognizing) return;
    const currentFrontKey = fileKey(frontFile);
    if (currentFrontKey === lastOcrPairRef.current) return;
    lastOcrPairRef.current = currentFrontKey;
    setRecognizing(true);
    runIdCardOcr({ frontFile: persistableFileAsset(frontFile) })
      .then((result) => {
        onChange(result.profile);
        onToast(result.message || "身份证信息已自动识别");
      })
      .catch((error) => {
        lastOcrPairRef.current = "";
        onToast(error instanceof Error ? error.message : "身份证识别失败");
      })
      .finally(() => setRecognizing(false));
  }, [frontFile, ocrTrigger, onChange, onToast, recognizing]);

  useEffect(() => {
    if (!educationOcrTrigger || !educationCertificateFile || recognizingEducation) return;
    const currentFileKey = fileKey(educationCertificateFile);
    if (!currentFileKey || currentFileKey === lastEducationOcrFileRef.current) return;
    lastEducationOcrFileRef.current = currentFileKey;
    setRecognizingEducation(true);
    runEducationCertificateOcr({ file: persistableFileAsset(educationCertificateFile) })
      .then((result) => {
        onChange(result.profile);
        onToast(result.message || "学历证明信息已自动识别");
      })
      .catch((error) => {
        lastEducationOcrFileRef.current = "";
        onToast(error instanceof Error ? error.message : "学历证明识别失败");
      })
      .finally(() => setRecognizingEducation(false));
  }, [educationCertificateFile, educationOcrTrigger, onChange, onToast, recognizingEducation]);

  return (
    <View className="material-card basic-profile-card">
      <View className="profile-card-head">
        <View>
          <Text className="step-title">基础信息</Text>
          <Text className="profile-card-desc">{profile.studentName} · {profile.phone}</Text>
        </View>
        <Text className="profile-status">{recognizing || recognizingEducation ? "识别中" : ocrStatusText(profile.idCardOcrStatus)}</Text>
      </View>
      <View className="basic-readonly-grid">
        <View>
          <Text className="basic-readonly-label">身份证号</Text>
          <Text className="basic-readonly-value">{profile.idCardNo || "未维护"}</Text>
        </View>
        <View>
          <Text className="basic-readonly-label">年龄</Text>
          <Text className="basic-readonly-value">{profile.age ?? "未维护"}</Text>
        </View>
      </View>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">身份证正面</Text></View>
        <ProfileImageField
          file={frontFile}
          label="上传正面"
          fieldCode="id_card_front"
          onChange={(file) => {
            setFrontFile(file);
            setOcrTrigger((value) => value + 1);
          }}
        />
      </View>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">身份证反面</Text></View>
        <ProfileImageField
          file={backFile}
          label="上传反面"
          fieldCode="id_card_back"
          onChange={(file) => {
            setBackFile(file);
            setOcrTrigger((value) => value + 1);
          }}
        />
      </View>
      <Text className="profile-ocr-note">
      上传身份证正面后会自动识别，识别结果仍可手动修正。
      </Text>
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
        <View className="material-field-head">
          <Text className="material-field-label">学历证明附件</Text>
          <View><Text className="field-badge">{recognizingEducation ? "识别中" : educationOcrStatusText(profile.educationCertificateOcrStatus)}</Text></View>
        </View>
        <ProfileImageField
          file={educationCertificateFile}
          label="上传学历证明"
          fieldCode="education_certificate"
          onChange={(file) => {
            setEducationCertificateFile(file);
            setEducationOcrTrigger((value) => value + 1);
          }}
        />
      </View>
      <Text className="profile-ocr-note">
        上传学历证明后会自动识别并填充所在学校和毕业时间，识别结果仍可手动修正。
      </Text>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">所在学校</Text></View>
        <Input className="mobile-input" value={schoolName} placeholder="上传学历证明后可自动识别" onInput={(event) => setSchoolName(String(event.detail.value || ""))} />
      </View>
      <View className="material-field-card">
        <View className="material-field-head"><Text className="material-field-label">毕业时间</Text></View>
        <Picker
          mode="date"
          value={graduationDate || ""}
          onChange={(event) => setGraduationDate(String(event.detail.value || ""))}
        >
          <View className="material-picker-trigger">
            <Text className={graduationDate ? "" : "placeholder"}>
              {dateValue(graduationDate) ? formatDate(dateValue(graduationDate)!.toISOString()) : "请选择毕业时间"}
            </Text>
            <Text className="picker-arrow">›</Text>
          </View>
        </Picker>
      </View>
    </View>
  );
}

export default BasicProfileForm;
