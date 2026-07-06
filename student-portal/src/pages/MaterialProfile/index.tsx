import { useCallback, useEffect, useState } from "react";
import { Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import BasicProfileForm, { type BasicProfileDraft } from "@/components/BasicProfileForm";
import HeadTeacherWechatModal from "@/components/HeadTeacherWechatModal";
import UnifiedMaterialForm from "@/components/UnifiedMaterialForm";
import Toast from "@/components/Toast";
import { fetchBasicProfile, fetchMaterialContext, saveBasicProfile, saveMaterialContext, type StudentBasicProfile } from "@/api/profile";
import type { MaterialContext, MaterialSubmissionItem } from "@/types/material";
import { MATERIAL_SUCCESS_STATE_KEY, ROUTES, replaceTo, getStorageText, setStorageText } from "@/utils/platform";

/** Render the student material profile page. */
function MaterialProfilePage() {
  const [context, setContext] = useState<MaterialContext | null>(null);
  const [profile, setProfile] = useState<StudentBasicProfile | null>(null);
  const [basicDraft, setBasicDraft] = useState<BasicProfileDraft | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState("");
  const [wechatModalOpen, setWechatModalOpen] = useState(false);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 2600);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    Promise.all([fetchBasicProfile(), fetchMaterialContext()])
      .then(([basicProfile, materialContext]) => {
        setProfile(basicProfile);
        setContext(materialContext);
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

  const handleBasicDraftChange = useCallback((draft: BasicProfileDraft) => {
    setBasicDraft(draft);
  }, []);

  async function submitAll(items: MaterialSubmissionItem[]) {
    if (!profile || !basicDraft || !context) {
      setToast("资料还未加载完成，请稍后再试");
      return;
    }
    setSaving(true);
    try {
      const savedProfile = await saveBasicProfile(basicDraft);
      setProfile(savedProfile);
      await saveMaterialContext(items);
      setStorageText(MATERIAL_SUCCESS_STATE_KEY, JSON.stringify({ student: context.student, order: context.order }));
      void replaceTo(ROUTES.materialSuccess);
    } catch (error) {
      setToast(error instanceof Error ? error.message : "资料保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppPage className="material-page" title="报名资料">
      <Toast message={toast} />
      <HeadTeacherWechatModal
        open={wechatModalOpen}
        teacher={context?.order?.headTeacher}
        onClose={() => setWechatModalOpen(false)}
      />
      <View className="page-pad material-content">
        <View className="material-hero">
          <Text className="material-hero-badge">资料填写</Text>
          <Text className="material-hero-title">完善报名信息</Text>
          <Text className="material-hero-desc">基础身份信息和报名附件会用于后续填报，请保持图片清晰。</Text>
        </View>
        {loading ? (
          <View className="material-card state-card">
            <Text className="step-title">正在加载报名资料</Text>
            <Text className="state-desc">正在读取后台配置的资料表单</Text>
          </View>
        ) : context ? (
          <>
            {profile ? (
              <BasicProfileForm
                profile={profile}
                onChange={setProfile}
                onDraftChange={handleBasicDraftChange}
                onToast={setToast}
              />
            ) : null}
            <View className="material-section-gap" />
            <UnifiedMaterialForm context={context} saving={saving} onSubmit={submitAll} onToast={setToast} />
          </>
        ) : (
          <View className="material-card state-card">
            <Text className="step-title">暂未找到资料表单</Text>
            <Text className="state-desc">当前学员暂未匹配到可填写的报名资料。</Text>
          </View>
        )}
      </View>
    </AppPage>
  );
}


export default MaterialProfilePage;
