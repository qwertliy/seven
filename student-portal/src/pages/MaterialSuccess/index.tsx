import { Button, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import { MATERIAL_SUCCESS_STATE_KEY, ROUTES, getStorageText, replaceTo } from "@/utils/platform";

function readSuccessState() {
  const rawState = getStorageText(MATERIAL_SUCCESS_STATE_KEY);
  if (!rawState) return null;
  try {
    return JSON.parse(rawState) as {
      student?: { studentName?: string; phone?: string };
      order?: { productName?: string; certificateName?: string | null; headTeacher?: { name?: string | null; phone?: string | null } | null };
    };
  } catch {
    return null;
  }
}

/** Render the material save success page. */
function MaterialSuccessPage() {
  const state = readSuccessState();

  return (
    <AppPage className="material-page" title="保存结果">
      <View className="page-pad material-content">
        <View className="success-card">
          <Text className="success-mark">✓</Text>
          <Text className="success-title">资料已保存</Text>
          <Text className="success-desc">
            {state?.student?.studentName ? `${state.student.studentName}，` : ""}报名资料已成功保存。
          </Text>
          <View className="success-info">
            <View>
              <Text className="success-info-label">手机号</Text>
              <Text className="success-info-value">{state?.student?.phone || "-"}</Text>
            </View>
            <View>
              <Text className="success-info-label">报名项目</Text>
              <Text className="success-info-value">{state?.order?.certificateName || state?.order?.productName || "-"}</Text>
            </View>
            <View>
              <Text className="success-info-label">班主任</Text>
              <Text className="success-info-value">{state?.order?.headTeacher?.name || "-"}</Text>
            </View>
          </View>
          <Button className="primary-button" onClick={() => void replaceTo(ROUTES.materialProfile)}>
            继续修改资料
          </Button>
          <Text className="success-note">刷题和视频学习功能即将开放</Text>
        </View>
      </View>
    </AppPage>
  );
}

export default MaterialSuccessPage;
