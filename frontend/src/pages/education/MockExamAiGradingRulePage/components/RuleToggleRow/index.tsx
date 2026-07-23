import { InputNumber, Switch } from "antd";
import type { ReactNode } from "react";

type RuleToggleRowProps = {
  checked: boolean;
  title: ReactNode;
  description: ReactNode;
  disabled?: boolean;
  danger?: boolean;
  value?: number;
  valueSuffix?: string;
  valueMin?: number;
  valueMax?: number;
  onCheckedChange?: (checked: boolean) => void;
  onValueChange?: (value: number) => void;
};

/** Render one switch-based rule with an optional numeric threshold. */
function RuleToggleRow({
  checked,
  title,
  description,
  disabled,
  danger,
  value,
  valueSuffix,
  valueMin,
  valueMax,
  onCheckedChange,
  onValueChange,
}: RuleToggleRowProps) {
  return (
    <div className={`flex flex-col gap-3 rounded-lg border p-4 sm:flex-row sm:items-center ${danger ? "border-red-100 bg-red-50/50" : "border-slate-100"}`}>
      <Switch
        checked={checked}
        disabled={disabled}
        onChange={onCheckedChange}
        className={danger ? "[&.ant-switch-checked]:!bg-red-500" : ""}
      />
      <div className="min-w-0 flex-1">
        <div className="font-medium text-slate-800">{title}</div>
        <div className="mt-1 text-sm leading-6 text-slate-400">{description}</div>
      </div>
      {value !== undefined ? (
        <div className="flex shrink-0 items-center gap-2 text-sm text-slate-500">
          <InputNumber
            min={valueMin}
            max={valueMax}
            value={value}
            disabled={disabled}
            onChange={(nextValue) => onValueChange?.(Number(nextValue ?? valueMin ?? 0))}
          />
          {valueSuffix}
        </div>
      ) : null}
    </div>
  );
}

export default RuleToggleRow;
