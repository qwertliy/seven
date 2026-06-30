import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Col,
  Form,
  Input,
  InputNumber,
  Modal,
  Row,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import {
  createPost,
  deletePost,
  fetchPosts,
  updatePost,
  type PostItem,
} from "@/api/auth";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import "@/styles/common.css";
import Select from "@/components/Select";

type PostModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; post: PostItem }
  | { type: "delete"; post: PostItem };

function PostFormModal({
  mode,
  post,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  post?: PostItem;
  onClose: () => void;
  onSaved: (saved: PostItem) => void;
}) {
  const [form] = Form.useForm();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      const payload = {
        name: values.name.trim(),
        sort: values.sort ?? 0,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      const result =
        mode === "create"
          ? await createPost({ ...payload, code: values.code.trim() })
          : await updatePost(post!.id, payload);
      onSaved(result);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      form.setFields([
        {
          name: "name",
          errors: [err instanceof Error ? err.message : "保存失败"],
        },
      ]);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Modal
      open
      title={mode === "create" ? "新增岗位" : "编辑岗位"}
      onCancel={onClose}
      width={520}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={mode === "create" ? "auth:post:create" : "auth:post:update"}>
            <Button type="primary" loading={isSaving} onClick={handleSubmit}>
              确认保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          code: post?.code ?? "",
          name: post?.name ?? "",
          sort: post?.sort ?? 0,
          status: post?.status ?? "ACTIVE",
          remark: post?.remark ?? "",
        }}
      >
        <Row gutter={16}>
          {mode === "create" && (
            <Col xs={24} md={12}>
              <Form.Item
                name="code"
                label="岗位编码"
                rules={[{ required: true, message: "岗位编码不能为空" }]}
              >
                <Input placeholder="如：RECRUIT_ADVISOR" />
              </Form.Item>
            </Col>
          )}
          <Col xs={24} md={mode === "create" ? 12 : 24}>
            <Form.Item
              name="name"
              label="岗位名称"
              rules={[{ required: true, message: "岗位名称不能为空" }]}
            >
              <Input placeholder="请输入岗位名称" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="sort" label="排序">
              <InputNumber style={{ width: "100%" }} min={0} />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="status" label="状态">
              <Select
                searchMode="off"
                options={[
                  { value: "ACTIVE", label: "启用" },
                  { value: "DISABLED", label: "禁用" },
                ]}
              />
            </Form.Item>
          </Col>
        </Row>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={3} placeholder="岗位职责或使用说明（选填）" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function PostPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [keyword, setKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [posts, setPosts] = useState<PostItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [modal, setModal] = useState<PostModalState>({ type: "none" });
  const [isDeleting, setIsDeleting] = useState(false);
  const [page, setPage] = useState(1);

  useEffect(() => {
    async function loadData() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const data = await fetchPosts();
        setPosts(data);
      } catch (err) {
        setErrorMessage(
          err instanceof Error ? err.message : "岗位数据加载失败"
        );
      } finally {
        setIsLoading(false);
      }
    }
    loadData();
  }, []);

  const filteredPosts = useMemo(() => {
    return posts
      .filter((item) => {
        const matcher = keyword.trim();
        if (
          matcher &&
          !item.name.includes(matcher) &&
          !item.code.includes(matcher)
        ) {
          return false;
        }
        if (statusFilter && item.status !== statusFilter) return false;
        return true;
      })
      .slice()
      .sort((a, b) => a.sort - b.sort || a.id - b.id);
  }, [keyword, posts, statusFilter]);

  const columns: TableColumnsType<PostItem> = [
    { title: "岗位名称", dataIndex: "name", width: 180 },
    {
      title: "岗位编码",
      dataIndex: "code",
      width: 180,
      render: (value: string) => <span className="text-muted">{value}</span>,
    },
    { title: "排序", dataIndex: "sort", width: 100 },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => (
        <StatusTag
          variant={value === "ACTIVE" ? "success" : "warning"}
          label={value === "ACTIVE" ? "启用" : "禁用"}
        />
      ),
    },
    {
      title: "备注",
      dataIndex: "remark",
      render: (value?: string) => value || "-",
    },
    {
      title: "操作",
      key: "actions",
      width: 160,
      fixed: "right",
      render: (_, row) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="auth:post:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setModal({ type: "edit", post: row })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:post:delete">
            <Button
              size="small"
              color="danger"
              variant="filled"
              onClick={() => setModal({ type: "delete", post: row })}
            >
              删除
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  function handleSaved(saved: PostItem) {
    setPosts((prev) => {
      const idx = prev.findIndex((item) => item.id === saved.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = saved;
        return next;
      }
      return [...prev, saved];
    });
    setModal({ type: "none" });
    messageApi.success(
      modal.type === "create" ? "岗位创建成功" : "岗位保存成功"
    );
  }

  async function handleDeleteConfirm() {
    if (modal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deletePost(modal.post.id);
      setPosts((prev) => prev.filter((item) => item.id !== modal.post.id));
      setModal({ type: "none" });
      messageApi.success("岗位已删除");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="岗位管理"
        actions={
          <PermissionControl permission="auth:post:create">
            <Button
              type="primary"
              icon={<i className="bi bi-plus-lg" />}
              onClick={() => setModal({ type: "create" })}
            >
              新增岗位
            </Button>
          </PermissionControl>
        }
      />

      <div className="prototype-filter-card">
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-9 gap-3 items-end">
          <div className="xl:col-span-4">
            <label className="prototype-filter-label">岗位名称 / 编码</label>
            <Input
              placeholder="请输入岗位名称或编码"
              allowClear
              value={keyword}
              onChange={(event) => {
                setKeyword(event.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="xl:col-span-2">
            <label className="prototype-filter-label">状态</label>
            <Select
              searchMode="off"
              placeholder="全部状态"
              allowClear
              value={statusFilter || undefined}
              onChange={(value) => {
                setStatusFilter(value ?? "");
                setPage(1);
              }}
              options={[
                { value: "ACTIVE", label: "启用" },
                { value: "DISABLED", label: "禁用" },
              ]}
            />
          </div>
          <div className="xl:col-span-3">
            <label className="prototype-filter-label">操作</label>
            <Space size={8} wrap>
              <Button type="primary" onClick={() => setPage(1)}>
                <i className="bi bi-search" /> 查询
              </Button>
              <Button
                onClick={() => {
                  setKeyword("");
                  setStatusFilter("");
                  setPage(1);
                }}
              >
                重置
              </Button>
            </Space>
          </div>
        </div>
      </div>

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      <div className="prototype-table-card">
        <DataTable<PostItem>
          className="prototype-ant-table"
          rowKey="id"
          columns={columns}
          dataSource={filteredPosts}
          loading={isLoading}
          scroll={{ x: 1080 }}
          pagination={{
            current: page,
            pageSize: 10,
            total: filteredPosts.length,
            showSizeChanger: false,
            showTotal: (total, range) =>
              `第 ${range[0]}-${range[1]} 条，共 ${total} 个岗位`,
            onChange: (nextPage) => setPage(nextPage),
          }}
          locale={{ emptyText: "暂无符合条件的数据" }}
        />
      </div>

      {(modal.type === "create" || modal.type === "edit") && (
        <PostFormModal
          mode={modal.type}
          post={modal.type === "edit" ? modal.post : undefined}
          onClose={() => setModal({ type: "none" })}
          onSaved={handleSaved}
        />
      )}

      <Modal
        open={modal.type === "delete"}
        title="删除岗位"
        onCancel={() => setModal({ type: "none" })}
        width={400}
        footer={
          <div className="d-flex gap-2 justify-content-end">
            <Button onClick={() => setModal({ type: "none" })}>取消</Button>
            <PermissionControl permission="auth:post:delete">
              <Button
                danger
                type="primary"
                loading={isDeleting}
                onClick={handleDeleteConfirm}
              >
                确认删除
              </Button>
            </PermissionControl>
          </div>
        }
      >
        {modal.type === "delete" && (
          <div style={{ fontSize: 14, color: "#374151" }}>
            确认删除岗位 <strong>「{modal.post.name}」</strong>
            ？请确保当前没有用户仍在使用该岗位。
          </div>
        )}
      </Modal>
    </div>
  );
}

export default PostPage;
