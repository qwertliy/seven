import { useLocation, useNavigate } from "react-router-dom";
import AppPage from "@/components/AppPage";

function MaterialSuccessPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as {
    student?: { studentName?: string; phone?: string };
    order?: { productName?: string; certificateName?: string | null };
  } | null;

  return (
    <AppPage className="material-page">
      <div className="page-pad" style={{ paddingTop: 0 }}>
        <section className="success-card">
          <div className="success-mark">✓</div>
          <h1 style={{ margin: 0, fontSize: 24, color: "#2f3b4d" }}>资料已保存</h1>
          <p style={{ color: "#8b97a8", lineHeight: 1.8 }}>
            {state?.student?.studentName ? `${state.student.studentName}，` : ""}报名资料已成功保存。
          </p>
          <div style={{ textAlign: "left", background: "#f4f7ff", borderRadius: 18, padding: 16, color: "#526176", margin: "22px 0" }}>
            <div>手机号：{state?.student?.phone || "-"}</div>
            <div>报名项目：{state?.order?.certificateName || state?.order?.productName || "-"}</div>
          </div>
          <button className="primary-button" type="button" onClick={() => navigate("/profile/materials")}>
            继续修改资料
          </button>
          <p style={{ marginTop: 20, color: "#a0aaba", fontSize: 13 }}>刷题和视频学习功能即将开放</p>
        </section>
      </div>
    </AppPage>
  );
}

export default MaterialSuccessPage;
