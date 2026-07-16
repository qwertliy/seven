import { useMemo, useRef, useState, type Key } from "react";
import { Button, message } from "antd";
import { Download, FileText, SlidersHorizontal } from "lucide-react";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import {
  assistantTabs,
  detailRows,
  mainRequests,
  metricCards,
  type AiRequestItem,
  type AiRequestStatus,
  type AssistantDatasetKey,
  type AssistantTabKey,
} from "./data";
import { initialFilters } from "./constants";
import {
  createDetailColumns,
  createKnowledgeColumns,
  createRequestColumns,
} from "./columns";
import { buildAiReply, exportCsv, matchKeyword } from "./helpers";
import AssistantPanel from "./AssistantPanel";
import DetailListModal from "./DetailListModal";
import KnowledgeConfigModal from "./KnowledgeConfigModal";
import ProcessModal from "./ProcessModal";
import QueueFilterPanel from "./QueueFilterPanel";
import RecordDetailModal from "./RecordDetailModal";
import type { ChatMessage, DetailState, ProcessMode, QueueFilters } from "./types";
import "./index.css";

/** 渲染 AI 请求队列页面与右下角 AI 助理。 */
function RequestQueuePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filters, setFilters] = useState<QueueFilters>(initialFilters);
  const [draftFilters, setDraftFilters] = useState<QueueFilters>(initialFilters);
  const [detailState, setDetailState] = useState<DetailState | null>(null);
  const [detailKeyword, setDetailKeyword] = useState("");
  const [detailStatus, setDetailStatus] = useState<AiRequestStatus | undefined>();
  const [detailType, setDetailType] = useState<string | undefined>();
  const [recordDetail, setRecordDetail] = useState<AiRequestItem | null>(null);
  const [processingRecord, setProcessingRecord] = useState<AiRequestItem | null>(null);
  const [processOwner, setProcessOwner] = useState("");
  const [processRemark, setProcessRemark] = useState("");
  const [knowledgeOpen, setKnowledgeOpen] = useState(false);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [requestOverrides, setRequestOverrides] = useState<Record<string, Partial<AiRequestItem>>>({});
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [activeAssistantTab, setActiveAssistantTab] =
    useState<AssistantTabKey>("appointments");
  const [assistantInput, setAssistantInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 1,
      role: "ai",
      content:
        "你好，我已关联当前「AI 请求队列」页面。你可以让我汇总待处理请求、筛出低置信度记录，或生成预约确认建议。",
    },
  ]);
  const nextMessageId = useRef(2);

  const allRows = useMemo(
    () =>
      mainRequests.map((record) => ({
        ...record,
        ...requestOverrides[record.id],
      })),
    [requestOverrides],
  );

  const filteredRows = useMemo(() => {
    return allRows.filter((record) => {
      const matchedKeyword = matchKeyword(record, filters.keyword.trim());
      const matchedStatus =
        !filters.status || filters.status === "ALL" || record.status === filters.status;
      const matchedType = !filters.type || record.type === filters.type;
      const matchedSource = !filters.source || record.source === filters.source;
      const matchedOwner = !filters.owner || record.owner === filters.owner;
      const matchedConfidence =
        !filters.confidence ||
        (filters.confidence === "HIGH" ? record.confidence >= 70 : record.confidence < 60);
      return (
        matchedKeyword &&
        matchedStatus &&
        matchedType &&
        matchedSource &&
        matchedOwner &&
        matchedConfidence
      );
    });
  }, [allRows, filters]);

  const detailRowsFiltered = useMemo(() => {
    if (!detailState) return [];
    return detailState.rows
      .map((record) => ({ ...record, ...requestOverrides[record.id] }))
      .filter((record) => {
        const matchedKeyword = matchKeyword(record, detailKeyword.trim());
        const matchedStatus = !detailStatus || record.status === detailStatus;
        const matchedType = !detailType || record.type === detailType;
        return matchedKeyword && matchedStatus && matchedType;
      });
  }, [detailKeyword, detailState, detailStatus, detailType, requestOverrides]);

  const ownerOptions = useMemo(() => {
    return Array.from(new Set(allRows.map((item) => item.owner)))
      .filter(Boolean)
      .map((owner) => ({ label: owner, value: owner }));
  }, [allRows]);

  const selectedRows = useMemo(() => {
    const selectedSet = new Set(selectedRowKeys);
    return filteredRows.filter((item) => selectedSet.has(item.id));
  }, [filteredRows, selectedRowKeys]);

  const activeTabLabel =
    assistantTabs.find((item) => item.key === activeAssistantTab)?.label || "待确认预约";

  const openDetailModal = (datasetKey: AssistantDatasetKey, title: string) => {
    setDetailState({
      title,
      subtitle: "支持搜索、筛选、采纳执行、转人工和拒绝，所有动作均模拟进入 AI 请求留痕。",
      rows: [...detailRows[datasetKey]].sort((a, b) => b.createdAt.localeCompare(a.createdAt)),
    });
    setDetailKeyword("");
    setDetailStatus(undefined);
    setDetailType(undefined);
  };

  const submitSearch = () => {
    setFilters(draftFilters);
    setSelectedRowKeys([]);
  };

  const resetSearch = () => {
    setDraftFilters(initialFilters);
    setFilters(initialFilters);
    setSelectedRowKeys([]);
  };

  const handleTabClick = (status: QueueFilters["status"]) => {
    const nextFilters = { ...filters, status };
    setFilters(nextFilters);
    setDraftFilters(nextFilters);
    setSelectedRowKeys([]);
  };

  const performQueueAction = (record: AiRequestItem, action: string) => {
    messageApi.success(`${record.id} 已${action}`);
  };

  const openProcessModal = (record: AiRequestItem) => {
    setProcessingRecord(record);
    setProcessOwner(record.owner === "未分配" ? "" : record.owner);
    setProcessRemark(record.confidence < 60 ? "低置信度或费用敏感请求，建议转人工复核。" : "");
  };

  const applyProcess = (mode: ProcessMode) => {
    if (!processingRecord) return;
    const owner = processOwner || (mode === "manual" ? "教务-王老师" : processingRecord.owner);
    const nextStatus: AiRequestStatus =
      mode === "execute" && processingRecord.confidence >= 60
        ? "DONE"
        : mode === "manual" || processingRecord.confidence < 60
        ? "MANUAL"
        : "PENDING";
    setRequestOverrides((previous) => ({
      ...previous,
      [processingRecord.id]: {
        owner,
        status: nextStatus,
      },
    }));
    messageApi.success(
      mode === "execute" && processingRecord.confidence >= 60
        ? `${processingRecord.id} 已采纳并执行`
        : mode === "reject"
        ? `${processingRecord.id} 已驳回 AI 建议`
        : `${processingRecord.id} 已转人工处理`,
    );
    setProcessingRecord(null);
    setProcessRemark("");
  };

  const sendMessage = () => {
    const content = assistantInput.trim();
    if (!content) {
      messageApi.warning("请输入问题或处理请求");
      return;
    }

    const userMessage: ChatMessage = {
      id: nextMessageId.current,
      role: "user",
      content,
    };
    nextMessageId.current += 1;
    const thinkingId = nextMessageId.current;
    nextMessageId.current += 1;
    setMessages((previous) => [
      ...previous,
      userMessage,
      { id: thinkingId, role: "ai", content: "", thinking: true },
    ]);
    setAssistantInput("");

    window.setTimeout(() => {
      setMessages((previous) =>
        previous.map((item) =>
          item.id === thinkingId
            ? {
                ...item,
                thinking: false,
                content: buildAiReply(content, activeTabLabel),
              }
            : item,
        ),
      );
    }, 900);
  };

  const handleExport = () => {
    const rows = selectedRows.length > 0 ? selectedRows : filteredRows;
    if (rows.length === 0) {
      messageApi.warning("当前没有可导出的 AI 请求");
      return;
    }
    exportCsv(rows);
    messageApi.success(`已导出 ${rows.length} 条 AI 请求`);
  };

  const requestColumns = useMemo(
    () =>
      createRequestColumns({
        onOpenProcess: openProcessModal,
        onOpenRecordDetail: setRecordDetail,
      }),
    [],
  );

  const detailColumns = useMemo(
    () =>
      createDetailColumns({
        onOpenProcess: (record) => {
          setDetailState(null);
          openProcessModal(record);
        },
        onQuickAction: performQueueAction,
      }),
    [messageApi],
  );

  const knowledgeColumns = useMemo(() => createKnowledgeColumns(), []);

  return (
    <div className="prototype-page-shell ai-request-page">
      {contextHolder}
      <PageHeader
        title="AI 请求处理队列"
        actions={
          <>
            <PermissionControl permission="ai-assistant:request-queue:export">
              <Button icon={<Download size={16} />} onClick={handleExport}>
                导出
              </Button>
            </PermissionControl>
            <PermissionControl permission="ai-assistant:request-queue:knowledge-config">
              <Button
                icon={<SlidersHorizontal size={16} />}
                onClick={() => setKnowledgeOpen(true)}
              >
                知识源配置
              </Button>
            </PermissionControl>
          </>
        }
      />

      <div className="ai-request-metrics">
        {metricCards.map((item) => (
          <div key={item.label} className={`ai-request-metric-card ${item.tone}`}>
            <div className="ai-request-metric-value">{item.value}</div>
            <div className="ai-request-metric-label">{item.label}</div>
            <div className="ai-request-metric-hint">{item.hint}</div>
          </div>
        ))}
      </div>

      <QueueFilterPanel
        filters={filters}
        draftFilters={draftFilters}
        ownerOptions={ownerOptions}
        onDraftChange={setDraftFilters}
        onSubmit={submitSearch}
        onReset={resetSearch}
        onTabClick={handleTabClick}
      />

      <div className="prototype-table-card">
        <DataTable<AiRequestItem>
          rowKey="id"
          columns={requestColumns}
          dataSource={filteredRows}
          rowClassName={(record) => (record.confidence < 60 ? "ai-request-risk-row" : "")}
          pagination={{
            pageSize: 10,
            showSizeChanger: false,
          }}
          rowSelection={{
            selectedRowKeys,
            onChange: setSelectedRowKeys,
          }}
          scroll={{ x: 1450 }}
        />
      </div>

      <div className="ai-request-prototype-note">
        <FileText size={15} />
        原型说明：本页是 AI 助理产生的「请求 / 资料 / 待办」统一处理队列。AI
        负责理解请求、给出建议动作并标注置信度；低置信度、退款、费用、节点强制跳转等敏感动作自动转人工。
      </div>

      <AssistantPanel
        open={assistantOpen}
        activeTab={activeAssistantTab}
        input={assistantInput}
        messages={messages}
        onOpenChange={setAssistantOpen}
        onActiveTabChange={setActiveAssistantTab}
        onInputChange={setAssistantInput}
        onSend={sendMessage}
        onOpenDataset={openDetailModal}
      />

      <DetailListModal
        detailState={detailState}
        rows={detailRowsFiltered}
        keyword={detailKeyword}
        status={detailStatus}
        type={detailType}
        columns={detailColumns}
        onKeywordChange={setDetailKeyword}
        onStatusChange={setDetailStatus}
        onTypeChange={setDetailType}
        onClose={() => setDetailState(null)}
      />

      <RecordDetailModal
        record={recordDetail}
        onClose={() => setRecordDetail(null)}
        onOpenProcess={openProcessModal}
      />

      <ProcessModal
        record={processingRecord}
        owner={processOwner}
        remark={processRemark}
        ownerOptions={ownerOptions}
        onOwnerChange={setProcessOwner}
        onRemarkChange={setProcessRemark}
        onApply={applyProcess}
        onClose={() => setProcessingRecord(null)}
      />

      <KnowledgeConfigModal
        open={knowledgeOpen}
        columns={knowledgeColumns}
        onClose={() => setKnowledgeOpen(false)}
        onSave={() => {
          messageApi.success("已保存知识源配置（模拟）");
          setKnowledgeOpen(false);
        }}
      />
    </div>
  );
}

export default RequestQueuePage;
