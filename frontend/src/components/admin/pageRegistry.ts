type AdminPageMeta = {
  title: string;
};

export const adminPageMeta: Record<string, AdminPageMeta> = {
  "/dashboard": {
    title: "数据看板",
  },
  "/crm/leads": {
    title: "线索列表",
  },
  "/auth/departments": {
    title: "组织管理",
  },
  "/auth/posts": {
    title: "岗位管理",
  },
  "/auth/users": {
    title: "用户管理",
  },
  "/auth/permissions": {
    title: "权限管理",
  },
  "/education/certificates": {
    title: "证书管理",
  },
  "/education/certificate-basic-config": {
    title: "证书基础配置",
  },
};
