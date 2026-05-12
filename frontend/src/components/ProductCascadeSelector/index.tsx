import { Cascader, type CascaderProps } from "antd";
import { useEffect, useState } from "react";
import {
  fetchCourseProductCascadeTree,
  type ProductCascadeNode,
} from "@/api/courseProduct";

export type ProductCascadeValue = {
  path: string[];
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  certificateId?: number;
  productId?: number;
};

type ProductCascadeSelectorProps = Omit<
  CascaderProps,
  "options" | "value" | "onChange" | "multiple"
> & {
  value?: ProductCascadeValue;
  onChange?: (value?: ProductCascadeValue) => void;
};

function parsePath(path: string[]): ProductCascadeValue {
  const result: ProductCascadeValue = { path };
  path.forEach((item) => {
    const [type, rawId] = item.split(":");
    const id = Number(rawId);
    if (!Number.isFinite(id)) return;
    if (type === "type") result.workTypeId = id;
    if (type === "level") result.workLevelId = id;
    if (type === "direction") result.workDirectionId = id;
    if (type === "certificate") result.certificateId = id;
    if (type === "product") result.productId = id;
  });
  return result;
}

/**
 * Product package cascader: work type -> level -> direction -> product.
 */
function ProductCascadeSelector({
  value,
  onChange,
  placeholder = "全部报名产品",
  className,
  ...props
}: ProductCascadeSelectorProps) {
  const [options, setOptions] = useState<ProductCascadeNode[]>([]);

  useEffect(() => {
    let alive = true;
    fetchCourseProductCascadeTree()
      .then((items) => {
        if (alive) setOptions(items);
      })
      .catch(() => {
        if (alive) setOptions([]);
      });
    return () => {
      alive = false;
    };
  }, []);

  return (
    <Cascader
      {...props}
      allowClear
      changeOnSelect
      className={className ?? "w-full"}
      options={options}
      placeholder={placeholder}
      showSearch
      value={value?.path}
      onChange={(nextValue) => {
        const path = Array.isArray(nextValue)
          ? nextValue.map((item) => String(item))
          : [];
        onChange?.(path.length ? parsePath(path) : undefined);
      }}
    />
  );
}

export default ProductCascadeSelector;
