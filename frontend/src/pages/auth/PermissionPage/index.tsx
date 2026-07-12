import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Checkbox,
  Form,
  Input,
  Modal,
  Switch,
  Space,
  Tree,
  message,
  type TableColumnsType,
} from "antd";
import {
  Building2,
  BriefcaseBusiness,
  Check,
  ChevronDown,
  ChevronRight,
  Database,
  Eye,
  FileText,
  FileDown,
  FileUp,
  Folder,
  FolderOpen,
  GraduationCap,
  KeyRound,
  LayoutGrid,
  Layers3,
  LockKeyhole,
  MenuSquare,
  PencilLine,
  Plus,
  Search,
  Settings2,
  Target,
  Shield,
  ShieldCheck,
  SquareCheckBig,
  SquareMousePointer,
  Trash2,
  Users,
  WalletCards,
  X,
  Settings,
  type LucideIcon,
} from "lucide-react";
import {
  createRole,
  deleteRole,
  fetchPermissions,
  fetchRoleDataPermissions,
  fetchRoleOperationPermissionScopes,
  fetchRoles,
  setRoleDataPermissions,
  setRoleOperationPermissionScopes,
  updateRole,
  type DataPermissionRule,
  type PermissionListItem,
  type RoleListItem,
  type DepartmentItem,
  fetchDepartments,
} from "@/api/auth";
import PermissionControl from "@/components/auth/PermissionControl";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import "@/styles/common.css";
import "./index.css";
import Select from "@/components/Select";
import type { DataNode } from "antd/es/tree";
import RoleUsersModal from "./components/RoleUsersModal";

type PermissionGroup = {
  groupId: number;
  groupName: string;
  groupIcon: LucideIcon;
  groupColor: string;
  items: PermissionListItem[];
};

type OperationScopeEditorState = {
  permissionId: number | null;
  permissionName: string;
  permissionCode?: string;
  scopeType: string;
  scopeValue?: string;
  relatedUserFields: string[];
  defaultUserField?: string;
};

type OperationScopeRuleState = {
  scopeType: string;
  scopeValue?: string;
  relatedUserFields: string[];
  defaultUserField?: string;
};

type MenuTreeNode = {
  menu: PermissionListItem;
  children: MenuTreeNode[];
  directButtons: PermissionListItem[];
  depth: number;
};

type DeptNode = DepartmentItem & { children: DeptNode[] };

function buildDeptTree(flat: DepartmentItem[]): DeptNode[] {
  const map = new Map<number, DeptNode>();
  flat.forEach((item) => {
    map.set(item.id, { ...item, children: [] });
  });
  const roots: DeptNode[] = [];
  flat.forEach((item) => {
    const node = map.get(item.id);
    if (!node) return;
    if (item.parentId != null && map.has(item.parentId)) {
      map.get(item.parentId)!.children.push(node);
    } else {
      roots.push(node);
    }
  });
  return roots;
}

function deptTreeToDataNodes(tree: DeptNode[]): DataNode[] {
  return tree.map((node) => ({
    key: node.id,
    title: `${node.name}${node.code ? `（${node.code}）` : ""}`,
    children: deptTreeToDataNodes(node.children),
  }));
}

function encodeDeptIds(deptIds: number[]) {
  return deptIds.length > 0 ? deptIds.join(",") : undefined;
}

function decodeDeptIds(scopeValue?: string) {
  if (!scopeValue) return [];
  return scopeValue
    .split(",")
    .map((item) => Number.parseInt(item, 10))
    .filter((item) => Number.isFinite(item) && item > 0);
}

const VIRTUAL_SYSTEM_MENU_ID = -9001;
const VIRTUAL_OVERVIEW_MENU_ID = -9002;

const SYSTEM_MANAGEMENT_MENU_CODES = new Set([
  "auth:department",
  "auth:post",
  "auth:user",
  "auth:role",
  "auth:permission",
  "system:scheduled-job",
  "system:order-channel:menu",
  "system:supplier:menu",
  "settings:crm-lead-rule",
  "system:operation-log",
]);

const OVERVIEW_MENU_CODES = new Set(["dashboard:view", "notification:view"]);
const LEGACY_AI_CUSTOMER_LEAD_PREFIX = "crm:ai-phone-customer-lead";
const LEGACY_C_LEAD_CODE = "crm:lead";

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
  { value: "CUSTOM", label: "自定义部门" },
  { value: "NONE", label: "无权限" },
];

const PAGE_DATA_SCOPE_OPTIONS = [
  { value: "", label: "继承默认数据范围" },
  ...DATA_SCOPE_OPTIONS,
];

const RELATED_USER_FIELD_OPTIONS = [
  { value: "order.created_by", label: "订单创建者ID" },
  { value: "order.owner_id", label: "订单所有者/负责人ID" },
  { value: "order.teacher_id", label: "订单班主任/教务老师ID" },
  { value: "order.recruiter_id", label: "订单招生老师ID" },
  { value: "order.source_owner_id", label: "订单来源负责人ID" },
  { value: "student.created_by", label: "学员创建者ID" },
  { value: "student.owner_id", label: "学员所有者/负责人ID" },
  { value: "student.recruiter_id", label: "学员招生老师ID" },
  { value: "student.source_owner_id", label: "学员来源负责人ID" },
];

function isViewPermission(item: PermissionListItem) {
  if (item.type === "MENU") return false;
  if (item.type === "DATA") return false;
  if (item.type === "VIEW") return true;
  return /(:view|:list|:detail)$/.test(item.code);
}

function isActionPermission(item: PermissionListItem) {
  if (item.type === "MENU") return false;
  if (item.type === "VIEW") return false;
  if (item.type === "DATA") return false;
  return !isViewPermission(item);
}

const DATA_SCOPE_MODULE_ALIASES: Record<string, string> = {
  "crm:c-lead": "crm:c-lead:list",
  "crm:c-customer": "crm:c-customer:list",
  "crm:c-deal": "crm:c-deal:list",
  "crm:deal": "crm:c-deal:list",
  "crm:c-contract": "crm:c-contract:list",
  "crm:c-payment": "crm:c-payment:list",
};

function normalizeDataScopeModule(moduleCode: string) {
  if (DATA_SCOPE_MODULE_ALIASES[moduleCode]) {
    return DATA_SCOPE_MODULE_ALIASES[moduleCode];
  }
  if (moduleCode.endsWith(":menu")) {
    return moduleCode.replace(/:menu$/, ":view");
  }
  return moduleCode;
}

function buildDataScopeRuleMap(rules: DataPermissionRule[]) {
  return rules.reduce<Record<string, { scopeType: string; scopeValue?: string }>>(
    (map, rule) => {
      map[normalizeDataScopeModule(rule.module)] = {
        scopeType: rule.scopeType,
        scopeValue: rule.scopeValue,
      };
      return map;
    },
    {}
  );
}

