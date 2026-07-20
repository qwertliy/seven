import { useMemo, useState } from "react";
import { Button, Form, Input, message, Modal, Space, type TableColumnsType } from "antd";
import { Eye, Monitor, Plus, RotateCcw, Search, Upload } from "lucide-react";
import DataTable from "@/components/DataTable";
import FileUploader from "@/components/FileUploader";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import {
  mockExamScenes,
  sceneStats,
  sceneTabs,
  statusVariantMap,
  type MockExamScene,
  type SceneStatus,
  type SceneType,
  typeIconMap,
  typeClassMap,
} from "@/pages/education/mockExam/data";
import MockExamStatsGrid from "@/pages/education/mockExam/components/MockExamStatsGrid";
import ScenePreviewCanvas from "@/pages/education/mockExam/components/ScenePreviewCanvas";
import CreateSceneModal from "./components/CreateSceneModal";
import EditSceneModal, { type EditSceneValues } from "./components/EditSceneModal";
import "@/styles/common.css";

type SceneFilterValues = {
  keyword?: string;
  sceneType?: "ALL" | SceneType;
  systemCategory?: string;
  direction?: string;
  status?: "ALL" | SceneStatus;
};

const DEFAULT_PAGE_SIZE = 10;

const sceneTypeOptions = [
  { label: "全部类型", value: "ALL" },
  { label: "图片热点", value: "IMAGE_HOTSPOT" },
  { label: "2D 面板", value: "PANEL_2D" },
  { label: "视频", value: "VIDEO" },
  { label: "3D 预留", value: "MODEL_3D" },
];

const categoryOptions = [
  { label: "全部大类", value: "全部大类" },
  { label: "火灾自动报警系统", value: "火灾自动报警系统" },
  { label: "自动喷水灭火系统", value: "自动喷水灭火系统" },
  { label: "防排烟及防火分隔设施", value: "防排烟及防火分隔设施" },
  { label: "灭火器实操", value: "灭火器实操" },
];

const directionOptions = [
  { label: "全部方向", value: "全部方向" },
  { label: "消操中级 · 监控", value: "消操中级 · 监控" },
  { label: "消操中级 · 维保", value: "消操中级 · 维保" },
  { label: "消操中级 · 通用", value: "消操中级 · 通用" },
];

const sceneStatusOptions = [
  { label: "全部状态", value: "ALL" },
  { label: "已发布", value: "PUBLISHED" },
  { label: "草稿", value: "DRAFT" },
  { label: "仅回传", value: "CALLBACK_ONLY" },
];

function normalizeText(value?: string) {
  return (value ?? "").trim().toLowerCase();
}

