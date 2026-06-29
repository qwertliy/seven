import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Alert,
  Button,
  Modal,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import { useNavigate, useParams } from "react-router-dom";
import {
  fetchApprovalDefinitionDetail,
  fetchApprovalDefinitionVersions,
  saveApprovalDefinitionDraft,
  publishApprovalDefinitionVersion,
  updateApprovalDefinition,
  type ApprovalDefinitionItem,
  type ApprovalDefinitionVersionItem,
} from "@/api/approval";
import {
  fetchRoles,
  fetchUsers,
  type RoleListItem,
  type UserListItem,
} from "@/api/auth";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import PageHeader from "@/components/PageHeader";
import { formatDateTime } from "@/utils/date";
import FlowCanvas from "./components/FlowCanvas";
import DesignerConfigPanel from "./components/DesignerConfigPanel";
import DesignerSetupPanel, {
  buildDefinitionUpdatePayload,
} from "./components/DesignerSetupPanel";
import {
  createApprovalStep,
  createCcStep,
  createConditionStep,
  parseDesignerDocument,
  serializeDesignerDocument,
} from "./designerDsl";
import {
  addBranch,
  getStepLocation,
  insertStep,
  moveBranch,
  removeStep,
  removeBranch,
  resolveSelectionEntity,
  updateBranch,
  updateStep,
} from "./designerDocumentUtils";
import type {
  ApprovalDesignerConditionBranch,
  ApprovalDesignerDocument,
  ApprovalDesignerSelection,
} from "./designerTypes";
import type { FlowNodeInsertType } from "./components/FlowCanvas";

type DesignerTabKey = "basic" | "fields" | "design" | "settings";

const DESIGNER_TABS: Array<{ key: DesignerTabKey; label: string }> = [
  { key: "basic", label: "基础信息" },
  { key: "fields", label: "表单字段" },
  { key: "design", label: "流程设计" },
  { key: "settings", label: "更多设置" },
];

/**
 * Render the approval process designer page.
 */
function ApprovalDesignerPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const { permissionCodes } = useAuth();
  const canUpdateDefinition = permissionCodes.includes("approval:definition:update");
  const [definition, setDefinition] = useState<ApprovalDefinitionItem | null>(
    null
  );
  const [version, setVersion] = useState<ApprovalDefinitionVersionItem | null>(
    null
  );
  const [currentVersion, setCurrentVersion] =
    useState<ApprovalDefinitionVersionItem | null>(null);
  const [document, setDocument] = useState<ApprovalDesignerDocument | null>(
    null
  );
  const [selection, setSelection] = useState<ApprovalDesignerSelection | null>({
    kind: "start",
    id: "start",
  });
  const [activeTab, setActiveTab] = useState<DesignerTabKey>("design");
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [roles, setRoles] = useState<RoleListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyVersions, setHistoryVersions] = useState<
    ApprovalDefinitionVersionItem[]
  >([]);
  const [historyPage, setHistoryPage] = useState(1);

  useEffect(() => {
    void loadData();
  }, [id]);

  async function loadData() {
    if (!id) {
      return;
    }
    setLoading(true);
    setErrorMessage("");
    try {
      const [detail, userData, roleData] = await Promise.all([
        fetchApprovalDefinitionDetail(Number(id)),
        fetchUsers().then((result) => result.items),
        fetchRoles(),
      ]);
      setDefinition(detail.definition);
      setCurrentVersion(detail.currentVersion || null);
      const editableVersion =
        detail.draftVersion || detail.currentVersion || null;
      setVersion(editableVersion);
      setDocument(parseDesignerDocument(editableVersion));
      setUsers(userData);
      setRoles(roleData);
      setSelection({ kind: "start", id: "start" });
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "加载设计器失败"
      );
    } finally {
      setLoading(false);
    }
  }

  /**
   * Persist current definition metadata and draft DSL.
   */
  async function persistDraft() {
    if (!id || !document) {
      throw new Error("审批定义不存在，无法保存草稿");
    }
    if (definition) {
      const definitionResult = await updateApprovalDefinition(
        Number(id),
        buildDefinitionUpdatePayload(definition)
      );
      setDefinition(definitionResult.definition);
      setCurrentVersion(definitionResult.currentVersion || null);
    }
    const result = await saveApprovalDefinitionDraft(Number(id), {
      dslJson: serializeDesignerDocument(document),
      variablesSchema: document.variables,
    });
    setVersion(result);
    setDocument(parseDesignerDocument(result));
    return result;
  }

  async function handleSave() {
    setSaving(true);
    setErrorMessage("");
    try {
      await persistDraft();
      messageApi.success("草稿已保存");
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "保存失败");
      messageApi.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function handlePublish() {
    if (!id) {
      return;
    }
    setPublishing(true);
    setErrorMessage("");
    try {
      const savedVersion = await persistDraft();
      await publishApprovalDefinitionVersion(Number(id), savedVersion.id);
      messageApi.success("草稿已发布为最新版本");
      void loadData();
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "发布失败");
      messageApi.error(error instanceof Error ? error.message : "发布失败");
    } finally {
      setPublishing(false);
    }
  }

  /**
   * Load one definition's history versions for preview.
   */
  async function handleOpenHistory() {
    if (!id) {
      return;
    }
    setHistoryOpen(true);
    setHistoryPage(1);
    setHistoryLoading(true);
    try {
      const versions = await fetchApprovalDefinitionVersions(Number(id));
      setHistoryVersions(versions);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载历史版本失败"
      );
    } finally {
      setHistoryLoading(false);
    }
  }

  /**
   * Apply one history version's flow content onto the current draft canvas.
   */
  function handleApplyHistoryVersion(
    targetVersion: ApprovalDefinitionVersionItem
  ) {
    setDocument(parseDesignerDocument(targetVersion));
    setSelection({ kind: "start", id: "start" });
    setHistoryOpen(false);
    messageApi.success(
      `已将 V${targetVersion.versionNo} 应用到当前画布，请保存草稿后再发布`
    );
  }

  const pageTitle = useMemo(() => {
    if (!version) {
      return "审批流程设计";
    }
    return `审批流程设计 · 草稿 V${version.versionNo}`;
  }, [version]);

  const selectedEntity = useMemo(() => {
    if (!document) {
      return null;
    }
    return resolveSelectionEntity(document, selection);
  }, [document, selection]);

  const versionColumns = useMemo<
    TableColumnsType<ApprovalDefinitionVersionItem>
  >(
    () => [
      {
        title: "版本",
        dataIndex: "versionNo",
        width: 100,
        render: (value: number, record) => (
          <div className="flex items-center gap-2 whitespace-nowrap">
            <span className="font-medium text-slate-900">{`V${value}`}</span>
            {record.id === version?.id ? (
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium leading-none text-amber-700">
                当前草稿
              </span>
            ) : null}
            {record.id === currentVersion?.id ? (
              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium leading-none text-emerald-700">
                已发布
              </span>
            ) : null}
          </div>
        ),
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 120,
        render: (value: string) => <ApprovalStatusTag status={value} />,
      },
      {
        title: "发布时间",
        dataIndex: "publishedAt",
        width: 180,
        render: (value?: string) => formatDateTime(value),
      },
      {
        title: "最后更新",
        dataIndex: "updatedAt",
        width: 180,
        render: (value?: string) => formatDateTime(value),
      },
      {
        title: "备注",
        dataIndex: "remark",
        render: (value?: string) =>
          value ? (
            <Tooltip title={value}>
              <span className="block max-w-[260px] truncate whitespace-nowrap text-slate-600">
                {value}
              </span>
            </Tooltip>
          ) : (
            "-"
          ),
      },
      {
        title: "操作",
        key: "actions",
        width: 130,
        render: (_, record) => (
          <PermissionControl permission="approval:definition:update">
            <Button
              size="small"
              type="link"
              onClick={(event) => {
                event.stopPropagation();
                handleApplyHistoryVersion(record);
              }}
            >
              应用到画布
            </Button>
          </PermissionControl>
        ),
      },
    ],
    [currentVersion?.id, messageApi, version?.id]
  );

  function handleAddConditionBranch(parentStepId: string) {
    const branchSeed = Date.now();
    const newBranch: ApprovalDesignerConditionBranch = {
      id: `branch_${branchSeed}`,
      name: "新条件分支",
      priority: 1,
      isDefault: false,
      conditionGroup: {
        logic: "AND",
        items: [
          {
            id: `condition_${branchSeed}`,
            field: "",
            operator: "EQ",
            value: "",
          },
        ],
      },
      steps: [createApprovalStep("审批")],
    };
    setDocument((current) =>
      current ? addBranch(current, parentStepId, newBranch) : current
    );
    setSelection({ kind: "branch", id: newBranch.id, parentStepId });
  }

  function handleDeleteBranch(branchId: string, parentStepId: string) {
    setDocument((current) => {
      if (!current) {
        return current;
      }
      const parent = resolveSelectionEntity(current, {
        kind: "step",
        id: parentStepId,
      });
      if (!parent || !("type" in parent) || parent.type !== "condition") {
        return current;
      }
      const remainingNormalBranches = parent.branches.filter(
        (branch) => !branch.isDefault && branch.id !== branchId
      );
      if (remainingNormalBranches.length === 0) {
        return removeStep(current, parentStepId);
      }
      return removeBranch(current, parentStepId, branchId);
    });
    if (selection?.kind === "branch" && selection.id === branchId) {
      setSelection({ kind: "start", id: "start" });
    }
  }

  function buildStepByType(type: FlowNodeInsertType) {
    if (type === "cc") {
      return createCcStep("抄送");
    }
    if (type === "condition") {
      return createConditionStep();
    }
    return createApprovalStep("审批");
  }

  function closeCanvasMenus(current: ApprovalDesignerDocument) {
    const clearSteps = (steps: ApprovalDesignerDocument["steps"]) =>
      steps.map((step) => {
        if (step.type !== "condition") {
          return step;
        }
        return {
          ...step,
          branches: step.branches.map((branch) => ({
            ...branch,
            steps: clearSteps(branch.steps),
          })),
        };
      });
    return {
      ...current,
      steps: clearSteps(current.steps),
      meta: { ...(current.meta ?? {}) },
    };
  }

  function handleAppendFromNode(
    target:
      | { kind: "root"; afterStepId?: string }
      | { kind: "branch"; branchId: string; afterStepId?: string }
      | { kind: "condition"; stepId: string },
    insertType: FlowNodeInsertType
  ) {
    const newStep = buildStepByType(insertType);
    setDocument((current) => {
      if (!current) {
        return current;
      }
      const baseDocument = closeCanvasMenus(current);
      if (target.kind === "condition") {
        return baseDocument;
      }
      if (target.kind === "branch") {
        const location = target.afterStepId
          ? getStepLocation(baseDocument, target.afterStepId)
          : { kind: "branch" as const, branchId: target.branchId, index: 0 };
        if (!location || location.kind !== "branch") {
          return baseDocument;
        }
        return insertStep(
          baseDocument,
          {
            kind: "branch",
            branchId: target.branchId,
            index: target.afterStepId ? location.index + 1 : 0,
          },
          newStep
        );
      }
      if (!target.afterStepId) {
        return insertStep(baseDocument, { kind: "root", index: 0 }, newStep);
      }
      const location = getStepLocation(baseDocument, target.afterStepId);
      if (!location || location.kind !== "root") {
        return baseDocument;
      }
      return insertStep(
        baseDocument,
        { kind: "root", index: location.index + 1 },
        newStep
      );
    });
    setSelection({ kind: "step", id: newStep.id });
  }

  function handleDeleteNode(
    target:
      | { kind: "step"; stepId: string }
      | { kind: "branch"; parentStepId: string; branchId: string }
  ) {
    if (target.kind === "branch") {
      handleDeleteBranch(target.branchId, target.parentStepId);
      return;
    }
    setDocument((current) => {
      if (!current) {
        return current;
      }
      return removeStep(closeCanvasMenus(current), target.stepId);
    });
    if (selection?.kind === "step" && selection.id === target.stepId) {
      setSelection({ kind: "start", id: "start" });
    }
  }

  function handleCanvasAddConditionBranch(stepId: string) {
    handleAddConditionBranch(stepId);
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title={pageTitle}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => navigate("/approval/definitions")}>
              返回列表
            </Button>
            <Button onClick={() => void handleOpenHistory()}>历史版本</Button>
            <PermissionControl permission="approval:definition:update">
              <Button
                loading={saving}
                type="primary"
                onClick={() => void handleSave()}
              >
                保存草稿
              </Button>
            </PermissionControl>
            <PermissionControl permission="approval:definition:publish">
              <Button loading={publishing} onClick={() => void handlePublish()}>
                发布
              </Button>
            </PermissionControl>
          </div>
        }
      />

      {errorMessage ? (
        <Alert type="error" showIcon className="mb-4" message={errorMessage} />
      ) : null}

      <div className="mb-4 rounded-[28px] border border-slate-200 bg-white px-5 py-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-4 text-sm text-slate-500">
          {DESIGNER_TABS.map((tab, index) => {
            const active = activeTab === tab.key;
            const activeIndex = DESIGNER_TABS.findIndex(
              (item) => item.key === activeTab
            );
            const passed = index < activeIndex;
            return (
              <button
                key={tab.key}
                type="button"
                className={`flex items-center gap-2 transition ${
                  active
                    ? "font-semibold text-blue-600"
                    : "text-slate-500 hover:text-slate-700"
                }`}
                onClick={() => setActiveTab(tab.key)}
              >
                <span
                  className={`rounded-full px-3 py-1 ${
                    active
                      ? "bg-blue-600 text-white"
                      : passed
                      ? "bg-blue-50 text-blue-600"
                      : "bg-slate-100 text-slate-500"
                  }`}
                >
                  {index + 1}
                </span>
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {loading || !document ? (
        <div className="rounded-[28px] border border-slate-200 bg-white px-6 py-20 text-center text-sm text-slate-500 shadow-sm">
          正在加载审批设计器...
        </div>
      ) : activeTab !== "design" ? (
        <DesignerSetupPanel
          tab={activeTab}
          definition={definition}
          document={document}
          onDefinitionChange={(patch) =>
            setDefinition((current) =>
              current ? { ...current, ...patch } : current
            )
          }
          onUpdateStart={(patch) =>
            setDocument((current) =>
              current
                ? { ...current, start: { ...current.start, ...patch } }
                : current
            )
          }
          onUpdateEnd={(patch) =>
            setDocument((current) =>
              current
                ? { ...current, end: { ...current.end, ...patch } }
                : current
            )
          }
          onVariablesChange={(variables) =>
            setDocument((current) =>
              current ? { ...current, variables } : current
            )
          }
          onSettingsChange={(patch) =>
            setDocument((current) =>
              current
                ? { ...current, settings: { ...current.settings, ...patch } }
                : current
            )
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
          <FlowCanvas
            document={document}
            selection={selection}
            onSelect={setSelection}
            onAppendFromNode={handleAppendFromNode}
            onDeleteNode={handleDeleteNode}
            onAddConditionBranch={handleCanvasAddConditionBranch}
          />

          <DesignerConfigPanel
            document={document}
            selection={selection}
            selectedEntity={selectedEntity}
            users={users}
            roles={roles}
            onUpdateStart={(patch) =>
              setDocument((current) =>
                current
                  ? { ...current, start: { ...current.start, ...patch } }
                  : current
              )
            }
            onUpdateEnd={(patch) =>
              setDocument((current) =>
                current
                  ? { ...current, end: { ...current.end, ...patch } }
                  : current
              )
            }
            onUpdateStep={(stepId, updater) =>
              setDocument((current) =>
                current ? updateStep(current, stepId, updater) : current
              )
            }
            onUpdateBranch={(branchId, updater) =>
              setDocument((current) =>
                current ? updateBranch(current, branchId, updater) : current
              )
            }
            onAddBranch={handleAddConditionBranch}
            onMoveBranch={(parentStepId, branchId, offset) =>
              setDocument((current) =>
                current
                  ? moveBranch(current, parentStepId, branchId, offset)
                  : current
              )
            }
          />
        </div>
      )}

      <Modal
        open={historyOpen}
        title="历史版本"
        width={920}
        footer={null}
        destroyOnHidden
        onCancel={() => setHistoryOpen(false)}
      >
        <div className="mb-4 rounded-2xl bg-slate-50 px-4 py-3 text-sm text-slate-500">
          当前正在编辑的是草稿版本，发布后会成为新的生效版本。
        </div>
        <DataTable
          rowKey="id"
          loading={historyLoading}
          pagination={{
            current: historyPage,
            pageSize: 5,
            total: historyVersions.length,
            onChange: (page) => setHistoryPage(page),
            showSizeChanger: false,
          }}
          columns={versionColumns}
          dataSource={historyVersions}
          scroll={{ x: 760 }}
          onRow={(record) => ({
            onClick: canUpdateDefinition ? () => handleApplyHistoryVersion(record) : undefined,
            className: canUpdateDefinition ? "cursor-pointer" : undefined,
          })}
        />
      </Modal>
    </div>
  );
}

export default ApprovalDesignerPage;
