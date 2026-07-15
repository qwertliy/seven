import { Text, View } from "@tarojs/components";
import { replaceTo, ROUTES } from "@/utils/platform";

type StudentTabKey = "home" | "course" | "quiz" | "service" | "mine";

type StudentTabBarProps = {
  active: StudentTabKey;
};

const items: Array<{ key: StudentTabKey; label: string; icon: string; route: string }> = [
  { key: "home", label: "首页", icon: "icon-home", route: ROUTES.home },
  { key: "course", label: "课程", icon: "icon-kecheng-", route: ROUTES.courseLearn },
  { key: "quiz", label: "题库", icon: "icon-tiku", route: ROUTES.quizHome },
  { key: "service", label: "服务", icon: "icon-daiban", route: ROUTES.studentService },
  { key: "mine", label: "我的", icon: "icon-yonghu", route: ROUTES.mine },
];

/** Render the shared bottom navigation for student portal pages. */
function StudentTabBar({ active }: StudentTabBarProps) {
  return (
    <View className="home-tab-bar">
      {items.map((item) => {
        const isActive = item.key === active;
        return (
          <View key={item.key} className={`home-tab ${isActive ? "active" : ""}`} onClick={() => !isActive && void replaceTo(item.route)}>
            <Text className={`iconfont ${item.icon} home-tab-icon ${isActive ? "active" : ""}`} />
            <Text className={`home-tab-label ${isActive ? "active" : ""}`}>{item.label}</Text>
          </View>
        );
      })}
    </View>
  );
}

export default StudentTabBar;
