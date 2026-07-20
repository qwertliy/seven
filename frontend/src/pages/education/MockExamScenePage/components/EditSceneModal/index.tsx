import { useEffect, useState } from "react";
import { Form, Input, InputNumber, Modal, Space } from "antd";
import { Plus, Trash2 } from "lucide-react";
import type { FileAsset } from "@/api/storage";
import FileUploader from "@/components/FileUploader";
import Select from "@/components/Select";
import type { MockExamHotspot, MockExamScene, SceneStatus, SceneType } from "@/pages/education/mockExam/data";

type EditSceneValues = {
  name: string;
  type: SceneType;
  systemCategory: string;
  direction: string;
  status: SceneStatus;
  assets: FileAsset[];
  hotspots: MockExamHotspot[];
};

type EditSceneModalProps = {
  scene: MockExamScene | null;
  categoryOptions: Array<{ label: string; value: string }>;
  directionOptions: Array<{ label: string; value: string }>;
  typeOptions: Array<{ label: string; value: SceneType }>;
  statusOptions: Array<{ label: string; value: SceneStatus }>;
  title?: string;
  submitText?: string;
  onCancel: () => void;
  onSubmit: (values: EditSceneValues) => Promise<void> | void;
};

const DEFAULT_HOTSPOTS: MockExamHotspot[] = [
  { id: 1, name: "火灾报警信息区", x: 16, y: 16, radius: 15, forbidden: "NO" },
  { id: 2, name: "复位键", x: 35, y: 82, radius: 12, forbidden: "CLEAR_QUESTION" },
];

const DEFAULT_HOTSPOT_NAMES = ["火灾报警信息区", "复位键", "消音键", "末端试水阀", "压力表", "启动按钮"];

const forbiddenOptions = [
  { label: "否", value: "NO" },
  { label: "是-清本题", value: "CLEAR_QUESTION" },
  { label: "是-答对后解锁", value: "BLOCK_UNTIL_CORRECT" },
];

function normalizeHotspots(scene: MockExamScene) {
  if (scene.hotspots?.length) return scene.hotspots;
  const count = Math.max(1, Math.min(scene.hotspotCount ?? DEFAULT_HOTSPOTS.length, 20));
  return Array.from({ length: count }, (_, index) => {
    const fallback = DEFAULT_HOTSPOTS[index];
    return fallback ?? {
      id: index + 1,
      name: DEFAULT_HOTSPOT_NAMES[index] ?? `热点 ${index + 1}`,
      x: Math.min(90, 16 + index * 13),
      y: Math.min(90, 16 + index * 11),
      radius: 12,
      forbidden: "NO" as const,
    };
  });
}

