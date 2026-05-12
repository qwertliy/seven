import { Cascader, type CascaderProps } from "antd";
import { useEffect, useMemo, useState } from "react";
import {
  fetchWorkDimensionTree,
  type WorkDimensionTreeNode,
} from "@/api/certificates";

export type CertificateDimensionPath = string[];

type CertificateDimensionCascaderProps = Omit<
  CascaderProps,
  "options" | "value" | "onChange" | "multiple"
> & {
  value?: CertificateDimensionPath;
  onChange?: (value?: CertificateDimensionPath) => void;
};

function buildOptions(tree: WorkDimensionTreeNode[]) {
  return tree.map((workType) => {
    const levelChildren = workType.levels.map((level) => ({
      label: level.name,
      value: `level:${level.id}`,
      children: workType.directions
        .filter((direction) => direction.workLevelId === level.id)
        .map((direction) => ({
          label: direction.name,
          value: `direction:${direction.id}`,
        })),
    }));
    const levelIds = new Set(workType.levels.map((level) => level.id));
    const directChildren = workType.directions
      .filter(
        (direction) =>
          !direction.workLevelId || !levelIds.has(direction.workLevelId)
      )
      .map((direction) => ({
        label: direction.name,
        value: `direction:${direction.id}`,
      }));

    return {
      label: workType.name,
      value: `type:${workType.id}`,
      children: [...levelChildren, ...directChildren],
    };
  });
}

/**
 * 证书工种/等级/方向级联筛选器，支持停留在工种或等级层级。
 */
function CertificateDimensionCascader({
  value,
  onChange,
  placeholder = "全部意向证书",
  className,
  ...props
}: CertificateDimensionCascaderProps) {
  const [tree, setTree] = useState<WorkDimensionTreeNode[]>([]);

  useEffect(() => {
    let alive = true;
    fetchWorkDimensionTree().then((items) => {
      if (alive) {
        setTree(items);
      }
    });
    return () => {
      alive = false;
    };
  }, []);

  const options = useMemo(() => buildOptions(tree), [tree]);

  return (
    <Cascader
      {...props}
      allowClear
      changeOnSelect
      className={className ?? "w-full"}
      options={options}
      placeholder={placeholder}
      showSearch
      value={value}
      onChange={(nextValue) => {
        const values = Array.isArray(nextValue)
          ? nextValue.map((item) => String(item))
          : undefined;
        onChange?.(values?.length ? values : undefined);
      }}
    />
  );
}

export default CertificateDimensionCascader;
