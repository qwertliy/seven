import TeacherSelectorBase from "@/components/TeacherSelectorBase";
import { type AppSelectProps } from "@/components/Select";

type AcademicTeacherSelectProps = Omit<AppSelectProps<number | number[]>, "options"> & {
  includeInactive?: boolean;
};

/**
 * 教务老师选择器，默认展示具备 EDU_TEACHER 角色的在职用户。
 */
function AcademicTeacherSelect({ includeInactive = false, ...props }: AcademicTeacherSelectProps) {
  return (
    <TeacherSelectorBase
      {...props}
      includeInactive={includeInactive}
      roleCode="EDU_TEACHER"
      placeholder={props.placeholder ?? "请选择教务老师"}
    />
  );
}

export default AcademicTeacherSelect;
