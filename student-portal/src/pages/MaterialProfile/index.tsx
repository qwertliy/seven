import { useEffect, useState } from "react";
import AppPage from "@/components/AppPage";
import StepMaterialForm from "@/components/StepMaterialForm";
import Toast from "@/components/Toast";
import { fetchMaterialContext } from "@/api/profile";
import type { MaterialContext } from "@/types/material";

function MaterialProfilePage() {
  const [context, setContext] = useState<MaterialContext | null>(null);
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState("");

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 2600);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    fetchMaterialContext()
      .then(setContext)
      .catch((error) => setToast(error instanceof Error ? error.message : "资料加载失败"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppPage className="material-page">
      <Toast message={toast} />
      <div className="page-pad" style={{ paddingTop: 0 }}>
        {loading ? (
          <section className="material-card" style={{ marginTop: 70 }}>
            <h1 className="step-title">正在加载报名资料</h1>
          </section>
        ) : context ? (
          <StepMaterialForm context={context} onToast={setToast} />
        ) : (
          <section className="material-card" style={{ marginTop: 70 }}>
            <h1 className="step-title">暂未找到资料表单</h1>
          </section>
        )}
      </div>
    </AppPage>
  );
}

export default MaterialProfilePage;
