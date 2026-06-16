import { useEffect, useMemo, useState } from "react";
import { Form, Tabs, message } from "antd";
import {
  changeCurrentUserPassword,
  fetchCurrentUser,
  updateCurrentUserProfile,
  type LoginUser,
  type ProfileUpdatePayload,
} from "@/api/auth";
import { clearAuthSession, updateStoredUser } from "@/components/auth/authStorage";
import useAuth from "@/components/auth/useAuth";
import PageHeader from "@/components/PageHeader";
import { useNavigate } from "react-router-dom";
import {
  assetUrl,
  fileFromUrl,
  ProfileBaseForm,
  type PasswordFormValues,
  ProfilePasswordForm,
  type ProfileFormValues,
  ProfileSummaryCard,
} from "./components";
import "./index.css";

function ProfilePage() {
  const navigate = useNavigate();
  const { user: storedUser } = useAuth();
  const [profileForm] = Form.useForm<ProfileFormValues>();
  const [passwordForm] = Form.useForm<PasswordFormValues>();
  const [profile, setProfile] = useState<LoginUser | null>(storedUser);
  const [isLoading, setIsLoading] = useState(false);
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [isChangingPassword, setIsChangingPassword] = useState(false);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    fetchCurrentUser()
      .then((data) => {
        if (!active) {
          return;
        }
        setProfile(data);
        updateStoredUser(data);
        profileForm.setFieldsValue({
          email: data.email,
          wechat: data.wechat,
          wechatQrCodeFiles: fileFromUrl("微信二维码", data.wechatQrCodeUrl),
        });
      })
      .catch((error) => {
        message.error(error instanceof Error ? error.message : "个人资料加载失败");
      })
      .finally(() => {
        if (active) {
          setIsLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [profileForm]);

  const roleText = useMemo(() => {
    if (profile?.roleNames?.length) {
      return profile.roleNames.join("、");
    }
    if (profile?.roleCodes?.includes("SUPER_ADMIN")) {
      return "超级管理员";
    }
    return profile?.roleCodes?.join("、") || "未分配角色";
  }, [profile]);

  async function handleSaveProfile() {
    const values = await profileForm.validateFields();
    setIsSavingProfile(true);
    try {
      const payload: ProfileUpdatePayload = {
        email: values.email?.trim() || undefined,
        wechat: values.wechat?.trim() || undefined,
        wechatQrCodeUrl: assetUrl(values.wechatQrCodeFiles),
      };
      const updated = await updateCurrentUserProfile(payload);
      setProfile(updated);
      updateStoredUser(updated);
      message.success("个人资料已保存");
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) {
        return;
      }
      message.error(error instanceof Error ? error.message : "个人资料保存失败");
    } finally {
      setIsSavingProfile(false);
    }
  }

  async function handleChangePassword() {
    const values = await passwordForm.validateFields();
    setIsChangingPassword(true);
    try {
      await changeCurrentUserPassword({
        oldPassword: values.oldPassword,
        newPassword: values.newPassword,
      });
      message.success("密码已修改，请重新登录");
      clearAuthSession();
      navigate("/login", { replace: true });
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) {
        return;
      }
      message.error(error instanceof Error ? error.message : "密码修改失败");
    } finally {
      setIsChangingPassword(false);
    }
  }

  return (
    <div className="profile-page">
      <PageHeader title="个人中心" />
      <ProfileSummaryCard profile={profile} roleText={roleText} />
      <Tabs
        className="profile-tabs"
        items={[
          {
            key: "base",
            label: "基本信息",
            children: (
              <ProfileBaseForm
                form={profileForm}
                disabled={isLoading}
                isSaving={isSavingProfile}
                onSave={handleSaveProfile}
              />
            ),
          },
          {
            key: "security",
            label: "账号安全",
            children: (
              <ProfilePasswordForm
                form={passwordForm}
                isChanging={isChangingPassword}
                onChangePassword={handleChangePassword}
              />
            ),
          },
        ]}
      />
    </div>
  );
}

export default ProfilePage;
