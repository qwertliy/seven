import { Button, Text, View } from "@tarojs/components";
import { navigateBack } from "@/utils/platform";

type AppPageProps = {
  children: React.ReactNode;
  className?: string;
  showBack?: boolean;
  title?: string;
  backFallbackUrl?: string;
};

/** Render the shared mobile page frame across H5 and WeChat mini program. */
function AppPage({ children, className = "", showBack = true, title, backFallbackUrl }: AppPageProps) {
  return (
    <View className={`app-shell ${className}`}>
      <View className="phone-frame">
        {showBack ? (
          <View className="mobile-nav">
            <Button className="icon-button" onClick={() => navigateBack(backFallbackUrl)} aria-label="返回">
              <Text className="icon-text">‹</Text>
            </Button>
            {title ? <Text className="mobile-nav-title">{title}</Text> : <Text />}
            <View className="mobile-nav-spacer" />
          </View>
        ) : null}
        {children}
      </View>
    </View>
  );
}

export default AppPage;
