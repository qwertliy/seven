import { useEffect, useMemo, useState } from "react";
import { Button, Checkbox, Form, Input, Modal, message } from "antd";
import {
  assignRolePermissions,
  createRole,
  deleteRole,
  fetchPermissions,
  fetchRoleDataPermissions,
  fetchRoles,
  setRoleDataPermissions,
  updateRole,
  type DataPermissionRule,
  type PermissionListItem,
  type RoleListItem,
} from "@/api/auth";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import "@/styles/common.css";
import "./index.css";
import Select from "@/components/Select";

type PermissionGroup = {
  groupId: number;
  groupName: string;
  groupIcon: string;
  groupColor: string;
  items: PermissionListItem[];
};

type PermissionAssignRow = {
  menu: PermissionListItem;
  buttons: PermissionListItem[];
  level: number;
};

const DATA_SCOPE_LABEL: Record<string, string> = {
  ALL: "全部数据",
  DEPT: "本部门相关数据",
  DEPT_AND_CHILD: "本部门及子部门相关数据",
  SELF: "与本人相关数据",
  CUSTOM: "自定义",
  NONE: "无权限",
};

const DATA_SCOPE_OPTIONS = [
  { value: "ALL", label: "全部数据" },
  { value: "DEPT_AND_CHILD", label: "本部门及子部门相关数据" },
  { value: "DEPT", label: "本部门相关数据" },
  { value: "SELF", label: "与本人相关数据" },
];

const MODULE_DATA_SCOPE_OPTIONS = [
  { value: "ALL", label: "全部数据" },
  { value: "DEPT_AND_CHILD", label: "本部门及子部门相关数据" },
  { value: "DEPT", label: "本部门相关数据" },
  { value: "SELF", label: "与本人相关数据" },
  { value: "NONE", label: "无权限" },
];

const BUSINESS_MODULES = [
  {
    code: "crm:c-lead",
    name: "C端线索",
    icon: "bi-person-lines-fill",
    color: "#4a90e2",
  },
  {
    code: "crm:c-customer",
    name: "客户跟进",
    icon: "bi-people",
    color: "#10b981",
  },
  {
    code: "crm:deal",
    name: "成交管理",
    icon: "bi-currency-yen",
    color: "#f59e0b",
  },
  {
    code: "crm:enterprise",
    name: "企业档案",
    icon: "bi-building",
    color: "#8b5cf6",
  },
  {
    code: "crm:opportunity",
    name: "商机管理",
    icon: "bi-bullseye",
    color: "#ef4444",
  },
  {
    code: "crm:project",
    name: "项目管理",
    icon: "bi-diagram-3",
    color: "#2563eb",
  },
  {
    code: "crm:contract",
    name: "合同管理",
    icon: "bi-file-earmark-text",
    color: "#64748b",
  },
  {
    code: "crm:bidding",
    name: "招投标管理",
    icon: "bi-briefcase",
    color: "#0f766e",
  },
  {
    code: "crm:bidding-library",
    name: "招标库",
    icon: "bi-journal-richtext",
    color: "#92400e",
  },
  {
    code: "crm:partner",
    name: "合伙人",
    icon: "bi-share-nodes",
    color: "#0ea5e9",
  },
  {
    code: "auth:user",
    name: "用户管理",
    icon: "bi-people-fill",
    color: "#6366f1",
  },
  {
    code: "education:student:menu",
    name: "学员列表",
    icon: "bi-mortarboard-fill",
    color: "#0d9488",
  },
  {
    code: "education:student-order:menu",
    name: "学员订单",
    icon: "bi-receipt-cutoff",
    color: "#db2777",
  },
  {
    code: "finance:fund-ledger:menu",
    name: "资金流水",
    icon: "bi-wallet2",
    color: "#16a34a",
  },
  {
    code: "finance:receivable:menu",
    name: "应收账款",
    icon: "bi-journal-text",
    color: "#0891b2",
  },
  {
    code: "finance:refund-application:menu",
    name: "退费支出",
    icon: "bi-arrow-return-left",
    color: "#dc2626",
  },
  {
    code: "finance:rebate-application:menu",
    name: "返费支出",
    icon: "bi-cash-coin",
    color: "#7c3aed",
  },
  {
    code: "finance:appraisal-fee-application:menu",
    name: "鉴定费支出",
    icon: "bi-receipt",
    color: "#ea580c",
  },
  {
    code: "finance:supplier-expense:menu",
    name: "供应商支出",
    icon: "bi-building-check",
    color: "#2563eb",
  },
  {
    code: "approval:instance",
    name: "审批数据",
    icon: "bi-file-earmark-text",
    color: "#2563eb",
  },
  {
    code: "system:order-channel:menu",
    name: "渠道管理",
    icon: "bi-diagram-3",
    color: "#0f766e",
  },
  {
    code: "system:supplier:menu",
    name: "供应商管理",
    icon: "bi-building-gear",
    color: "#475569",
  },
];

