import { useCallback, useEffect, useMemo, useState } from "react";
import { Alert, Button, Input, Tabs, message, type TableColumnsType } from "antd";
import { BookOpen, Pencil, Plus, RotateCcw, Search, ShieldCheck, SlidersHorizontal } from "lucide-react";
import {
  createAiIntent,
  fetchAiActions,
  fetchAiAssistantOverview,
  fetchAiIntents,
  fetchAiKnowledgeSources,
  updateAiAction,
  updateAiGlobalConfig,
  updateAiIntent,
  updateAiKnowledgeSource,
  type AiActionItem,
  type AiActionPayload,
  type AiAssistantOverview,
  type AiGlobalConfig,
  type AiIntentItem,
  type AiIntentPayload,
  type AiKnowledgeSourceItem,
  type AiKnowledgeSourcePayload,
} from "@/api/aiAssistant";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import PermissionControl from "@/components/auth/PermissionControl";
import ActionConfigModal from "./components/ActionConfigModal";
import GlobalConfigModal from "./components/GlobalConfigModal";
import IntentConfigModal from "./components/IntentConfigModal";
import KnowledgeSourceModal from "./components/KnowledgeSourceModal";
import {
  CodeChips,
  EnabledTag,
  LineTag,
  RiskTag,
} from "./components/ConfigPresentation";
import { ACTION_TYPE_LABELS, GROUP_LABELS } from "./constants";
import "@/styles/common.css";

type IntentFilters = {
  keyword: string;
  applicableLine: string;
  riskLevel: string;
  enabled: string;
};

const defaultFilters: IntentFilters = { keyword: "", applicableLine: "", riskLevel: "", enabled: "" };
const defaultGlobalConfig: AiGlobalConfig = {
  autoThreshold: 80,
  humanThreshold: 60,
  matchScoreThreshold: 60,
  topK: 3,
  disclaimer: "AI 回复仅供参考，涉及退款/费用等会转人工客服处理。",
};

