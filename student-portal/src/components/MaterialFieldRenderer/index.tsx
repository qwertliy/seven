import { Button, Input, Picker, Switch, Text, Textarea, View } from "@tarojs/components";
import MaterialUploadField from "@/components/MaterialUploadField";
import { formatDate } from "@/utils/date";
import { formatRegion } from "@/utils/region";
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

function optionText(options: FieldOption[], value: MaterialValue) {
  const rawValue = stringValue(value);
  return options.find((item) => item.value === rawValue)?.label || "";
}

function addressText(value: MaterialValue) {
  return formatRegion(value) || stringValue(value);
}

function toSelectedValues(value: MaterialValue) {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function selectIndex(options: FieldOption[], value: MaterialValue) {
  const index = options.findIndex((item) => item.value === stringValue(value));
  return index >= 0 ? index : 0;
}

function regionValue(value: MaterialValue): string[] {
  const text = addressText(value);
  return text ? text.split(" / ").filter(Boolean).slice(0, 3) : [];
}

function regionPayload(names: string[]) {
  return {
    codes: [],
    province: names[0] || "",
    city: names[1] || "",
    district: names[2] || "",
    detail: names.filter(Boolean).join(" / "),
  };
}

function MaterialFieldRenderer({ field, value, disabled = false, onChange, onBusyChange }: MaterialFieldRendererProps) {
  const placeholder = fieldPlaceholder(field);
  const options = fieldOptions(field);

  if (field.fieldType === "TEXTAREA") {
    return (
      <Textarea
        className="mobile-textarea"
        value={stringValue(value)}
        placeholder={placeholder}
        disabled={disabled}
        maxlength={500}
        onInput={(event) => onChange(String(event.detail.value || ""))}
      />
    );
  }

  if (field.fieldType === "NUMBER") {
    return (
      <Input
        className="mobile-input"
        value={stringValue(value)}
        type="number"
        placeholder={placeholder}
        disabled={disabled}
        onInput={(event) => {
          const nextValue = String(event.detail.value || "");
          onChange(nextValue === "" ? "" : Number(nextValue));
        }}
      />
    );
  }

  if (field.fieldType === "DATE") {
    return (
      <Picker
        mode="date"
        value={stringValue(value).slice(0, 10) || ""}
        disabled={disabled}
        onChange={(event) => onChange(String(event.detail.value || ""))}
      >
        <View className={`material-picker-trigger ${disabled ? "disabled" : ""}`}>
          <Text className={dateValue(value) ? "" : "placeholder"}>{dateValue(value) ? formatDate(dateValue(value)!.toISOString()) : placeholder}</Text>
          <Text className="picker-arrow">›</Text>
        </View>
      </Picker>
    );
  }

  if (field.fieldType === "BOOLEAN") {
    return <Switch checked={Boolean(value)} disabled={disabled} onChange={(event) => onChange(Boolean(event.detail.value))} />;
  }

  if (field.fieldType === "SELECT") {
    const labels = options.map((item) => item.label);
    return (
      <Picker
        mode="selector"
        range={labels}
        value={selectIndex(options, value)}
        disabled={disabled}
        onChange={(event) => onChange(options[Number(event.detail.value)]?.value || "")}
      >
        <View className={`material-picker-trigger ${disabled ? "disabled" : ""}`}>
          <Text className={value ? "" : "placeholder"}>{optionText(options, value) || placeholder}</Text>
          <Text className="picker-arrow">›</Text>
        </View>
      </Picker>
    );
  }

  if (field.fieldType === "RADIO") {
    return (
      <View className={`material-selector ${field.fieldCode === "fire_signup_qualification" ? "material-selector-single-column" : ""}`}>
        {options.map((option) => (
          <Button
            key={option.value}
            className={`material-selector-item ${stringValue(value) === option.value ? "active" : ""}`}
            disabled={disabled}
            onClick={() => onChange(option.value)}
          >
            {option.label}
          </Button>
        ))}
      </View>
    );
  }

  if (field.fieldType === "CHECKBOX") {
    const selectedValues = toSelectedValues(value);
    return (
      <View className="material-selector">
        {options.map((option) => {
          const checked = selectedValues.includes(option.value);
          return (
            <Button
              key={option.value}
              className={`material-selector-item ${checked ? "active" : ""}`}
              disabled={disabled}
              onClick={() => {
                onChange(checked ? selectedValues.filter((item) => item !== option.value) : [...selectedValues, option.value]);
              }}
            >
              {option.label}
            </Button>
          );
        })}
      </View>
    );
  }

  if (field.fieldType === "ADDRESS") {
    return (
      <Picker
        mode="region"
        value={regionValue(value)}
        disabled={disabled}
        onChange={(event) => onChange(regionPayload(event.detail.value.map(String)))}
      >
        <View className={`material-picker-trigger ${disabled ? "disabled" : ""}`}>
          <Text className={addressText(value) ? "" : "placeholder"}>{addressText(value) || placeholder}</Text>
          <Text className="picker-arrow">›</Text>
        </View>
      </Picker>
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
      className="mobile-input"
      value={stringValue(value)}
      placeholder={placeholder}
      disabled={disabled}
      onInput={(event) => onChange(String(event.detail.value || ""))}
    />
  );
}

export { fieldLabel, fieldPlaceholder };
export default MaterialFieldRenderer;
