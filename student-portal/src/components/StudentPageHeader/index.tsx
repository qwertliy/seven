import { Text, View } from "@tarojs/components";
import { navigateBack } from "@/utils/platform";

type StudentPageHeaderProps = {
  title: string;
  className?: string;
  backFallbackUrl?: string;
  onBack?: () => void;
};

/** Render a reusable student portal page header with a back action and title. */
function StudentPageHeader({ title, className = "", backFallbackUrl, onBack }: StudentPageHeaderProps) {
  return (
    <View className={`student-page-header ${className}`}>
      <View className="student-page-header-back" onClick={() => onBack ? onBack() : navigateBack(backFallbackUrl)}>
        <View className="student-page-header-back-icon" />
      </View>
      <View className="student-page-header-main">
        <Text className="student-page-header-title">{title}</Text>
      </View>
      <View className="student-page-header-spacer" />
    </View>
  );
}

export default StudentPageHeader;
