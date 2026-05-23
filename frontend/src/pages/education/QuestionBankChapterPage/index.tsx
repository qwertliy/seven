import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Space, Switch, message, type TableColumnsType } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  createQuestionBankChapter,
  deleteQuestionBankChapter,
  fetchQuestionBankTree,
  updateQuestionBankChapter,
  type QuestionBankChapterItem,
  type QuestionBankTreeItem,
} from "@/api/questionBank";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FormValues = {
  subjectId?: number;
  chapterName?: string;
  sort?: number;
  isTry?: boolean;
  isSprint?: boolean;
  status?: "ACTIVE" | "DISABLED";
  remark?: string;
};

type SearchValues = {
  keyword?: string;
  status?: "ACTIVE" | "DISABLED";
};

type ChapterRow = QuestionBankChapterItem & {
  subjectName: string;
};

const STATUS_LABELS = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

function statusTag(status: "ACTIVE" | "DISABLED") {
  return <StatusTag variant={status === "ACTIVE" ? "success" : "danger"} label={STATUS_LABELS[status]} />;
}

/** Render the question chapter management page. */
function QuestionBankChapterPage() {
  const [filterForm] = Form.useForm<SearchValues>();
  const [modalForm] = Form.useForm<FormValues>();
  const [tree, setTree] = useState<QuestionBankTreeItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingItem, setEditingItem] = useState<QuestionBankChapterItem | null>(null);
  const [open, setOpen] = useState(false);

  const rows = useMemo<ChapterRow[]>(
    () =>
      tree.flatMap((bank) =>
        bank.subjects.flatMap((subject) =>
          subject.chapters.map((chapter) => ({
            ...chapter,
            subjectName: subject.subjectName || "基础题库",
          })),
        ),
      ),
    [tree],
  );
  const keyword = Form.useWatch("keyword", filterForm);
  const status = Form.useWatch("status", filterForm);
  const subjectOptions = useMemo(
    () =>
      tree.flatMap((bank) =>
        bank.subjects.map((subject) => ({
          label: subject.subjectName,
          value: subject.id,
        })),
      ),
    [tree],
  );
  const filteredRows = useMemo(
    () =>
      rows.filter((item) => {
        const keywordText = keyword?.trim();
        const hitKeyword =
          !keywordText ||
          item.chapterName.includes(keywordText) ||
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

  const columns = useMemo<TableColumnsType<ChapterRow>>(
    () => [
      { title: "所属科目", dataIndex: "subjectName", width: 220 },
      { title: "章节名称", dataIndex: "chapterName", width: 240 },
      { title: "排序", dataIndex: "sort", width: 90 },
      {
        title: "试练",
        dataIndex: "isTry",
        width: 90,
        render: (value) => <StatusTag variant={value ? "success" : "danger"} label={value ? "是" : "否"} />,
      },
      {
        title: "冲刺",
        dataIndex: "isSprint",
        width: 90,
        render: (value) => <StatusTag variant={value ? "success" : "danger"} label={value ? "是" : "否"} />,
      },
      { title: "状态", dataIndex: "status", width: 90, render: (value) => statusTag(value as "ACTIVE" | "DISABLED") },
      { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 140,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="education:question-bank:chapter:update">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => {
                  setEditingItem(record);
                  setOpen(true);
                  modalForm.setFieldsValue({
                    subjectId: record.subjectId,
                    chapterName: record.chapterName,
                    sort: record.sort,
                    isTry: record.isTry,
                    isSprint: record.isSprint,
                    status: record.status,
                    remark: record.remark,
                  });
                }}
              >
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:question-bank:chapter:delete">
              <Button
                size="small"
                color="danger"
                variant="filled"
                onClick={() => {
                  Modal.confirm({
                    title: "删除章节",
                    content: `确认删除章节「${record.chapterName}」吗？`,
                    okText: "删除",
                    okButtonProps: { danger: true },
                    cancelText: "取消",
                    onOk: async () => {
                      await deleteQuestionBankChapter(record.id);
                      message.success("章节已删除");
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
    if (!values.subjectId) {
      message.warning("请选择科目");
      return;
    }
    setSaving(true);
    try {
      if (editingItem) {
        await updateQuestionBankChapter(editingItem.id, {
          subjectId: values.subjectId,
          chapterName: values.chapterName || "",
          sort: values.sort,
          isTry: values.isTry,
          isSprint: values.isSprint,
          status: values.status || "ACTIVE",
          remark: values.remark,
        });
        message.success("章节已更新");
      } else {
        const subject = tree.flatMap((bank) => bank.subjects).find((item) => item.id === values.subjectId);
        if (!subject) {
          message.warning("未找到可用科目");
          return;
        }
        await createQuestionBankChapter(subject.bankId, {
          subjectId: values.subjectId,
          chapterName: values.chapterName || "",
          sort: values.sort,
          isTry: values.isTry,
          isSprint: values.isSprint,
          status: values.status || "ACTIVE",
          remark: values.remark,
        });
        message.success("章节已创建");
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

  const modalSubjectOptions = useMemo(
    () =>
      tree.flatMap((bank) =>
        bank.subjects.map((subject) => ({
          label: subject.subjectName,
          value: subject.id,
        })),
      ),
    [tree],
  );

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="章节管理"
        actions={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void loadTree()} loading={loading}>
              刷新
            </Button>
            <PermissionControl permission="education:question-bank:chapter:create">
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => {
                  setEditingItem(null);
                  setOpen(true);
                  modalForm.setFieldsValue({
                    subjectId: tree[0]?.subjects[0]?.id,
                    status: "ACTIVE",
                    isTry: false,
                    isSprint: false,
                    sort: 0,
                  });
                }}
              >
                新增章节
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="prototype-filter-card">
        <Form form={filterForm} layout="vertical">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="keyword" label="关键词">
              <Input placeholder="章节名称、科目名称" allowClear />
            </Form.Item>
            <Form.Item name="subjectId" label="科目">
              <Select options={subjectOptions} placeholder="全部科目" searchMode="local" allowClear />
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
        </Form>
      </div>

      <DataTable<ChapterRow>
        rowKey="id"
        columns={columns}
        dataSource={filteredRows}
        pagination={false}
      />

      <Modal
        open={open}
        title={editingItem ? "编辑章节" : "新增章节"}
        onCancel={() => setOpen(false)}
        onOk={() => void submit()}
        confirmLoading={saving}
        width={720}
        destroyOnClose
      >
        <Form form={modalForm} layout="vertical" initialValues={{ status: "ACTIVE", sort: 0, isTry: false, isSprint: false }}>
          <Form.Item name="subjectId" label="科目" rules={[{ required: true, message: "请选择科目" }]}>
            <Select options={modalSubjectOptions} placeholder="请选择科目" searchMode="local" />
          </Form.Item>
          <Form.Item name="chapterName" label="章节名称" rules={[{ required: true, message: "请输入章节名称" }]}>
            <Input />
          </Form.Item>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Form.Item name="sort" label="排序">
              <InputNumber className="w-full" />
            </Form.Item>
            <Form.Item name="isTry" label="试练" valuePropName="checked">
              <Switch />
            </Form.Item>
            <Form.Item name="isSprint" label="冲刺" valuePropName="checked">
              <Switch />
            </Form.Item>
          </div>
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

export default QuestionBankChapterPage;
