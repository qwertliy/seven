import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Empty, message, type TableColumnsType } from "antd";
import {
  fetchCOrderApprovalHistory,
  type COrderApprovalItem,
  type COrderItem,
} from "@/api/crm";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import DataTable from "@/components/DataTable";
import { formatDateTime } from "@/utils/date";

type OrderApprovalHistoryDrawerProps = {
  open: boolean;
  order: COrderItem | null;
  onClose: () => void;
};

/**
 * Render all approval instances related to one C-end order.
 */
function OrderApprovalHistoryDrawer({
  open,
  order,
  onClose,
}: OrderApprovalHistoryDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<COrderApprovalItem[]>([]);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();

  useEffect(() => {
    if (!open || !order?.id) {
      return;
    }
    let active = true;
    setLoading(true);
    void fetchCOrderApprovalHistory(order.id)
      .then((response) => {
        if (active) {
          setItems(response.items);
        }
      })
      .catch((error) => {
        if (active) {
          setItems([]);
          messageApi.error(error instanceof Error ? error.message : "加载订单审批记录失败");
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [messageApi, open, order?.id]);

  const columns: TableColumnsType<COrderApprovalItem> = useMemo(
    () => [
      { title: "审批类型", dataIndex: "bizTypeLabel", width: 150, render: (value?: string) => value || "-" },
      {
        title: "审批标题",
        dataIndex: "title",
        width: 260,
        ellipsis: true,
        render: (value?: string) => value || "-",
      },
      {
        title: "审批状态",
        dataIndex: "status",
        width: 120,
        render: (value: string) => <ApprovalStatusTag status={value} />,
      },
      { title: "当前节点", dataIndex: "currentNodeName", width: 140, render: (value?: string) => value || "-" },
      { title: "提交时间", dataIndex: "submittedAt", width: 170, render: formatDateTime },
      {
        title: "操作",
        key: "actions",
        width: 100,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setApprovalInstanceId(record.id)}
            >
              查看
            </Button>
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <>
      {contextHolder}
      <Drawer
        open={open}
        width={860}
        title={order ? `订单审批记录：${order.orderNo}` : "订单审批记录"}
        onClose={onClose}
        destroyOnHidden
      >
        {items.length === 0 && !loading ? (
          <Empty description="暂无订单相关审批" />
        ) : (
          <DataTable<COrderApprovalItem>
            rowKey="id"
            className="prototype-ant-table"
            columns={columns}
            dataSource={items}
            loading={loading}
            pagination={false}
            scroll={{ x: 940 }}
          />
        )}
      </Drawer>
      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
    </>
  );
}

export default OrderApprovalHistoryDrawer;