/** Render the complete scene-material editor shown from the scene list. */
function EditSceneModal({
  scene,
  categoryOptions,
  directionOptions,
  typeOptions,
  statusOptions,
  title = "编辑场景素材",
  submitText = "保存",
  onCancel,
  onSubmit,
}: EditSceneModalProps) {
  const [form] = Form.useForm<EditSceneValues>();
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!scene) return;
    form.setFieldsValue({
      name: scene.name,
      type: scene.type,
      systemCategory: scene.systemCategory,
      direction: scene.direction,
      status: scene.status,
      assets: scene.assets ?? [],
      hotspots: normalizeHotspots(scene),
    });
  }, [form, scene]);

  const handleCancel = () => {
    form.resetFields();
    onCancel();
  };

  const handleSubmit = async () => {
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await onSubmit(values);
      form.resetFields();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={Boolean(scene)}
      title={title}
      width={900}
      okText={submitText}
      cancelText="取消"
      confirmLoading={submitting}
      onCancel={handleCancel}
      onOk={() => void handleSubmit()}
      destroyOnClose
    >
      <Form form={form} layout="vertical">
        <Form.Item label="场景名称" name="name" rules={[{ required: true, message: "请输入场景名称" }, { max: 80, message: "场景名称不能超过 80 个字符" }]}>
          <Input placeholder="如：火灾报警控制器 + 末端试水阀组" maxLength={80} />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item label="场景类型" name="type" rules={[{ required: true, message: "请选择场景类型" }]}>
            <Select options={typeOptions} searchMode="off" />
          </Form.Item>
          <Form.Item label="系统大类" name="systemCategory" rules={[{ required: true, message: "请选择系统大类" }]}>
            <Select options={categoryOptions} searchMode="local" />
          </Form.Item>
          <Form.Item label="适用方向" name="direction" rules={[{ required: true, message: "请选择适用方向" }]}>
            <Select options={directionOptions} searchMode="local" />
          </Form.Item>
          <Form.Item label="状态" name="status" rules={[{ required: true, message: "请选择状态" }]}>
            <Select options={statusOptions} searchMode="off" />
          </Form.Item>
        </div>

        <Form.Item label="素材文件（OSS）" name="assets">
          <FileUploader
            bizType="education/mock-exam-scene"
            maxCount={6}
            accept="image/*,video/mp4,video/*"
            buttonText="点击上传图片 / 视频 / 面板素材，或拖拽到此处"
            triggerVariant="dropzone"
            visibility="PRIVATE"
            maxSizeBytes={50 * 1024 * 1024}
            sizeLimitText="支持 PNG/JPG/MP4，单文件 ≤ 50MB，存七牛云 OSS"
          />
        </Form.Item>

        <div className="mb-2 text-sm font-semibold text-slate-900">
          热点标注 <span className="font-normal text-slate-500">（坐标为占位百分比，真实版可在画布拖拽打点）</span>
        </div>
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <div className="min-w-[760px]">
            <div className="grid grid-cols-[56px_minmax(220px,1fr)_90px_90px_90px_180px_44px] gap-2 bg-slate-50 px-3 py-2 text-xs text-slate-500">
              <span>编号</span><span>名称</span><span>x%</span><span>y%</span><span>r</span><span>禁止性</span><span />
            </div>
            <Form.List name="hotspots">
              {(fields, { add, remove }) => (
                <>
                  {fields.map((field, index) => (
                    <div key={field.key} className="grid grid-cols-[56px_minmax(220px,1fr)_90px_90px_90px_180px_44px] items-center gap-2 border-t border-slate-100 px-3 py-2">
                      <span className="text-sm text-slate-600">{index + 1}</span>
                      <Form.Item name={[field.name, "name"]} className="mb-0" rules={[{ required: true, message: "请输入热点名称" }]}>
                        <Input placeholder="热点名称" />
                      </Form.Item>
                      <Form.Item name={[field.name, "x"]} className="mb-0" rules={[{ required: true, type: "number", min: 0, max: 100, message: "0-100" }]}>
                        <InputNumber className="w-full" min={0} max={100} precision={2} />
                      </Form.Item>
                      <Form.Item name={[field.name, "y"]} className="mb-0" rules={[{ required: true, type: "number", min: 0, max: 100, message: "0-100" }]}>
                        <InputNumber className="w-full" min={0} max={100} precision={2} />
                      </Form.Item>
                      <Form.Item name={[field.name, "radius"]} className="mb-0" rules={[{ required: true, type: "number", min: 1, max: 50, message: "1-50" }]}>
                        <InputNumber className="w-full" min={1} max={50} precision={0} />
                      </Form.Item>
                      <Form.Item name={[field.name, "forbidden"]} className="mb-0" rules={[{ required: true, message: "请选择" }]}>
                        <Select options={forbiddenOptions} searchMode="off" />
                      </Form.Item>
                      <button type="button" className="inline-flex h-8 w-8 items-center justify-center rounded-md text-slate-400 hover:bg-red-50 hover:text-red-500" aria-label="删除热点" onClick={() => remove(field.name)}>
                        <Trash2 size={15} />
                      </button>
                    </div>
                  ))}
                  <div className="border-t border-slate-100 px-3 py-3">
                    <Space>
                      <button
                        type="button"
                        disabled={fields.length >= 20}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-3 py-1.5 text-sm text-slate-600 hover:border-blue-300 hover:text-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
                        onClick={() => {
                          if (fields.length < 20) add({ id: fields.length + 1, name: "", x: 50, y: 50, radius: 12, forbidden: "NO" });
                        }}
                      >
                        <Plus size={15} /> 新增热点
                      </button>
                      <span className="text-xs text-slate-400">最多添加 20 个热点</span>
                    </Space>
                  </div>
                </>
              )}
            </Form.List>
          </div>
        </div>
      </Form>
    </Modal>
  );
}

export type { EditSceneValues };
export default EditSceneModal;
