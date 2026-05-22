import { useEffect, useState } from "react";
import { Descriptions, Drawer, Empty, Space, Tag, Typography, message } from "antd";
import DataTable from "@/components/DataTable";
import {
  fetchFireOperatorSyncTasks,
  type FireOperatorSyncTask,
  type LifecycleStudent,
  type PagedResponse,
} from "@/api/educationLifecycle";
import { formatDateTime } from "@/utils/date";

type SyncTaskHistoryDrawerProps = {
  open: boolean;
  record: LifecycleStudent | null;
  onClose: () => void;
};

const STATUS_COLOR: Record<string, string> = {
  PENDING: "default",
  RUNNING: "processing",
  SUCCESS: "success",
  FAILED: "error",
};

/** Format one JSON object for compact troubleshooting display. */
function formatJson(value?: Record<string, unknown>) {
  if (!value || Object.keys(value).length === 0) return "-";
  return JSON.stringify(value, null, 2);
}

/** Render station sync task history for a lifecycle order. */
function SyncTaskHistoryDrawer({ open, record, onClose }: SyncTaskHistoryDrawerProps) {
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<PagedResponse<FireOperatorSyncTask>>({
    items: [],
    page: 1,
    pageSize: 10,
    total: 0,
  });
  const [selected, setSelected] = useState<FireOperatorSyncTask | null>(null);

  const loadData = async (nextPage = 1, nextPageSize = data.pageSize) => {
    if (!record) return;
    setLoading(true);
    try {
      const result = await fetchFireOperatorSyncTasks(record.orderId || record.id, {
        page: nextPage,
        pageSize: nextPageSize,
      });
      setData(result);
      setSelected((current) => current || result.items[0] || null);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "同步记录加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    setSelected(null);
    void loadData(1, 10);
  }, [open, record?.id]);

  return (
    <Drawer title="同步记录" open={open} onClose={onClose} width={980} destroyOnClose>
      <div className="space-y-4">
        <Descriptions size="small" bordered column={2}>
          <Descriptions.Item label="学员">{record?.studentName || "-"}</Descriptions.Item>
          <Descriptions.Item label="订单号">{record?.orderNo || "-"}</Descriptions.Item>
        </Descriptions>
        <DataTable<FireOperatorSyncTask>
          rowKey="id"
          size="small"
          loading={loading}
          columns={[
            { title: "任务", dataIndex: "taskTypeName", width: 150, render: (value, row) => value || row.taskType },
            {
              title: "状态",
              dataIndex: "taskStatus",
              width: 100,
              render: (value) => <Tag color={STATUS_COLOR[value] || "default"}>{value}</Tag>,
            },
            { title: "说明", dataIndex: "remark", width: 220, render: (value, row) => value || row.errorMessage || "-" },
            { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
            { title: "完成时间", dataIndex: "finishedAt", width: 170, render: (value) => formatDateTime(value) },
          ]}
          dataSource={data.items}
          onRow={(row) => ({
            onClick: () => setSelected(row),
          })}
          pagination={{
            current: data.page,
            pageSize: data.pageSize,
            total: data.total,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条`,
            onChange: (nextPage, nextPageSize) => loadData(nextPage, nextPageSize),
          }}
        />
        {selected ? (
          <div className="rounded border border-slate-200 bg-slate-50 p-3">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <span className="font-semibold text-slate-900">任务详情</span>
              <Tag color={STATUS_COLOR[selected.taskStatus] || "default"}>{selected.taskStatus}</Tag>
              {selected.errorType ? <Tag color="error">{selected.errorType}</Tag> : null}
            </div>
            <Descriptions size="small" bordered column={2} className="mb-3">
              <Descriptions.Item label="任务类型">{selected.taskTypeName || selected.taskType}</Descriptions.Item>
              <Descriptions.Item label="任务ID">{selected.id}</Descriptions.Item>
              <Descriptions.Item label="开始时间">{formatDateTime(selected.startedAt)}</Descriptions.Item>
              <Descriptions.Item label="结束时间">{formatDateTime(selected.finishedAt)}</Descriptions.Item>
              <Descriptions.Item label="错误信息" span={2}>{selected.errorMessage || "-"}</Descriptions.Item>
            </Descriptions>
            <Space direction="vertical" className="w-full" size="middle">
              <div>
                <div className="mb-2 text-sm font-semibold text-slate-700">请求摘要</div>
                <Typography.Text code className="block max-h-56 overflow-auto whitespace-pre-wrap break-all bg-white p-3">
                  {formatJson(selected.requestPayload)}
                </Typography.Text>
              </div>
              <div>
                <div className="mb-2 text-sm font-semibold text-slate-700">响应摘要</div>
                <Typography.Text code className="block max-h-80 overflow-auto whitespace-pre-wrap break-all bg-white p-3">
                  {formatJson(selected.responseSummary)}
                </Typography.Text>
              </div>
            </Space>
          </div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无同步记录" />
        )}
      </div>
    </Drawer>
  );
}

export default SyncTaskHistoryDrawer;