function sceneTypeTag(scene: MockExamScene) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-semibold ${typeClassMap[scene.type]}`}>
      {typeIconMap[scene.type]}
      {scene.typeLabel}
    </span>
  );
}

function buildSceneCode(sceneType: SceneType, sequence: number) {
  const codePrefixMap: Record<SceneType, string> = {
    PANEL_2D: "SCENE2D",
    IMAGE_HOTSPOT: "SCENEIMG",
    VIDEO: "SCENEVID",
    MODEL_3D: "SCENE3D",
  };
  const now = new Date();
  const timestamp = [
    String(now.getFullYear()).slice(-2),
    String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0"),
    String(now.getHours()).padStart(2, "0"),
    String(now.getMinutes()).padStart(2, "0"),
    String(now.getSeconds()).padStart(2, "0"),
  ].join("");
  return `${codePrefixMap[sceneType]}${timestamp}${String(sequence).padStart(3, "0")}`;
}

/**
 * Render scene material management for mock exam PAD scenarios.
 */
function MockExamScenePage() {
  const [form] = Form.useForm<SceneFilterValues>();
  const { user } = useAuth();
  const [scenes, setScenes] = useState<MockExamScene[]>(mockExamScenes);
  const [activeTab, setActiveTab] = useState("ALL");
  const [filters, setFilters] = useState<SceneFilterValues>({
    sceneType: "ALL",
    systemCategory: "全部大类",
    direction: "全部方向",
    status: "ALL",
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [previewScene, setPreviewScene] = useState<MockExamScene | null>(null);
  const [editScene, setEditScene] = useState<MockExamScene | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [padPreviewOpen, setPadPreviewOpen] = useState(false);

  const filteredScenes = useMemo(() => {
    const keyword = normalizeText(filters.keyword);
    return scenes.filter((scene) => {
      if (activeTab === "DRAFT" && scene.status !== "DRAFT") return false;
      if (activeTab !== "ALL" && activeTab !== "DRAFT" && scene.type !== activeTab) return false;
      if (filters.sceneType && filters.sceneType !== "ALL" && scene.type !== filters.sceneType) return false;
      if (filters.systemCategory && filters.systemCategory !== "全部大类" && scene.systemCategory !== filters.systemCategory) return false;
      if (filters.direction && filters.direction !== "全部方向" && scene.direction !== filters.direction) return false;
      if (filters.status && filters.status !== "ALL" && scene.status !== filters.status) return false;
      if (!keyword) return true;
      return [scene.name, scene.code, scene.systemCategory, scene.direction, scene.maintainer]
        .some((text) => normalizeText(text).includes(keyword));
    });
  }, [activeTab, filters, scenes]);

  const pagedScenes = useMemo(() => {
    const start = (page - 1) * pageSize;
    return filteredScenes.slice(start, start + pageSize);
  }, [filteredScenes, page, pageSize]);

  const handleSearch = () => {
    setFilters(form.getFieldsValue());
    setPage(1);
  };

  const handleReset = () => {
    const nextFilters: SceneFilterValues = {
      sceneType: "ALL",
      systemCategory: "全部大类",
      direction: "全部方向",
      status: "ALL",
    };
    form.setFieldsValue(nextFilters);
    setFilters(nextFilters);
    setPage(1);
  };

  const openEditModal = (record: MockExamScene) => {
    setEditScene(record);
  };

  const closeEditModal = () => {
    setEditScene(null);
  };

  const handleEditConfirm = async (values: EditSceneValues) => {
    if (!editScene) return;

    const selectedType = sceneTypeOptions.find((item) => item.value === values.type);
    setScenes((prevScenes) =>
      prevScenes.map((scene) =>
        scene.id === editScene.id
          ? {
              ...scene,
              name: values.name.trim(),
              type: values.type,
              typeLabel: selectedType?.label ?? scene.typeLabel,
              systemCategory: values.systemCategory,
              direction: values.direction,
              status: values.status,
              statusText: sceneStatusOptions.find((item) => item.value === values.status)?.label ?? scene.statusText,
              assets: values.assets,
              hotspots: values.hotspots,
              hotspotCount: values.hotspots.length,
            }
          : scene,
      ),
    );
    message.success('场景已保存');
    closeEditModal();
  };

  const handleCreateConfirm = (values: EditSceneValues) => {
    const nextId = Math.max(0, ...scenes.map((scene) => scene.id)) + 1;
    const selectedType = sceneTypeOptions.find((item) => item.value === values.type);
    const statusText = sceneStatusOptions.find((item) => item.value === values.status)?.label ?? "草稿";
    const createdScene: MockExamScene = {
      id: nextId,
      name: values.name.trim(),
      code: buildSceneCode(values.type, nextId),
      type: values.type,
      typeLabel: selectedType?.label ?? values.type,
      systemCategory: values.systemCategory,
      direction: values.direction,
      questionCount: 0,
      hotspotCount: values.hotspots.length,
      version: "v1",
      status: values.status,
      statusText,
      maintainer: user?.realName || user?.username || "系统预留",
      assets: values.assets,
      hotspots: values.hotspots,
    };
    setScenes((currentScenes) => [createdScene, ...currentScenes]);
    setActiveTab("ALL");
    setPage(1);
    setCreateOpen(false);
    message.success("场景素材已创建");
  };

  const columns: TableColumnsType<MockExamScene> = [
    {
      title: "场景名称",
      dataIndex: "name",
      width: 310,
      render: (_, record) => (
        <div className="min-w-[250px]">
          <div className="whitespace-normal text-sm font-semibold leading-6 text-slate-950">{record.name}</div>
          <div className="font-mono text-xs text-blue-400">{record.code}</div>
        </div>
      ),
    },
    {
      title: "场景类型",
      dataIndex: "typeLabel",
      width: 150,
      render: (_, record) => sceneTypeTag(record),
    },
    {
      title: "系统大类",
      dataIndex: "systemCategory",
      width: 210,
    },
    {
      title: "适用方向",
      dataIndex: "direction",
      width: 170,
    },
    {
      title: "关联题目",
      dataIndex: "questionCount",
      width: 120,
      render: (value: number) => `${value} 题`,
    },
    {
      title: "热点数",
      dataIndex: "hotspotCount",
      width: 110,
      render: (value?: number) => value ?? "—",
    },
    {
      title: "版本",
      dataIndex: "version",
      width: 100,
    },
    {
      title: "状态",
      dataIndex: "statusText",
      width: 120,
      render: (_, record) => <StatusTag variant={statusVariantMap[record.status]} label={record.statusText} />,
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:mock-exam-scene:detail">
            <Button size="small" type="primary" icon={<Eye size={14} />} onClick={() => setPreviewScene(record)}>
              查看
            </Button>
          </PermissionControl>
          {record.status === "CALLBACK_ONLY" ? (
            <Button size="small" disabled>
              预留
            </Button>
          ) : (
            <PermissionControl permission="education:mock-exam-scene:update">
              <Button size="small" color="default" variant="filled" onClick={() => openEditModal(record)}>
                编辑
              </Button>
            </PermissionControl>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="实操场景素材"
        actions={
          <Space wrap>
            <PermissionControl permission="education:mock-exam-scene:import">
              <Button icon={<Upload size={16} />} onClick={() => setImportOpen(true)}>
                导入素材
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:mock-exam-scene:pad-preview">
              <Button icon={<Monitor size={16} />} onClick={() => setPadPreviewOpen(true)}>
                PAD 预览
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:mock-exam-scene:create">
              <Button type="primary" icon={<Plus size={16} />} onClick={() => setCreateOpen(true)}>
                新建场景
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <MockExamStatsGrid stats={sceneStats} />

      <div className="prototype-filter-card">
        <div className="mb-4 flex flex-wrap gap-2 border-b border-slate-100">
          {sceneTabs.map((item) => {
            const active = activeTab === item.key;
            return (
              <button
                key={item.key}
                type="button"
                className={`inline-flex h-11 items-center gap-2 border-b-2 px-6 text-sm font-semibold transition ${
                  active
                    ? "border-blue-500 text-blue-600"
                    : "border-transparent text-slate-700 hover:text-blue-600"
                }`}
                onClick={() => {
                  setActiveTab(item.key);
                  setPage(1);
                }}
              >
                <span>{item.label}</span>
                <span className={`rounded-full px-2 py-1 text-xs ${active ? "bg-blue-100 text-blue-600" : "bg-slate-100 text-slate-500"}`}>
                  {item.count}
                </span>
              </button>
            );
          })}
        </div>

        <Form form={form} layout="vertical" initialValues={filters}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-[1.2fr_1.2fr_1.2fr_1fr_1fr_auto]">
            <Form.Item name="keyword" label="关键词">
              <Input allowClear placeholder="场景名称 / 设备 / 编号" />
            </Form.Item>
            <Form.Item name="sceneType" label="场景类型">
              <Select options={sceneTypeOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="systemCategory" label="系统大类">
              <Select options={categoryOptions} searchMode="local" />
            </Form.Item>
            <Form.Item name="direction" label="适用方向">
              <Select options={directionOptions} searchMode="local" />
            </Form.Item>
            <Form.Item name="status" label="状态">
              <Select options={sceneStatusOptions} searchMode="off" />
            </Form.Item>
            <div className="flex items-end gap-2 pb-6 xl:pb-0">
              <Button type="primary" icon={<Search size={16} />} onClick={handleSearch}>
                搜索
              </Button>
              <Button icon={<RotateCcw size={16} />} onClick={handleReset}>
                重置
              </Button>
            </div>
          </div>
        </Form>
      </div>

      <div className="prototype-table-card">
        <DataTable<MockExamScene>
          rowKey="id"
          columns={columns}
          dataSource={pagedScenes}
          pagination={{
            current: page,
            pageSize,
            total: filteredScenes.length,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
        />
      </div>

      <div className="mt-4 text-sm leading-7 text-slate-400">
        原型说明：实操场景素材是老师 PAD 现场评分与 AI 初评的共用底座。每个场景挂“系统大类 → 大项/设问 → 评分点”四层结构；详情含素材预览、热点坐标标注、标准操作步骤、禁止性/阻断性错误、关联题目与版本。3D 虚拟灭火首期只存素材并预留成绩回传接口，不做作答页。
      </div>

      <Modal open={Boolean(previewScene)} title="场景详情" width={1080} footer={null} onCancel={() => setPreviewScene(null)}>
        {previewScene ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 text-sm text-slate-600 md:grid-cols-4">
              <div>场景编号：{previewScene.code}</div>
              <div>系统大类：{previewScene.systemCategory}</div>
              <div>适用方向：{previewScene.direction}</div>
              <div>版本：{previewScene.version}</div>
            </div>
            <ScenePreviewCanvas />
          </div>
        ) : null}
      </Modal>

      <EditSceneModal
        scene={editScene}
        categoryOptions={categoryOptions.filter((item) => item.value !== "全部大类")}
        directionOptions={directionOptions.filter((item) => item.value !== "全部方向")}
        typeOptions={sceneTypeOptions.filter((item) => item.value !== "ALL") as Array<{ label: string; value: SceneType }>}
        statusOptions={sceneStatusOptions.filter((item) => item.value !== "ALL") as Array<{ label: string; value: SceneStatus }>}
        onCancel={closeEditModal}
        onSubmit={handleEditConfirm}
      />
      <Modal open={importOpen} title="导入场景素材" width={640} onCancel={() => setImportOpen(false)} okText="完成" cancelText="取消">
        <div className="space-y-4">
          <div className="rounded-lg bg-slate-50 p-4 text-sm leading-6 text-slate-600">
            支持导入场景图片、视频、热点标注说明或素材压缩包。文件会走统一七牛云上传流程，后续由场景编辑页补齐评分点。
          </div>
          <FileUploader bizType="education/mock-exam-scene" maxCount={10} buttonText="上传素材" visibility="PRIVATE" />
        </div>
      </Modal>

      <CreateSceneModal
        open={createOpen}
        categoryOptions={categoryOptions.filter((item) => item.value !== "全部大类")}
        directionOptions={directionOptions.filter((item) => item.value !== "全部方向")}
        typeOptions={sceneTypeOptions.filter((item) => item.value !== "ALL") as Array<{ label: string; value: SceneType }>}
        statusOptions={sceneStatusOptions.filter((item) => item.value !== "ALL") as Array<{ label: string; value: SceneStatus }>}
        onCancel={() => setCreateOpen(false)}
        onSubmit={handleCreateConfirm}
      />

      <Modal open={padPreviewOpen} title="PAD 预览" width={1080} footer={null} onCancel={() => setPadPreviewOpen(false)}>
        <ScenePreviewCanvas />
      </Modal>
    </div>
  );
}

export default MockExamScenePage;
