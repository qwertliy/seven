import { Input, Picker, Switch, Text, View } from "@tarojs/components";
import MaterialTextareaField from "@/components/MaterialTextareaField";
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

type MobileInputFieldProps = {
  value: MaterialValue;
  placeholder: string;
  disabled: boolean;
  type?: "text" | "number";
  onChange: (value: MaterialValue) => void;
};

/** Render a mobile material input with a stable wrapper for Mini Program styling. */
function MobileInputField({ value, placeholder, disabled, type = "text", onChange }: MobileInputFieldProps) {
  return (
    <View className={`material-control material-control-input ${disabled ? "disabled" : ""}`}>
      <Input
        className="mobile-input material-control-native"
        value={stringValue(value)}
        type={type}
        placeholder={placeholder}
        disabled={disabled}
        onInput={(event) => {
          const nextValue = String(event.detail.value || "");
          onChange(type === "number" && nextValue !== "" ? Number(nextValue) : nextValue);
        }}
      />
    </View>
  );
}

type OptionSelectorProps = {
  multiple?: boolean;
  options: FieldOption[];
  value: MaterialValue;
  disabled: boolean;
  onChange: (value: MaterialValue) => void;
};

/** Render mobile-friendly radio and checkbox options for material forms. */
function OptionSelector({ multiple = false, options, value, disabled, onChange }: OptionSelectorProps) {
  const selectedValues = toSelectedValues(value);
  const currentValue = stringValue(value);
  return (
    <View className={`material-choice-list ${multiple ? "multiple" : "single"} ${disabled ? "disabled" : ""}`}>
      {options.map((option) => {
        const checked = multiple ? selectedValues.includes(option.value) : currentValue === option.value;
        return (
          <View
            key={option.value}
            className={`material-choice-item ${checked ? "active" : ""} ${disabled ? "disabled" : ""}`}
            onClick={() => {
              if (disabled) return;
              if (!multiple) {
                onChange(option.value);
                return;
              }
              onChange(checked ? selectedValues.filter((item) => item !== option.value) : [...selectedValues, option.value]);
            }}
          >
            <View className={`material-choice-mark ${multiple ? "checkbox" : "radio"} ${checked ? "active" : ""}`}>
              {checked ? <Text className="material-choice-mark-text">✓</Text> : null}
            </View>
            <Text className="material-choice-label">{option.label}</Text>
          </View>
        );
      })}
    </View>
  );
}

function MaterialFieldRenderer({ field, value, disabled = false, onChange, onBusyChange }: MaterialFieldRendererProps) {
  const placeholder = fieldPlaceholder(field);
  const options = fieldOptions(field);

  if (field.fieldType === "TEXTAREA") {
    return <MaterialTextareaField value={stringValue(value)} placeholder={placeholder} disabled={disabled} onChange={onChange} />;
  }

  if (field.fieldType === "NUMBER") {
    return <MobileInputField value={value} placeholder={placeholder} disabled={disabled} type="number" onChange={onChange} />;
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
    return <OptionSelector options={options} value={value} disabled={disabled} onChange={onChange} />;
  }

  if (field.fieldType === "CHECKBOX") {
    return <OptionSelector multiple options={options} value={value} disabled={disabled} onChange={onChange} />;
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
    <MobileInputField value={value} placeholder={placeholder} disabled={disabled} onChange={onChange} />
  );
}

export { fieldLabel, fieldPlaceholder };
export default MaterialFieldRenderer;
