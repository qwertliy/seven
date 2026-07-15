import { useEffect, useState } from "react";
import { Image, Text, View } from "@tarojs/components";
import { useRouter } from "@tarojs/taro";
import StudentPageHeader from "@/components/StudentPageHeader";
import ProfileInfoRow from "@/components/ProfileInfoRow";
import ProfileEditSheet, { type EditableFieldKey } from "@/components/ProfileEditSheet";
import Toast from "@/components/Toast";
import "./index.css";
import { fetchCurrentStudent, updateCurrentStudent } from "@/api/auth";
import type { FileAsset } from "@/types/material";
import type { StudentUser } from "@/types/auth";
import { maskPhoneNumber } from "@/utils/studentProfile";
import { resolveFileAssetUrl } from "@/utils/fileAsset";

/** Render the student profile summary page. */
function ProfilePage() {
  const router = useRouter();
  const [student, setStudent] = useState<StudentUser | null>(null);
  const [toast, setToast] = useState("");
  const [editingField, setEditingField] = useState<EditableFieldKey | null>(null);
  const [avatarUrl, setAvatarUrl] = useState("");

  useEffect(() => {
    fetchCurrentStudent()
      .then(setStudent)
      .catch((error) => setToast(error instanceof Error ? error.message : "个人资料加载失败"));
  }, [router.path]);

  useEffect(() => {
    let mounted = true;
    resolveFileAssetUrl(student?.avatar ? ({ key: student.avatar, name: student.studentName, visibility: "PRIVATE" } as FileAsset) : null)
      .then((url) => {
        if (mounted) setAvatarUrl(url);
      })
      .catch(() => {
        if (mounted) setAvatarUrl("");
      });
    return () => {
      mounted = false;
    };
  }, [student]);

  async function handleSave(value: string | Record<string, unknown>) {
    if (!student || !editingField) return;
    const payload: Record<string, unknown> = {};
    if (editingField === "avatar") payload.avatar = value as string;
    if (editingField === "studentName") payload.studentName = String(value || "");
    if (editingField === "gender") payload.gender = String(value || "");
    if (editingField === "householdRegion") payload.householdRegion = value;
    if (editingField === "email") payload.email = String(value || "");
    const next = await updateCurrentStudent(payload);
    setStudent(next);
    setToast("已更新");
  }

  return (
    <View className="profile-page">
      <StudentPageHeader title="个人资料" className="profile-header" />
      <Toast message={toast} duration={3000} onClose={() => setToast("")} />
      <View className="profile-hero">
        <View className="profile-hero-avatar">
          {student?.avatar ? (
            <Image className="profile-hero-avatar-image" src={avatarUrl || student.avatar} mode="aspectFill" />
          ) : (
            <Text className="iconfont icon-yonghu profile-hero-avatar-icon" />
          )}
        </View>
        <View className="profile-hero-info">
          <Text className="profile-hero-name">{student?.studentName || "学员"}</Text>
          <Text className="profile-hero-phone">{maskPhoneNumber(student?.phone)}</Text>
        </View>
      </View>
      <View className="profile-shell">
        <View className="profile-list-card">
          <View className="profile-avatar-row" onClick={() => setEditingField("avatar")}>
            <Text className="profile-info-label">头像</Text>
            <View className="profile-avatar-inline-wrap">
              {student?.avatar ? (
                <Image className="profile-avatar-inline-image" src={avatarUrl || student.avatar} mode="aspectFill" />
              ) : (
                <View className="profile-avatar-inline-placeholder">
                  <Text className="iconfont icon-yonghu profile-avatar-inline-icon" />
                </View>
              )}
              <Text className="profile-info-arrow">›</Text>
            </View>
          </View>
          <ProfileInfoRow label="名字" value={student?.studentName || "-"} onClick={() => setEditingField("studentName")} />
          <ProfileInfoRow label="性别" value={student?.gender === "2" ? "女" : student?.gender === "1" ? "男" : "未设置"} onClick={() => setEditingField("gender")} />
          <ProfileInfoRow label="地区" value={student?.householdRegion ? "已设置" : "未设置"} onClick={() => setEditingField("householdRegion")} />
          <ProfileInfoRow label="手机号" value={maskPhoneNumber(student?.phone)} disabled />
          <ProfileInfoRow label="邮箱" value={student?.email ? "已绑定" : "未绑定"} onClick={() => setEditingField("email")} />
        </View>
      </View>

      <ProfileEditSheet
        open={Boolean(editingField)}
        title={editingField === "avatar" ? "修改头像" : editingField === "studentName" ? "修改名字" : editingField === "gender" ? "修改性别" : editingField === "householdRegion" ? "修改地区" : "修改邮箱"}
        field={editingField || "avatar"}
        value={
          editingField === "studentName"
            ? student?.studentName || ""
            : editingField === "gender"
              ? student?.gender || "0"
              : editingField === "householdRegion"
                ? JSON.stringify(student?.householdRegion || {})
                : editingField === "email"
                  ? student?.email || ""
                  : student?.avatar || ""
        }
        currentAvatar={student?.avatar || null}
        avatarName={student?.studentName || "学员"}
        onClose={() => setEditingField(null)}
        onConfirm={handleSave}
      />
    </View>
  );
}

export default ProfilePage;