const GROUP_COLORS: Array<{ icon: string; color: string }> = [
  { icon: "bi-grid-1x2", color: "#4a90e2" },
  { icon: "bi-people-fill", color: "#10b981" },
  { icon: "bi-currency-yen", color: "#f59e0b" },
  { icon: "bi-building", color: "#8b5cf6" },
  { icon: "bi-shield-lock", color: "#ef4444" },
  { icon: "bi-gear", color: "#64748b" },
];

const GROUP_NAME_OVERRIDES: Record<string, string> = {
  "product:menu": "课程管理",
  "crm:ai-phone-customer-lead:menu": "AI客户线索",
};

function buildChildrenMap(items: PermissionListItem[]) {
  const childrenMap = new Map<number | null, PermissionListItem[]>();
  items.forEach((item) => {
    const parentId = item.parentId ?? null;
    const siblings = childrenMap.get(parentId) ?? [];
    siblings.push(item);
    childrenMap.set(parentId, siblings);
  });
  return childrenMap;
}

function collectDescendantPermissions(
  parentId: number,
  childrenMap: Map<number | null, PermissionListItem[]>
): PermissionListItem[] {
  const children = childrenMap.get(parentId) ?? [];
  return children.flatMap((child) => [
    child,
    ...collectDescendantPermissions(child.id, childrenMap),
  ]);
}

function buildPermissionGroups(
  allPermissions: PermissionListItem[]
): PermissionGroup[] {
  const menuPermissions = allPermissions.filter((p) => p.type === "MENU");
  const topMenus = menuPermissions.filter((p) => p.parentId == null);
  const childrenMap = buildChildrenMap(allPermissions);

  if (topMenus.length === 0) {
    if (allPermissions.length === 0) return [];
    return [
      {
        groupId: 0,
        groupName: "全部权限",
        groupIcon: "bi-check-circle-fill",
        groupColor: "#10b981",
        items: allPermissions,
      },
    ];
  }

  return topMenus.map((menu, idx) => {
    const descendants = collectDescendantPermissions(menu.id, childrenMap);
    const colorEntry = GROUP_COLORS[idx % GROUP_COLORS.length];
    return {
      groupId: menu.id,
      groupName: GROUP_NAME_OVERRIDES[menu.code] ?? menu.name,
      groupIcon: menu.icon ? menu.icon : colorEntry.icon,
      groupColor: colorEntry.color,
      items: [menu, ...descendants],
    };
  });
}

function buildPermissionAssignRows(
  groupId: number,
  childrenMap: Map<number | null, PermissionListItem[]>
): PermissionAssignRow[] {
  const rows: PermissionAssignRow[] = [];
  const directButtons = (childrenMap.get(groupId) ?? []).filter(
    (item) => item.type !== "MENU"
  );

  if (directButtons.length > 0) {
    rows.push({
      menu: {
        id: -groupId,
        parentId: groupId,
        type: "MENU",
        name: "通用操作",
        code: `virtual:${groupId}`,
        sort: 0,
      } as PermissionListItem,
      buttons: directButtons,
      level: 0,
    });
  }

  function walk(menu: PermissionListItem, level: number) {
    const children = childrenMap.get(menu.id) ?? [];
    const childMenus = children.filter((item) => item.type === "MENU");
    const buttons = children.filter((item) => item.type !== "MENU");
    rows.push({ menu, buttons, level });
    childMenus.forEach((child) => walk(child, level + 1));
  }

  (childrenMap.get(groupId) ?? [])
    .filter((item) => item.type === "MENU")
    .forEach((child) => walk(child, 0));

  return rows;
}

function formatMenuLevel(level: number) {
  const labels = ["一级菜单", "二级菜单", "三级菜单", "四级菜单"];
  return labels[level] ?? `${level + 1}级菜单`;
}

