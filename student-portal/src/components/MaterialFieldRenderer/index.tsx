import { Cascader, DatePicker, Input, Picker, Selector, Switch, TextArea } from "antd-mobile";
import type { PickerColumn, PickerValue } from "antd-mobile/es/components/picker-view";
import { ChevronRight } from "lucide-react";
import MaterialUploadField from "@/components/MaterialUploadField";
import { formatDate } from "@/utils/date";
import { buildRegionPayload, formatRegion, normalizeRegionCodes, regionOptions } from "@/utils/region";
import type { FileAsset, MaterialField, MaterialValue } from "@/types/material";

type MaterialFieldRendererProps = {
  field: MaterialField;
  value: MaterialValue;
  disabled?: boolean;
  onChange: (value: MaterialValue) => void;
  onBusyChange?: (busy: boolean) => void;
};

type FieldOption = {
  label: string;
  value: string;
};

function fieldLabel(field: MaterialField) {
  return field.customLabel || field.fieldName;
}

function fieldPlaceholder(field: MaterialField) {
  return field.customPlaceholder || `请输入${fieldLabel(field)}`;
}

function fieldOptions(field: MaterialField): FieldOption[] {
  return (field.options || [])
    .map((item) => ({
      label: String(item.label || "").trim(),
      value: String(item.value || item.label || "").trim(),
    }))
    .filter((item) => item.label && item.value);
}

function stringValue(value: MaterialValue) {
  return typeof value === "string" || typeof value === "number" ? String(value) : "";
}

function dateValue(value: MaterialValue) {
  const text = stringValue(value);
  if (!text) return null;
  const parsed = new Date(text);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

function formatLocalDate(value: Date) {
  const pad = (item: number) => String(item).padStart(2, "0");
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
}

function optionText(options: FieldOption[], value: MaterialValue) {
  const rawValue = stringValue(value);
  return options.find((item) => item.value === rawValue)?.label || "";
}

function addressText(value: MaterialValue) {
  return formatRegion(value) || stringValue(value);
}

function toPickerColumns(options: FieldOption[]): PickerColumn[] {
  return [options.map((item) => ({ label: item.label, value: item.value }))];
}

function toSelectedValues(value: MaterialValue) {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function MaterialFieldRenderer({ field, value, disabled = false, onChange, onBusyChange }: MaterialFieldRendererProps) {
  const placeholder = fieldPlaceholder(field);
  const options = fieldOptions(field);

  if (field.fieldType === "TEXTAREA") {
    return (
      <TextArea
        value={stringValue(value)}
        placeholder={placeholder}
        autoSize={{ minRows: 3, maxRows: 6 }}
        disabled={disabled}
        onChange={onChange}
      />
    );
  }

  if (field.fieldType === "NUMBER") {
    return (
      <Input
        value={stringValue(value)}
        type="number"
        inputMode="decimal"
        placeholder={placeholder}
        disabled={disabled}
        clearable={!disabled}
        onChange={(nextValue) => onChange(nextValue === "" ? "" : Number(nextValue))}
      />
    );
  }

  if (field.fieldType === "DATE") {
    return (
      <DatePicker
        value={dateValue(value)}
        precision="day"
        title={fieldLabel(field)}
        onConfirm={(nextValue) => onChange(formatLocalDate(nextValue))}
      >
        {(selectedValue, actions) => (
          <button className="material-picker-trigger" type="button" disabled={disabled} onClick={actions.open}>
            <span className={selectedValue ? "" : "placeholder"}>{selectedValue ? formatDate(selectedValue.toISOString()) : placeholder}</span>
            <ChevronRight size={16} />
          </button>
        )}
      </DatePicker>
    );
  }

  if (field.fieldType === "BOOLEAN") {
    return <Switch checked={Boolean(value)} disabled={disabled} onChange={onChange} />;
  }

  if (field.fieldType === "SELECT") {
    return (
      <Picker
        columns={toPickerColumns(options)}
        value={stringValue(value) ? [stringValue(value)] : []}
        title={fieldLabel(field)}
        onConfirm={(nextValue: PickerValue[]) => onChange(String(nextValue[0] || ""))}
      >
        {(_, actions) => (
          <button className="material-picker-trigger" type="button" disabled={disabled} onClick={actions.open}>
            <span className={value ? "" : "placeholder"}>{optionText(options, value) || placeholder}</span>
            <ChevronRight size={16} />
          </button>
        )}
      </Picker>
    );
  }

  if (field.fieldType === "RADIO") {
    return (
      <Selector
        className={field.fieldCode === "fire_signup_qualification" ? "material-selector-single-column" : undefined}
        options={options}
        value={stringValue(value) ? [stringValue(value)] : []}
        disabled={disabled}
        columns={field.fieldCode === "fire_signup_qualification" ? 1 : 2}
        onChange={(nextValue) => onChange(String(nextValue[0] || ""))}
      />
    );
  }

  if (field.fieldType === "CHECKBOX") {
    return (
      <Selector
        multiple
        options={options}
        value={toSelectedValues(value)}
        disabled={disabled}
        columns={2}
        onChange={(nextValue) => onChange(nextValue.map(String))}
      />
    );
  }

  if (field.fieldType === "ADDRESS") {
    return (
      <Cascader
        options={regionOptions}
        value={normalizeRegionCodes(value)}
        title={fieldLabel(field)}
        onConfirm={(nextValue) => onChange(buildRegionPayload(nextValue.map(String)))}
      >
        {(_, actions) => (
          <button className="material-picker-trigger" type="button" disabled={disabled} onClick={actions.open}>
            <span className={addressText(value) ? "" : "placeholder"}>{addressText(value) || placeholder}</span>
            <ChevronRight size={16} />
          </button>
        )}
      </Cascader>
    );
  }

  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") {
    return (
      <MaterialUploadField
        field={field}
        value={Array.isArray(value) ? (value as FileAsset[]) : []}
        disabled={disabled}
        onChange={onChange}
        onBusyChange={onBusyChange}
      />
    );
  }

  return (
    <Input
      value={stringValue(value)}
      placeholder={placeholder}
      disabled={disabled}
      clearable={!disabled}
      onChange={onChange}
    />
  );
}

export { fieldLabel, fieldPlaceholder };
export default MaterialFieldRenderer;
