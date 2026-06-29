import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Spin, message } from "antd";
import { PlusOutlined } from "@ant-design/icons";
import {
  createEducationCourseCategory,
  deleteEducationCourseCategory,
  type EducationCourseCategoryIcon,
  type EducationCourseCategoryItem,
  type EducationCourseCategoryPayload,
  type EducationCourseCategoryStatus,
  fetchEducationCourseCategoryTree,
  updateEducationCourseCategory,
} from "@/api/educationCourseCategories";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import "@/styles/common.css";
import "./index.css";

type CategoryFormValues = {
  categoryName: string;
  parentId?: number | null;
  iconKey: EducationCourseCategoryIcon;
  sort: number;
  status: EducationCourseCategoryStatus;
  remark?: string;
};

const iconOptions: Array<{
  value: EducationCourseCategoryIcon;
  icon: string;
  bg: string;
  color: string;
}> = [
  { value: "fire", icon: "bi-fire", bg: "#fee2e2", color: "#dc2626" },
  { value: "shield", icon: "bi-shield-check", bg: "#dbeafe", color: "#2563eb" },
  { value: "building", icon: "bi-building-fill", bg: "#dcfce7", color: "#16a34a" },
  { value: "badge", icon: "bi-person-badge", bg: "#fef3c7", color: "#d97706" },
];

const statusOptions = [
  { label: "启用", value: "ACTIVE" },
  { label: "禁用", value: "DISABLED" },
];

function iconMeta(iconKey: EducationCourseCategoryIcon) {
  return iconOptions.find((item) => item.value === iconKey) ?? iconOptions[0];
}

function flattenCategories(tree: EducationCourseCategoryItem[]) {
  return tree.flatMap((item) => [item, ...item.children]);
}

function toPayload(values: CategoryFormValues): EducationCourseCategoryPayload {
  return {
    categoryName: values.categoryName.trim(),
    parentId: values.parentId || null,
    iconKey: values.iconKey,
    sort: values.sort,
    status: values.status,
    remark: values.remark?.trim(),
  };
}

