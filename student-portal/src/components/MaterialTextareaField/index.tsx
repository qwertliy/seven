import { useState } from "react";
import { Text, Textarea, View } from "@tarojs/components";
import "./index.css";

type MaterialTextareaFieldProps = {
  value: string;
  placeholder: string;
  disabled?: boolean;
  maxLength?: number;
  onChange: (value: string) => void;
};

/** Render a reusable mobile textarea for material-style forms. */
function MaterialTextareaField({ value, placeholder, disabled = false, maxLength = 500, onChange }: MaterialTextareaFieldProps) {
  const [focused, setFocused] = useState(false);
  const text = String(value || "");
  const count = text.length;

  return (
    <View className={`material-textarea-field ${focused ? "focused" : ""} ${disabled ? "disabled" : ""}`}>
      <View className="material-textarea-input-wrap">
        <Textarea
          className="material-textarea-native"
          value={text}
          placeholder={placeholder}
          placeholderClass="material-textarea-placeholder"
          disabled={disabled}
          maxlength={maxLength}
          autoHeight={false}
          showConfirmBar={false}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          onInput={(event) => onChange(String(event.detail.value || ""))}
        />
      </View>
      <View className="material-textarea-footer">
        <Text className={`material-textarea-count ${count > maxLength ? "over" : ""}`}>{count}/{maxLength}</Text>
      </View>
    </View>
  );
}

export default MaterialTextareaField;
