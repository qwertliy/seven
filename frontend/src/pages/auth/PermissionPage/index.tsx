import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Checkbox,
  Form,
  Input,
  Modal,
  Switch,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import {
  Banknote,
  BookOpenText,
  Building,
  Building2,
  BriefcaseBusiness,
  Check,
  ChevronDown,
  ChevronRight,
  Bell,
  Coins,
  CornerDownLeft,
  Database,
  Eye,
  Factory,
  FileBadge,
  FileDown,
  FileText,
  FileUp,
  Folder,
  FolderOpen,
  GraduationCap,
  Info,
  KeyRound,
  LayoutGrid,
  Layers3,
  LockKeyhole,
  MenuSquare,
  NotebookText,
  PencilLine,
  PersonStanding,
  Plus,
  Receipt,
  Search,
  Settings2,
  Share2,
  Target,
  Shield,
  ShieldCheck,
  SquareCheckBig,
  SquareMousePointer,
  Trash2,
  Users,
  UserRoundCog,
  WalletCards,
  Workflow,
  X,
  type LucideIcon,
} from "lucide-react";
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
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import "@/styles/common.css";
import "./index.css";
import Select from "@/components/Select";

type PermissionGroup = {
  groupId: number;
  groupName: string;
  groupIcon: LucideIcon;
  groupColor: string;
  items: PermissionListItem[];
};

type MenuTreeNode = {
  menu: PermissionListItem;
  children: MenuTreeNode[];
  directButtons: PermissionListItem[];
  depth: number;
};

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
];

const MODULE_DATA_SCOPE_OPTIONS = [
  { value: "ALL", label: "全部数据" },
  { value: "DEPT_AND_CHILD", label: "本部门及子部门相关数据" },
  { value: "DEPT", label: "本部门相关数据" },
  { value: "SELF", label: "与本人相关数据" },
  { value: "NONE", label: "无权限" },
];

const DATA_SCOPE_MODULE_ALIASES: Record<string, string> = {
  "crm:c-lead": "crm:c-lead:list",
  "crm:c-customer": "crm:c-customer:list",
  "crm:c-deal": "crm:c-deal:list",
  "crm:deal": "crm:c-deal:list",
  "crm:c-contract": "crm:c-contract:list",
  "crm:c-payment": "crm:c-payment:list",
};

function normalizeDataScopeModule(moduleCode: string) {
  return DATA_SCOPE_MODULE_ALIASES[moduleCode] ?? moduleCode;
}

function buildDataScopeMap(rules: DataPermissionRule[]) {
  return rules.reduce<Record<string, string>>((map, rule) => {
    map[normalizeDataScopeModule(rule.module)] = rule.scopeType;
    return map;
  }, {});
}

const BUSINESS_MODULES = [
  {
    code: "dashboard:view",
    name: "数据看板",
    icon: LayoutGrid,
    color: "#0ea5e9",
  },
  {
    code: "notification:view",
    name: "通知中心",
    icon: Bell,
    color: "#f59e0b",
  },
  {
    code: "crm:c-lead:list",
    name: "C端线索",
    icon: PersonStanding,
    color: "#4a90e2",
  },
  {
    code: "crm:c-customer:list",
    name: "客户跟进",
    icon: Users,
    color: "#10b981",
  },
  {
    code: "crm:c-deal:list",
    name: "成交管理",
    icon: Banknote,
    color: "#f59e0b",
  },
  {
    code: "crm:c-contract:list",
    name: "C端合同",
    icon: FileText,
    color: "#475569",
  },
  {
    code: "crm:c-payment:list",
    name: "收款记录",
    icon: Receipt,
    color: "#16a34a",
  },
  {
    code: "crm:enterprise",
    name: "企业档案",
    icon: Building2,
    color: "#8b5cf6",
  },
  {
    code: "crm:opportunity",
    name: "商机管理",
    icon: Target,
    color: "#ef4444",
  },
  {
    code: "crm:project",
    name: "项目管理",
    icon: Workflow,
    color: "#2563eb",
  },
  {
    code: "crm:contract",
    name: "合同管理",
    icon: FileText,
    color: "#64748b",
  },
  {
    code: "crm:bidding",
    name: "招投标管理",
    icon: BriefcaseBusiness,
    color: "#0f766e",
  },
  {
    code: "crm:bidding-library",
    name: "招标库",
    icon: BookOpenText,
    color: "#92400e",
  },
  {
    code: "crm:partner",
    name: "合伙人",
    icon: Share2,
    color: "#0ea5e9",
  },
  {
    code: "crm:ai-customer-lead:list",
    name: "AI客户线索",
    icon: SquareMousePointer,
    color: "#0284c7",
  },
  {
    code: "auth:user",
    name: "用户管理",
    icon: UserRoundCog,
    color: "#6366f1",
  },
  {
    code: "education:student:menu",
    name: "学员列表",
    icon: GraduationCap,
    color: "#0d9488",
  },
  {
    code: "education:student-order:menu",
    name: "学员订单",
    icon: Receipt,
    color: "#db2777",
  },
  {
    code: "finance:fund-ledger:view",
    name: "资金流水",
    icon: WalletCards,
    color: "#16a34a",
  },
  {
    code: "finance:receivable:view",
    name: "应收账款",
    icon: NotebookText,
    color: "#0891b2",
  },
  {
    code: "finance:refund-application:view",
    name: "退费支出",
    icon: CornerDownLeft,
    color: "#dc2626",
  },
  {
    code: "finance:rebate-application:view",
    name: "返费支出",
    icon: Coins,
    color: "#7c3aed",
  },
  {
    code: "finance:appraisal-fee-application:view",
    name: "鉴定费支出",
    icon: FileBadge,
    color: "#ea580c",
  },
  {
    code: "finance:supplier-expense:view",
    name: "供应商支出",
    icon: Building,
    color: "#2563eb",
  },
  {
    code: "approval:instance:view",
    name: "审批数据",
    icon: FileText,
    color: "#2563eb",
  },
  {
    code: "system:order-channel:menu",
    name: "渠道管理",
    icon: Workflow,
    color: "#0f766e",
  },
  {
    code: "system:supplier:menu",
    name: "供应商管理",
    icon: Factory,
    color: "#475569",
  },
];

