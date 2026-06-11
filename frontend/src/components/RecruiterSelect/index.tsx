import TeacherSelectorBase from "@/components/TeacherSelectorBase";
import { type AppSelectProps } from "@/components/Select";

type RecruiterSelectProps = Omit<AppSelectProps<number | number[]>, "options">;

/**
 * 招生老师选择器，默认展示具备 SALES 角色的在职用户。
 */
function RecruiterSelect(props: RecruiterSelectProps) {
  return (
    <TeacherSelectorBase
      {...props}
      roleCode="SALES"
      placeholder={props.placeholder ?? "请选择招生老师"}
    />
  );
}

export default RecruiterSelect;
