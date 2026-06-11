import TeacherSelectorBase from "@/components/TeacherSelectorBase";
import { type AppSelectProps } from "@/components/Select";

type AcademicTeacherSelectProps = Omit<AppSelectProps<number | number[]>, "options">;

/**
 * 教务老师选择器，默认展示具备 EDU_TEACHER 角色的在职用户。
 */
function AcademicTeacherSelect(props: AcademicTeacherSelectProps) {
  return (
    <TeacherSelectorBase
      {...props}
      roleCode="EDU_TEACHER"
      placeholder={props.placeholder ?? "请选择教务老师"}
    />
  );
}

export default AcademicTeacherSelect;
