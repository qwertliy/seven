import { useEffect, useState } from "react";
import { Avatar, message } from "antd";
import { pinyin } from "pinyin-pro";
import { fetchRoles, fetchUsers, type RoleListItem, type UserListItem } from "@/api/auth";
import Select, { type AppSelectProps } from "@/components/Select";

type TeacherSelectorValue = number | number[] | undefined;

type TeacherSelectorBaseProps = Omit<
  AppSelectProps<TeacherSelectorValue>,
  "options" | "searchMode"
> & {
  roleCode: string;
  includeInactive?: boolean;
};

type TeacherOption = {
  value: number;
  label: string;
  user: UserListItem;
  searchText: string;
};

const roleIdCache = new Map<string, number>();
let rolesRequest: Promise<RoleListItem[]> | null = null;
let rolesCache: RoleListItem[] | null = null;
let usersRequest: Promise<UserListItem[]> | null = null;
let usersCache: UserListItem[] | null = null;
let usersLoadFailed = false;

function firstChar(value?: string) {
  return value?.trim().slice(0, 1) || "用";
}

function normalize(value: string) {
  return value
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[^\p{Script=Han}\p{Letter}\p{Number}]+/gu, "");
}

function buildSearchText(user: UserListItem) {
  const values = [user.realName, user.username, user.phone, user.departmentName, user.postName]
    .filter((item): item is string => Boolean(item?.trim()))
    .map((item) => item.trim());
  const tokens = new Set<string>();

  for (const rawText of values) {
    const normalized = normalize(rawText);
    if (normalized) tokens.add(normalized);
    try {
      const fullPinyin = pinyin(rawText, {
        toneType: "none",
        type: "array",
        nonZh: "consecutive",
        v: true,
      }).join("");
      const firstLetters = pinyin(rawText, {
        toneType: "none",
        pattern: "first",
        type: "array",
        nonZh: "consecutive",
        v: true,
      }).join("");
      const pinyinTokens = [fullPinyin, firstLetters].map(normalize).filter(Boolean);
      pinyinTokens.forEach((item) => tokens.add(item));
    } catch {
      // 拼音提取失败时保留原文搜索即可。
    }
  }

  return Array.from(tokens).join(" ");
}

async function loadRoles() {
  if (rolesCache) return rolesCache;
  if (!rolesRequest) {
    rolesRequest = fetchRoles()
      .then((items) => {
        rolesCache = items;
        return items;
      })
      .finally(() => {
        rolesRequest = null;
      });
  }
  return rolesRequest;
}

async function getRoleIdByCode(roleCode: string) {
  const cached = roleIdCache.get(roleCode);
  if (typeof cached === "number") return cached;
  const roles = await loadRoles();
  const role = roles.find((item) => item.code === roleCode);
  if (role) {
    roleIdCache.set(roleCode, role.id);
    return role.id;
  }
  return undefined;
}

async function loadUsers() {
  if (usersCache) {
    return usersCache;
  }
  if (usersLoadFailed) {
    return [];
  }
  if (!usersRequest) {
    usersRequest = fetchUsers()
      .then((response) => {
        usersCache = response.items;
        return response.items;
      })
      .catch(() => {
        usersLoadFailed = true;
        return [];
      })
      .finally(() => {
        usersRequest = null;
      });
  }
  return usersRequest;
}

/**
 * 公共老师选择器底座，按角色码过滤用户并提供头像 + 姓名下拉项。
 */
function TeacherSelectorBase({
  roleCode,
  includeInactive = false,
  allowClear = true,
  ...props
}: TeacherSelectorBaseProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [options, setOptions] = useState<TeacherOption[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let alive = true;

    async function loadData() {
      setLoading(true);
      try {
        const roleId = await getRoleIdByCode(roleCode);
        if (!roleId) {
          if (alive) {
            setOptions([]);
          }
          return;
        }

        const items = (await loadUsers()).filter((item) => {
          if (!includeInactive && item.status !== "ACTIVE") return false;
          return item.roleIds.includes(roleId);
        });

        if (!alive) return;
        setOptions(
          items.map((item) => ({
            value: item.id,
            label: item.realName,
            user: item,
            searchText: buildSearchText(item),
          })),
        );
      } catch (error) {
        if (alive) {
          setOptions([]);
        }
        messageApi.error(error instanceof Error ? error.message : "加载老师选项失败");
      } finally {
        if (alive) setLoading(false);
      }
    }

    void loadData();

    return () => {
      alive = false;
    };
  }, [includeInactive, messageApi, roleCode]);

  return (
    <>
      {contextHolder}
      <Select<TeacherSelectorValue>
        {...props}
        allowClear={allowClear}
        loading={loading}
        placeholder={props.placeholder ?? "请选择老师"}
        options={options.map((item) => ({
          value: item.value,
          label: (
            <span className="flex min-w-0 items-center gap-2">
              <Avatar
                size={24}
                src={item.user.avatar}
                className="shrink-0"
              >
                {firstChar(item.user.realName)}
              </Avatar>
              <span className="min-w-0 overflow-hidden text-ellipsis whitespace-nowrap">
                {item.user.realName}
              </span>
            </span>
          ),
          searchText: item.searchText,
        }))}
      />
    </>
  );
}

export default TeacherSelectorBase;