const GROUP_COLORS: Array<{ icon: LucideIcon; color: string }> = [
  { icon: LayoutGrid, color: "#4a90e2" },
  { icon: Users, color: "#10b981" },
  { icon: Database, color: "#f59e0b" },
  { icon: Building2, color: "#8b5cf6" },
  { icon: Shield, color: "#ef4444" },
  { icon: Settings2, color: "#64748b" },
];

const ROLE_ACCENTS: Array<{ icon: LucideIcon; color: string }> = [
  { icon: ShieldCheck, color: "#3b82f6" },
  { icon: GraduationCap, color: "#22c55e" },
  { icon: BriefcaseBusiness, color: "#f97316" },
  { icon: Users, color: "#8b5cf6" },
  { icon: Target, color: "#fb923c" },
  { icon: WalletCards, color: "#2563eb" },
  { icon: Shield, color: "#16a34a" },
  { icon: LockKeyhole, color: "#60a5fa" },
  { icon: FileText, color: "#ef4444" },
];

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

function buildMenuNode(
  menu: PermissionListItem,
  childrenMap: Map<number | null, PermissionListItem[]>,
  depth = 0
): MenuTreeNode {
  const children = buildMenuTree(menu.id, childrenMap, depth + 1);
  const directButtons = (childrenMap.get(menu.id) ?? []).filter((item) => item.type !== "MENU");
  return {
    menu,
    children,
    directButtons,
    depth,
  };
}

function normalizePermissionHierarchy(
  items: PermissionListItem[]
): PermissionListItem[] {
  const systemMenu = items.find((item) => item.code === "system:menu");
  const systemMenuId = systemMenu?.id ?? VIRTUAL_SYSTEM_MENU_ID;
  const hasSystemChildren = items.some((item) =>
    SYSTEM_MANAGEMENT_MENU_CODES.has(item.code)
  );
  const normalizedItems = items.map((item) => {
    if (!SYSTEM_MANAGEMENT_MENU_CODES.has(item.code)) {
      return item;
    }
    return {
      ...item,
      parentId: systemMenuId,
    };
  });

  if (systemMenu || !hasSystemChildren) {
    return normalizedItems;
  }

  return [
    ...normalizedItems,
    {
      id: VIRTUAL_SYSTEM_MENU_ID,
      code: "system:menu",
      name: "系统管理",
      type: "MENU",
      sort: 90,
      status: "ACTIVE",
    },
  ];
}

function buildMenuTree(
  groupId: number,
  childrenMap: Map<number | null, PermissionListItem[]>,
  depth = 0
): MenuTreeNode[] {
  const menus = (childrenMap.get(groupId) ?? []).filter((item) => item.type === "MENU");
  return menus.map((menu) => buildMenuNode(menu, childrenMap, depth));
}

function flattenMenuTree(nodes: MenuTreeNode[]): MenuTreeNode[] {
  return nodes.flatMap((node) => [node, ...flattenMenuTree(node.children)]);
}

function hasSelectedDescendant(node: MenuTreeNode, selected: Set<number>) {
  return (
    node.children.some((child) => selected.has(child.menu.id) || hasSelectedDescendant(child, selected))
  );
}

function findMenuPath(
  nodes: MenuTreeNode[],
  targetId: number,
  trail: MenuTreeNode[] = []
): MenuTreeNode[] | null {
  for (const node of nodes) {
    const nextTrail = [...trail, node];
    if (node.menu.id === targetId) {
      return nextTrail;
    }
    const childMatch = findMenuPath(node.children, targetId, nextTrail);
    if (childMatch) {
      return childMatch;
    }
  }
  return null;
}

function filterMenuTree(nodes: MenuTreeNode[], query: string): MenuTreeNode[] {
  const keyword = query.trim().toLowerCase();
  if (!keyword) {
    return nodes;
  }

  return nodes.flatMap((node) => {
    const directMatch =
      node.menu.name.toLowerCase().includes(keyword) ||
      node.menu.code.toLowerCase().includes(keyword);
    const filteredChildren = filterMenuTree(node.children, query);

    if (directMatch) {
      return [
        {
          ...node,
          children: node.children,
        },
      ];
    }

    if (filteredChildren.length > 0) {
      return [
        {
          ...node,
          children: filteredChildren,
        },
      ];
    }

    return [];
  });
}

function getPermissionIcon(code: string): LucideIcon {
  if (code.includes("view") || code.includes("detail") || code.includes("list")) return Eye;
  if (code.includes("add") || code.includes("create")) return Plus;
  if (code.includes("import") || code.includes("upload")) return FileUp;
  if (code.includes("assign") || code.includes("distribution")) return Layers3;
  if (code.includes("delete") || code.includes("remove")) return Trash2;
  if (code.includes("question-bank")) return MenuSquare;
  if (code.includes("exam-paper")) return FileDown;
  if (code.includes("course-system")) return Layers3;
  if (code.includes("course")) return Folder;
  if (code.includes("student")) return SquareMousePointer;
  if (code.includes("finance")) return Database;
  if (code.includes("approval")) return ShieldCheck;
  if (code.includes("auth")) return LockKeyhole;
  if (code.includes("system")) return FolderOpen;
  return Folder;
}

function normalizePermissionCode(code: string) {
  return code.startsWith(LEGACY_AI_CUSTOMER_LEAD_PREFIX)
    ? code.replace(LEGACY_AI_CUSTOMER_LEAD_PREFIX, "crm:ai-customer-lead")
    : code;
}

function isLegacyCLeadPermission(code: string) {
  return code === LEGACY_C_LEAD_CODE || code.startsWith(`${LEGACY_C_LEAD_CODE}:`);
}

function getGroupIcon(code: string): LucideIcon {
  if (code.includes("course")) return Layers3;
  if (code.includes("finance")) return Database;
  if (code.includes("approval")) return ShieldCheck;
  if (code.includes("auth")) return LockKeyhole;
  if (code.includes("system")) return FolderOpen;
  if (code.includes("ai-phone")) return SquareMousePointer;
  return Folder;
}

