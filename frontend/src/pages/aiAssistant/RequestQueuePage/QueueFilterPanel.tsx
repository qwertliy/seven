import { Button, Input } from "antd";
import { RotateCcw, Search } from "lucide-react";
import Select from "@/components/Select";
import {
  requestTypeOptions,
  sourceOptions,
  tabCounts,
} from "./data";
import type { QueueFilters } from "./types";

type QueueFilterPanelProps = {
  filters: QueueFilters;
  draftFilters: QueueFilters;
  ownerOptions: Array<{ label: string; value: string }>;
  onDraftChange: (filters: QueueFilters) => void;
  onSubmit: () => void;
  onReset: () => void;
  onTabClick: (status: QueueFilters["status"]) => void;
};

/** 渲染 AI 请求队列筛选区与状态页签。 */
function QueueFilterPanel({
  filters,
  draftFilters,
  ownerOptions,
  onDraftChange,
  onSubmit,
  onReset,
  onTabClick,
}: QueueFilterPanelProps) {
  return (
    <div className="prototype-filter-card ai-request-filter-card">
      <div className="ai-request-status-tabs">
        {tabCounts.map((item) => (
          <button
            key={item.value}
            type="button"
            className={`ai-request-status-tab ${item.className} ${
              filters.status === item.value ? "active" : ""
            }`}
            onClick={() => onTabClick(item.value)}
          >
            {item.label}
            <span>{item.count}</span>
          </button>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-[1.15fr_0.9fr_0.9fr_0.9fr_0.9fr_auto_auto]">
        <div>
          <label className="prototype-filter-label">关键词</label>
          <Input
            allowClear
            placeholder="请求编号/学员/老师"
            value={draftFilters.keyword}
            onChange={(event) =>
              onDraftChange({
                ...draftFilters,
                keyword: event.target.value,
              })
            }
            onPressEnter={onSubmit}
          />
        </div>
        <div>
          <label className="prototype-filter-label">请求类型</label>
          <Select
            allowClear
            placeholder="全部类型"
            value={draftFilters.type}
            options={requestTypeOptions.map((item) => ({ label: item, value: item }))}
            onChange={(value) =>
              onDraftChange({
                ...draftFilters,
                type: value,
              })
            }
          />
        </div>
        <div>
          <label className="prototype-filter-label">来源</label>
          <Select
            allowClear
            placeholder="全部来源"
            value={draftFilters.source}
            options={sourceOptions.map((item) => ({ label: item, value: item }))}
            onChange={(value) =>
              onDraftChange({
                ...draftFilters,
                source: value,
              })
            }
          />
        </div>
        <div>
          <label className="prototype-filter-label">AI 置信度</label>
          <Select
            allowClear
            searchMode="off"
            placeholder="全部"
            value={draftFilters.confidence}
            options={[
              { label: "70% 以上", value: "HIGH" },
              { label: "低于 60%", value: "LOW" },
            ]}
            onChange={(value) =>
              onDraftChange({
                ...draftFilters,
                confidence: value,
              })
            }
          />
        </div>
        <div>
          <label className="prototype-filter-label">负责人</label>
          <Select
            allowClear
            placeholder="全部"
            value={draftFilters.owner}
            options={ownerOptions}
            onChange={(value) =>
              onDraftChange({
                ...draftFilters,
                owner: value,
              })
            }
          />
        </div>
        <div className="ai-request-filter-action">
          <Button type="primary" icon={<Search size={16} />} onClick={onSubmit}>
            搜索
          </Button>
        </div>
        <div className="ai-request-filter-action">
          <Button icon={<RotateCcw size={16} />} onClick={onReset}>
            重置
          </Button>
        </div>
      </div>
    </div>
  );
}

export default QueueFilterPanel;