function RoleFormModal({
  mode,
  role,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  role?: RoleListItem;
  onClose: () => void;
  onSaved: (updated: RoleListItem) => void;
}) {
  const [form] = Form.useForm();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      let result: RoleListItem;
      if (mode === "create") {
        result = await createRole({
          code: values.code.trim(),
          name: values.name.trim(),
          dataScope: values.dataScope,
          status: values.status,
          permissionIds: [],
          remark: values.remark?.trim() || undefined,
        });
      } else {
        result = await updateRole(role!.id, {
          name: values.name.trim(),
          dataScope: values.dataScope,
          status: values.status,
          permissionIds: role?.permissionIds ?? [],
          remark: values.remark?.trim() || undefined,
        });
      }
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
      title={mode === "create" ? "新增角色" : "编辑角色"}
      onCancel={onClose}
      width={480}
      footer={
        <div className="flex gap-2 justify-end">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={isSaving} onClick={handleSubmit}>
            确认保存
          </Button>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          code: role?.code ?? "",
          name: role?.name ?? "",
          dataScope: role?.dataScope ?? "ALL",
          status: role?.status ?? "ACTIVE",
          remark: role?.remark ?? "",
        }}
      >
        {mode === "create" && (
          <Form.Item
            name="code"
            label="角色编码"
            rules={[{ required: true, message: "角色编码不能为空" }]}
          >
            <Input placeholder="如：SALES_MANAGER" />
          </Form.Item>
        )}
        <Form.Item
          name="name"
          label="角色名称"
          rules={[{ required: true, message: "角色名称不能为空" }]}
        >
          <Input placeholder="请输入角色名称" />
        </Form.Item>
        <Form.Item
          name="dataScope"
          label="默认数据范围"
          extra="作为兜底数据范围，各模块可单独覆盖配置"
        >
          <Select searchMode="off" options={DATA_SCOPE_OPTIONS} />
        </Form.Item>
        <Form.Item name="status" label="状态">
          <Select
            searchMode="off"
            options={[
              { value: "ACTIVE", label: "启用" },
              { value: "DISABLED", label: "禁用" },
            ]}
          />
        </Form.Item>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="角色描述说明（选填）" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function GroupCheckbox({
  checked,
  indeterminate,
  onChange,
}: {
  checked: boolean;
  indeterminate: boolean;
  onChange: () => void;
}) {
  return (
    <Checkbox
      checked={checked}
      indeterminate={indeterminate}
      onChange={onChange}
    />
  );
}

