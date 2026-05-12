import { Tag } from "antd";

export const operationTypeLabels: Record<string, string> = {
  LOGIN: "登录",
  LOGOUT: "退出",
  CREATE: "新增",
  UPDATE: "修改",
  DELETE: "删除",
  EXPORT: "导出",
  ASSIGN: "分配",
  BATCH_ASSIGN: "批量分配",
  CLAIM: "领取",
  RELEASE: "退回",
  FOLLOW: "跟进",
  APPROVE: "审批",
  REJECT: "驳回",
  UPLOAD: "上传",
  QUERY: "查询",
  PERMISSION: "权限",
};

const operationTypeColors: Record<string, string> = {
  LOGIN: "green",
  LOGOUT: "default",
  CREATE: "cyan",
  UPDATE: "blue",
  DELETE: "red",
  EXPORT: "purple",
  ASSIGN: "geekblue",
  BATCH_ASSIGN: "geekblue",
  CLAIM: "lime",
  RELEASE: "orange",
  FOLLOW: "gold",
  APPROVE: "green",
  REJECT: "red",
  UPLOAD: "processing",
  QUERY: "default",
  PERMISSION: "magenta",
};

type OperationTypeTagProps = {
  value?: string;
};

export function getOperationTypeLabel(value?: string) {
  return value ? operationTypeLabels[value] || value : "-";
}

function OperationTypeTag({ value }: OperationTypeTagProps) {
  return <Tag color={value ? operationTypeColors[value] : undefined}>{getOperationTypeLabel(value)}</Tag>;
}

export default OperationTypeTag;
