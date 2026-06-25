import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Form, Input, Modal, Pagination, Tabs, Tag, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime } from "@/utils/date";
import {
  assignStudentOrderSuppliers,
  fetchStudentOrderSupplierAssignable,
  type StudentOrderSupplierAssignableGroup,
  type StudentOrderSupplierAssignableItem,
} from "@/api/students";
import "./index.css";

type StudentOrderSupplierAssignModalProps = {
  open: boolean;
  onClose: () => void;
  onAssigned?: () => void | Promise<void>;
};

type FormValues = {
  remark?: string;
};

type ProductPaginationState = {
  page: number;
  pageSize: number;
};

/**
 * Assign supplier product prices to eligible student orders by product group.
 */
function StudentOrderSupplierAssignModal({
  open,
  onClose,
  onAssigned,
}: StudentOrderSupplierAssignModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<FormValues>();
  const [keyword, setKeyword] = useState("");
  const [items, setItems] = useState<StudentOrderSupplierAssignableItem[]>([]);
  const [groups, setGroups] = useState<StudentOrderSupplierAssignableGroup[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [assignConfirmOpen, setAssignConfirmOpen] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [activeProductId, setActiveProductId] = useState<number>();
  const [paginationByProduct, setPaginationByProduct] = useState<Record<number, ProductPaginationState>>({});
  const [selectedByProduct, setSelectedByProduct] = useState<Record<number, number[]>>({});
  const [priceByProduct, setPriceByProduct] = useState<Record<number, number | undefined>>({});

  const activeGroup = useMemo(
    () => groups.find((group) => group.productId === activeProductId) || groups[0],
    [activeProductId, groups],
  );

  const tabItems = useMemo(() => (
    groups.map((group) => ({
      key: String(group.productId),
      label: (
        <span className="student-order-supplier-tab-label">
          <span className="student-order-supplier-tab-name">{group.productName || "未命名产品"}</span>
          <span className="student-order-supplier-tab-count">{group.orderCount}</span>
        </span>
      ),
    }))
  ), [groups]);

  const loadData = async (
    nextPage = page,
    nextPageSize = pageSize,
    nextKeyword = keyword,
    nextProductId = activeProductId,
  ) => {
    setLoading(true);
    try {
      const data = await fetchStudentOrderSupplierAssignable({
        keyword: nextKeyword.trim() || undefined,
        productId: nextProductId,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setGroups(data.groups);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
      setSelectedByProduct({});
      setActiveProductId(() => {
        if (nextProductId && data.groups.some((group) => group.productId === nextProductId)) {
          return nextProductId;
        }
        return data.groups[0]?.productId;
      });
      if (nextProductId) {
        setPaginationByProduct((previous) => ({
          ...previous,
          [nextProductId]: { page: data.page, pageSize: data.pageSize },
        }));
      }
      setPriceByProduct((previous) => {
        const next: Record<number, number | undefined> = {};
        data.groups.forEach((group) => {
          next[group.productId] = previous[group.productId] || group.priceOptions[0]?.id;
        });
        return next;
      });
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载可分配订单失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    form.resetFields();
    setKeyword("");
    setSelectedByProduct({});
    setPriceByProduct({});
    setPaginationByProduct({});
    setAssignConfirmOpen(false);
    setActiveProductId(undefined);
    void loadData(1, 10, "", undefined);
  }, [open]);

  const changeActiveProduct = (productId: number) => {
    setActiveProductId(productId);
    const pagination = paginationByProduct[productId] || { page: 1, pageSize };
    void loadData(pagination.page, pagination.pageSize, keyword, productId);
  };

  const search = () => {
    setPaginationByProduct({});
    void loadData(1, pageSize, keyword, activeProductId);
  };

  const closeMainModal = () => {
    setAssignConfirmOpen(false);
    onClose();
  };

  const openAssignConfirm = () => {
    if (!activeGroup) {
      messageApi.warning("暂无可分配供应商的订单");
      return;
    }
    const orderIds = selectedByProduct[activeGroup.productId] || [];
    if (!orderIds.length) {
      messageApi.warning("请选择当前产品需要分配供应商的订单");
      return;
    }
    form.resetFields();
    setAssignConfirmOpen(true);
  };

  const submit = async () => {
    if (!activeGroup) {
      messageApi.warning("暂无可分配供应商的订单");
      return;
    }
    const orderIds = selectedByProduct[activeGroup.productId] || [];
    if (!orderIds.length) {
      messageApi.warning("请选择当前产品需要分配供应商的订单");
      return;
    }
    const supplierProductPriceId = priceByProduct[activeGroup.productId];
    if (!supplierProductPriceId) {
      messageApi.warning("请选择供应商产品价格");
      return;
    }
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      const result = await assignStudentOrderSuppliers({
        assignments: [{
          productId: activeGroup.productId,
          supplierProductPriceId,
          orderIds,
        }],
        remark: values.remark,
      });
      if (result.assignedCount > 0) {
        messageApi.success(`已分配供应商 ${result.assignedCount} 单`);
        await onAssigned?.();
        setSelectedByProduct((previous) => ({ ...previous, [activeGroup.productId]: [] }));
        setAssignConfirmOpen(false);
        void loadData(page, pageSize, keyword, activeGroup.productId);
        return;
      }
      messageApi.warning(result.skippedItems[0]?.reason || "没有订单完成分配");
      void loadData(page, pageSize, keyword, activeGroup.productId);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "分配供应商失败");
    } finally {
      setSubmitting(false);
    }
  };

  const columns: TableColumnsType<StudentOrderSupplierAssignableItem> = [
    { title: "订单号", dataIndex: "orderNo", width: 170, fixed: "left" },
    {
      title: "学员",
      dataIndex: "studentName",
      width: 170,
      fixed: "left",
      render: (_, record) => (
        <StudentProfilePopover
          studentId={record.studentId}
          name={record.studentName}
          phone={record.phone}
          maskPhone
          idCardNo={record.idCardNo}
          certificateName={record.certificateName}
        />
      ),
    },
    {
      title: "证书",
      dataIndex: "certificateName",
      width: 180,
      render: (value) => value || "-",
    },
    {
      title: "订单金额",
      dataIndex: "amount",
      width: 120,
      render: (value) => formatCurrency(value),
    },
    {
      title: "实付金额",
      dataIndex: "paidAmount",
      width: 120,
      render: (value) => <span className="font-semibold text-emerald-600">{formatCurrency(value)}</span>,
    },
    {
      title: "当前供应商",
      dataIndex: "supplierNameSnapshot",
      width: 180,
      render: (_, record) => (
        record.supplierNameSnapshot ? (
          <div className="max-w-[180px]">
            <div className="truncate text-slate-800">{record.supplierNameSnapshot}</div>
            <div className="truncate text-xs text-slate-400">{record.supplierProductNameSnapshot || "-"}</div>
          </div>
        ) : <Tag>未分配</Tag>
      ),
    },
    {
      title: "生效时间",
      dataIndex: "effectiveAt",
      width: 170,
      render: (value) => formatDateTime(value),
    },
  ];

  return (
    <>
      {contextHolder}
      <Modal
        open={open}
        title="分配供应商"
        width={1120}
        onCancel={closeMainModal}
        onOk={openAssignConfirm}
        okText="分配"
        cancelText="取消"
      >
        <div className="space-y-4">
          <Alert
            showIcon
            type="info"
            message="仅展示产品已有供应商价格，且尚未提交供应商支出申请的订单。"
          />
          <div className="flex flex-col gap-2 md:flex-row">
            <Input
              allowClear
              placeholder="订单号 / 学员 / 手机号 / 产品"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={search}
            />
            <Button type="primary" onClick={search}>查询</Button>
          </div>

          {groups.length === 0 ? (
            <div className="rounded border border-dashed border-slate-300 py-10 text-center text-slate-500">
              暂无可分配供应商的订单
            </div>
          ) : activeGroup ? (
            <div className="space-y-3">
              <Tabs
                className="student-order-supplier-tabs"
                activeKey={String(activeGroup.productId)}
                items={tabItems}
                onChange={(key) => changeActiveProduct(Number(key))}
              />
              <DataTable<StudentOrderSupplierAssignableItem>
                rowKey="id"
                columns={columns}
                dataSource={items}
                loading={loading}
                pagination={false}
                rowSelection={{
                  selectedRowKeys: selectedByProduct[activeGroup.productId] || [],
                  onChange: (keys) => {
                    setSelectedByProduct((previous) => ({
                      ...previous,
                      [activeGroup.productId]: keys.map(Number),
                    }));
                  },
                }}
                scroll={{ x: 1120 }}
              />
            </div>
          ) : null}

          <Pagination
            current={page}
            pageSize={pageSize}
            total={total}
            showSizeChanger
            showTotal={(count) => `当前产品共 ${count} 条可分配订单`}
            onChange={(nextPage, nextPageSize) => void loadData(nextPage, nextPageSize, keyword, activeGroup?.productId)}
          />

        </div>
      </Modal>
      <Modal
        open={assignConfirmOpen}
        title="选择供应商"
        width={520}
        onCancel={() => setAssignConfirmOpen(false)}
        onOk={() => void submit()}
        okText="确认分配"
        cancelText="取消"
        confirmLoading={submitting}
      >
        {activeGroup ? (
          <Form form={form} layout="vertical">
            <Form.Item label="产品">
              <div className="rounded-[8px] bg-slate-50 px-3 py-2 text-sm text-slate-700">
                {activeGroup.productName || "未命名产品"}
                <span className="ml-2 text-xs text-slate-500">
                  已选择 {(selectedByProduct[activeGroup.productId] || []).length} 单
                </span>
              </div>
            </Form.Item>
            <Form.Item label="供应商产品价格" required>
              <Select
                showSearch
                placeholder="选择供应商产品价格"
                value={priceByProduct[activeGroup.productId]}
                onChange={(value) => {
                  setPriceByProduct((previous) => ({ ...previous, [activeGroup.productId]: Number(value) }));
                }}
                options={activeGroup.priceOptions.map((option) => ({
                  value: option.id,
                  label: `${option.supplierName} / ${formatCurrency(option.supplyPrice)}${option.priceUnit ? `/${option.priceUnit}` : ""}`,
                }))}
              />
            </Form.Item>
            <Form.Item name="remark" label="分配备注" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
              <Input.TextArea rows={3} placeholder="可填写本次分配原因或说明" />
            </Form.Item>
          </Form>
        ) : null}
      </Modal>
    </>
  );
}

export default StudentOrderSupplierAssignModal;
