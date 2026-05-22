import { useEffect, useState } from "react";
import {
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import {
  createEducationSite,
  deleteEducationSite,
  fetchEducationSites,
  updateEducationSite,
  type CommonStatus,
  type EducationSiteItem,
  type EducationSitePayload,
} from "@/api/booking";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  status?: CommonStatus;
};

const STATUS_LABELS: Record<CommonStatus, string> = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

const STATUS_OPTIONS = [
  { label: "启用", value: "ACTIVE" },
  { label: "停用", value: "DISABLED" },
];

/**
 * Manage education teaching sites inside system settings.
 */
function SiteManagementPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm<FilterValues>();
  const [siteForm] = Form.useForm<EducationSitePayload>();
  const [items, setItems] = useState<EducationSiteItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingItem, setEditingItem] = useState<EducationSiteItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  async function loadSites(nextPage = page, nextPageSize = pageSize) {
    const values = filterForm.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchEducationSites({
        keyword: values.keyword?.trim(),
        status: values.status,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "站点列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadSites(1, pageSize);
  }, []);

  function openCreateModal() {
    setEditingItem(null);
    siteForm.setFieldsValue({ status: "ACTIVE", sort: 0 });
    setModalOpen(true);
  }

  function openEditModal(record: EducationSiteItem) {
    setEditingItem(record);
    siteForm.setFieldsValue({
      siteCode: record.siteCode,
      siteName: record.siteName,
      contactPerson: record.contactPerson,
      contactPhone: record.contactPhone,
      address: record.address,
      capacity: record.capacity,
      sort: record.sort,
      status: record.status,
      remark: record.remark,
    });
    setModalOpen(true);
  }

  async function submitSite() {
    setSaving(true);
    try {
      const values = await siteForm.validateFields();
      if (editingItem) {
        await updateEducationSite(editingItem.id, values);
      } else {
        await createEducationSite(values);
      }
      messageApi.success("站点已保存");
      setModalOpen(false);
      setEditingItem(null);
      void loadSites(editingItem ? page : 1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存站点失败");
    } finally {
      setSaving(false);
    }
  }

  async function removeSite(record: EducationSiteItem) {
    try {
      await deleteEducationSite(record.id);
      messageApi.success("站点已删除");
      void loadSites(1, pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "删除站点失败");
    }
  }

  const columns: TableColumnsType<EducationSiteItem> = [
    { title: "站点名称", dataIndex: "siteName", width: 180 },
    { title: "站点编码", dataIndex: "siteCode", width: 150 },
    { title: "联系人", dataIndex: "contactPerson", width: 120, render: (value) => value || "-" },
    { title: "联系电话", dataIndex: "contactPhone", width: 140, render: (value) => value || "-" },
    { title: "地址", dataIndex: "address", width: 260, render: (value) => value || "-" },
    { title: "容量", dataIndex: "capacity", width: 90, render: (value) => value ?? "-" },
    { title: "排序", dataIndex: "sort", width: 80 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: CommonStatus) => (
        <Tag color={value === "ACTIVE" ? "green" : "default"}>{STATUS_LABELS[value]}</Tag>
      ),
    },
    { title: "更新时间", dataIndex: "updatedAt", width: 170, render: (value) => formatDateTime(value) },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:site:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEditModal(record)}>
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="settings:site:delete">
            <Popconfirm title="确认删除该站点？" onConfirm={() => removeSite(record)}>
              <Button size="small" color="danger" variant="filled">
                删除
              </Button>
            </Popconfirm>
          </PermissionControl>
        </div>
      ),
    },
  ];

  function search() {
    void loadSites(1, pageSize);
  }

  function resetSearch() {
    filterForm.resetFields();
    void loadSites(1, pageSize);
  }

  return (
    <div>
      {contextHolder}
      <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="text-base font-semibold text-slate-900">站点管理</div>
          <div className="mt-1 text-xs text-slate-500">维护排课可选择的教学站点、地址、容量和启停状态</div>
        </div>
        <PermissionControl permission="settings:site:create">
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>
            新增站点
          </Button>
        </PermissionControl>
      </div>

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="站点名称 / 编码 / 联系人 / 地址" />
          </Form.Item>
          <Form.Item name="status" label="状态" className="mb-0">
            <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
          </Form.Item>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" icon={<SearchOutlined />} onClick={search}>
            查询
          </Button>
          <Button icon={<ReloadOutlined />} onClick={resetSearch}>
            重置
          </Button>
        </div>
      </Form>

      <div className="prototype-table-card">
        <DataTable<EducationSiteItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => {
            void loadSites(pagination.current || 1, pagination.pageSize || 10);
          }}
        />
      </div>

      <Modal
        title={editingItem ? "编辑站点" : "新增站点"}
        open={modalOpen}
        confirmLoading={saving}
        onOk={submitSite}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        destroyOnHidden
      >
        <Form form={siteForm} layout="vertical" initialValues={{ status: "ACTIVE", sort: 0 }} onKeyDown={submitOnEnter(submitSite)}>
          <Form.Item name="siteName" label="站点名称" rules={[{ required: true, message: "请输入站点名称" }, { max: 128, message: "站点名称不能超过128个字符" }]}>
            <Input placeholder="请输入站点名称" />
          </Form.Item>
          <Form.Item name="siteCode" label="站点编码" rules={[{ required: true, message: "请输入站点编码" }, { max: 64, message: "站点编码不能超过64个字符" }]}>
            <Input placeholder="例如 CQ_YB_001" />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="contactPerson" label="联系人" rules={[{ max: 64, message: "联系人不能超过64个字符" }]}>
              <Input placeholder="请输入联系人" />
            </Form.Item>
            <Form.Item name="contactPhone" label="联系电话" rules={[{ max: 32, message: "联系电话不能超过32个字符" }]}>
              <Input placeholder="请输入联系电话" />
            </Form.Item>
          </div>
          <Form.Item name="address" label="站点地址" rules={[{ max: 255, message: "站点地址不能超过255个字符" }]}>
            <Input placeholder="请输入站点地址" />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Form.Item name="capacity" label="容量">
              <InputNumber min={0} max={100000} className="w-full" />
            </Form.Item>
            <Form.Item name="sort" label="排序" rules={[{ required: true, message: "请输入排序" }]}>
              <InputNumber min={0} max={100000} className="w-full" />
            </Form.Item>
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select options={STATUS_OPTIONS} />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default SiteManagementPage;
