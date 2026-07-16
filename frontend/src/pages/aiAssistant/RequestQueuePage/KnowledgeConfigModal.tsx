import { Button, Modal, type TableColumnsType } from "antd";
import { CheckCircle2 } from "lucide-react";
import DataTable from "@/components/DataTable";
import { knowledgeSources } from "./constants";
import type { KnowledgeSourceItem } from "./types";

type KnowledgeConfigModalProps = {
  open: boolean;
  columns: TableColumnsType<KnowledgeSourceItem>;
  onClose: () => void;
  onSave: () => void;
};

/** 渲染 AI 请求队列知识源配置弹窗。 */
function KnowledgeConfigModal({
  open,
  columns,
  onClose,
  onSave,
}: KnowledgeConfigModalProps) {
  return (
    <Modal
      open={open}
      title="知识源配置"
      width={880}
      destroyOnClose
      footer={
        <>
          <Button onClick={onClose}>关闭</Button>
          <Button type="primary" icon={<CheckCircle2 size={16} />} onClick={onSave}>
            保存配置
          </Button>
        </>
      }
      onCancel={onClose}
    >
      <div className="ai-request-process-box mb-4">
        当前启用：报名材料清单、退费政策、约课规则、老师答疑标准回复。低置信度与敏感费用规则会触发人工复核。
      </div>
      <DataTable<KnowledgeSourceItem>
        rowKey="id"
        columns={columns}
        dataSource={knowledgeSources}
        pagination={false}
        scroll={{ x: 870 }}
      />
    </Modal>
  );
}

export default KnowledgeConfigModal;
