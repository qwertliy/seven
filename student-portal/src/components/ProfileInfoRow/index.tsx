import { Text, View } from "@tarojs/components";

type ProfileInfoRowProps = {
  label: string;
  value: string;
  onClick?: () => void;
  valueClassName?: string;
  hint?: string;
  disabled?: boolean;
};

/** Render one tappable profile information row. */
function ProfileInfoRow({ label, value, onClick, valueClassName = "", hint, disabled = false }: ProfileInfoRowProps) {
  return (
    <View className={`profile-info-row ${disabled ? "disabled" : ""}`} onClick={disabled ? undefined : onClick}>
      <Text className="profile-info-label">{label}</Text>
      <View className="profile-info-value-wrap">
        <Text className={`profile-info-value ${valueClassName}`}>{value}</Text>
        {hint ? <Text className="profile-info-hint">{hint}</Text> : null}
        <Text className="profile-info-arrow">›</Text>
      </View>
    </View>
  );
}

export default ProfileInfoRow;
