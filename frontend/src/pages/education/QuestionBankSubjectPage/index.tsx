import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Space, message, type TableColumnsType } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  createQuestionBankSubject,
  deleteQuestionBankSubject,
  fetchQuestionBankTree,
  updateQuestionBankSubject,
  type QuestionBankSubjectItem,
  type QuestionBankTreeItem,
} from "@/api/questionBank";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FormValues = {
  subjectName?: string;
  sort?: number;
  status?: "ACTIVE" | "DISABLED";
  remark?: string;
};

type SearchValues = {
  keyword?: string;
  status?: "ACTIVE" | "DISABLED";
};

const STATUS_LABELS = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

function statusTag(status: "ACTIVE" | "DISABLED") {
  return <StatusTag variant={status === "ACTIVE" ? "success" : "danger"} label={STATUS_LABELS[status]} />;
}

/** Render the question subject management page. */
function QuestionBankSubjectPage() {
  const [filterForm] = Form.useForm<SearchValues>();
  const [modalForm] = Form.useForm<FormValues>();
  const [tree, setTree] = useState<QuestionBankTreeItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingItem, setEditingItem] = useState<QuestionBankSubjectItem | null>(null);
  const [open, setOpen] = useState(false);

  const rows = useMemo<QuestionBankSubjectItem[]>(
    () => tree.flatMap((bank) => bank.subjects.map((subject) => ({ ...subject }))),
    [tree],
  );
  const keyword = Form.useWatch("keyword", filterForm);
  const status = Form.useWatch("status", filterForm);
  const filteredRows = useMemo(
    () =>
      rows.filter((item) => {
        const keywordText = keyword?.trim();
        const hitKeyword =
          !keywordText ||
          item.subjectName.includes(keywordText) ||
          String(item.sort).includes(keywordText);
        const hitStatus = !status || item.status === status;
        return hitKeyword && hitStatus;
      }),
    [keyword, rows, status],
  );

  async function loadTree() {
    setLoading(true);
    try {
      const data = await fetchQuestionBankTree();
      setTree(data);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题库加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTree();
  }, []);

  const columns = useMemo<TableColumnsType<QuestionBankSubjectItem>>(
    () => [
      { title: "科目名称", dataIndex: "subjectName", width: 240 },
      { title: "排序", dataIndex: "sort", width: 90 },
      { title: "状态", dataIndex: "status", width: 90, render: (value) => statusTag(value as "ACTIVE" | "DISABLED") },
      { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 140,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="education:question-bank:subject:update">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => {
                  setEditingItem(record);
                  setOpen(true);
                  modalForm.setFieldsValue({ subjectName: record.subjectName, sort: record.sort, status: record.status, remark: record.remark });
                }}
              >
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:question-bank:subject:delete">
              <Button
                size="small"
                color="danger"
                variant="filled"
                onClick={() => {
                  Modal.confirm({
                    title: "删除科目",
                    content: `确认删除科目「${record.subjectName}」吗？`,
                    okText: "删除",
                    okButtonProps: { danger: true },
                    cancelText: "取消",
                    onOk: async () => {
                      await deleteQuestionBankSubject(record.id);
                      message.success("科目已删除");
                      void loadTree();
                    },
                  });
                }}
              >
                删除
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    [modalForm],
  );

  async function submit() {
    const values = await modalForm.validateFields();
    setSaving(true);
    try {
      if (editingItem) {
        await updateQuestionBankSubject(editingItem.id, {
          subjectName: values.subjectName || "",
          sort: values.sort,
          status: values.status || "ACTIVE",
          remark: values.remark,
        });
        message.success("科目已更新");
      } else {
        const bank = tree[0];
        if (!bank) {
          message.warning("未找到可用科目归属");
          return;
        }
        await createQuestionBankSubject(bank.id, {
          subjectName: values.subjectName || "",
          sort: values.sort,
          status: values.status || "ACTIVE",
          remark: values.remark,
        });
        message.success("科目已创建");
      }
      setOpen(false);
      setEditingItem(null);
      modalForm.resetFields();
      void loadTree();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="科目管理"
        actions={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void loadTree()} loading={loading}>
              刷新
            </Button>
            <PermissionControl permission="education:question-bank:subject:create">
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => {
                  setEditingItem(null);
                  setOpen(true);
                  modalForm.setFieldsValue({
                    status: "ACTIVE",
                    sort: 0,
                  });
                }}
              >
                新增科目
              </Button>
            </PermissionControl>
          </Space>
        }
      />
      <div className="prototype-filter-card">
        <Form form={filterForm} layout="vertical" onFinish={() => void loadTree()}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="keyword" label="关键词">
              <Input placeholder="科目名称" allowClear />
            </Form.Item>
            <Form.Item name="status" label="状态">
              <Select
                options={[
                  { label: "全部", value: undefined },
                  { label: "启用", value: "ACTIVE" },
                  { label: "停用", value: "DISABLED" },
                ]}
                placeholder="全部状态"
                searchMode="off"
                allowClear
              />
            </Form.Item>
          </div>
          <div className="flex justify-end gap-2">
            <Button icon={<ReloadOutlined />} onClick={() => filterForm.submit()}>
              查询
            </Button>
            <Button
              onClick={() => {
                filterForm.resetFields();
              }}
            >
              重置
            </Button>
          </div>
        </Form>
      </div>
      <DataTable<QuestionBankSubjectItem>
        rowKey="id"
        columns={columns}
        dataSource={filteredRows}
        pagination={false}
      />
      <Modal
        open={open}
        title={editingItem ? "编辑科目" : "新增科目"}
        onCancel={() => setOpen(false)}
        onOk={() => void submit()}
        confirmLoading={saving}
        destroyOnClose
      >
        <Form form={modalForm} layout="vertical" initialValues={{ status: "ACTIVE", sort: 0 }}>
          <Form.Item name="subjectName" label="科目名称" rules={[{ required: true, message: "请输入科目名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="sort" label="排序">
            <InputNumber className="w-full" />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select
              options={[
                { label: "启用", value: "ACTIVE" },
                { label: "停用", value: "DISABLED" },
              ]}
              searchMode="off"
            />
          </Form.Item>
          <Form.Item name="remark" label="备注">
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default QuestionBankSubjectPage;