function getPermissionDisplayName(permission: PermissionListItem) {
  if (permission.code === "auth:permission" || permission.code === "auth:role") {
    return "权限管理";
  }
  if (permission.code.startsWith(LEGACY_AI_CUSTOMER_LEAD_PREFIX)) {
    return "AI客户线索";
  }
  if (permission.code === "crm:ai-customer-lead:menu") {
    return "AI客户线索";
  }
  if (permission.code === "crm:c-customer") {
    return "客户跟进";
  }
  return permission.name;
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
  const hasModernCLead = allPermissions.some(
    (p) => p.code === "crm:c-lead" || p.code.startsWith("crm:c-lead:")
  );
  const visiblePermissions = hasModernCLead
    ? allPermissions.filter((p) => !isLegacyCLeadPermission(p.code))
    : allPermissions;
  const menuPermissions = visiblePermissions.filter((p) => p.type === "MENU");
  const topMenus = menuPermissions.filter((p) => p.parentId == null);
  const childrenMap = buildChildrenMap(visiblePermissions);
  const overviewMenus = topMenus.filter((menu) => OVERVIEW_MENU_CODES.has(menu.code));
  const otherTopMenus = topMenus.filter((menu) => !OVERVIEW_MENU_CODES.has(menu.code));

  if (topMenus.length === 0) {
    if (visiblePermissions.length === 0) return [];
    return [
      {
        groupId: 0,
        groupName: "全部权限",
        groupIcon: ShieldCheck,
        groupColor: "#10b981",
        items: visiblePermissions,
      },
    ];
  }

  const groups: PermissionGroup[] = [];

  if (overviewMenus.length > 0) {
    groups.push({
      groupId: VIRTUAL_OVERVIEW_MENU_ID,
      groupName: "概览",
      groupIcon: LayoutGrid,
      groupColor: "#0ea5e9",
      items: overviewMenus,
    });
  }

  otherTopMenus.forEach((menu, idx) => {
    const descendants = collectDescendantPermissions(menu.id, childrenMap);
    const colorEntry = GROUP_COLORS[idx % GROUP_COLORS.length];
    groups.push({
      groupId: menu.id,
      groupName: getPermissionDisplayName(menu),
      groupIcon: getGroupIcon(menu.code),
      groupColor: colorEntry.color,
      items: [menu, ...descendants],
    });
  });

  return groups;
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
          <PermissionControl permission={mode === "create" ? "auth:role:create" : "auth:role:update"}>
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

function AssignPermissionsPanel({
  role,
  allPermissions,
  onClose,
  onSaved,
}: {
  role: RoleListItem;
  allPermissions: PermissionListItem[];
  onClose: () => void;
  onSaved: (updated: RoleListItem) => void;
}) {
  const [selected, setSelected] = useState<Set<number>>(
    new Set(role.permissionIds)
  );
  const [defaultDataScope, setDefaultDataScope] = useState(role.dataScope || "ALL");
  const normalizedPermissions = useMemo(
    () => normalizePermissionHierarchy(allPermissions),
    [allPermissions]
  );
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");
  const [expandedMenuIds, setExpandedMenuIds] = useState<Set<number>>(
    () => new Set()
  );
  const [collapsedGroupIds, setCollapsedGroupIds] = useState<Set<number> | null>(
    null
  );
  const [menuQuery, setMenuQuery] = useState("");
  const [activeMenuId, setActiveMenuId] = useState<number | null>(null);
  const [operationScopeRules, setOperationScopeRules] = useState<
    Record<number, OperationScopeRuleState>
  >({});
  const [operationScopeEditor, setOperationScopeEditor] = useState<OperationScopeEditorState>({
    permissionId: null,
    permissionName: "",
    scopeType: "",
    relatedUserFields: [],
  });
  const [pageDataScopeRules, setPageDataScopeRules] = useState<
    Record<string, { scopeType: string; scopeValue?: string }>
  >({});
  const [deptTree, setDeptTree] = useState<DeptNode[]>([]);
  const [selectedPageDeptIds, setSelectedPageDeptIds] = useState<Record<string, number[]>>({});

  const groups = useMemo(() => buildPermissionGroups(normalizedPermissions), [
    normalizedPermissions,
  ]);
  const groupIdsKey = useMemo(
    () => groups.map((group) => group.groupId).join(","),
    [groups]
  );
  const childrenMap = useMemo(() => buildChildrenMap(normalizedPermissions), [
    normalizedPermissions,
  ]);
  const menuTree = useMemo(
    () =>
      groups.map((group) => ({
        ...group,
        tree:
          group.groupId === VIRTUAL_OVERVIEW_MENU_ID
            ? group.items.map((item) => buildMenuNode(item, childrenMap))
            : [buildMenuNode(group.items[0], childrenMap)],
      })),
    [childrenMap, groups]
  );
  const visibleTree = useMemo(
    () =>
      menuTree
        .map((group) => ({
          ...group,
          tree: filterMenuTree(group.tree, menuQuery),
        }))
        .filter((group) => group.tree.length > 0),
    [menuQuery, menuTree]
  );
  const visibleFlatMenus = useMemo(
    () => visibleTree.flatMap((group) => flattenMenuTree(group.tree)),
    [visibleTree]
  );
  const menuMap = useMemo(() => {
    const map = new Map<number, MenuTreeNode>();
    const walk = (nodes: MenuTreeNode[]) => {
      nodes.forEach((node) => {
        map.set(node.menu.id, node);
        walk(node.children);
      });
    };
    menuTree.forEach((group) => walk(group.tree));
    return map;
  }, [menuTree]);
  const deptDataNodes = useMemo(() => deptTreeToDataNodes(deptTree), [deptTree]);

  useEffect(() => {
    const groupIds = groups.map((group) => group.groupId);
    setCollapsedGroupIds(new Set(groupIds));
    setExpandedMenuIds(new Set());
  }, [groupIdsKey, groups, role.id]);

  useEffect(() => {
    async function loadScopes() {
      const [dataScopeData, operationScopeData, departments] = await Promise.all([
        fetchRoleDataPermissions(role.id),
        fetchRoleOperationPermissionScopes(role.id),
        fetchDepartments(),
      ]);
      const nextRules: Record<number, OperationScopeRuleState> = {};
      operationScopeData.forEach((item) => {
        nextRules[item.permissionId] = {
          scopeType: item.scopeType,
          scopeValue: item.scopeValue,
          relatedUserFields: item.relatedUserFields ?? [],
          defaultUserField: item.defaultUserField,
        };
      });
      setPageDataScopeRules(buildDataScopeRuleMap(dataScopeData));
      setOperationScopeRules(nextRules);
      const tree = buildDeptTree(departments);
      setDeptTree(tree);
    }

    void loadScopes().catch((err) => {
      setError(err instanceof Error ? err.message : "加载权限范围失败");
    });
  }, [role.id]);

  useEffect(() => {
    if (activeMenuId == null && visibleFlatMenus.length > 0) {
      setActiveMenuId(visibleFlatMenus[0].menu.id);
    }
  }, [activeMenuId, visibleFlatMenus]);

  useEffect(() => {
    if (activeMenuId == null) return;
    if (!visibleFlatMenus.some((node) => node.menu.id === activeMenuId)) {
      setActiveMenuId(visibleFlatMenus[0]?.menu.id ?? null);
    }
  }, [activeMenuId, visibleFlatMenus]);

  function applySelection(ids: number[], checked: boolean) {
    setSelected((prev) => {
      const next = new Set(prev);
      ids.forEach((id) => {
        if (checked) next.add(id);
        else next.delete(id);
      });
      return next;
    });
  }

  function toggleGroup(items: PermissionListItem[]) {
    const ids = items.filter((item) => item.type === "MENU").map((item) => item.id);
    const allChecked = ids.every((id) => selected.has(id));
    applySelection(ids, !allChecked);
  }

  function getEffectiveOperationScope(permissionId: number) {
    return operationScopeRules[permissionId] ?? {
      scopeType: "",
      scopeValue: undefined,
      relatedUserFields: [],
      defaultUserField: undefined,
    };
  }

  function updateOperationScope(permissionId: number, rule: OperationScopeRuleState) {
    setOperationScopeRules((prev) => ({
      ...prev,
      [permissionId]: rule,
    }));
  }

  function getPageDataScope(moduleCode: string) {
    return pageDataScopeRules[moduleCode] ?? { scopeType: "", scopeValue: undefined };
  }

  function updatePageDataScope(moduleCode: string, scopeType: string, scopeValue?: string) {
    setPageDataScopeRules((prev) => ({
      ...prev,
      [moduleCode]: { scopeType, scopeValue },
    }));
  }

  function getPageDataScopeDeptIds(moduleCode: string) {
    const cached = selectedPageDeptIds[moduleCode];
    if (cached) return cached;
    return decodeDeptIds(getPageDataScope(moduleCode).scopeValue);
  }

  function updatePageDataScopeDeptIds(moduleCode: string, deptIds: number[]) {
    setSelectedPageDeptIds((prev) => ({
      ...prev,
      [moduleCode]: deptIds,
    }));
    updatePageDataScope(moduleCode, "CUSTOM", encodeDeptIds(deptIds));
  }

  function openOperationScopeEditor(permission: PermissionListItem) {
    const scope = getEffectiveOperationScope(permission.id);
    setOperationScopeEditor({
      permissionId: permission.id,
      permissionName: permission.name,
      permissionCode: permission.code,
      scopeType: scope.scopeType || "",
      scopeValue: scope.scopeValue,
      relatedUserFields: scope.relatedUserFields ?? [],
      defaultUserField: scope.defaultUserField,
    });
  }

  function saveOperationScopeEditor() {
    if (!operationScopeEditor.permissionId) return;
    const relatedUserFields = Array.from(new Set(operationScopeEditor.relatedUserFields));
    const defaultUserField =
      operationScopeEditor.defaultUserField && relatedUserFields.includes(operationScopeEditor.defaultUserField)
        ? operationScopeEditor.defaultUserField
        : relatedUserFields[0];
    if (operationScopeEditor.scopeType) {
      setSelected((prev) => {
        const next = new Set(prev);
        next.add(operationScopeEditor.permissionId!);
        return next;
      });
    }
    updateOperationScope(operationScopeEditor.permissionId, {
      scopeType: operationScopeEditor.scopeType,
      scopeValue: operationScopeEditor.scopeValue,
      relatedUserFields,
      defaultUserField,
    });
  }

  function toggleNode(node: MenuTreeNode) {
    applySelection([node.menu.id], !selected.has(node.menu.id));
  }

  function toggleGroupExpanded(groupId: number) {
    setCollapsedGroupIds((prev) => {
      const next = new Set(prev ?? groups.map((group) => group.groupId));
      if (next.has(groupId)) {
        next.delete(groupId);
      } else {
        next.add(groupId);
      }
      return next;
    });
  }

  function getSelectedActionCount(node: MenuTreeNode): number {
    const directCount = node.directButtons.filter((item) => isActionPermission(item) && selected.has(item.id)).length;
    const childCount = node.children.reduce((sum, child) => sum + getSelectedActionCount(child), 0);
    return directCount + childCount;
  }

  function renderMenuNode(node: MenuTreeNode, level = 0) {
    const isChecked = selected.has(node.menu.id);
    const isIndeterminate = !isChecked && hasSelectedDescendant(node, selected);
    const isActive = activeMenuId === node.menu.id;
    const hasChildren = node.children.length > 0;
    const isExpanded = expandedMenuIds.has(node.menu.id);
    const Icon = getPermissionIcon(node.menu.code);
    const selectedActionCount = getSelectedActionCount(node);

    return (
      <div key={node.menu.id} className="perm-page-node-wrap">
        <button
          type="button"
          className={`perm-page-tree-node${isActive ? " active" : ""}`}
          style={{ paddingLeft: 16 + level * 18 }}
          onClick={() => setActiveMenuId(node.menu.id)}
        >
          <span className="perm-page-tree-node-left">
            <span
              className="perm-page-tree-arrow-button"
              role="button"
              tabIndex={0}
              aria-label={hasChildren ? "展开或收起菜单" : undefined}
              onClick={(e) => {
                e.stopPropagation();
                if (!hasChildren) return;
                setExpandedMenuIds((prev) => {
                  const next = new Set(prev);
                  if (next.has(node.menu.id)) {
                    next.delete(node.menu.id);
                  } else {
                    next.add(node.menu.id);
                  }
                  return next;
                });
              }}
              onKeyDown={(e) => {
                if (e.key !== "Enter" && e.key !== " ") return;
                e.preventDefault();
                e.stopPropagation();
                if (!hasChildren) return;
                setExpandedMenuIds((prev) => {
                  const next = new Set(prev);
                  if (next.has(node.menu.id)) {
                    next.delete(node.menu.id);
                  } else {
                    next.add(node.menu.id);
                  }
                  return next;
                });
              }}
            >
              {hasChildren ? (
                isExpanded ? (
                  <ChevronDown size={14} />
                ) : (
                  <ChevronRight size={14} />
                )
              ) : (
                <span className="perm-page-tree-arrow-placeholder" />
              )}
            </span>
            <Checkbox
              checked={isChecked}
              indeterminate={isIndeterminate}
              onChange={() => toggleNode(node)}
            />
            <Icon size={15} color={isChecked || isIndeterminate ? "#2563eb" : "#64748b"} />
            <span className="perm-page-tree-label">{node.menu.name}</span>
            {selectedActionCount > 0 ? (
              <span className="perm-page-action-badge" title={`已分配${selectedActionCount}个操作权限`}>
                {selectedActionCount}
              </span>
            ) : null}
          </span>
        </button>
        {hasChildren && isExpanded ? (
          <div className="perm-page-tree-children">
            {node.children.map((child) => renderMenuNode(child, level + 1))}
          </div>
        ) : null}
      </div>
    );
  }

  async function handleSave() {
    setIsSaving(true);
    setError("");
    try {
      const validPermissionIds = new Set(
        allPermissions.filter((item) => item.id > 0).map((item) => item.id)
      );
      const permissionIds = Array.from(selected).filter((id) =>
        validPermissionIds.has(id)
      );
      const operationRules = Object.entries(operationScopeRules)
        .filter(([permissionId, scope]) =>
          permissionIds.includes(Number(permissionId)) && Boolean(scope.scopeType)
        )
        .map(([permissionId, scope]) => ({
          permissionId: Number(permissionId),
          scopeType: scope.scopeType,
          scopeValue: scope.scopeValue,
          relatedUserFields: scope.relatedUserFields ?? [],
          defaultUserField: scope.defaultUserField,
        }));
      const dataRules = Object.entries(pageDataScopeRules)
        .filter(([, scope]) => Boolean(scope.scopeType))
        .map(([module, scope]) => ({
          module,
          scopeType: scope.scopeType,
          scopeValue: scope.scopeValue,
        }));
      const updatedRole = await updateRole(role.id, {
        name: role.name,
        dataScope: defaultDataScope,
        status: role.status,
        permissionIds,
        remark: role.remark,
      });
      await setRoleDataPermissions(role.id, dataRules);
      await setRoleOperationPermissionScopes(role.id, operationRules);
      onSaved(updatedRole);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setIsSaving(false);
    }
  }

  const currentMenu = activeMenuId ? menuMap.get(activeMenuId) : null;
  const currentDataScopeModule = currentMenu
    ? normalizeDataScopeModule(currentMenu.menu.code)
    : "";
  const currentPathInfo = currentMenu
    ? menuTree.reduce<{
        groupName: string;
        path: MenuTreeNode[];
      } | null>((matched, group) => {
        if (matched) return matched;
        const path = findMenuPath(group.tree, currentMenu.menu.id);
        return path ? { groupName: group.groupName, path } : null;
      }, null)
    : null;
  const breadcrumbLabels = currentPathInfo
    ? [
        currentPathInfo.groupName,
        ...currentPathInfo.path.map((node) => getPermissionDisplayName(node.menu)),
      ]
        .filter((label, index, labels) => index === 0 || label !== labels[index - 1])
    : currentMenu
      ? [getPermissionDisplayName(currentMenu.menu)]
      : [];
  const currentViewPermissions = currentMenu?.directButtons.filter(isViewPermission) ?? [];
  const currentActionPermissions = currentMenu?.directButtons.filter(isActionPermission) ?? [];
  const currentSelectedViewCount = currentViewPermissions.filter((item) => selected.has(item.id)).length;
  const currentSelectedActionCount = currentActionPermissions.filter((item) => selected.has(item.id)).length;
  const currentPageDataScope = currentDataScopeModule
    ? getPageDataScope(currentDataScopeModule)
    : { scopeType: "", scopeValue: undefined };
  const currentPageDeptIds = currentDataScopeModule
    ? getPageDataScopeDeptIds(currentDataScopeModule)
    : [];
  const relatedUserFieldOptions = RELATED_USER_FIELD_OPTIONS;
  const defaultUserFieldOptions = operationScopeEditor.relatedUserFields
    .map((field) => RELATED_USER_FIELD_OPTIONS.find((option) => option.value === field))
    .filter((option): option is { value: string; label: string } => Boolean(option));

  return (
    <div className="perm-page-editor-shell">
      <div className="perm-page-editor-header">
        <div>
          <div className="perm-page-editor-title">编辑{role.name}权限</div>
          <div className="perm-page-editor-subtitle">
            可为角色分配功能权限、默认数据范围和操作数据范围
          </div>
        </div>
        <div className="perm-page-editor-actions">
          <Button onClick={onClose} icon={<X size={16} />}>
            返回
          </Button>
          <PermissionControl permission="auth:role:assign-permissions">
            <Button
              type="primary"
              loading={isSaving}
              onClick={handleSave}
              icon={<Check size={16} />}
            >
              保存
            </Button>
          </PermissionControl>
        </div>
      </div>

      <div className="perm-page-editor-meta">
        <div className="perm-page-editor-role-meta">
          <span>当前角色：{role.name}</span>
          <span>角色编码：{role.code}</span>
        </div>
        <div className="perm-page-default-scope">
          <span className="perm-page-default-scope-label">默认数据范围</span>
          <Select
            value={defaultDataScope}
            onChange={(value) => setDefaultDataScope(value || "ALL")}
            options={DATA_SCOPE_OPTIONS}
            searchMode="off"
          />
        </div>
      </div>

      <div className="perm-page-editor-body">
        <aside className="perm-page-editor-sidebar">
          <div className="perm-page-search">
            <Search size={16} />
            <Input
              value={menuQuery}
              onChange={(e) => setMenuQuery(e.target.value)}
              placeholder="搜索菜单名称"
              bordered={false}
            />
          </div>
          <div className="perm-page-tree-scroll">
            <div className="perm-page-tree">
              {visibleTree.map((group) => {
                const menuItems = group.items.filter((item) => item.type === "MENU");
                const groupChecked =
                  menuItems.length > 0 && menuItems.every((item) => selected.has(item.id));
                const groupIndeterminate =
                  menuItems.some((item) => selected.has(item.id)) && !groupChecked;
                const GroupIcon = group.groupIcon;
                const groupIconColor =
                  group.groupId === VIRTUAL_OVERVIEW_MENU_ID
                    ? "#0ea5e9"
                    : group.groupColor;
                const groupExpanded =
                  menuQuery.trim().length > 0 ||
                  (collapsedGroupIds !== null && !collapsedGroupIds.has(group.groupId));
                const selectedActionCount = group.tree.reduce(
                  (sum, node) => sum + getSelectedActionCount(node),
                  0
                );
                return (
                  <div key={group.groupId} className="perm-page-tree-group">
                    <button
                      type="button"
                      className="perm-page-tree-root"
                      onClick={() => setActiveMenuId(group.tree[0]?.menu.id ?? null)}
                    >
                      <span className="perm-page-tree-root-left">
                        <span
                          className="perm-page-tree-arrow-button"
                          role="button"
                          tabIndex={0}
                          aria-label="展开或收起分组"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleGroupExpanded(group.groupId);
                          }}
                          onKeyDown={(e) => {
                            if (e.key !== "Enter" && e.key !== " ") return;
                            e.preventDefault();
                            e.stopPropagation();
                            toggleGroupExpanded(group.groupId);
                          }}
                        >
                          {group.tree.length > 0 ? (
                            groupExpanded ? (
                              <ChevronDown size={14} />
                            ) : (
                              <ChevronRight size={14} />
                            )
                          ) : (
                            <span className="perm-page-tree-arrow-placeholder" />
                          )}
                        </span>
                        {(() => {
                          return (
                            <>
                              <Checkbox
                                checked={groupChecked}
                                indeterminate={groupIndeterminate}
                                onChange={() => toggleGroup(menuItems)}
                              />
                              <GroupIcon
                                size={16}
                                color={groupIconColor}
                              />
                              <span className="perm-page-tree-label">{group.groupName}</span>
                              {selectedActionCount > 0 ? (
                                <span className="perm-page-action-badge" title={`已分配${selectedActionCount}个操作权限`}>
                                  {selectedActionCount}
                                </span>
                              ) : null}
                            </>
                          );
                        })()}
                      </span>
                    </button>
                    {groupExpanded ? (
                      <div className="perm-page-tree-children">
                        {group.groupId === VIRTUAL_OVERVIEW_MENU_ID ? (
                          group.tree.map((node) => renderMenuNode(node))
                        ) : group.tree[0]?.children.length ? (
                          group.tree[0].children.map((node) => renderMenuNode(node))
                        ) : (
                          <div className="perm-page-empty">未匹配到菜单</div>
                        )}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
          <div className="perm-page-sidebar-footer">
            <span>菜单树支持独立滚动</span>
            <ChevronDown size={16} />
          </div>
        </aside>

        <section className="perm-page-editor-content">
          {currentMenu ? (
            <>
              <div className="perm-page-breadcrumb">
                {breadcrumbLabels.map((label, index) => (
                  <span key={`${label}-${index}`}>
                    {index > 0 ? (
                      <span className="perm-page-breadcrumb-sep">/</span>
                    ) : null}
                    {index === breadcrumbLabels.length - 1 ? (
                      <strong>{label}</strong>
                    ) : (
                      label
                    )}
                  </span>
                ))}
              </div>
              <div className="perm-page-tip">
                <ShieldCheck size={16} />
                配置当前页面的视图权限、页面数据范围、操作权限与操作数据范围
              </div>

              <div className="perm-page-section">
                <div className="perm-page-section-head">
                  <h3>
                    视图权限
                    <span className="perm-page-section-count">
                      已选 {currentSelectedViewCount}/{currentViewPermissions.length}
                    </span>
                  </h3>
                </div>
                <div className="perm-page-permission-scroll">
                  {currentViewPermissions.length > 0 ? (
                    <div className="perm-page-permission-grid">
                      {currentViewPermissions.map((item) => {
                        const checked = selected.has(item.id);
                        const Icon = getPermissionIcon(item.code);
                        return (
                          <div key={item.id} className="perm-page-permission-card">
                            <label className="perm-page-permission-check">
                              <Checkbox checked={checked} onChange={() => applySelection([item.id], !checked)} />
                              <span className="perm-page-permission-icon">
                                <Icon size={18} />
                              </span>
                              <div className="perm-page-permission-main">
                                <div className="perm-page-permission-name">{item.name}</div>
                                <div className="perm-page-permission-code">
                                  {normalizePermissionCode(item.code)}
                                </div>
                              </div>
                            </label>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="perm-page-empty">当前页面暂无视图权限</div>
                  )}
                </div>
              </div>

              <div className="perm-page-section">
                <div className="perm-page-section-head">
                  <h3>
                    页面数据范围
                    <span className="perm-page-section-count">
                      {currentDataScopeModule || "未映射"}
                    </span>
                  </h3>
                </div>
                <div className="perm-page-data-scope-panel">
                  <div className="perm-page-data-scope-main">
                    <div className="perm-page-data-scope-meta">
                      <span className="perm-page-data-scope-label">
                        {getPermissionDisplayName(currentMenu.menu)}
                      </span>
                      <span className="perm-page-data-scope-hint">
                        未配置时继承顶部默认数据范围
                      </span>
                    </div>
                    <Select
                      value={currentPageDataScope.scopeType || undefined}
                      onChange={(value) => {
                        const nextScopeType = value || "";
                        if (!currentDataScopeModule) return;
                        if (nextScopeType !== "CUSTOM") {
                          updatePageDataScope(currentDataScopeModule, nextScopeType, undefined);
                          return;
                        }
                        updatePageDataScopeDeptIds(currentDataScopeModule, currentPageDeptIds);
                      }}
                      options={PAGE_DATA_SCOPE_OPTIONS}
                      searchMode="off"
                      allowClear
                      placeholder="配置页面数据范围"
                    />
                  </div>
                  {currentPageDataScope.scopeType === "CUSTOM" ? (
                    <div className="perm-page-data-scope-tree">
                      <Tree
                        checkable
                        checkedKeys={currentPageDeptIds}
                        treeData={deptDataNodes}
                        onCheck={(keys) => {
                          const nextKeys = Array.isArray(keys) ? keys : keys.checked;
                          const nextDeptIds = nextKeys
                            .map((key) => Number(key))
                            .filter((id) => Number.isFinite(id));
                          if (!currentDataScopeModule) return;
                          updatePageDataScopeDeptIds(currentDataScopeModule, nextDeptIds);
                        }}
                      />
                    </div>
                  ) : null}
                </div>
              </div>

              <div className="perm-page-section">
                <div className="perm-page-section-head">
                  <h3>
                    操作权限
                    <span className="perm-page-section-count">
                      已选 {currentSelectedActionCount}/{currentActionPermissions.length}
                    </span>
                  </h3>
                  <Button
                    type="text"
                    icon={<SquareCheckBig size={16} />}
                    onClick={() => {
                      const ids = currentActionPermissions.map((item) => item.id);
                      const allChecked = ids.every((id) => selected.has(id));
                      applySelection(ids, !allChecked);
                    }}
                  >
                    全选
                  </Button>
                </div>
                <div className="perm-page-permission-scroll">
                  {currentActionPermissions.length > 0 ? (
                    <div className="perm-page-permission-grid">
                      {currentActionPermissions.map((btn) => {
                        const checked = selected.has(btn.id);
                        const Icon = getPermissionIcon(btn.code);
                        return (
                          <div
                            key={btn.id}
                            className="perm-page-permission-card"
                          >
                            <div className="perm-page-permission-card-head">
                              <label className="perm-page-permission-check">
                                <Checkbox
                                  checked={checked}
                                  onChange={() => applySelection([btn.id], !checked)}
                                />
                                <span className="perm-page-permission-icon">
                                  <Icon size={18} />
                                </span>
                                <div className="perm-page-permission-main">
                                  <div className="perm-page-permission-name">
                                    {btn.name}
                                  </div>
                                  <div className="perm-page-permission-code">
                                    {normalizePermissionCode(btn.code)}
                                  </div>
                                </div>
                              </label>
                              <Button
                                type="text"
                                className="perm-page-permission-scope-trigger"
                                icon={<Settings size={16} />}
                                title="设置操作数据范围"
                                onClick={() => openOperationScopeEditor(btn)}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="perm-page-empty">
                      当前菜单下暂无可配置的操作权限
                    </div>
                  )}
                </div>
              </div>

              <div className="perm-page-footer-card">
                <div>
                  <div className="perm-page-footer-title">权限继承说明</div>
                  <ul>
                    <li>
                      父菜单权限勾选后，该菜单下的所有子菜单及操作权限将默认被选中
                    </li>
                    <li>
                      如需精细化控制，可在子菜单或操作权限处单独调整
                    </li>
                  </ul>
                </div>
                <div className="perm-page-footer-illustration">
                  <div className="perm-page-lock">
                    <ShieldCheck size={34} />
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="perm-page-empty">暂无可分配权限</div>
          )}
        </section>
      </div>
      {error ? <div className="prototype-form-alert mt-3">{error}</div> : null}
      <Modal
        title="设置操作数据范围"
        open={operationScopeEditor.permissionId != null}
        okText="保存"
        cancelText="取消"
        onOk={() => {
          saveOperationScopeEditor();
          setOperationScopeEditor({ permissionId: null, permissionName: "", scopeType: "", relatedUserFields: [] });
        }}
        onCancel={() => setOperationScopeEditor({ permissionId: null, permissionName: "", scopeType: "", relatedUserFields: [] })}
        destroyOnClose
        width={640}
      >
        <Form layout="vertical">
          <Form.Item label="操作权限">
            <Input
              value={
                operationScopeEditor.permissionCode
                  ? `${operationScopeEditor.permissionName}（${normalizePermissionCode(operationScopeEditor.permissionCode)}）`
                  : operationScopeEditor.permissionName
              }
              disabled
            />
          </Form.Item>
          <Form.Item label="数据范围">
            <Select
              value={operationScopeEditor.scopeType || undefined}
              onChange={(value) => {
                const nextScopeType = value || "";
                setOperationScopeEditor((prev) => ({
                  ...prev,
                  scopeType: nextScopeType,
                  scopeValue: nextScopeType === "CUSTOM" ? prev.scopeValue : undefined,
                }));
              }}
              options={PAGE_DATA_SCOPE_OPTIONS}
              searchMode="off"
              allowClear
              placeholder="继承默认数据范围"
            />
          </Form.Item>
          {operationScopeEditor.scopeType === "CUSTOM" ? (
            <Form.Item label="自定义部门">
              <div className="perm-page-permission-scope-tree">
                <Tree
                  checkable
                  checkedKeys={decodeDeptIds(operationScopeEditor.scopeValue)}
                  treeData={deptDataNodes}
                  onCheck={(keys) => {
                    const nextKeys = Array.isArray(keys) ? keys : keys.checked;
                    const nextDeptIds = nextKeys
                      .map((key) => Number(key))
                      .filter((id) => Number.isFinite(id));
                    setOperationScopeEditor((prev) => ({
                      ...prev,
                      scopeValue: encodeDeptIds(nextDeptIds),
                    }));
                  }}
                />
              </div>
            </Form.Item>
          ) : null}
          <Form.Item
            label="相关用户ID字段"
            extra="用于判断当前列表数据是否与当前用户相关，例如创建者ID、所有者ID、班主任/教务老师ID。"
          >
            <Select
              mode="multiple"
              value={operationScopeEditor.relatedUserFields}
              onChange={(value) => {
                const nextFields = (value || []).map(String);
                setOperationScopeEditor((prev) => {
                  return {
                    ...prev,
                    relatedUserFields: nextFields,
                    defaultUserField:
                      prev.defaultUserField && nextFields.includes(prev.defaultUserField)
                        ? prev.defaultUserField
                        : nextFields[0],
                  };
                });
              }}
              placeholder="选择当前列表中用于判定相关数据的用户ID字段"
              options={relatedUserFieldOptions}
              showSearch
              optionFilterProp="label"
            />
          </Form.Item>
          <Form.Item
            label="默认相关字段"
            extra="未选择时沿用系统默认相关字段；选择后会优先使用这里的字段参与 SELF/部门范围判断。"
          >
            <Select
              value={operationScopeEditor.defaultUserField}
              onChange={(value) => {
                setOperationScopeEditor((prev) => ({
                  ...prev,
                  defaultUserField: value ? String(value) : undefined,
                }));
              }}
              allowClear
              placeholder="选择默认相关用户字段"
              options={defaultUserFieldOptions}
              showSearch
              optionFilterProp="label"
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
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
          <PermissionControl permission="auth:role:delete">
            <Button
              danger
              type="primary"
              loading={isDeleting}
              onClick={onConfirm}
            >
              确认删除
            </Button>
          </PermissionControl>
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

type ModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; role: RoleListItem }
  | { type: "assign"; role: RoleListItem }
  | { type: "delete"; role: RoleListItem }
  | { type: "users"; role: RoleListItem };
function PermissionPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [roles, setRoles] = useState<RoleListItem[]>([]);
  const [permissions, setPermissions] = useState<PermissionListItem[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [modal, setModal] = useState<ModalState>({ type: "none" });
  const [pageEditor, setPageEditor] = useState<{ type: "none" | "assign"; role?: RoleListItem }>({
    type: "none",
  });
  const [isDeleting, setIsDeleting] = useState(false);
  const [roleKeyword, setRoleKeyword] = useState("");
  const [roleStatusFilter, setRoleStatusFilter] = useState("");
  const [roleDataScopeFilter, setRoleDataScopeFilter] = useState("");
  const [rolePage, setRolePage] = useState(1);

  async function loadData() {
    setIsLoading(true);
    setErrorMessage("");
    try {
      const [roleData, permissionData, departmentData] = await Promise.all([
        fetchRoles(),
        fetchPermissions(),
        fetchDepartments(),
      ]);
      setRoles(roleData);
      setPermissions(permissionData);
      setDepartments(departmentData);
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "数据加载失败"
      );
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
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
    messageApi.success(modal.type === "create" ? "角色创建成功" : "角色保存成功");
  }

  function handlePermissionsSaved(updatedRole: RoleListItem) {
    setRoles((prev) =>
      prev.map((r) => (r.id === updatedRole.id ? updatedRole : r))
    );
    messageApi.success("权限配置已保存");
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

  const filteredRoles = useMemo(() => {
    const keyword = roleKeyword.trim().toLowerCase();
    return roles.filter((role) => {
      if (
        keyword &&
        !role.name.toLowerCase().includes(keyword) &&
        !role.code.toLowerCase().includes(keyword)
      ) {
        return false;
      }
      if (roleStatusFilter && role.status !== roleStatusFilter) return false;
      if (roleDataScopeFilter && role.dataScope !== roleDataScopeFilter) return false;
      return true;
    });
  }, [roleDataScopeFilter, roleKeyword, roleStatusFilter, roles]);

  const roleStats = useMemo(() => {
    const dataScopeKinds = new Set(
      roles.map((role) => role.dataScope).filter(Boolean)
    ).size;
    return {
      total: roles.length,
      active: roles.filter((role) => role.status === "ACTIVE").length,
      permissionTotal: permissions.length,
      dataScopeKinds,
    };
  }, [permissions.length, roles]);

  const roleColumns: TableColumnsType<RoleListItem> = [
    {
      title: "角色名称",
      dataIndex: "name",
      width: 250,
      render: (_value, role) => {
        const accent = ROLE_ACCENTS[Math.abs(role.id) % ROLE_ACCENTS.length];
        const Icon = accent.icon;
        return (
          <div className="perm-role-name-cell">
            <span
              className="perm-role-avatar"
              style={{ color: accent.color, backgroundColor: `${accent.color}16` }}
            >
              <Icon size={18} />
            </span>
            <span className="perm-role-name-main">
              <span className="perm-role-name-line">
                <span className="perm-role-name-text">{role.name}</span>
                {role.isSystem ? (
                  <span className="perm-system-badge">系统角色</span>
                ) : null}
              </span>
              <span className="perm-role-desc-line">
                {role.remark || "暂无角色说明"}
              </span>
            </span>
          </div>
        );
      },
    },
    {
      title: "角色编码",
      dataIndex: "code",
      width: 160,
      render: (value: string) => <span className="perm-role-code">{value}</span>,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 130,
      render: (value: string, role) => (
        <div className="perm-role-status-cell">
          <PermissionControl permission="auth:role:update">
            <Switch
              checked={value === "ACTIVE"}
              checkedChildren="启用"
              unCheckedChildren="禁用"
              onChange={() => void handleToggleStatus(role)}
            />
          </PermissionControl>
        </div>
      ),
    },
    {
      title: "用户数",
      dataIndex: "userCount",
      width: 110,
      align: "center",
      sorter: (a, b) => a.userCount - b.userCount,
      render: (value: number, role) => (
        <PermissionControl
          permission="auth:role:view-users"
          fallback={<span>{value} 人</span>}
        >
          <Button
            type="link"
            size="small"
            className="perm-role-user-count-btn"
            onClick={() => setModal({ type: "users", role })}
          >
            {value} 人
          </Button>
        </PermissionControl>
      ),
    },
    {
      title: "功能权限",
      dataIndex: "permissionIds",
      width: 120,
      align: "center",
      sorter: (a, b) => a.permissionIds.length - b.permissionIds.length,
      render: (value: number[]) => <span>{value.length} 项</span>,
    },
    {
      title: "数据范围",
      dataIndex: "dataScope",
      width: 180,
      render: (value: string) => (
        <span className={`perm-scope-badge perm-scope-${value}`}>
          {DATA_SCOPE_LABEL[value] ?? value}
        </span>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 220,
      fixed: "right",
      render: (_, role) => (
        <Space className="prototype-table-actions" size={8}>
          <PermissionControl permission="auth:role:assign-permissions">
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={<KeyRound size={14} />}
              onClick={() => setPageEditor({ type: "assign", role })}
            >
              权限配置
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:role:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={<PencilLine size={14} />}
              onClick={() => setModal({ type: "edit", role })}
            >
              编辑
            </Button>
          </PermissionControl>
          {!role.isSystem ? (
            <PermissionControl permission="auth:role:delete">
              <Button
                size="small"
                color="danger"
                variant="filled"
                icon={<Trash2 size={14} />}
                onClick={() => setModal({ type: "delete", role })}
              >
                删除
              </Button>
            </PermissionControl>
          ) : null}
        </Space>
      ),
    },
  ];

  function resetRoleFilters() {
    setRoleKeyword("");
    setRoleStatusFilter("");
    setRoleDataScopeFilter("");
    setRolePage(1);
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="权限管理"
        actions={
          <PermissionControl permission="auth:role:create">
            <Button
              type="primary"
              size="small"
              icon={<Plus size={16} />}
              onClick={() => setModal({ type: "create" })}
            >
              新增角色
            </Button>
          </PermissionControl>
        }
      />

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      <div className="perm-role-filter-card">
        <div className="perm-role-filter-main">
          <Input
            allowClear
            className="perm-role-search"
            prefix={<Search size={16} />}
            placeholder="搜索角色名称、角色编码"
            value={roleKeyword}
            onChange={(event) => {
              setRoleKeyword(event.target.value);
              setRolePage(1);
            }}
          />
          <div className="perm-role-filter-field">
            <span className="perm-role-filter-label">角色状态</span>
            <Select
              searchMode="off"
              allowClear
              placeholder="全部"
              value={roleStatusFilter || undefined}
              onChange={(value) => {
                setRoleStatusFilter(value ?? "");
                setRolePage(1);
              }}
              options={[
                { value: "ACTIVE", label: "启用" },
                { value: "DISABLED", label: "禁用" },
              ]}
            />
          </div>
          <div className="perm-role-filter-field">
            <span className="perm-role-filter-label">数据范围</span>
            <Select
              searchMode="off"
              allowClear
              placeholder="全部"
              value={roleDataScopeFilter || undefined}
              onChange={(value) => {
                setRoleDataScopeFilter(value ?? "");
                setRolePage(1);
              }}
              options={DATA_SCOPE_OPTIONS}
            />
          </div>
          <Button onClick={resetRoleFilters}>重置</Button>
          <Button
            color="primary"
            variant="outlined"
            icon={<Search size={15} />}
            onClick={() => setRolePage(1)}
          >
            筛选
          </Button>
        </div>
        <div className="perm-role-stats-strip">
          <div className="perm-role-stat-item">
            <span>角色总数</span>
            <strong>{roleStats.total}</strong>
          </div>
          <div className="perm-role-stat-item">
            <span>启用角色</span>
            <strong>{roleStats.active}</strong>
          </div>
          <div className="perm-role-stat-item">
            <span>功能权限</span>
            <strong>{roleStats.permissionTotal} 项</strong>
          </div>
          <div className="perm-role-stat-item">
            <span>数据范围</span>
            <strong>{roleStats.dataScopeKinds} 种</strong>
          </div>
        </div>
      </div>

      <div className="prototype-table-card perm-role-table-card">
        <DataTable<RoleListItem>
          className="perm-role-table"
          rowKey="id"
          columns={roleColumns}
          dataSource={filteredRoles}
          loading={isLoading}
          scroll={{ x: 1280 }}
          pagination={{
            current: rolePage,
            pageSize: 10,
            total: filteredRoles.length,
            showSizeChanger: false,
            showQuickJumper: true,
            showTotal: (total) => `共 ${total} 条`,
            onChange: (nextPage) => setRolePage(nextPage),
          }}
          locale={{ emptyText: "暂无符合条件的角色数据" }}
        />
      </div>

      {pageEditor.type === "assign" ? (
        <Modal
          open
          title={null}
          footer={null}
          closable={false}
          centered
          width="min(1280px, 96vw)"
          className="perm-editor-modal"
          onCancel={() => setPageEditor({ type: "none" })}
        >
          <AssignPermissionsPanel
            role={pageEditor.role!}
            allPermissions={permissions}
            onClose={() => setPageEditor({ type: "none" })}
            onSaved={handlePermissionsSaved}
          />
        </Modal>
      ) : null}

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
      {modal.type === "delete" && (
        <DeleteConfirmModal
          roleName={modal.role.name}
          onClose={() => setModal({ type: "none" })}
          onConfirm={handleDeleteConfirm}
          isDeleting={isDeleting}
        />
      )}
      {modal.type === "users" && (
        <RoleUsersModal
          open
          role={modal.role}
          departments={departments}
          onClose={() => setModal({ type: "none" })}
          onChanged={() => void loadData()}
        />
      )}
    </div>
  );
}

export default PermissionPage;
