import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Form, Input, InputNumber, Modal, Select as AntdSelect, Switch, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, textOrDash } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import { fetchProductSkuOptions, type ProductSkuOption } from "@/api/productSku";
import {
  createSystemOrderChannel,
  deleteSystemOrderChannel,
  fetchSystemOrderChannelDetail,
  fetchSystemOrderChannels,
  saveSystemOrderChannelPrices,
  updateSystemOrderChannel,
  type SystemOrderChannel,
} from "@/api/system";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";

type ChannelFormValues = {
  channelCode?: string;
  channelName: string;
  channelType: string;
  status: string;
  sort: number;
  remark?: string;
  productPrices: Array<{ productId: number; basePrice: number }>;
};

function SystemOrderChannelPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<SystemOrderChannel[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [channelType, setChannelType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [pageKey, setPageKey] = useState(0);
  const [detail, setDetail] = useState<SystemOrderChannel | null>(null);
  const [editing, setEditing] = useState<SystemOrderChannel | null>(null);
  const [form] = Form.useForm<ChannelFormValues>();
  const [products, setProducts] = useState<CourseProductOption[]>([]);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const loadProducts = async () => {
    try {
      const options = await fetchCourseProductOptions({ status: "ON_SHELF", page: 1, pageSize: 100 });
      setProducts(options.items);
    } catch {
      setProducts([]);
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchSystemOrderChannels({
        keyword: keyword || undefined,
        channelType,
        status,
        page: 1,
        pageSize: 10,
      });
      setItems(response.items);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载渠道列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    void loadProducts();
  }, [pageKey]);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      channelType: "NORMAL",
      status: "ACTIVE",
      sort: 0,
      productPrices: [],
    });
    setDrawerOpen(true);
  };

  const openEdit = async (record: SystemOrderChannel) => {
    setEditing(record);
    const detailData = await fetchSystemOrderChannelDetail(record.id);
    setDetail(detailData);
    form.setFieldsValue({
      channelCode: detailData.channelCode,
      channelName: detailData.channelName,
      channelType: detailData.channelType,
      status: detailData.status,
      sort: detailData.sort,
      remark: detailData.remark,
      productPrices: detailData.productPrices.map((item) => ({
        productId: item.productId,
        basePrice: Number(item.basePrice || 0),
      })),
    });
    setDrawerOpen(true);
  };

  const save = async () => {
    const values = await form.validateFields();
    try {
      const payload = {
        channelCode: editing ? editing.channelCode : values.channelCode,
        channelName: values.channelName,
        channelType: values.channelType,
        status: values.status,
        sort: values.sort,
        remark: values.remark,
        productPrices: values.productPrices || [],
      };
      if (editing) {
        await updateSystemOrderChannel(editing.id, payload);
        await saveSystemOrderChannelPrices(editing.id, values.productPrices || []);
        messageApi.success("渠道已保存");
      } else {
        await createSystemOrderChannel(payload);
        messageApi.success("渠道已创建");
      }
      setDrawerOpen(false);
      setEditing(null);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存渠道失败");
    }
  };

  const remove = (record: SystemOrderChannel) => {
    Modal.confirm({
      title: "删除渠道",
      content: `确认删除渠道【${record.channelName}】？`,
      okButtonProps: { danger: true },
      async onOk() {
        await deleteSystemOrderChannel(record.id);
        messageApi.success("渠道已删除");
        await loadData();
      },
    });
  };

  const columns: TableColumnsType<SystemOrderChannel> = useMemo(
    () => [
      { title: "渠道编码", dataIndex: "channelCode", fixed: "left", width: 160 },
      { title: "渠道名称", dataIndex: "channelName", width: 180 },
      { title: "渠道类型", dataIndex: "channelType", width: 120, render: textOrDash },
      { title: "状态", dataIndex: "status", width: 100, render: textOrDash },
      { title: "排序", dataIndex: "sort", width: 100 },
      { title: "底价数", dataIndex: "productPrices", width: 100, render: (value?: SystemOrderChannel["productPrices"]) => value?.length || 0 },
      { title: "备注", dataIndex: "remark", width: 220, render: textOrDash },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 160,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openEdit(record)}>
              编辑
            </Button>
            {!record.isSystem ? (
              <PermissionControl permission="system:order-channel:disable">
                <Button size="small" color="danger" variant="filled" onClick={() => remove(record)}>
                  删除
                </Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [products],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="渠道管理"
        actions={
          <Button type="primary" onClick={openCreate}>
            新增渠道
          </Button>
        }
      />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(() => setPageKey((value) => value + 1))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="渠道编码 / 渠道名称" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">渠道类型</label>
            <Select allowClear searchMode="off" value={channelType} onChange={setChannelType} options={[{ label: "普通渠道", value: "NORMAL" }, { label: "特殊渠道", value: "SPECIAL" }]} />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select allowClear searchMode="off" value={status} onChange={setStatus} options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={() => setPageKey((value) => value + 1)}>
            查询
          </Button>
          <Button onClick={() => { setKeyword(""); setChannelType(undefined); setStatus(undefined); setPageKey((value) => value + 1); }}>
            重置
          </Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<SystemOrderChannel>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: 1, pageSize: 10, total: items.length, showSizeChanger: false }}
          scroll={{ x: 1200 }}
        />
      </div>
      <Drawer
        title={editing ? "编辑渠道" : "新增渠道"}
        open={drawerOpen}
        width={860}
        onClose={() => setDrawerOpen(false)}
        destroyOnClose
      >
        <Form form={form} layout="vertical" onFinish={save} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {!editing ? (
              <Form.Item name="channelCode" label="渠道编码" rules={[{ required: true, message: "请输入渠道编码" }]}>
                <Input placeholder="请输入渠道编码" />
              </Form.Item>
            ) : null}
            <Form.Item name="channelName" label="渠道名称" rules={[{ required: true, message: "请输入渠道名称" }]}>
              <Input placeholder="请输入渠道名称" />
            </Form.Item>
            <Form.Item name="channelType" label="渠道类型" rules={[{ required: true, message: "请选择渠道类型" }]}>
              <Select searchMode="off" options={[{ label: "普通渠道", value: "NORMAL" }, { label: "特殊渠道", value: "SPECIAL" }]} />
            </Form.Item>
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
            </Form.Item>
            <Form.Item name="sort" label="排序">
              <InputNumber className="w-full" />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注">
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.List name="productPrices">
            {(fields, { add, remove }) => (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="font-medium text-slate-700">产品底价</div>
                  <Button onClick={() => add({ basePrice: 0 })}>添加产品</Button>
                </div>
                {fields.map((field) => (
                  <div key={field.key} className="grid grid-cols-1 gap-3 rounded border border-slate-200 p-3 md:grid-cols-[1fr_180px_80px]">
                    <Form.Item {...field} name={[field.name, "productId"]} label="产品" rules={[{ required: true, message: "请选择产品" }]}>
                      <AntdSelect
                        showSearch
                        optionFilterProp="label"
                        options={products.map((item) => ({ label: `${item.productName} (${item.productCode})`, value: item.id }))}
                      />
                    </Form.Item>
                    <Form.Item {...field} name={[field.name, "basePrice"]} label="底价" rules={[{ required: true, message: "请输入底价" }]}>
                      <InputNumber className="w-full" min={0} step={0.01} />
                    </Form.Item>
                    <div className="flex items-end">
                      <Button danger onClick={() => remove(field.name)}>
                        移除
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Form.List>
          <div className="flex justify-end gap-3">
            <Button onClick={() => setDrawerOpen(false)}>取消</Button>
            <Button type="primary" htmlType="submit">
              保存
            </Button>
          </div>
        </Form>
      </Drawer>
    </div>
  );
}

export default SystemOrderChannelPage;
