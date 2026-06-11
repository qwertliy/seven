import { useEffect, useRef, useState } from "react";
import { DatePicker, ImageUploader, Input } from "antd-mobile";
import type { ImageUploadItem } from "antd-mobile";
import { ChevronRight } from "lucide-react";
import { runEducationCertificateOcr, runIdCardOcr, type StudentBasicProfile } from "@/api/profile";
import { fetchFileAccessUrl, uploadFileToQiniu } from "@/api/storage";
import { formatDate } from "@/utils/date";
import type { FileAsset } from "@/types/material";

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

function toImageItem(file?: FileAsset | null): ImageUploadItem[] {
  if (!file?.key || !file.url) return [];
  return [{ key: file.key, url: file.url || "", extra: file }];
}

function toFileAsset(item?: ImageUploadItem): FileAsset | null {
  return item?.extra ? (item.extra as FileAsset) : null;
}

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

function formatLocalDate(value: Date) {
  const pad = (item: number) => String(item).padStart(2, "0");
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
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
    if (!ocrTrigger || (!frontFile && !backFile) || recognizing) return;
    const currentPair = filePairKey(frontFile, backFile);
    if (currentPair === lastOcrPairRef.current) return;
    lastOcrPairRef.current = currentPair;
    setRecognizing(true);
    runIdCardOcr({ frontFile: persistableFileAsset(frontFile), backFile: persistableFileAsset(backFile) })
      .then((result) => {
        onChange(result.profile);
        onToast(result.message || "身份证信息已自动识别");
      })
      .catch((error) => {
        lastOcrPairRef.current = "";
        onToast(error instanceof Error ? error.message : "身份证识别失败");
      })
      .finally(() => setRecognizing(false));
  }, [backFile, frontFile, ocrTrigger, onChange, onToast, recognizing]);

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

  async function uploadProfileImage(file: File, fieldCode: "id_card_front" | "id_card_back" | "education_certificate") {
    const uploaded = await uploadFileToQiniu(file, fieldCode);
    const previewUrl = uploaded.url || URL.createObjectURL(file);
    const fileAsset = { ...uploaded, url: previewUrl };
    return {
      key: uploaded.key,
      url: previewUrl,
      extra: fileAsset,
    };
  }

  return (
    <section className="material-card basic-profile-card">
      <div className="profile-card-head">
        <div>
          <h1 className="step-title">基础信息</h1>
          <p>{profile.studentName} · {profile.phone}</p>
        </div>
        <span>{recognizing || recognizingEducation ? "识别中" : ocrStatusText(profile.idCardOcrStatus)}</span>
      </div>
      <div className="basic-readonly-grid">
        <div>
          <span>身份证号</span>
          <strong>{profile.idCardNo || "未维护"}</strong>
        </div>
        <div>
          <span>年龄</span>
          <strong>{profile.age ?? "未维护"}</strong>
        </div>
      </div>
      <div className="material-field-card">
        <div className="material-field-head"><span>身份证正面</span></div>
        <ImageUploader
          value={toImageItem(frontFile)}
          maxCount={1}
          accept="image/*"
          upload={(file) => uploadProfileImage(file, "id_card_front")}
          onChange={(items) => {
            setFrontFile(toFileAsset(items[0]));
            setOcrTrigger((value) => value + 1);
          }}
        />
      </div>
      <div className="material-field-card">
        <div className="material-field-head"><span>身份证反面</span></div>
        <ImageUploader
          value={toImageItem(backFile)}
          maxCount={1}
          accept="image/*"
          upload={(file) => uploadProfileImage(file, "id_card_back")}
          onChange={(items) => {
            setBackFile(toFileAsset(items[0]));
            setOcrTrigger((value) => value + 1);
          }}
        />
      </div>
      <p className="profile-ocr-note">
        上传身份证任一面后会自动识别，正面优先填充民族、户口所在地和身份证地址，识别结果仍可手动修正。
      </p>
      <div className="material-field-card">
        <div className="material-field-head"><span>民族</span></div>
        <Input value={nation} placeholder="上传身份证后可自动识别" clearable onChange={setNation} />
      </div>
      <div className="material-field-card">
        <div className="material-field-head"><span>户口所在地</span></div>
        <Input value={householdRegion} placeholder="请输入省 / 市 / 区" clearable onChange={setHouseholdRegion} />
      </div>
      <div className="material-field-card">
        <div className="material-field-head"><span>身份证地址</span></div>
        <Input value={idCardAddress} placeholder="上传身份证后可自动识别" clearable onChange={setIdCardAddress} />
      </div>
      <div className="material-field-card">
        <div className="material-field-head">
          <span>学历证明附件</span>
          <div><em>{recognizingEducation ? "识别中" : educationOcrStatusText(profile.educationCertificateOcrStatus)}</em></div>
        </div>
        <ImageUploader
          value={toImageItem(educationCertificateFile)}
          maxCount={1}
          accept="image/*"
          upload={(file) => uploadProfileImage(file, "education_certificate")}
          onChange={(items) => {
            setEducationCertificateFile(toFileAsset(items[0]));
            setEducationOcrTrigger((value) => value + 1);
          }}
        />
      </div>
      <p className="profile-ocr-note">
        上传学历证明后会自动识别并填充所在学校和毕业时间，识别结果仍可手动修正。
      </p>
      <div className="material-field-card">
        <div className="material-field-head"><span>所在学校</span></div>
        <Input value={schoolName} placeholder="上传学历证明后可自动识别" clearable onChange={setSchoolName} />
      </div>
      <div className="material-field-card">
        <div className="material-field-head"><span>毕业时间</span></div>
        <DatePicker
          value={dateValue(graduationDate)}
          precision="day"
          title="毕业时间"
          onConfirm={(nextValue) => setGraduationDate(formatLocalDate(nextValue))}
        >
          {(selectedValue, actions) => (
            <button className="material-picker-trigger" type="button" onClick={actions.open}>
              <span className={selectedValue ? "" : "placeholder"}>
                {selectedValue ? formatDate(selectedValue.toISOString()) : "请选择毕业时间"}
              </span>
              <ChevronRight size={16} />
            </button>
          )}
        </DatePicker>
      </div>
    </section>
  );
}

export default BasicProfileForm;
