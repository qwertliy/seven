import { useEffect, useState } from "react";
import { Button, Skeleton, message } from "antd";
import { MonitorSmartphone, RefreshCw } from "lucide-react";
import {
  fetchMockExamStudentPadWorkbench,
  type MockExamPadWorkbench,
} from "@/api/mockExam";
import ExamStage from "./components/ExamStage";
import PadTaskHome from "./components/PadTaskHome";
import { PAD_ASSIGNMENTS } from "./data";
import type { PadAssignment, PadPageStage } from "./types";
import "./index.css";

const BINDING_STORAGE_KEY = "jh_mock_exam_student_pad_binding_v1";

function readStoredBinding(): PadAssignment | undefined {
  try {
    const storedCode = window.localStorage.getItem(BINDING_STORAGE_KEY);
    return storedCode ? PAD_ASSIGNMENTS[storedCode] : undefined;
  } catch {
    return undefined;
  }
}

/** Render the student PAD binding, task confirmation, and exam flow. */
function MockExamStudentPadPage() {
  const [messageApi, messageContextHolder] = message.useMessage();
  const [workbench, setWorkbench] = useState<MockExamPadWorkbench>();
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [reloadToken, setReloadToken] = useState(0);
  const [openCode, setOpenCode] = useState("");
  const [binding, setBinding] = useState<PadAssignment | undefined>(readStoredBinding);
  const [stage, setStage] = useState<PadPageStage>("home");

  useEffect(() => {
    let active = true;
    fetchMockExamStudentPadWorkbench()
      .then((data) => {
        if (active) setWorkbench(data);
      })
      .catch((error) => {
        if (active) setErrorMessage(error instanceof Error ? error.message : "学员 Pad 加载失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reloadToken]);

  const bindExam = () => {
    const matchedBinding = PAD_ASSIGNMENTS[openCode.trim()];
    if (!matchedBinding) {
      messageApi.warning("开考码无效，请与主考老师核对");
      return;
    }
    setBinding(matchedBinding);
    setOpenCode("");
    window.localStorage.setItem(BINDING_STORAGE_KEY, matchedBinding.code);
    messageApi.success("本场考试绑定成功，请核对考试任务");
  };

  const clearBinding = () => {
    setBinding(undefined);
    setOpenCode("");
    setStage("home");
    window.localStorage.removeItem(BINDING_STORAGE_KEY);
    messageApi.success("已解除本场学员绑定");
  };

  const reloadWorkbench = () => {
    setLoading(true);
    setErrorMessage("");
    setReloadToken((value) => value + 1);
  };

  if (loading) {
    return <div className="student-pad-page student-pad-loading"><Skeleton active paragraph={{ rows: 12 }} /></div>;
  }

  if (!workbench || errorMessage) {
    return (
      <div className="student-pad-page student-pad-error">
        <MonitorSmartphone size={36} />
        <h2>学员 Pad 暂时无法加载</h2>
        <p>{errorMessage || "未读取到当前考试任务"}</p>
        <Button type="primary" icon={<RefreshCw size={16} />} onClick={reloadWorkbench}>重新加载</Button>
      </div>
    );
  }

  if (stage === "exam" && binding) {
    return <ExamStage assignment={binding} onExamComplete={() => setStage("home")} />;
  }

  return (
    <>
      {messageContextHolder}
      <PadTaskHome
        assignment={binding}
        openCode={openCode}
        snapshotTime={workbench.task.syncedAt}
        onBind={bindExam}
        onClearBinding={clearBinding}
        onCodeChange={setOpenCode}
        onStartExam={() => setStage("exam")}
      />
    </>
  );
}

export default MockExamStudentPadPage;
