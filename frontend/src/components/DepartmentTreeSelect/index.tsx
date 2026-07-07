import { useEffect, useMemo, useState } from "react";
import { TreeSelect, type TreeSelectProps } from "antd";
import { fetchDepartments, type DepartmentItem } from "@/api/auth";
import type { DataNode } from "antd/es/tree";

type DeptNode = DepartmentItem & { children: DeptNode[] };

type DepartmentTreeSelectProps = Omit<
  TreeSelectProps<number | number[]>,
  "treeData" | "value" | "onChange" | "multiple"
> & {
  value?: number | number[];
  multiple?: boolean;
  onChange?: (value?: number | number[]) => void;
};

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

function toTreeData(tree: DeptNode[]): DataNode[] {
  return tree.map((node) => ({
    value: node.id,
    title: `${node.name}${node.code ? `（${node.code}）` : ""}`,
    key: node.id,
    children: toTreeData(node.children),
  }));
}

let departmentRequest: Promise<DepartmentItem[]> | null = null;
let departmentCache: DepartmentItem[] | null = null;

async function loadDepartmentsOnce() {
  if (departmentCache) {
    return departmentCache;
  }
  if (!departmentRequest) {
    departmentRequest = fetchDepartments()
      .then((items) => {
        departmentCache = items;
        return items;
      })
      .finally(() => {
        departmentRequest = null;
      });
  }
  return departmentRequest;
}

/**
 * Render a searchable department tree selector.
 */
function DepartmentTreeSelect({
  value,
  multiple,
  onChange,
  placeholder = "请选择部门",
  ...props
}: DepartmentTreeSelectProps) {
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);

  useEffect(() => {
    let active = true;
    void loadDepartmentsOnce()
      .then((items) => {
        if (active) {
          setDepartments(items);
        }
      })
      .catch(() => {
        if (active) {
          setDepartments([]);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const treeData = useMemo(() => toTreeData(buildDeptTree(departments)), [departments]);

  return (
    <TreeSelect<number | number[]>
      {...props}
      value={value}
      multiple={multiple}
      placeholder={placeholder}
      treeData={treeData}
      showSearch
      allowClear
      treeDefaultExpandAll
      treeNodeFilterProp="title"
      onChange={(nextValue) => {
        if (Array.isArray(nextValue)) {
          onChange?.(nextValue.map((item) => Number(item)));
          return;
        }
        if (nextValue === null || typeof nextValue === "undefined") {
          onChange?.(undefined);
          return;
        }
        onChange?.(Number(nextValue));
      }}
    />
  );
}

export default DepartmentTreeSelect;
