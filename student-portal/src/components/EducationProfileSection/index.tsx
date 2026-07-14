import { useEffect, useRef, useState } from "react";
import { Input, Picker, Text, View } from "@tarojs/components";
import { validateEducationCertificateOcr, type StudentBasicProfile } from "@/api/profile";
import ProfileImageField from "@/components/ProfileImageField";
import { formatDate } from "@/utils/date";
import type { FileAsset } from "@/types/material";

export type EducationProfileDraft = {
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: FileAsset | null;
};

type EducationProfileSectionProps = {
  profile: StudentBasicProfile;
  onChange: (profile: StudentBasicProfile) => void;
  onDraftChange: (draft: EducationProfileDraft) => void;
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

function educationOcrStatusText(status?: string | null) {
  if (status === "SUCCESS") return "学历已识别";
  if (status === "FAILED") return "学历识别失败";
  if (status === "NOT_CONFIGURED") return "OCR未配置";
  return "学历未识别";
}

function fileKey(file?: FileAsset | null) {
  return file?.key || "";
}

function dateValue(value?: string | null) {
  if (!value) return null;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/** Render education certificate fields for student profile. */
function EducationProfileSection({ profile, onChange, onDraftChange, onToast }: EducationProfileSectionProps) {
  const [schoolName, setSchoolName] = useState(profile.schoolName || "");
  const [graduationDate, setGraduationDate] = useState(profile.graduationDate || "");
  const [educationCertificateFile, setEducationCertificateFile] = useState<FileAsset | null>(profile.educationCertificateFile || null);
  const [pendingEducationCertificateFile, setPendingEducationCertificateFile] = useState<FileAsset | null>(null);
  const [educationCertificateError, setEducationCertificateError] = useState("");
  const [recognizingEducation, setRecognizingEducation] = useState(false);
  const [educationOcrTrigger, setEducationOcrTrigger] = useState(0);
  const lastEducationOcrFileRef = useRef(fileKey(profile.educationCertificateFile));

  useEffect(() => {
    setSchoolName(profile.schoolName || "");
    setGraduationDate(profile.graduationDate || "");
    setEducationCertificateFile(profile.educationCertificateFile || null);
    setPendingEducationCertificateFile(null);
    setEducationCertificateError("");
    lastEducationOcrFileRef.current = fileKey(profile.educationCertificateFile);
  }, [profile]);

  useEffect(() => {
    onDraftChange({
      schoolName,
      graduationDate,
      educationCertificateFile: persistableFileAsset(educationCertificateFile),
    });
  }, [educationCertificateFile, graduationDate, onDraftChange, schoolName]);

  useEffect(() => {
    if (!pendingEducationCertificateFile) return;
    if (!educationOcrTrigger || recognizingEducation) return;
    const currentFileKey = fileKey(pendingEducationCertificateFile);
    if (!currentFileKey || currentFileKey === lastEducationOcrFileRef.current) return;
    lastEducationOcrFileRef.current = currentFileKey;
    setEducationCertificateError("");
    setRecognizingEducation(true);
    validateEducationCertificateOcr({ file: persistableFileAsset(pendingEducationCertificateFile) })
      .then((result) => {
        if (result.status !== "SUCCESS") {
          setEducationCertificateError(result.message || "学历证明识别失败，请重新上传清晰图片");
          return;
        }
        setEducationCertificateFile(pendingEducationCertificateFile);
        setPendingEducationCertificateFile(null);
        setEducationCertificateError("");
        onChange({
          ...profile,
          ...result.profilePatch,
          educationCertificateFile: pendingEducationCertificateFile,
          educationCertificateOcrStatus: "SUCCESS",
        });
        onToast(result.message || "学历证明信息已自动识别");
      })
      .catch((error) => {
        lastEducationOcrFileRef.current = "";
        setEducationCertificateError(error instanceof Error ? error.message : "学历证明识别失败");
      })
      .finally(() => {
        setPendingEducationCertificateFile(null);
        setRecognizingEducation(false);
      });
  }, [educationOcrTrigger, onChange, onToast, pendingEducationCertificateFile, profile, recognizingEducation]);

  return (
    <View className="profile-section-card">
      <View className="profile-card-head">
        <View>
          <Text className="step-title">学历证明</Text>
          <Text className="profile-card-desc">学历证明附件、所在学校和毕业时间</Text>
        </View>
        <Text className="profile-status">{recognizingEducation ? "识别中" : educationOcrStatusText(profile.educationCertificateOcrStatus)}</Text>
      </View>
      <View className="material-field-card profile-upload-card">
        <View className="material-field-head">
          <Text className="material-field-label">学历证明附件</Text>
          <Text className="field-badge required">必填</Text>
        </View>
        <ProfileImageField
          file={educationCertificateFile}
          label="上传学历证明"
          fieldCode="education_certificate"
          compact
          markerIcon="icon-xueli"
          markerText="学历证明"
          invalid={Boolean(educationCertificateError)}
          validating={recognizingEducation}
          deferPreviewUntilValidated
          onChange={(file) => {
            if (!file) {
              setEducationCertificateFile(null);
              setPendingEducationCertificateFile(null);
              setEducationCertificateError("请上传学历证明附件");
              return;
            }
            setPendingEducationCertificateFile(file);
            setEducationCertificateError("");
            setEducationOcrTrigger((value) => value + 1);
          }}
        />
        {educationCertificateError ? <Text className="identity-photo-error">{educationCertificateError}</Text> : null}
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

export default EducationProfileSection;
