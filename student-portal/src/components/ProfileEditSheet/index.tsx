import { useEffect, useMemo, useState } from "react";
import { Button, Input, Picker, Text, View } from "@tarojs/components";
import ProfileAvatarPicker from "@/components/ProfileAvatarPicker";
import { buildRegionPayload, normalizeRegionCodes } from "@/utils/region";

type EditableFieldKey = "avatar" | "studentName" | "gender" | "householdRegion" | "email";

type ProfileEditSheetProps = {
  open: boolean;
  title: string;
  field: EditableFieldKey;
  value: string;
  avatarName?: string;
  currentAvatar?: string | null;
  onClose: () => void;
  onConfirm: (value: string | Record<string, unknown>) => Promise<void> | void;
};

function genderOptions() {
  return [
    { label: "男", value: "1" },
    { label: "女", value: "2" },
  ];
}

/** Render one compact edit dialog for profile fields. */
function ProfileEditSheet({ open, title, field, value, avatarName = "", currentAvatar, onClose, onConfirm }: ProfileEditSheetProps) {
  const [textValue, setTextValue] = useState(value);
  const [regionValue, setRegionValue] = useState<string[]>(normalizeRegionCodes(value));
  const [avatarValue, setAvatarValue] = useState(currentAvatar || "");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setTextValue(value);
    setRegionValue(normalizeRegionCodes(value));
    setAvatarValue(currentAvatar || "");
  }, [currentAvatar, open, value]);

  const regionText = useMemo(() => buildRegionPayload(regionValue).detail, [regionValue]);

  if (!open) return null;

  async function handleConfirm() {
    setBusy(true);
    try {
      let nextValue: string | Record<string, unknown> = textValue.trim();
      if (field === "avatar") nextValue = avatarValue;
      if (field === "gender") nextValue = textValue || "";
      if (field === "householdRegion") nextValue = buildRegionPayload(regionValue);
      await onConfirm(nextValue);
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <View className="profile-edit-mask" onClick={onClose}>
      <View className="profile-edit-sheet" onClick={(event) => event.stopPropagation()}>
        <View className="profile-edit-header">
          <Text className="profile-edit-title">{title}</Text>
          <Text className="profile-edit-close" onClick={onClose}>×</Text>
        </View>
        <View className="profile-edit-body">
          {field === "avatar" ? (
            <ProfileAvatarPicker avatar={avatarValue || undefined} name={avatarName} onChange={(next) => setAvatarValue(next || "")} />
          ) : field === "gender" ? (
            <View className="profile-gender-list">
              {genderOptions().map((item) => (
                <View key={item.value} className={`profile-gender-item ${textValue === item.value ? "active" : ""}`} onClick={() => setTextValue(item.value)}>
                  <Text>{item.label}</Text>
                  <Text className="profile-gender-check">{textValue === item.value ? "✓" : ""}</Text>
                </View>
              ))}
            </View>
          ) : field === "householdRegion" ? (
            <Picker mode="region" value={regionValue} onChange={(event) => setRegionValue(event.detail.value.map(String))}>
              <View className="profile-picker-trigger">
                <Text>{regionText || "请选择地区"}</Text>
                <Text className="profile-picker-arrow">›</Text>
              </View>
            </Picker>
          ) : (
            <Input
              className="profile-edit-input"
              value={textValue}
              placeholder={field === "email" ? "请输入邮箱" : "请输入内容"}
              onInput={(event) => setTextValue(String(event.detail.value || ""))}
            />
          )}
        </View>
        <View className="profile-edit-footer">
          <Button className="profile-edit-button ghost" onClick={onClose}>取消</Button>
          <Button className="profile-edit-button primary" loading={busy} onClick={() => void handleConfirm()}>
            完成
          </Button>
        </View>
      </View>
    </View>
  );
}

export type { EditableFieldKey };
export default ProfileEditSheet;
