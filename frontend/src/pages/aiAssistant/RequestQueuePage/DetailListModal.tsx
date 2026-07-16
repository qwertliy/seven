import { Input, Modal, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import Select from "@/components/Select";
import {
  requestTypeOptions,
  statusOptions,
  type AiRequestItem,
  type AiRequestStatus,
} from "./data";
import type { DetailState } from "./types";

type DetailListModalProps = {
  detailState: DetailState | null;
  rows: AiRequestItem[];
  keyword: string;
  status?: AiRequestStatus;
  type?: string;
  columns: TableColumnsType<AiRequestItem>;
  onKeywordChange: (keyword: string) => void;
  onStatusChange: (status?: AiRequestStatus) => void;
  onTypeChange: (type?: string) => void;
  onClose: () => void;
};

/** 渲染 AI 助理快捷卡片打开的请求明细列表弹窗。 */
function DetailListModal({
  detailState,
  rows,
  keyword,
  status,
  type,
  columns,
  onKeywordChange,
  onStatusChange,
  onTypeChange,
  onClose,
}: DetailListModalProps) {
  return (
    <Modal
      open={Boolean(detailState)}
      title={detailState?.title || "AI 请求明细"}
      width={1040}
      footer={null}
      destroyOnClose
      onCancel={onClose}
    >
      {detailState?.subtitle ? (
        <div className="mb-3 text-sm text-slate-500">{detailState.subtitle}</div>
      ) : null}
      <div className="ai-request-detail-filters">
        <Input
          allowClear
          placeholder="编号 / 发起人 / 内容摘要"
          value={keyword}
          onChange={(event) => onKeywordChange(event.target.value)}
        />
        <Select
          allowClear
          placeholder="全部状态"
          value={status}
          options={statusOptions}
          onChange={onStatusChange}
        />
        <Select
          allowClear
          placeholder="全部类型"
          value={type}
          options={requestTypeOptions.map((item) => ({ label: item, value: item }))}
          onChange={onTypeChange}
        />
      </div>
      <DataTable<AiRequestItem>
        rowKey="id"
        columns={columns}
        dataSource={rows}
        pagination={{
          pageSize: 10,
          showSizeChanger: false,
        }}
        scroll={{ x: 1370 }}
      />
    </Modal>
  );
}

export default DetailListModal;