function errorText(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

/** AI 助理意图、动作白名单与知识源配置页。 */
export default function AiAssistantConfigPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [activeTab, setActiveTab] = useState("intent");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [overview, setOverview] = useState<AiAssistantOverview | null>(null);
  const [filters, setFilters] = useState(defaultFilters);
  const [queryFilters, setQueryFilters] = useState(defaultFilters);
  const [intentItems, setIntentItems] = useState<AiIntentItem[]>([]);
  const [intentPage, setIntentPage] = useState(1);
  const [intentPageSize, setIntentPageSize] = useState(10);
  const [intentTotal, setIntentTotal] = useState(0);
  const [actionItems, setActionItems] = useState<AiActionItem[]>([]);
  const [actionPage, setActionPage] = useState(1);
  const [actionPageSize, setActionPageSize] = useState(10);
  const [actionTotal, setActionTotal] = useState(0);
  const [knowledgeItems, setKnowledgeItems] = useState<AiKnowledgeSourceItem[]>([]);
  const [knowledgePage, setKnowledgePage] = useState(1);
  const [knowledgePageSize, setKnowledgePageSize] = useState(10);
  const [knowledgeTotal, setKnowledgeTotal] = useState(0);
  const [allIntents, setAllIntents] = useState<AiIntentItem[]>([]);
  const [allActions, setAllActions] = useState<AiActionItem[]>([]);
  const [allKnowledgeSources, setAllKnowledgeSources] = useState<AiKnowledgeSourceItem[]>([]);
  const [intentModalOpen, setIntentModalOpen] = useState(false);
  const [selectedIntent, setSelectedIntent] = useState<AiIntentItem | null>(null);
  const [selectedAction, setSelectedAction] = useState<AiActionItem | null>(null);
  const [selectedKnowledge, setSelectedKnowledge] = useState<AiKnowledgeSourceItem | null>(null);
  const [globalModalOpen, setGlobalModalOpen] = useState(false);

  const loadOverview = useCallback(async () => {
    const data = await fetchAiAssistantOverview();
    setOverview(data);
  }, []);

  const loadReferences = useCallback(async () => {
    const [intents, actions, sources] = await Promise.all([
      fetchAiIntents({ page: 1, pageSize: 100 }),
      fetchAiActions({ page: 1, pageSize: 100 }),
      fetchAiKnowledgeSources({ page: 1, pageSize: 100 }),
    ]);
    setAllIntents(intents.items);
    setAllActions(actions.items);
    setAllKnowledgeSources(sources.items);
  }, []);

  const loadIntentPage = useCallback(async () => {
    const data = await fetchAiIntents({
      keyword: queryFilters.keyword || undefined,
      applicableLine: queryFilters.applicableLine || undefined,
      riskLevel: queryFilters.riskLevel || undefined,
      enabled: queryFilters.enabled ? queryFilters.enabled === "true" : undefined,
      page: intentPage,
      pageSize: intentPageSize,
    });
    setIntentItems(data.items);
    setIntentTotal(data.total);
  }, [intentPage, intentPageSize, queryFilters]);

  const loadActionPage = useCallback(async () => {
    const data = await fetchAiActions({ page: actionPage, pageSize: actionPageSize });
    setActionItems(data.items);
    setActionTotal(data.total);
  }, [actionPage, actionPageSize]);

  const loadKnowledgePage = useCallback(async () => {
    const data = await fetchAiKnowledgeSources({ page: knowledgePage, pageSize: knowledgePageSize });
    setKnowledgeItems(data.items);
    setKnowledgeTotal(data.total);
  }, [knowledgePage, knowledgePageSize]);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    try {
      await Promise.all([loadOverview(), loadIntentPage(), loadActionPage(), loadKnowledgePage(), loadReferences()]);
    } catch (error) {
      messageApi.error(errorText(error, "加载 AI 配置失败"));
    } finally {
      setLoading(false);
    }
  }, [loadActionPage, loadIntentPage, loadKnowledgePage, loadOverview, loadReferences, messageApi]);

  useEffect(() => {
    const timer = window.setTimeout(() => void refreshAll(), 0);
    return () => window.clearTimeout(timer);
  }, [refreshAll]);

  async function saveAndRefresh(task: () => Promise<unknown>, successMessage: string) {
    setSaving(true);
    try {
      await task();
      messageApi.success(successMessage);
      setIntentModalOpen(false);
      setSelectedAction(null);
      setSelectedKnowledge(null);
      setGlobalModalOpen(false);
      await refreshAll();
    } catch (error) {
      messageApi.error(errorText(error, "保存配置失败"));
    } finally {
      setSaving(false);
    }
  }

  const intentColumns = useMemo<TableColumnsType<AiIntentItem>>(
    () => [
      {
        title: "意图名 / 意图码",
        key: "intent",
        width: 230,
        render: (_, row) => (
          <div>
            <div className="mb-1 font-medium text-slate-800">{row.intentName}</div>
            <CodeChips values={[row.intentCode]} />
          </div>
        ),
      },
      { title: "线路", dataIndex: "applicableLine", width: 85, render: (value: string) => <LineTag value={value} /> },
      { title: "可调接口（动作）", dataIndex: "boundActions", width: 270, render: (value: string[]) => <CodeChips values={value} emptyText="知识库问答（无动作）" /> },
      { title: "风险", dataIndex: "riskLevel", width: 80, render: (value: string) => <RiskTag value={value} /> },
      {
        title: "需确认",
        key: "confirmation",
        width: 100,
        render: (_, row) => (
          <span className={row.forceEscalate ? "text-red-500" : row.requiresConfirmation ? "text-amber-600" : "text-slate-500"}>
            {row.forceEscalate ? "硬编码转人工" : row.requiresConfirmation ? "写=是" : "否"}
          </span>
        ),
      },
      {
        title: "置信度阈值",
        key: "threshold",
        width: 130,
        render: (_, row) => row.forceEscalate ? <span className="text-slate-400">不自动执行</span> : (
          <div className="flex gap-1"><span className="rounded bg-emerald-50 px-2 py-1 text-emerald-600">≥{row.autoThreshold}</span><span className="rounded bg-amber-50 px-2 py-1 text-amber-600">&lt;{row.humanThreshold}</span></div>
        ),
      },
      {
        title: "转人工规则",
        key: "escalation",
        width: 170,
        render: (_, row) => row.forceEscalate ? <span className="text-red-500">强制 → {GROUP_LABELS[row.escalationGroup]}</span> : <span>&lt;{row.humanThreshold} → {GROUP_LABELS[row.escalationGroup]}</span>,
      },
      { title: "知识库范围", dataIndex: "knowledgeScopes", width: 200, render: (value: string[]) => <CodeChips values={value} /> },
      { title: "状态", dataIndex: "enabled", width: 90, render: (value: boolean) => <EnabledTag value={value} /> },
      {
        title: "操作",
        key: "actions",
        width: 90,
        render: (_, row) => (
          <PermissionControl permission="ai-assistant:config:update">
            <div className="prototype-table-actions">
              <Button size="small" color="default" variant="filled" icon={<Pencil size={14} />} onClick={() => { setSelectedIntent(row); setIntentModalOpen(true); }}>
                编辑
              </Button>
            </div>
          </PermissionControl>
        ),
      },
    ],
    [],
  );

  const actionColumns = useMemo<TableColumnsType<AiActionItem>>(
    () => [
      { title: "动作 / 动作码", key: "action", width: 230, render: (_, row) => <div><div className="mb-1 font-medium">{row.actionName}</div><CodeChips values={[row.actionCode]} /></div> },
      { title: "目标对象", dataIndex: "targetType", width: 110 },
      { title: "类型", dataIndex: "actionType", width: 100, render: (value: string) => ACTION_TYPE_LABELS[value] ?? value },
      { title: "风险", dataIndex: "riskLevel", width: 80, render: (value: string) => <RiskTag value={value} /> },
      { title: "需确认", dataIndex: "requiresConfirmation", width: 80, render: (value: boolean) => value ? "是" : "否" },
      { title: "直接执行", dataIndex: "directExecute", width: 90, render: (value: boolean, row) => value ? (row.actionType === "DRAFT" ? "是（草稿）" : "是") : "否" },
      { title: "可执行 / 确认角色", dataIndex: "executionRole", width: 200 },
      { title: "底层接口", dataIndex: "endpoint", width: 270, render: (value: string | null) => value ? <CodeChips values={[value]} /> : "-" },
      { title: "状态", dataIndex: "enabled", width: 90, render: (value: boolean) => <EnabledTag value={value} /> },
      {
        title: "操作", key: "actions", width: 90,
        render: (_, row) => <PermissionControl permission="ai-assistant:config:update"><div className="prototype-table-actions"><Button size="small" color="default" variant="filled" icon={<Pencil size={14} />} onClick={() => setSelectedAction(row)}>编辑</Button></div></PermissionControl>,
      },
    ],
    [],
  );

  const knowledgeColumns = useMemo<TableColumnsType<AiKnowledgeSourceItem>>(
    () => [
      { title: "知识分类", dataIndex: "bizCategory", width: 130, render: (value: string) => <CodeChips values={[value]} /> },
      { title: "范围说明", dataIndex: "scopeDescription", width: 360 },
      { title: "主体隔离", dataIndex: "isolationMode", width: 110, render: (value: string) => value === "SUBJECT" ? "按主体" : "全局" },
      { title: "硬规则优先", dataIndex: "hardRuleFirst", width: 100, render: (value: boolean) => value ? "是" : "否" },
      { title: "低置信策略", key: "policy", width: 150, render: (_, row) => <span>&lt;{row.matchScoreThreshold} → {GROUP_LABELS[row.escalationGroup]}</span> },
      { title: "关联意图", dataIndex: "relatedIntents", width: 320, render: (value: string[]) => <CodeChips values={value} /> },
      { title: "状态", dataIndex: "enabled", width: 90, render: (value: boolean) => <EnabledTag value={value} /> },
      {
        title: "操作", key: "actions", width: 90,
        render: (_, row) => <PermissionControl permission="ai-assistant:config:update"><div className="prototype-table-actions"><Button size="small" color="default" variant="filled" icon={<Pencil size={14} />} onClick={() => setSelectedKnowledge(row)}>编辑</Button></div></PermissionControl>,
      },
    ],
    [],
  );

  const globalConfig = overview?.globalConfig ?? defaultGlobalConfig;
  const stats = [
    { value: overview?.configuredIntentCount ?? 0, label: "已配置意图（首批）", detail: `${overview?.enabledConfiguredIntentCount ?? 0} 个已启用`, color: "text-slate-900" },
    { value: overview?.forcedEscalationCount ?? 0, label: "硬编码转人工意图", detail: "退款 / 费用 / 合同", color: "text-red-600" },
    { value: overview?.actionCount ?? 0, label: "动作白名单条目", detail: `读 ${overview?.actionTypeCounts.READ ?? 0} · 草稿 ${overview?.actionTypeCounts.DRAFT ?? 0} · 写 ${overview?.actionTypeCounts.WRITE ?? 0} · 高风险 ${overview?.actionTypeCounts.HIGH_RISK ?? 0}`, color: "text-amber-600" },
    { value: `${globalConfig.autoThreshold} / ${globalConfig.humanThreshold}`, label: "默认自动 / 转人工阈值", detail: `高≥${globalConfig.autoThreshold} · 中${globalConfig.humanThreshold}-${globalConfig.autoThreshold} · 低<${globalConfig.humanThreshold}`, color: "text-emerald-600" },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="AI 意图与知识配置"
        actions={<PermissionControl permission="ai-assistant:config:create"><Button type="primary" icon={<Plus size={16} />} onClick={() => { setSelectedIntent(null); setIntentModalOpen(true); }}>新增意图</Button></PermissionControl>}
      />

      <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((item) => (
          <div key={item.label} className="min-h-32 rounded-lg border border-slate-100 bg-white p-5 shadow-sm">
            <div className={`text-3xl font-semibold ${item.color}`}>{item.value}</div>
            <div className="mt-2 text-sm text-slate-600">{item.label}</div>
            <div className="mt-1 text-xs text-slate-500">{item.detail}</div>
          </div>
        ))}
      </div>

      <div className="overflow-hidden rounded-lg bg-white shadow-sm">
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          tabBarStyle={{ margin: 0, paddingInline: 20 }}
          items={[
            {
              key: "intent",
              label: `意图清单 ${overview?.intentCount ?? 0}`,
              children: (
                <>
                  <div className="prototype-filter-card !mb-0 !rounded-none !shadow-none">
                    <div className="grid grid-cols-1 items-end gap-3 md:grid-cols-2 xl:grid-cols-[1.2fr_1fr_1fr_1fr_auto]">
                      <label><span className="prototype-filter-label">关键词</span><Input value={filters.keyword} placeholder="意图码 / 意图名" onChange={(event) => setFilters((current) => ({ ...current, keyword: event.target.value }))} onPressEnter={() => { setIntentPage(1); setQueryFilters(filters); }} /></label>
                      <label><span className="prototype-filter-label">适用线</span><Select value={filters.applicableLine || undefined} allowClear placeholder="全部" options={[{ label: "ToC（学员端）", value: "TOC" }, { label: "ToB（老师/后台）", value: "TOB" }, { label: "双线", value: "BOTH" }]} onChange={(value) => setFilters((current) => ({ ...current, applicableLine: value ?? "" }))} /></label>
                      <label><span className="prototype-filter-label">风险等级</span><Select value={filters.riskLevel || undefined} allowClear placeholder="全部" options={[{ label: "低", value: "LOW" }, { label: "中", value: "MEDIUM" }, { label: "高", value: "HIGH" }]} onChange={(value) => setFilters((current) => ({ ...current, riskLevel: value ?? "" }))} /></label>
                      <label><span className="prototype-filter-label">状态</span><Select value={filters.enabled || undefined} allowClear placeholder="全部" searchMode="off" options={[{ label: "已启用", value: "true" }, { label: "已停用", value: "false" }]} onChange={(value) => setFilters((current) => ({ ...current, enabled: value ?? "" }))} /></label>
                      <div className="flex gap-2"><Button type="primary" icon={<Search size={15} />} onClick={() => { setIntentPage(1); setQueryFilters(filters); }}>搜索</Button><Button icon={<RotateCcw size={15} />} onClick={() => { setFilters(defaultFilters); setIntentPage(1); setQueryFilters(defaultFilters); }}>重置</Button></div>
                    </div>
                  </div>
                  <DataTable<AiIntentItem> rowKey="id" loading={loading} columns={intentColumns} dataSource={intentItems} scroll={{ x: 1650 }} pagination={{ current: intentPage, pageSize: intentPageSize, total: intentTotal, showSizeChanger: true, onChange: (page, pageSize) => { setIntentPage(page); setIntentPageSize(pageSize); } }} />
                  <Alert className="m-4" type="info" showIcon title="意图码供内部权限与接口白名单使用；强制转人工意图不允许绑定写动作，阈值须满足“转人工 < 自动”。" />
                </>
              ),
            },
            {
              key: "action",
              label: `动作白名单 ${overview?.actionCount ?? 0}`,
              children: (
                <>
                  <Alert className="m-4" type="info" showIcon icon={<ShieldCheck size={18} />} title="动作白名单是 AI 唯一允许触发的操作集合；写动作进入待确认，高风险动作只允许对应组发起审批。" />
                  <DataTable<AiActionItem> rowKey="id" loading={loading} columns={actionColumns} dataSource={actionItems} scroll={{ x: 1450 }} rowClassName={(row) => row.riskLevel === "HIGH" ? "bg-orange-50" : ""} pagination={{ current: actionPage, pageSize: actionPageSize, total: actionTotal, showSizeChanger: true, onChange: (page, pageSize) => { setActionPage(page); setActionPageSize(pageSize); } }} />
                </>
              ),
            },
            {
              key: "knowledge",
              label: `知识源范围与阈值 ${overview?.knowledgeSourceCount ?? 0}`,
              children: (
                <>
                  <Alert className="m-4" type="info" showIcon icon={<BookOpen size={18} />} title="知识检索只返回已发布、未停用、未过期且属于请求人可见主体的内容；低于匹配阈值且无硬规则命中时直接转人工。" />
                  <div className="mx-4 mb-4 grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 md:grid-cols-3">
                    <div><div className="text-xs text-slate-500">高置信 ≥{globalConfig.autoThreshold}</div><div className="mt-1 text-sm">自动答复 / 执行只读白名单动作</div></div>
                    <div><div className="text-xs text-slate-500">中置信 {globalConfig.humanThreshold}-{globalConfig.autoThreshold}</div><div className="mt-1 text-sm">建议复核，写动作进入待确认</div></div>
                    <div><div className="text-xs text-slate-500">低置信 &lt;{globalConfig.humanThreshold}</div><div className="mt-1 text-sm">按意图域自动转人工</div></div>
                    <div><div className="text-xs text-slate-500">知识匹配下限</div><div className="mt-1 text-sm">{globalConfig.matchScoreThreshold}</div></div>
                    <div><div className="text-xs text-slate-500">默认检索 top_k</div><div className="mt-1 text-sm">{globalConfig.topK}</div></div>
                    <div className="flex items-end justify-start md:justify-end"><PermissionControl permission="ai-assistant:config:update"><Button icon={<SlidersHorizontal size={15} />} onClick={() => setGlobalModalOpen(true)}>调整全局阈值</Button></PermissionControl></div>
                  </div>
                  <DataTable<AiKnowledgeSourceItem> rowKey="id" loading={loading} columns={knowledgeColumns} dataSource={knowledgeItems} scroll={{ x: 1300 }} pagination={{ current: knowledgePage, pageSize: knowledgePageSize, total: knowledgeTotal, showSizeChanger: true, onChange: (page, pageSize) => { setKnowledgePage(page); setKnowledgePageSize(pageSize); } }} />
                </>
              ),
            },
          ]}
        />
      </div>

      <IntentConfigModal open={intentModalOpen} loading={saving} value={selectedIntent} actions={allActions} knowledgeSources={allKnowledgeSources} onCancel={() => setIntentModalOpen(false)} onSubmit={(payload: AiIntentPayload) => saveAndRefresh(() => selectedIntent ? updateAiIntent(selectedIntent.id, payload) : createAiIntent(payload), selectedIntent ? "意图配置已更新" : "意图配置已新增")} />
      <ActionConfigModal open={Boolean(selectedAction)} loading={saving} value={selectedAction} onCancel={() => setSelectedAction(null)} onSubmit={(payload: AiActionPayload) => saveAndRefresh(() => updateAiAction(selectedAction!.id, payload), "动作白名单已更新")} />
      <KnowledgeSourceModal open={Boolean(selectedKnowledge)} loading={saving} value={selectedKnowledge} intents={allIntents} onCancel={() => setSelectedKnowledge(null)} onSubmit={(payload: AiKnowledgeSourcePayload) => saveAndRefresh(() => updateAiKnowledgeSource(selectedKnowledge!.id, payload), "知识源配置已更新")} />
      <GlobalConfigModal open={globalModalOpen} loading={saving} value={globalConfig} onCancel={() => setGlobalModalOpen(false)} onSubmit={(payload: AiGlobalConfig) => saveAndRefresh(() => updateAiGlobalConfig(payload), "全局阈值已更新")} />
    </div>
  );
}