function AssignPermissionsModal({
  role,
  allPermissions,
  onClose,
  onSaved,
}: {
  role: RoleListItem;
  allPermissions: PermissionListItem[];
  onClose: () => void;
  onSaved: (roleId: number, permissionIds: number[]) => void;
}) {
  const [selected, setSelected] = useState<Set<number>>(
    new Set(role.permissionIds)
  );
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");

  const groups = useMemo(
    () => buildPermissionGroups(allPermissions),
    [allPermissions]
  );
  const childrenMap = useMemo(() => buildChildrenMap(allPermissions), [allPermissions]);
  const ancestorIdsById = useMemo(() => {
    const permissionMap = new Map(
      allPermissions.map((item) => [item.id, item])
    );
    const cache = new Map<number, number[]>();

    function collectAncestors(itemId: number): number[] {
      const cached = cache.get(itemId);
      if (cached) {
        return cached;
      }

      const item = permissionMap.get(itemId);
      if (!item?.parentId) {
        cache.set(itemId, []);
        return [];
      }

      const parentAncestors = collectAncestors(item.parentId);
      const ancestors = [...parentAncestors, item.parentId];
      cache.set(itemId, ancestors);
      return ancestors;
    }

    allPermissions.forEach((item) => {
      collectAncestors(item.id);
    });

    return cache;
  }, [allPermissions]);

  function toggleItem(id: number, parentIds: number[]) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
        parentIds.forEach((pid) => next.add(pid));
      }
      return next;
    });
  }

  function togglePermissionsWithParents(ids: number[]) {
    setSelected((prev) => {
      const next = new Set(prev);
      const allChecked = ids.every((id) => next.has(id));
      if (allChecked) {
        ids.forEach((id) => next.delete(id));
      } else {
        ids.forEach((id) => {
          next.add(id);
          const parentIds = ancestorIdsById.get(id) ?? [];
          parentIds.forEach((pid) => next.add(pid));
        });
      }
      return next;
    });
  }

  function toggleGroup(items: PermissionListItem[]) {
    togglePermissionsWithParents(items.map((i) => i.id));
  }

  function toggleAll() {
    if (selected.size === allPermissions.length) {
      setSelected(new Set());
    } else {
      setSelected(new Set(allPermissions.map((p) => p.id)));
    }
  }

  async function handleSave() {
    setIsSaving(true);
    setError("");
    try {
      const validPermissionIds = new Set(allPermissions.map((item) => item.id));
      const permissionIds = Array.from(selected).filter((id) =>
        validPermissionIds.has(id)
      );
      const result = await assignRolePermissions(role.id, permissionIds);
      onSaved(role.id, result.permissionIds);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setIsSaving(false);
    }
  }

  const isAllChecked =
    allPermissions.length > 0 && selected.size === allPermissions.length;
  const isIndeterminate =
    selected.size > 0 && selected.size < allPermissions.length;

  return (
    <Modal
      open
      title={`分配功能权限 — ${role.name}`}
      onCancel={onClose}
      width={1000}
      footer={
        <div className="flex gap-2 justify-end">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={isSaving} onClick={handleSave}>
            确认保存
          </Button>
        </div>
      }
    >
      {error ? <div className="prototype-form-alert mb-3">{error}</div> : null}

      <div className="perm-assign-select-all">
        <label className="perm-checkbox-label">
          <GroupCheckbox
            checked={isAllChecked}
            indeterminate={isIndeterminate}
            onChange={toggleAll}
          />
          <span>全选 / 全不选</span>
        </label>
        <span className="perm-assign-count">
          已选 {selected.size} / {allPermissions.length} 项
        </span>
      </div>

      {groups.map((group) => {
        const groupIds = group.items.map((i) => i.id);
        const checkedCount = groupIds.filter((id) => selected.has(id)).length;
        const groupAllChecked = checkedCount === groupIds.length;
        const groupIndeterminate =
          checkedCount > 0 && checkedCount < groupIds.length;

        const rows = buildPermissionAssignRows(group.groupId, childrenMap);

        return (
          <div key={group.groupId} className="perm-assign-group">
            <div className="perm-assign-group-header">
              <label className="perm-checkbox-label">
                <GroupCheckbox
                  checked={groupAllChecked}
                  indeterminate={groupIndeterminate}
                  onChange={() => toggleGroup(group.items)}
                />
                <i
                  className={`bi ${group.groupIcon}`}
                  style={{ color: group.groupColor }}
                />
                <span className="perm-assign-group-name">
                  {group.groupName}
                </span>
                <span className="perm-assign-group-count">
                  {checkedCount}/{groupIds.length}
                </span>
              </label>
              <Button
                type="link"
                size="small"
                className="perm-assign-group-select-link"
                onClick={() => toggleGroup(group.items)}
              >
                {groupAllChecked ? "取消全选" : "全选"}
              </Button>
            </div>

            <div className="perm-assign-rows">
              {rows.map((row) => {
                const isVirtualMenu = row.menu.id < 0;
                const isMenuChecked =
                  !isVirtualMenu && selected.has(row.menu.id);
                const menuParentIds = ancestorIdsById.get(row.menu.id) ?? [];
                const rowButtonIds = row.buttons.map((btn) => btn.id);
                const rowMenuAndButtonIds = [
                  ...(isVirtualMenu ? [] : [row.menu.id]),
                  ...rowButtonIds,
                ];
                const checkedButtonCount = rowButtonIds.filter((id) =>
                  selected.has(id)
                ).length;
                const rowButtonsAllChecked =
                  rowButtonIds.length > 0 &&
                  checkedButtonCount === rowButtonIds.length;
                const rowButtonsIndeterminate =
                  checkedButtonCount > 0 &&
                  checkedButtonCount < rowButtonIds.length;
                const rowAllChecked =
                  rowMenuAndButtonIds.length > 0 &&
                  rowMenuAndButtonIds.every((id) => selected.has(id));

                return (
                  <div
                    key={row.menu.id}
                    className={`perm-assign-row perm-assign-row-level-${row.level}`}
                  >
                    <div
                      className={`perm-assign-menu-cell perm-assign-menu-cell-level-${row.level}`}
                      onClick={() => {
                        if (!isVirtualMenu) {
                          toggleItem(row.menu.id, menuParentIds);
                        }
                      }}
                    >
                      <div className="perm-assign-menu-main">
                        <i className="bi bi-layout-sidebar" />
                        {!isVirtualMenu ? (
                          <i
                            className={`bi perm-assign-menu-check ${
                              isMenuChecked
                                ? "bi-check-circle-fill"
                                : "bi-circle"
                            }`}
                          />
                        ) : null}
                        <span
                          className={`prototype-permission-item${
                            isMenuChecked ? " checked" : ""
                          } perm-item-menu`}
                        >
                          {row.menu.name}
                        </span>
                      </div>
                      <span className="perm-assign-level-badge">
                        {isVirtualMenu ? "按钮组" : formatMenuLevel(row.level)}
                      </span>
                    </div>

                    <div className="perm-assign-button-cell">
                      {row.buttons.length > 0 ? (
                        <>
                          <div className="perm-assign-button-header">
                            <div className="perm-assign-button-meta">
                              <span className="perm-assign-button-count">
                                已选 {checkedButtonCount}/{row.buttons.length}
                              </span>
                              {rowButtonsIndeterminate ? (
                                <span className="perm-assign-button-hint">
                                  部分已选
                                </span>
                              ) : null}
                            </div>
                            <Button
                              type="link"
                              size="small"
                              className="perm-assign-row-select-link"
                              onClick={() =>
                                togglePermissionsWithParents(rowMenuAndButtonIds)
                              }
                            >
                              {rowAllChecked ? "取消全选" : "全选"}
                            </Button>
                          </div>
                          <div className="perm-assign-items">
                            {row.buttons.map((btn) => {
                              const isBtnChecked = selected.has(btn.id);
                              return (
                                <div
                                  key={btn.id}
                                  className="perm-assign-item"
                                  onClick={() => togglePermissionsWithParents([btn.id])}
                                >
                                  <span
                                    className={`prototype-permission-item${
                                      isBtnChecked ? " checked" : ""
                                    } perm-item-btn`}
                                  >
                                    <i className="bi bi-cursor" />
                                    <i
                                      className={`bi ${
                                        isBtnChecked
                                          ? "bi-check-circle-fill"
                                          : "bi-circle"
                                      }`}
                                    />
                                    {btn.name}
                                  </span>
                                </div>
                              );
                            })}
                          </div>
                        </>
                      ) : (
                        <div className="perm-assign-empty">无子操作</div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}

      {allPermissions.length === 0 && (
        <div className="text-muted text-center py-4" style={{ fontSize: 13 }}>
          暂无可分配权限
        </div>
      )}
    </Modal>
  );
}

function DataPermissionModal({
  role,
  onClose,
  onSaved,
}: {
  role: RoleListItem;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [rules, setRules] = useState<Record<string, string>>({});
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      setIsLoading(true);
      try {
        const data = await fetchRoleDataPermissions(role.id);
        const map: Record<string, string> = {};
        data.forEach((r) => {
          map[r.module] = r.scopeType;
        });
        setRules(map);
      } catch (err) {
        setError(err instanceof Error ? err.message : "加载失败");
      } finally {
        setIsLoading(false);
      }
    }
    load();
  }, [role.id]);

  function setModuleScope(moduleCode: string, scope: string) {
    setRules((prev) => ({ ...prev, [moduleCode]: scope }));
  }

  async function handleSave() {
    setIsSaving(true);
    setError("");
    try {
      const payload = Object.entries(rules)
        .filter(
          ([, scopeType]) => scopeType !== "" && scopeType !== role.dataScope
        )
        .map(([module, scopeType]) => ({ module, scopeType }));
      await setRoleDataPermissions(role.id, payload);
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Modal
      open
      title={`数据权限配置 — ${role.name}`}
      onCancel={onClose}
      width={680}
      footer={
        <div className="flex gap-2 justify-end">
          <Button onClick={onClose}>取消</Button>
          <Button
            type="primary"
            loading={isSaving}
            disabled={isLoading}
            onClick={handleSave}
          >
            确认保存
          </Button>
        </div>
      }
    >
      {error ? <div className="prototype-form-alert mb-3">{error}</div> : null}

      <div className="perm-data-default-scope">
        <i className="bi bi-info-circle" />
        角色默认数据范围：
        <strong>{DATA_SCOPE_LABEL[role.dataScope] ?? role.dataScope}</strong>
        <span className="perm-data-scope-hint">
          — 未单独配置的模块将使用默认值
        </span>
      </div>

      {isLoading ? (
        <div className="text-center py-4 text-muted" style={{ fontSize: 13 }}>
          加载中...
        </div>
      ) : (
        <div className="perm-data-modules">
          <div className="perm-data-module-row">
            <div className="perm-data-module-info">
              <i className="bi bi-file-earmark-text" style={{ color: "#2563eb" }} />
              <span className="perm-data-module-name">审批数据</span>
              {rules["approval:instance"] ? (
                <span className="perm-data-override-badge">已自定义</span>
              ) : (
                <span className="perm-data-inherit-badge">继承默认</span>
              )}
            </div>
            <div className="perm-data-module-scope">
              <Select
                searchMode="off"
                size="small"
                style={{ minWidth: 140 }}
                value={rules["approval:instance"] || role.dataScope}
                onChange={(val) => {
                  if (val === role.dataScope) {
                    setModuleScope("approval:instance", "");
                  } else {
                    setModuleScope("approval:instance", val);
                  }
                }}
                options={MODULE_DATA_SCOPE_OPTIONS.map((opt) => ({
                  value: opt.value,
                  label:
                    opt.value === role.dataScope
                      ? `${opt.label} (默认)`
                      : opt.label,
                }))}
              />
            </div>
          </div>
          {BUSINESS_MODULES.map((mod) => {
            const currentScope = rules[mod.code] ?? "";
            const effectiveScope = currentScope || role.dataScope;
            const isOverride = currentScope !== "";
            return (
              <div
                key={mod.code}
                className={`perm-data-module-row${
                  isOverride ? " overridden" : ""
                }`}
              >
                <div className="perm-data-module-info">
                  <i
                    className={`bi ${mod.icon}`}
                    style={{ color: mod.color }}
                  />
                  <span className="perm-data-module-name">{mod.name}</span>
                  {isOverride ? (
                    <span className="perm-data-override-badge">已自定义</span>
                  ) : (
                    <span className="perm-data-inherit-badge">继承默认</span>
                  )}
                </div>
                <div className="perm-data-module-scope">
                  <Select
                    searchMode="off"
                    size="small"
                    style={{ minWidth: 140 }}
                    value={currentScope || role.dataScope}
                    onChange={(val) => {
                      if (val === role.dataScope) {
                        setModuleScope(mod.code, "");
                      } else {
                        setModuleScope(mod.code, val);
                      }
                    }}
                    options={MODULE_DATA_SCOPE_OPTIONS.map((opt) => ({
                      value: opt.value,
                      label:
                        effectiveScope === opt.value && !isOverride
                          ? `${opt.label} (默认)`
                          : opt.label,
                    }))}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Modal>
  );
}

function DeleteConfirmModal({
  roleName,
  onClose,
  onConfirm,
  isDeleting,
}: {
  roleName: string;
  onClose: () => void;
  onConfirm: () => void;
  isDeleting: boolean;
}) {
  return (
    <Modal
      open
      title="删除角色"
      onCancel={onClose}
      width={400}
      footer={
        <div className="flex gap-2 justify-end">
          <Button onClick={onClose}>取消</Button>
          <Button
            danger
            type="primary"
            loading={isDeleting}
            onClick={onConfirm}
          >
            确认删除
          </Button>
        </div>
      }
    >
      <div style={{ fontSize: 14, color: "#374151" }}>
        确认删除角色 <strong>「{roleName}」</strong>
        ？此操作不可撤销，该角色下的用户将失去对应权限。
      </div>
    </Modal>
  );
}

type Tab = "roles" | "data-permissions";

type ModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; role: RoleListItem }
  | { type: "assign"; role: RoleListItem }
  | { type: "dataPermission"; role: RoleListItem }
  | { type: "delete"; role: RoleListItem };

function DataPermissionsTab({
  roles,
  onSaved,
}: {
  roles: RoleListItem[];
  onSaved: (msg: string) => void;
}) {
  const [selectedRole, setSelectedRole] = useState<RoleListItem | null>(
    roles.length > 0 ? roles[0] : null
  );
  const [savedRulesMap, setSavedRulesMap] = useState<
    Record<number, DataPermissionRule[]>
  >({});
  const [draftRules, setDraftRules] = useState<Record<string, string>>({});
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!selectedRole) return;
    setError("");
    if (savedRulesMap[selectedRole.id] !== undefined) {
      const map: Record<string, string> = {};
      savedRulesMap[selectedRole.id].forEach((r) => {
        map[r.module] = r.scopeType;
      });
      setDraftRules(map);
      return;
    }
    setIsLoading(true);
    fetchRoleDataPermissions(selectedRole.id)
      .then((data) => {
        setSavedRulesMap((prev) => ({ ...prev, [selectedRole.id]: data }));
        const map: Record<string, string> = {};
        data.forEach((r) => {
          map[r.module] = r.scopeType;
        });
        setDraftRules(map);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "加载失败"))
      .finally(() => setIsLoading(false));
  }, [selectedRole]);

  function handleSelectRole(role: RoleListItem) {
    setSelectedRole(role);
  }

  function setModuleScope(moduleCode: string, scope: string) {
    setDraftRules((prev) => ({ ...prev, [moduleCode]: scope }));
  }

  function resetModule(moduleCode: string) {
    setDraftRules((prev) => {
      const next = { ...prev };
      delete next[moduleCode];
      return next;
    });
  }

  const isDirty = useMemo(() => {
    if (!selectedRole) return false;
    const saved = savedRulesMap[selectedRole.id] ?? [];
    const savedMap: Record<string, string> = {};
    saved.forEach((r) => {
      savedMap[r.module] = r.scopeType;
    });
    const draftKeys = Object.keys(draftRules);
    const savedKeys = Object.keys(savedMap);
    if (draftKeys.length !== savedKeys.length) return true;
    return draftKeys.some((k) => draftRules[k] !== savedMap[k]);
  }, [draftRules, savedRulesMap, selectedRole]);

  async function handleSave() {
    if (!selectedRole) return;
    setIsSaving(true);
    setError("");
    try {
      const payload = Object.entries(draftRules)
        .filter(
          ([, scopeType]) =>
            scopeType !== "" && scopeType !== selectedRole.dataScope
        )
        .map(([module, scopeType]) => ({ module, scopeType }));
      const result = await setRoleDataPermissions(selectedRole.id, payload);
      setSavedRulesMap((prev) => ({ ...prev, [selectedRole.id]: result }));
      onSaved("数据权限配置已保存");
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="perm-data-tab-layout">
      <div className="perm-data-role-list">
        <div className="perm-data-role-list-title">选择角色</div>
        {roles.map((role) => (
          <div
            key={role.id}
            className={`perm-data-role-item${
              selectedRole?.id === role.id ? " active" : ""
            }`}
            onClick={() => handleSelectRole(role)}
          >
            <span>{role.name}</span>
            {role.isSystem && <span className="perm-system-badge">系统</span>}
          </div>
        ))}
      </div>

      <div className="perm-data-matrix">
        {!selectedRole ? (
          <div className="text-center py-5 text-muted">请在左侧选择角色</div>
        ) : isLoading ? (
          <div className="text-center py-4 text-muted" style={{ fontSize: 13 }}>
            加载中...
          </div>
        ) : (
          <>
            <div className="perm-data-matrix-header">
              <div className="perm-data-matrix-header-left">
                <strong>{selectedRole.name}</strong>
                <span className="ms-2 text-muted" style={{ fontSize: 12 }}>
                  默认范围：
                  {DATA_SCOPE_LABEL[selectedRole.dataScope] ??
                    selectedRole.dataScope}
                </span>
              </div>
              <div className="perm-data-matrix-header-right">
                {isDirty && (
                  <span className="perm-data-unsaved-hint">
                    <i className="bi bi-pencil-fill" /> 有未保存的修改
                  </span>
                )}
                <Button
                  type="primary"
                  size="small"
                  loading={isSaving}
                  disabled={!isDirty}
                  onClick={handleSave}
                >
                  保存配置
                </Button>
              </div>
            </div>

            {error ? (
              <div className="prototype-form-alert mb-3">{error}</div>
            ) : null}

            <div className="perm-data-default-scope">
              <i className="bi bi-info-circle" />
              未单独配置的模块将使用角色默认数据范围：
              <strong>
                {DATA_SCOPE_LABEL[selectedRole.dataScope] ??
                  selectedRole.dataScope}
              </strong>
            </div>

            <div className="perm-data-modules">
              {BUSINESS_MODULES.map((mod) => {
                const currentScope = draftRules[mod.code] ?? "";
                const effectiveScope = currentScope || selectedRole.dataScope;
                const isOverride = currentScope !== "";
                return (
                  <div
                    key={mod.code}
                    className={`perm-data-module-row${
                      isOverride ? " overridden" : ""
                    }`}
                  >
                    <div className="perm-data-module-info">
                      <i
                        className={`bi ${mod.icon}`}
                        style={{ color: mod.color }}
                      />
                      <span className="perm-data-module-name">{mod.name}</span>
                      {isOverride ? (
                        <span className="perm-data-override-badge">
                          已自定义
                        </span>
                      ) : (
                        <span className="perm-data-inherit-badge">
                          继承默认
                        </span>
                      )}
                    </div>
                    <div className="perm-data-module-scope">
                      <Select
                        searchMode="off"
                        size="small"
                        style={{ minWidth: 140 }}
                        value={effectiveScope}
                        onChange={(val) => {
                          if (val === selectedRole.dataScope) {
                            resetModule(mod.code);
                          } else {
                            setModuleScope(mod.code, val);
                          }
                        }}
                        options={MODULE_DATA_SCOPE_OPTIONS.map((opt) => ({
                          value: opt.value,
                          label:
                            opt.value === selectedRole.dataScope
                              ? `${opt.label} (默认)`
                              : opt.label,
                        }))}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function PermissionPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [activeTab, setActiveTab] = useState<Tab>("roles");
  const [roles, setRoles] = useState<RoleListItem[]>([]);
  const [permissions, setPermissions] = useState<PermissionListItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [modal, setModal] = useState<ModalState>({ type: "none" });
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    async function loadData() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const [roleData, permissionData] = await Promise.all([
          fetchRoles(),
          fetchPermissions(),
        ]);
        setRoles(roleData);
        setPermissions(permissionData);
      } catch (error) {
        setErrorMessage(
          error instanceof Error ? error.message : "数据加载失败"
        );
      } finally {
        setIsLoading(false);
      }
    }
    loadData();
  }, []);

  function handleRoleSaved(saved: RoleListItem) {
    setRoles((prev) => {
      const idx = prev.findIndex((r) => r.id === saved.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = saved;
        return next;
      }
      return [...prev, saved];
    });
    setModal({ type: "none" });
    messageApi.success(
      modal.type === "create" ? "角色创建成功" : "角色保存成功"
    );
  }

  function handlePermissionsSaved(roleId: number, permissionIds: number[]) {
    setRoles((prev) =>
      prev.map((r) => (r.id === roleId ? { ...r, permissionIds } : r))
    );
    setModal({ type: "none" });
    messageApi.success("功能权限配置已保存");
  }

  function handleDataPermissionsSaved() {
    setModal({ type: "none" });
    messageApi.success("数据权限配置已保存");
  }

  async function handleDeleteConfirm() {
    if (modal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deleteRole(modal.role.id);
      setRoles((prev) => prev.filter((r) => r.id !== modal.role.id));
      setModal({ type: "none" });
      messageApi.success("角色已删除");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  async function handleToggleStatus(role: RoleListItem) {
    const newStatus = role.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    try {
      const updated = await updateRole(role.id, {
        name: role.name,
        dataScope: role.dataScope,
        status: newStatus,
        permissionIds: role.permissionIds,
        remark: role.remark,
      });
      setRoles((prev) => prev.map((r) => (r.id === role.id ? updated : r)));
      messageApi.success(newStatus === "ACTIVE" ? "角色已启用" : "角色已禁用");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "操作失败");
    }
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="权限管理"
        actions={
          activeTab === "roles" ? (
            <PermissionControl permission="auth:role:create">
              <Button
                type="primary"
                size="small"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => setModal({ type: "create" })}
              >
                新增角色
              </Button>
            </PermissionControl>
          ) : null
        }
      />

      <div className="prototype-tab-nav prototype-card mb-4">
        <div
          className={`prototype-tab-item${
            activeTab === "roles" ? " active" : ""
          }`}
          onClick={() => setActiveTab("roles")}
        >
          角色管理
        </div>
        <div
          className={`prototype-tab-item${
            activeTab === "data-permissions" ? " active" : ""
          }`}
          onClick={() => setActiveTab("data-permissions")}
        >
          数据权限
        </div>
      </div>

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      {activeTab === "roles" &&
        (isLoading ? (
          <div className="text-center py-5 text-muted">数据加载中...</div>
        ) : roles.length === 0 ? (
          <div className="text-center py-5 text-muted">暂无角色数据</div>
        ) : (
          roles.map((role) => (
            <div key={role.id} className="prototype-role-card">
              <div className="prototype-role-header">
                <div className="prototype-role-info">
                  <div className="prototype-role-name-row">
                    <span className="prototype-role-name">{role.name}</span>
                    <StatusTag
                      variant={role.status === "ACTIVE" ? "success" : "warning"}
                      label={role.status === "ACTIVE" ? "启用" : "禁用"}
                    />
                    {role.isSystem && (
                      <span className="perm-system-badge">系统角色</span>
                    )}
                  </div>
                  <div className="prototype-role-desc">
                    {role.remark || `角色编码：${role.code}`}
                  </div>
                </div>
                <div className="prototype-role-stats">
                  <div>
                    用户数: <strong>{role.userCount}</strong>
                  </div>
                  <div>
                    功能权限: <strong>{role.permissionIds.length} 项</strong>
                  </div>
                  <div>
                    默认数据范围:{" "}
                    <strong>
                      {DATA_SCOPE_LABEL[role.dataScope] ?? role.dataScope}
                    </strong>
                  </div>
                </div>
                <div className="d-flex gap-2 flex-wrap">
                  <PermissionControl permission="auth:role:assign-permissions">
                    <Button
                      size="small"
                      icon={<i className="bi bi-key" />}
                      onClick={() => setModal({ type: "assign", role })}
                    >
                      功能权限
                    </Button>
                  </PermissionControl>
                  <PermissionControl permission="auth:role:set-data-permission">
                    <Button
                      size="small"
                      icon={<i className="bi bi-database-lock" />}
                      onClick={() => setModal({ type: "dataPermission", role })}
                    >
                      数据权限
                    </Button>
                  </PermissionControl>
                  <PermissionControl permission="auth:role:update">
                    <Button
                      size="small"
                      icon={<i className="bi bi-pencil" />}
                      onClick={() => setModal({ type: "edit", role })}
                    >
                      编辑
                    </Button>
                  </PermissionControl>
                  <PermissionControl permission="auth:role:update">
                    <Button
                      size="small"
                      icon={
                        role.status === "ACTIVE" ? (
                          <i className="bi bi-toggle-on" />
                        ) : (
                          <i className="bi bi-toggle-off" />
                        )
                      }
                      onClick={() => handleToggleStatus(role)}
                    >
                      {role.status === "ACTIVE" ? "禁用" : "启用"}
                    </Button>
                  </PermissionControl>
                  {!role.isSystem ? (
                    <PermissionControl permission="auth:role:delete">
                      <Button
                        size="small"
                        danger
                        icon={<i className="bi bi-trash" />}
                        onClick={() => setModal({ type: "delete", role })}
                      >
                        删除
                      </Button>
                    </PermissionControl>
                  ) : null}
                </div>
              </div>
            </div>
          ))
        ))}

      {activeTab === "data-permissions" &&
        (isLoading ? (
          <div className="text-center py-5 text-muted">数据加载中...</div>
        ) : (
          <div className="prototype-table-card" style={{ padding: 0 }}>
            <DataPermissionsTab
              roles={roles}
              onSaved={(msg) => messageApi.success(msg)}
            />
          </div>
        ))}

      {modal.type === "create" && (
        <RoleFormModal
          mode="create"
          onClose={() => setModal({ type: "none" })}
          onSaved={handleRoleSaved}
        />
      )}
      {modal.type === "edit" && (
        <RoleFormModal
          mode="edit"
          role={modal.role}
          onClose={() => setModal({ type: "none" })}
          onSaved={handleRoleSaved}
        />
      )}
      {modal.type === "assign" && (
        <AssignPermissionsModal
          role={modal.role}
          allPermissions={permissions}
          onClose={() => setModal({ type: "none" })}
          onSaved={handlePermissionsSaved}
        />
      )}
      {modal.type === "dataPermission" && (
        <DataPermissionModal
          role={modal.role}
          onClose={() => setModal({ type: "none" })}
          onSaved={handleDataPermissionsSaved}
        />
      )}
      {modal.type === "delete" && (
        <DeleteConfirmModal
          roleName={modal.role.name}
          onClose={() => setModal({ type: "none" })}
          onConfirm={handleDeleteConfirm}
          isDeleting={isDeleting}
        />
      )}
    </div>
  );
}

export default PermissionPage;
