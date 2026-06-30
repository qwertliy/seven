import { Cascader, type CascaderProps } from "antd";
import { normalizeRegionCodes, regionOptions, type RegionCodePath } from "@/utils/region";

type CityCascaderProps = Omit<
  CascaderProps,
  "options" | "value" | "onChange" | "multiple"
> & { value?: RegionCodePath; onChange?: (value?: RegionCodePath) => void };

/**
 * CRM 统一城市选择器，表单值为省/市/区地区码数组。
 */
function CityCascader({
  value,
  onChange,
  placeholder = "请选择省 / 市 / 区",
  className,
  ...props
}: CityCascaderProps) {
  return (
    <Cascader
      {...props}
      allowClear
      changeOnSelect
      className={className ?? "w-full"}
      options={regionOptions}
      placeholder={placeholder}
      showSearch
      value={normalizeRegionCodes(value)}
      onChange={(nextValue) => {
        const codes = Array.isArray(nextValue)
          ? nextValue.map((item) => String(item))
          : undefined;
        onChange?.(codes?.length ? codes : undefined);
      }}
    />
  );
}

export default CityCascader;
