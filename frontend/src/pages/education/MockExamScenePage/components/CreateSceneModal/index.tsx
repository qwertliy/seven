import type { FileAsset } from "@/api/storage";
import type { MockExamScene, SceneStatus, SceneType } from "@/pages/education/mockExam/data";
import EditSceneModal, { type EditSceneValues } from "../EditSceneModal";

type CreateSceneModalProps = {
  open: boolean;
  categoryOptions: Array<{ label: string; value: string }>;
  directionOptions: Array<{ label: string; value: string }>;
  typeOptions: Array<{ label: string; value: SceneType }>;
  statusOptions: Array<{ label: string; value: SceneStatus }>;
  onCancel: () => void;
  onSubmit: (values: EditSceneValues) => Promise<void> | void;
};

const CREATE_SCENE_DRAFT: MockExamScene = {
  id: 0,
  name: "",
  code: "SCENEDRAFT",
  type: "IMAGE_HOTSPOT",
  typeLabel: "图片热点",
  systemCategory: "",
  direction: "",
  questionCount: 0,
  hotspotCount: 2,
  version: "v1",
  status: "DRAFT",
  statusText: "草稿",
  maintainer: "当前用户",
  assets: [] as FileAsset[],
};

/** Reuse the complete scene-material form for creating a new draft scene. */
function CreateSceneModal({
  open,
  categoryOptions,
  directionOptions,
  typeOptions,
  statusOptions,
  onCancel,
  onSubmit,
}: CreateSceneModalProps) {
  return (
    <EditSceneModal
      scene={open ? { ...CREATE_SCENE_DRAFT, systemCategory: categoryOptions[0]?.value ?? "", direction: directionOptions[0]?.value ?? "" } : null}
      categoryOptions={categoryOptions}
      directionOptions={directionOptions}
      typeOptions={typeOptions}
      statusOptions={statusOptions}
      title="新建场景素材"
      submitText="创建"
      onCancel={onCancel}
      onSubmit={onSubmit}
    />
  );
}

export default CreateSceneModal;