function EducationCourseCategoryPage() {
  const [form] = Form.useForm<CategoryFormValues>();
  const selectedIcon = Form.useWatch("iconKey", form) ?? "fire";
  const [tree, setTree] = useState<EducationCourseCategoryItem[]>([]);
  const [expandedIds, setExpandedIds] = useState<Set<number>>(new Set());
  const [selected, setSelected] = useState<EducationCourseCategoryItem | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const rootOptions = useMemo(
    () => [
      { label: "顶级分类", value: 0 },
      ...tree.map((item) => ({ label: item.categoryName, value: item.id })),
    ],
    [tree],
  );

  async function loadTree(selectFirst = false) {
    setLoading(true);
    try {
      const data = await fetchEducationCourseCategoryTree();
      setTree(data);
      setExpandedIds((prev) => new Set([...prev, ...data.filter((item) => item.children.length > 0).map((item) => item.id)]));
      if (selectFirst && data[0]) {
        selectCategory(data[0]);
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载课程分类失败");
    } finally {
      setLoading(false);
    }
  }

  function selectCategory(item: EducationCourseCategoryItem) {
    setSelected(item);
    form.setFieldsValue({
      categoryName: item.categoryName,
      parentId: item.parentId ?? 0,
      iconKey: item.iconKey,
      sort: item.sort,
      status: item.status,
      remark: item.remark,
    });
  }

  function startCreate(parent?: EducationCourseCategoryItem) {
    setSelected(null);
    form.setFieldsValue({
      categoryName: "",
      parentId: parent?.id ?? 0,
      iconKey: parent?.iconKey ?? "fire",
      sort: parent ? parent.children.length + 1 : tree.length + 1,
      status: "ACTIVE",
      remark: undefined,
    });
  }

  async function handleSave() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      if (selected) {
        const saved = await updateEducationCourseCategory(selected.id, toPayload(values));
        message.success("分类已保存");
        await loadTree();
        selectCategory({ ...selected, ...saved, children: selected.children });
      } else {
        const saved = await createEducationCourseCategory(toPayload(values));
        message.success("分类已新增");
        await loadTree();
        selectCategory({ ...saved, children: [] });
      }
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存分类失败");
    } finally {
      setSaving(false);
    }
  }

  function handleDelete(item: EducationCourseCategoryItem) {
    Modal.confirm({
      title: "删除分类",
      content: `确认删除分类「${item.categoryName}」吗？`,
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      async onOk() {
        try {
          await deleteEducationCourseCategory(item.id);
          message.success("分类已删除");
          setSelected(null);
          form.resetFields();
          await loadTree(true);
        } catch (error) {
          message.error(error instanceof Error ? error.message : "删除分类失败");
        }
      },
    });
  }

  useEffect(() => {
    loadTree(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function toggleExpand(id: number) {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  function renderRoot(item: EducationCourseCategoryItem) {
    const meta = iconMeta(item.iconKey);
    const expanded = expandedIds.has(item.id);
    return (
      <div className="course-category-item" key={item.id}>
        <div className="course-category-header">
          <button className="course-category-toggle" onClick={() => toggleExpand(item.id)}>
            <i className={`bi ${expanded ? "bi-chevron-down" : "bi-chevron-right"}`} />
          </button>
          <span className="course-category-icon" style={{ background: meta.bg, color: meta.color }}>
            <i className={`bi ${meta.icon}`} />
          </span>
          <button className="course-category-name" onClick={() => selectCategory(item)}>
            {item.categoryName}
          </button>
          <span className="course-category-count">{item.courseCount}门课程</span>
          <div className="course-category-actions">
            <PermissionControl permission="education:course-category:update">
              <Button size="small" color="default" variant="filled" onClick={() => selectCategory(item)}>
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:course-category:create">
              <Button size="small" type="primary" onClick={() => startCreate(item)}>
                添加子分类
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:course-category:delete">
              <Button size="small" color="danger" variant="filled" onClick={() => handleDelete(item)}>
                删除
              </Button>
            </PermissionControl>
          </div>
        </div>
        {expanded && item.children.length > 0 ? (
          <div className="course-category-children">
            {item.children.map((child) => (
              <div className="course-category-child" key={child.id}>
                <button className="course-category-child-name" onClick={() => selectCategory(child)}>
                  {child.categoryName}
                </button>
                <span className="course-category-count">{child.courseCount}门课程</span>
                <PermissionControl permission="education:course-category:update">
                  <Button size="small" color="default" variant="filled" onClick={() => selectCategory(child)}>
                    编辑
                  </Button>
                </PermissionControl>
                <PermissionControl permission="education:course-category:delete">
                  <Button size="small" color="danger" variant="filled" onClick={() => handleDelete(child)}>
                    删除
                  </Button>
                </PermissionControl>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    );
  }

  const allCategories = flattenCategories(tree);
  const selectedId = selected?.id;
  const parentOptions = rootOptions.filter((item) => item.value !== selectedId);

  return (
    <div>
      <div className="mb-5 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <h1 className="m-0 text-xl font-semibold text-slate-900">课程分类</h1>
        <PermissionControl permission="education:course-category:create">
          <Button type="primary" icon={<PlusOutlined />} onClick={() => startCreate()}>
            新增分类
          </Button>
        </PermissionControl>
      </div>

      <div className="course-category-layout">
        <div className="course-category-tree">
          <Spin spinning={loading}>
            {tree.length > 0 ? (
              tree.map(renderRoot)
            ) : (
              <div className="py-16 text-center text-slate-500">暂无课程分类</div>
            )}
          </Spin>
        </div>

        <div className="course-category-detail">
          <div className="course-category-detail-header">分类信息</div>
          <div className="course-category-detail-body">
            <Form
              form={form}
              layout="vertical"
              initialValues={{ iconKey: "fire", parentId: 0, sort: 1, status: "ACTIVE" }}
            >
              <Form.Item
                name="categoryName"
                label="分类名称"
                rules={[
                  { required: true, message: "请输入分类名称" },
                  { max: 100, message: "分类名称不能超过100个字" },
                ]}
              >
                <Input placeholder="请输入分类名称" />
              </Form.Item>
              <Form.Item name="parentId" label="上级分类">
                <Select options={parentOptions} />
              </Form.Item>
              <Form.Item name="iconKey" label="分类图标" rules={[{ required: true, message: "请选择分类图标" }]}>
                <div className="course-category-icon-picker">
                  {iconOptions.map((item) => (
                    <button
                      key={item.value}
                      type="button"
                      className={`course-category-icon-option ${selectedIcon === item.value ? "active" : ""}`}
                      onClick={() => form.setFieldValue("iconKey", item.value)}
                    >
                      <i className={`bi ${item.icon}`} style={{ color: item.color, fontSize: 20 }} />
                    </button>
                  ))}
                </div>
              </Form.Item>
              <Form.Item name="sort" label="排序" rules={[{ required: true, message: "请输入排序" }]}>
                <InputNumber className="w-full" min={0} precision={0} />
              </Form.Item>
              <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
                <Select options={statusOptions} />
              </Form.Item>
              <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500个字" }]}>
                <Input.TextArea rows={3} placeholder="分类补充说明" />
              </Form.Item>
              <div className="mt-5 flex gap-2">
                <PermissionControl permission={selected ? "education:course-category:update" : "education:course-category:create"}>
                  <Button className="flex-1" type="primary" loading={saving} onClick={handleSave}>
                    保存
                  </Button>
                </PermissionControl>
                <Button
                  onClick={() => {
                    if (selected) {
                      selectCategory(selected);
                    } else {
                      startCreate();
                    }
                  }}
                >
                  取消
                </Button>
              </div>
            </Form>
            {allCategories.length === 0 ? null : (
              <div className="mt-4 text-xs text-slate-400">
                当前共 {allCategories.length} 个分类
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default EducationCourseCategoryPage;
