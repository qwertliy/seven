import { useLocation, useNavigate } from "react-router-dom";
import AppPage from "@/components/AppPage";

function MaterialSuccessPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as {
    student?: { studentName?: string; phone?: string };
    order?: { productName?: string; certificateName?: string | null; headTeacher?: { name?: string | null; phone?: string | null } | null };
  } | null;

  return (
    <AppPage className="material-page" title="保存结果">
      <div className="page-pad material-content">
        <section className="success-card">
          <div className="success-mark">✓</div>
          <h1>资料已保存</h1>
          <p>
            {state?.student?.studentName ? `${state.student.studentName}，` : ""}报名资料已成功保存。
          </p>
          <div className="success-info">
            <div>
              <span>手机号</span>
              <strong>{state?.student?.phone || "-"}</strong>
            </div>
            <div>
              <span>报名项目</span>
              <strong>{state?.order?.certificateName || state?.order?.productName || "-"}</strong>
            </div>
            <div>
              <span>班主任</span>
              <strong>{state?.order?.headTeacher?.name || "-"}</strong>
            </div>
          </div>
          <button className="primary-button" type="button" onClick={() => navigate("/profile/materials")}>
            继续修改资料
          </button>
          <p className="success-note">刷题和视频学习功能即将开放</p>
        </section>
      </div>
    </AppPage>
  );
}

export default MaterialSuccessPage;
