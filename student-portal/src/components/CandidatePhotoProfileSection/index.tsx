import { useEffect, useState } from "react";
import { Text, View } from "@tarojs/components";
import type { StudentBasicProfile } from "@/api/profile";
import ProfileImageField from "@/components/ProfileImageField";
import type { FileAsset } from "@/types/material";

export type CandidatePhotoProfileDraft = {
  candidatePhotoFile?: FileAsset | null;
};

type CandidatePhotoProfileSectionProps = {
  profile: StudentBasicProfile;
  onChange: (profile: StudentBasicProfile) => void;
  onDraftChange: (draft: CandidatePhotoProfileDraft) => void;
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

/** Render the required candidate photo profile section. */
function CandidatePhotoProfileSection({ profile, onChange, onDraftChange, onToast }: CandidatePhotoProfileSectionProps) {
  const [candidatePhotoFile, setCandidatePhotoFile] = useState<FileAsset | null>(profile.candidatePhotoFile || null);

  useEffect(() => {
    setCandidatePhotoFile(profile.candidatePhotoFile || null);
  }, [profile]);

  useEffect(() => {
    onDraftChange({ candidatePhotoFile: persistableFileAsset(candidatePhotoFile) });
  }, [candidatePhotoFile, onDraftChange]);

  return (
    <View className="profile-section-card">
      <View className="profile-card-head">
        <View>
          <Text className="step-title">二寸白底证件照</Text>
          <Text className="profile-card-desc">请上传清晰、完整、白底的证件照</Text>
        </View>
        <Text className="field-badge required">必填</Text>
      </View>
      <View className="material-field-card profile-upload-card candidate-photo-upload-card">
        <View className="material-field-head">
          <Text className="material-field-label">证件照</Text>
          <Text className="field-badge required">必填</Text>
        </View>
        <ProfileImageField
          file={candidatePhotoFile}
          label="上传证件照"
          fieldCode="candidate_photo"
          compact
          markerIcon="icon-yonghu"
          markerText="白底证件照"
          onChange={(file) => {
            setCandidatePhotoFile(file);
            onChange({
              ...profile,
              candidatePhotoFile: file,
            });
            if (!file) {
              onToast("请上传二寸白底证件照");
            }
          }}
        />
      </View>
      <Text className="profile-ocr-note">照片需为本人近期正面免冠白底证件照，提交后将用于资料审核。</Text>
    </View>
  );
}

export default CandidatePhotoProfileSection;
