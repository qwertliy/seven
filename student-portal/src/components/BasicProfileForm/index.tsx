import { useCallback, useEffect, useState } from "react";
import { Text, View } from "@tarojs/components";
import EducationProfileSection, { type EducationProfileDraft } from "@/components/EducationProfileSection";
import IdentityProfileSection, { type IdentityProfileDraft } from "@/components/IdentityProfileSection";
import type { StudentBasicProfile } from "@/api/profile";
import type { FileAsset } from "@/types/material";

export type BasicProfileDraft = {
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardValidPeriod?: string;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
  idCardOcrStatus?: string | null;
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: FileAsset | null;
  educationCertificateOcrStatus?: string | null;
  candidatePhotoFile?: FileAsset | null;
};

type BasicProfileFormProps = {
  profile: StudentBasicProfile;
  onChange: (profile: StudentBasicProfile) => void;
  onDraftChange: (draft: BasicProfileDraft) => void;
  onToast: (message: string) => void;
};

/** Render student-owned basic profile sections. */
function BasicProfileForm({ profile, onChange, onDraftChange, onToast }: BasicProfileFormProps) {
  const [identityDraft, setIdentityDraft] = useState<IdentityProfileDraft>({});
  const [educationDraft, setEducationDraft] = useState<EducationProfileDraft>({});

  useEffect(() => {
    onDraftChange({ ...identityDraft, ...educationDraft });
  }, [educationDraft, identityDraft, onDraftChange]);

  const handleIdentityDraftChange = useCallback((draft: IdentityProfileDraft) => {
    setIdentityDraft(draft);
  }, []);

  const handleEducationDraftChange = useCallback((draft: EducationProfileDraft) => {
    setEducationDraft(draft);
  }, []);

  return (
    <View className="material-card basic-profile-card">
      <View className="profile-card-head">
        <View>
          <Text className="step-title">基础信息</Text>
          <Text className="profile-card-desc">{profile.studentName} · {profile.phone}</Text>
        </View>
      </View>
      <IdentityProfileSection
        profile={profile}
        onChange={onChange}
        onDraftChange={handleIdentityDraftChange}
        onToast={onToast}
      />
      <View className="profile-section-gap" />
      <EducationProfileSection
        profile={profile}
        onChange={onChange}
        onDraftChange={handleEducationDraftChange}
        onToast={onToast}
      />
    </View>
  );
}

export default BasicProfileForm;
