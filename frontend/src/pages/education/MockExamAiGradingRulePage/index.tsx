import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Alert, Button, Empty, Skeleton, Tabs, message } from "antd";
import { CheckCircle2, ClipboardCheck, ListChecks, RefreshCcw, Repeat2, ShieldCheck, SlidersHorizontal, Workflow } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { fetchAiGradingRules, saveAiGradingRules, type AiGradingRules } from "@/api/aiGradingRules";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import { hasPermission } from "@/components/auth/permission";
import useAuth from "@/components/auth/useAuth";
import BackflowTab from "./components/BackflowTab";
import ConfidenceTab from "./components/ConfidenceTab";
import ScorePointsTab from "./components/ScorePointsTab";
import StrategyTab from "./components/StrategyTab";

/** Render and persist the mock-exam AI grading rule configuration. */
function MockExamAiGradingRulePage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const canEdit = hasPermission(user, "education:mock-exam:ai-grading-rule:update");
  const [rules, setRules] = useState<AiGradingRules>();
  const [savedRules, setSavedRules] = useState<AiGradingRules>();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchAiGradingRules()
      .then((data) => {
        setRules(data);
        setSavedRules(data);
      })
      .catch((error) => message.error(error instanceof Error ? error.message : "AI评分规则加载失败"))
      .finally(() => setLoading(false));
  }, []);

  const thresholdError = useMemo(() => {
    if (!rules || rules.lowConfidenceThreshold < rules.autoAdoptThreshold) return "";
    return "默认采纳阈值必须高于低置信度下限";
  }, [rules]);

  const handleReset = () => {
    if (!savedRules) return;
    setRules(structuredClone(savedRules));
    message.success("已恢复为上次保存的配置");
  };

  const handleSave = async () => {
    if (!rules || thresholdError) {
      message.warning(thresholdError || "配置尚未加载完成");
      return;
    }
    setSaving(true);
    try {
      const saved = await saveAiGradingRules(rules);
      setRules(saved);
      setSavedRules(saved);
      message.success("AI评分规则已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "AI评分规则保存失败");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="rounded-xl bg-white p-6"><Skeleton active paragraph={{ rows: 12 }} /></div>;
  if (!rules) return <div className="rounded-xl bg-white p-10"><Empty description="AI评分规则暂不可用" /></div>;

  const statCards = [
    { value: "6", label: "AI 初评题型（需复核）", hint: "客观题系统自动判分", color: "text-slate-950" },
    { value: `${rules.autoAdoptThreshold}%`, label: "默认采纳阈值", hint: "高置信度一键确认", color: "text-green-600" },
    { value: `${rules.lowConfidenceThreshold}%`, label: "转复核置信度下限", hint: "低于即强制转人工", color: "text-amber-600", hintColor: "text-red-500" },
    { value: `±${rules.reviewTriggers.criticalScoreBandwidth}%`, label: "临界分复核带宽", hint: "及格线上下强制复核", color: "text-red-600" },
  ];

  const renderTabContent = (content: ReactNode) => (
    <div>
      <Alert
        className="mb-4"
        type="warning"
        showIcon
        title="合规提示：消防持证涉及安全责任，AI 仅输出分数、置信度、命中/缺失/风险；主观、口述、实操、步骤题必须由教师复核确认后方可计入正式成绩，AI 不做终判。"
      />
      {content}
    </div>
  );

  const items = [
    { key: "strategy", label: <span className="inline-flex items-center gap-2"><Workflow size={16} />题型评分策略</span>, children: renderTabContent(<StrategyTab value={rules} disabled={!canEdit} onChange={(questionStrategies) => setRules({ ...rules, questionStrategies })} />) },
    { key: "confidence", label: <span className="inline-flex items-center gap-2"><SlidersHorizontal size={16} />置信度与复核</span>, children: renderTabContent(<ConfidenceTab value={rules} disabled={!canEdit} onChange={setRules} />) },
    { key: "points", label: <span className="inline-flex items-center gap-2"><ShieldCheck size={16} />评分点与禁止性错误</span>, children: renderTabContent(<ScorePointsTab value={rules} disabled={!canEdit} onChange={setRules} />) },
    { key: "backflow", label: <span className="inline-flex items-center gap-2"><Repeat2 size={16} />样本回流</span>, children: renderTabContent(<BackflowTab value={rules} disabled={!canEdit} onChange={setRules} />) },
  ];

  return (
    <div className="pb-24">
      <PageHeader
        title="AI 评分规则配置"
        actions={
          <div className="flex flex-wrap gap-2">
            <PermissionControl permission="ai-assistant:request-queue:menu">
              <Button icon={<ListChecks size={16} />} onClick={() => navigate("/ai-assistant/request-queue")}>AI 请求队列</Button>
            </PermissionControl>
            <PermissionControl permission="education:mock-exam-pad:menu">
              <Button icon={<ClipboardCheck size={16} />} onClick={() => navigate("/education/mock-exams/teacher-pad")}>复核工作台</Button>
            </PermissionControl>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {statCards.map((card) => (
          <div key={card.label} className="rounded-xl border border-slate-100 bg-white p-6 shadow-sm">
            <div className={`text-3xl font-bold ${card.color}`}>{card.value}</div>
            <div className="mt-3 text-sm text-slate-500">{card.label}</div>
            <div className={`mt-2 text-sm font-medium ${card.hintColor ?? "text-slate-700"}`}>{card.hint}</div>
          </div>
        ))}
      </div>

      <div className="mt-4 rounded-xl border border-slate-100 bg-white px-4 pt-1 shadow-sm sm:px-6">
        <Tabs items={items} destroyOnHidden={false} />
      </div>

      {thresholdError ? <Alert className="mt-4" type="error" showIcon title={thresholdError} /> : null}

      {canEdit ? (
        <div className="sticky bottom-0 z-20 mt-4 flex w-full justify-end gap-3 border-t border-slate-100 bg-white/95 px-5 py-4 shadow-[0_-8px_24px_rgba(15,23,42,0.06)] backdrop-blur md:fixed md:right-0 md:mt-0 md:w-[calc(100%-var(--admin-sidebar-width,240px))]">
          <Button icon={<RefreshCcw size={16} />} onClick={handleReset}>重置</Button>
          <Button type="primary" icon={<CheckCircle2 size={16} />} loading={saving} disabled={Boolean(thresholdError)} onClick={handleSave}>保存配置</Button>
        </div>
      ) : null}
    </div>
  );
}

export default MockExamAiGradingRulePage;