const GROUP_COLORS: Array<{ icon: LucideIcon; color: string }> = [
  { icon: LayoutGrid, color: "#4a90e2" },
  { icon: Users, color: "#10b981" },
  { icon: Banknote, color: "#f59e0b" },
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
  const directButtons = (childrenMap.get(menu.id) ?? []).filter(
    (item) => item.type !== "MENU"
  );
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

function AssignPermissionsPanel({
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

  useEffect(() => {
    const groupIds = groups.map((group) => group.groupId);
    setCollapsedGroupIds(new Set(groupIds));
    setExpandedMenuIds(new Set());
  }, [groupIdsKey, groups, role.id]);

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
    const directCount = node.directButtons.filter((item) => selected.has(item.id)).length;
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
      const result = await assignRolePermissions(role.id, permissionIds);
      onSaved(role.id, result.permissionIds);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setIsSaving(false);
    }
  }

  const currentMenu = activeMenuId ? menuMap.get(activeMenuId) : null;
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
  const currentButtons = currentMenu?.directButtons ?? [];
  const currentSelectedButtonCount = currentButtons.filter((item) => selected.has(item.id)).length;

  return (
    <div className="perm-page-editor-shell">
      <div className="perm-page-editor-header">
        <div>
          <div className="perm-page-editor-title">编辑{role.name}权限</div>
          <div className="perm-page-editor-subtitle">
            可为角色分配菜单访问权限及操作权限
          </div>
        </div>
        <div className="perm-page-editor-actions">
          <Button onClick={onClose} icon={<X size={16} />}>
            返回
          </Button>
          <Button
            type="primary"
            loading={isSaving}
            onClick={handleSave}
            icon={<Check size={16} />}
          >
            保存
          </Button>
        </div>
      </div>

      <div className="perm-page-editor-meta">
        <span>当前角色：{role.name}</span>
        <span>默认数据范围：{DATA_SCOPE_LABEL[role.dataScope] ?? role.dataScope}</span>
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
                <Info size={16} />
                配置当前菜单下的操作权限，勾选后角色将拥有对应的操作权限
              </div>

              <div className="perm-page-section">
                <div className="perm-page-section-head">
                  <h3>
                    操作权限
                    <span className="perm-page-section-count">
                      已选 {currentSelectedButtonCount}/{currentButtons.length}
                    </span>
                  </h3>
                  <Button
                    type="text"
                    icon={<SquareCheckBig size={16} />}
                    onClick={() => {
                      const ids = currentButtons.map((item) => item.id);
                      const allChecked = ids.every((id) => selected.has(id));
                      applySelection(ids, !allChecked);
                    }}
                    >
                      全选
                    </Button>
                </div>
                <div className="perm-page-permission-scroll">
                  {currentButtons.length > 0 ? (
                    <div className="perm-page-permission-grid">
                      {currentButtons.map((btn) => {
                        const checked = selected.has(btn.id);
                        const Icon = getPermissionIcon(btn.code);
                        return (
                          <label
                            key={btn.id}
                            className="perm-page-permission-card"
                          >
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
    </div>
  );
}

function DataPermissionPanel({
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
        setRules(buildDataScopeMap(data));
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
        .map(([module, scopeType]) => ({
          module: normalizeDataScopeModule(module),
          scopeType,
        }));
      await setRoleDataPermissions(role.id, payload);
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="perm-page-editor-shell">
      <div className="perm-page-editor-header">
        <div>
          <div className="perm-page-editor-title">编辑{role.name}数据权限</div>
          <div className="perm-page-editor-subtitle">
            为角色单独设置各业务模块的数据范围
          </div>
        </div>
        <div className="perm-page-editor-actions">
          <Button onClick={onClose} icon={<X size={16} />}>
            返回
          </Button>
          <Button
            type="primary"
            loading={isSaving}
            disabled={isLoading}
            onClick={handleSave}
            icon={<Check size={16} />}
          >
            保存
          </Button>
        </div>
      </div>

      <div className="perm-page-editor-meta">
        <span>当前角色：{role.name}</span>
        <span>默认数据范围：{DATA_SCOPE_LABEL[role.dataScope] ?? role.dataScope}</span>
      </div>

      {error ? <div className="prototype-form-alert mb-3">{error}</div> : null}

      <div className="perm-data-default-scope">
        <Info size={16} />
        角色默认数据范围：
        <strong>{DATA_SCOPE_LABEL[role.dataScope] ?? role.dataScope}</strong>
        <span className="perm-data-scope-hint">
          — 未单独配置的模块将使用默认值
        </span>
      </div>

      {isLoading ? (
        <div className="perm-page-empty perm-page-loading">加载中...</div>
      ) : (
        <div className="perm-data-modules">
          <div className="perm-data-module-row">
            <div className="perm-data-module-info">
              <FileText size={16} color="#2563eb" />
              <span className="perm-data-module-name">审批数据</span>
              {rules["approval:instance:view"] ? (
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
                value={rules["approval:instance:view"] || role.dataScope}
                onChange={(val) => {
                  if (val === role.dataScope) {
                    setModuleScope("approval:instance:view", "");
                  } else {
                    setModuleScope("approval:instance:view", val);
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
            const ModuleIcon = mod.icon;
            return (
              <div
                key={mod.code}
                className={`perm-data-module-row${
                  isOverride ? " overridden" : ""
                }`}
              >
                <div className="perm-data-module-info">
                  <ModuleIcon size={16} color={mod.color} />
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

type PageEditorState =
  | { type: "none" }
  | { type: "assign"; role: RoleListItem }
  | { type: "dataPermission"; role: RoleListItem };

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
      setDraftRules(buildDataScopeMap(savedRulesMap[selectedRole.id]));
      return;
    }
    setIsLoading(true);
    fetchRoleDataPermissions(selectedRole.id)
      .then((data) => {
        setSavedRulesMap((prev) => ({ ...prev, [selectedRole.id]: data }));
        setDraftRules(buildDataScopeMap(data));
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
    const savedMap = buildDataScopeMap(saved);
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
        .map(([module, scopeType]) => ({
          module: normalizeDataScopeModule(module),
          scopeType,
        }));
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
                    <PencilLine size={14} /> 有未保存的修改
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
              <Info size={16} />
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
                      <mod.icon size={16} color={mod.color} />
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
  const [pageEditor, setPageEditor] = useState<PageEditorState>({
    type: "none",
  });
  const [isDeleting, setIsDeleting] = useState(false);
  const [roleKeyword, setRoleKeyword] = useState("");
  const [roleStatusFilter, setRoleStatusFilter] = useState("");
  const [roleDataScopeFilter, setRoleDataScopeFilter] = useState("");
  const [rolePage, setRolePage] = useState(1);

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
    messageApi.success("功能权限配置已保存");
  }

  function handleDataPermissionsSaved() {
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
      title: "数据权限范围",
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
              功能权限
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
          activeTab === "roles" ? (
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
          ) : null
        }
      />

      {pageEditor.type === "none" ? (
        <>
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

          {activeTab === "roles" ? (
            <>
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
                    <span>数据权限</span>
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
            </>
          ) : null}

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
        </>
      ) : null}

      {activeTab === "roles" && pageEditor.type === "assign" ? (
        <div className="perm-editor-page">
          <AssignPermissionsPanel
            role={pageEditor.role}
            allPermissions={permissions}
            onClose={() => setPageEditor({ type: "none" })}
            onSaved={handlePermissionsSaved}
          />
        </div>
      ) : null}

      {activeTab === "roles" && pageEditor.type === "dataPermission" ? (
        <div className="perm-editor-page">
          <DataPermissionPanel
            role={pageEditor.role}
            onClose={() => setPageEditor({ type: "none" })}
            onSaved={handleDataPermissionsSaved}
          />
        </div>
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
    </div>
  );
}

export default PermissionPage;
