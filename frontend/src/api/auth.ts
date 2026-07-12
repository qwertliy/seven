import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type LoginPayload = {
  username: string;
  password: string;
};

export type LoginUser = {
  id: number;
  username: string;
  realName: string;
  avatar?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  wechatQrCodeUrl?: string;
  companyId?: number;
  companyName?: string;
  departmentId?: number;
  departmentName?: string;
  postId?: number;
  postName?: string;
  status: string;
  lastLoginAt?: string;
  roleCodes: string[];
  roleNames?: string[];
  permissionCodes: string[];
  feishuBindingStatus?: string;
  feishuLastSyncedAt?: string;
};

export type LoginResponse = {
  token: {
    accessToken: string;
    refreshToken: string;
    tokenType: string;
    expiresIn: number;
    refreshExpiresIn: number;
  };
  user: LoginUser;
};

export type ProfileUpdatePayload = {
  email?: string;
  wechat?: string;
  wechatQrCodeUrl?: string;
};

export type PasswordChangePayload = {
  oldPassword: string;
  newPassword: string;
};

export type UserFormPayload = {
  username: string;
  password?: string;
  realName: string;
  avatar?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  wechatQrCodeUrl?: string;
  departmentId?: number;
  postId?: number;
  status: string;
  roleIds: number[];
};

export type RoleFormPayload = {
  code: string;
  name: string;
  dataScope: string;
  status: string;
  isSystem?: boolean;
  permissionIds: number[];
  remark?: string;
};

export type PermissionFormPayload = {
  parentId?: number;
  type: string;
  code: string;
  name: string;
  path?: string;
  component?: string;
  icon?: string;
  method?: string;
  routeName?: string;
  sort: number;
  status: string;
  remark?: string;
};

export type UserListItem = {
  id: number;
  username: string;
  realName: string;
  avatar?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  wechatQrCodeUrl?: string;
  companyId?: number;
  companyName?: string;
  departmentId?: number;
  departmentName?: string;
  postId?: number;
  postName?: string;
  status: string;
  tokenVersion: number;
  lastLoginAt?: string;
  roleIds: number[];
  feishuOpenId?: string;
  feishuUserId?: string;
  feishuBindingStatus?: string;
  feishuLastSyncedAt?: string;
};

export type AiPhoneUserDetail = {
  bound: boolean;
  matchedMobile?: string;
  message: string;
  localUser: {
    id: number;
    realName: string;
    phone?: string;
  };
  aiUser?: {
    employeeName?: string;
    employeeId?: string | number;
    appAccount?: string;
    appNickName?: string;
    mobile?: string;
    position?: string;
    status?: number;
    statusText?: string;
    department?: string;
  } | null;
};

export type UserListResponse = {
  items: UserListItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type UserPageQuery = {
  username?: string;
  realName?: string;
  phone?: string;
  companyId?: number;
  departmentId?: number;
  postId?: number;
  status?: string;
  page?: number;
  pageSize?: number;
};

export type RoleUserQuery = {
  keyword?: string;
  status?: string;
  departmentId?: number;
  includeChildren?: boolean;
  page?: number;
  pageSize?: number;
};

export type RolePullUsersPayload = {
  userIds?: number[];
  departmentIds?: number[];
  includeChildren?: boolean;
};

export type RolePullUsersResult = {
  roleId: number;
  addedCount: number;
  skippedExistingCount: number;
  userIds: number[];
};

export type RoleListItem = {
  id: number;
  code: string;
  name: string;
  dataScope: string;
  status: string;
  isSystem: boolean;
  permissionIds: number[];
  userCount: number;
  remark?: string;
};

export type PermissionListItem = {
  id: number;
  code: string;
  name: string;
  type: string;
  scopeType?: string;
  scopeValue?: string;
  path?: string;
  component?: string;
  icon?: string;
  method?: string;
  routeName?: string;
  parentId?: number;
  sort: number;
  status: string;
  remark?: string;
};

export type DepartmentItem = {
  id: number;
  code: string;
  name: string;
  companyId: number;
  siteId: number;
  siteName?: string;
  parentId?: number;
  leader?: string;
  leaderId?: number;
  phone?: string;
  sort: number;
  status: string;
  remark?: string;
};

export type DepartmentFormPayload = {
  name: string;
  companyId: number;
  siteId: number;
  parentId?: number;
  leader?: string;
  leaderId?: number;
  phone?: string;
  sort?: number;
  status: string;
  remark?: string;
};

export type DataPermissionRule = {
  id: number;
  roleId: number;
  module: string;
  scopeType: string;
  scopeValue?: string;
};

export type OperationPermissionScopeRule = {
  id: number;
  roleId: number;
  permissionId: number;
  scopeType: string;
  scopeValue?: string;
  relatedUserFields?: string[];
  defaultUserField?: string;
  permissionCode: string;
  permissionName: string;
  permissionType: string;
  permissionParentId?: number;
};

export type CompanyItem = {
  id: number;
  code: string;
  name: string;
  shortName?: string;
  creditCode?: string;
  legalPerson?: string;
  contactPhone?: string;
  address?: string;
  logoUrl?: string;
  status: string;
  remark?: string;
};

export type CompanyFormPayload = {
  name: string;
  shortName: string;
  creditCode?: string;
  legalPerson?: string;
  contactPhone?: string;
  address?: string;
  logoUrl?: string;
  status: string;
  remark?: string;
};

export type OrganizationSiteItem = {
  id: number;
  companyId: number;
  companyName?: string;
  siteCode: string;
  siteName: string;
  siteType?: string;
  contactPerson?: string;
  contactPhone?: string;
  address?: string;
  capacity?: number;
  sort: number;
  status: string;
  isDefault?: boolean;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type OrganizationSitePayload = {
  companyId: number;
  siteCode?: string;
  siteName: string;
  siteType?: string;
  contactPerson?: string;
  contactPhone?: string;
  address?: string;
  capacity?: number;
  sort: number;
  status: string;
  isDefault?: boolean;
  remark?: string;
};

export type OrganizationSiteListResponse = {
  items: OrganizationSiteItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type CurrentOrganizationContext = {
  companyId?: number;
  companyName?: string;
  siteId?: number;
  siteName?: string;
  departmentId?: number;
  departmentName?: string;
};

export type PostItem = {
  id: number;
  code: string;
  name: string;
  sort: number;
  status: string;
  remark?: string;
};

export type PostFormPayload = {
  code?: string;
  name: string;
  sort: number;
  status: string;
  remark?: string;
};

export async function login(payload: LoginPayload) {
  const response = await apiClient.post<ApiResponse<LoginResponse>>(
    "/api/auth/login",
    payload,
  );
  return response.data.data;
}

export async function refreshToken(refreshToken: string) {
  const response = await apiClient.post<ApiResponse<LoginResponse>>(
    "/api/auth/refresh",
    { refreshToken },
  );
  return response.data.data;
}

export async function logout() {
  const response =
    await apiClient.post<ApiResponse<{ loggedOut: boolean }>>(
      "/api/auth/logout",
    );
  return response.data.data;
}

let currentUserRequest: Promise<LoginUser> | null = null;

/** 获取当前登录用户，并复用进行中的请求避免启动阶段重复拉取。 */
export async function fetchCurrentUser() {
  if (!currentUserRequest) {
    currentUserRequest = apiClient
      .get<ApiResponse<LoginUser>>("/api/auth/me")
      .then((response) => response.data.data)
      .finally(() => {
        currentUserRequest = null;
      });
  }

  return currentUserRequest;
}

export async function updateCurrentUserProfile(payload: ProfileUpdatePayload) {
  const response = await apiClient.patch<ApiResponse<LoginUser>>(
    "/api/auth/me/profile",
    payload,
  );
  return response.data.data;
}

export async function changeCurrentUserPassword(payload: PasswordChangePayload) {
  const response = await apiClient.patch<ApiResponse<{ changed: boolean }>>(
    "/api/auth/me/password",
    payload,
  );
  return response.data.data;
}

export async function fetchUsers() {
  const response =
    await apiClient.get<ApiResponse<UserListResponse>>("/api/admin/users");
  return response.data.data;
}

export async function fetchUserPage(params: UserPageQuery) {
  const response = await apiClient.get<ApiResponse<UserListResponse>>(
    "/api/admin/users/page",
    { params },
  );
  return response.data.data;
}

export async function createUser(payload: UserFormPayload) {
  const response = await apiClient.post<ApiResponse<UserListItem>>(
    "/api/admin/users",
    payload,
  );
  return response.data.data;
}

export type FeishuUserSyncResult = {
  total: number;
  createdUsers: number;
  updatedUsers: number;
  createdBindings: number;
  updatedBindings: number;
  matchedByBinding: number;
  matchedByPhone: number;
  matchedByName: number;
  skippedUsers: number;
  items: Array<{
    userId: number;
    username: string;
    realName: string;
    matchType: string;
    feishuOpenId?: string;
    feishuUserId?: string;
  }>;
};

export async function syncFeishuUsers() {
  const response = await apiClient.post<ApiResponse<FeishuUserSyncResult>>(
    "/api/admin/users/feishu/sync",
  );
  return response.data.data;
}

export async function fetchUserAiPhoneDetail(id: number) {
  const response = await apiClient.get<ApiResponse<AiPhoneUserDetail>>(
    `/api/admin/users/${id}/ai-phone`,
  );
  return response.data.data;
}

export async function updateUser(
  id: number,
  payload: Omit<UserFormPayload, "username" | "password">,
) {
  const response = await apiClient.put<ApiResponse<UserListItem>>(
    `/api/admin/users/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteUser(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/users/${id}`,
  );
  return response.data.data;
}

export async function resetUserPassword(id: number, newPassword: string) {
  const response = await apiClient.post<ApiResponse<{ reset: boolean }>>(
    `/api/admin/users/${id}/reset-password`,
    { newPassword },
  );
  return response.data.data;
}

export async function fetchRoles() {
  const response =
    await apiClient.get<ApiResponse<RoleListItem[]>>("/api/admin/roles");
  return response.data.data;
}

export async function createRole(payload: RoleFormPayload) {
  const response = await apiClient.post<ApiResponse<RoleListItem>>(
    "/api/admin/roles",
    payload,
  );
  return response.data.data;
}

export async function updateRole(
  id: number,
  payload: Omit<RoleFormPayload, "code" | "isSystem">,
) {
  const response = await apiClient.put<ApiResponse<RoleListItem>>(
    `/api/admin/roles/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteRole(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/roles/${id}`,
  );
  return response.data.data;
}

export async function assignRolePermissions(
  id: number,
  permissionIds: number[],
) {
  const response = await apiClient.put<
    ApiResponse<{ roleId: number; permissionIds: number[] }>
  >(`/api/admin/roles/${id}/permissions`, { permissionIds });
  return response.data.data;
}

export async function fetchRoleUsers(roleId: number, query: RoleUserQuery = {}) {
  const response = await apiClient.get<ApiResponse<UserListResponse>>(
    `/api/admin/roles/${roleId}/users`,
    { params: query },
  );
  return response.data.data;
}

export async function fetchRoleAvailableUsers(
  roleId: number,
  query: RoleUserQuery = {},
) {
  const response = await apiClient.get<ApiResponse<UserListResponse>>(
    `/api/admin/roles/${roleId}/available-users`,
    { params: query },
  );
  return response.data.data;
}

export async function pullRoleUsers(
  roleId: number,
  payload: RolePullUsersPayload,
) {
  const response = await apiClient.post<ApiResponse<RolePullUsersResult>>(
    `/api/admin/roles/${roleId}/users/pull`,
    payload,
  );
  return response.data.data;
}

export async function fetchPermissions() {
  const response = await apiClient.get<ApiResponse<PermissionListItem[]>>(
    "/api/admin/permissions",
  );
  return response.data.data;
}

export async function createPermission(payload: PermissionFormPayload) {
  const response = await apiClient.post<ApiResponse<PermissionListItem>>(
    "/api/admin/permissions",
    payload,
  );
  return response.data.data;
}

export async function updatePermission(
  id: number,
  payload: Omit<PermissionFormPayload, "code">,
) {
  const response = await apiClient.put<ApiResponse<PermissionListItem>>(
    `/api/admin/permissions/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deletePermission(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/permissions/${id}`,
  );
  return response.data.data;
}

export async function fetchDepartments() {
  const response = await apiClient.get<ApiResponse<DepartmentItem[]>>(
    "/api/admin/departments",
  );
  return response.data.data;
}

export async function createDepartment(payload: DepartmentFormPayload) {
  const response = await apiClient.post<ApiResponse<DepartmentItem>>(
    "/api/admin/departments",
    payload,
  );
  return response.data.data;
}

export async function updateDepartment(
  id: number,
  payload: DepartmentFormPayload,
) {
  const response = await apiClient.put<ApiResponse<DepartmentItem>>(
    `/api/admin/departments/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteDepartment(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/departments/${id}`,
  );
  return response.data.data;
}

export async function fetchCompanies() {
  const response =
    await apiClient.get<ApiResponse<CompanyItem[]>>("/api/admin/companies");
  return response.data.data;
}

export async function createCompany(payload: CompanyFormPayload) {
  const response = await apiClient.post<ApiResponse<CompanyItem>>(
    "/api/admin/companies",
    payload,
  );
  return response.data.data;
}

export async function updateCompany(id: number, payload: CompanyFormPayload) {
  const response = await apiClient.put<ApiResponse<CompanyItem>>(
    `/api/admin/companies/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteCompany(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/companies/${id}`,
  );
  return response.data.data;
}

export async function fetchOrganizationSites(params?: {
  companyId?: number;
  keyword?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<OrganizationSiteListResponse>>(
    "/api/admin/auth/sites",
    { params },
  );
  return response.data.data;
}

export async function fetchOrganizationSiteOptions(params?: { companyId?: number; keyword?: string }) {
  const response = await apiClient.get<ApiResponse<OrganizationSiteItem[]>>(
    "/api/admin/auth/sites/options",
    { params },
  );
  return response.data.data;
}

export async function createOrganizationSite(payload: OrganizationSitePayload) {
  const response = await apiClient.post<ApiResponse<OrganizationSiteItem>>(
    "/api/admin/auth/sites",
    payload,
  );
  return response.data.data;
}

export async function updateOrganizationSite(id: number, payload: OrganizationSitePayload) {
  const response = await apiClient.put<ApiResponse<OrganizationSiteItem>>(
    `/api/admin/auth/sites/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteOrganizationSite(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/auth/sites/${id}`,
  );
  return response.data.data;
}

export async function fetchCurrentOrganization() {
  const response = await apiClient.get<ApiResponse<CurrentOrganizationContext>>(
    "/api/admin/auth/current-organization",
  );
  return response.data.data;
}

export async function fetchRoleDataPermissions(roleId: number) {
  const response = await apiClient.get<ApiResponse<DataPermissionRule[]>>(
    `/api/admin/roles/${roleId}/data-permissions`,
  );
  return response.data.data;
}

export async function setRoleDataPermissions(
  roleId: number,
  rules: Array<{ module: string; scopeType: string; scopeValue?: string }>,
) {
  const response = await apiClient.put<ApiResponse<DataPermissionRule[]>>(
    `/api/admin/roles/${roleId}/data-permissions`,
    { rules },
  );
  return response.data.data;
}

export async function fetchRoleOperationPermissionScopes(roleId: number) {
  const response = await apiClient.get<ApiResponse<OperationPermissionScopeRule[]>>(
    `/api/admin/roles/${roleId}/operation-permission-scopes`,
  );
  return response.data.data;
}

export async function setRoleOperationPermissionScopes(
  roleId: number,
  rules: Array<{
    permissionId: number;
    scopeType: string;
    scopeValue?: string;
    relatedUserFields?: string[];
    defaultUserField?: string;
  }>,
) {
  const response = await apiClient.put<ApiResponse<OperationPermissionScopeRule[]>>(
    `/api/admin/roles/${roleId}/operation-permission-scopes`,
    { rules },
  );
  return response.data.data;
}

export async function fetchPosts() {
  const response =
    await apiClient.get<ApiResponse<PostItem[]>>("/api/admin/posts");
  return response.data.data;
}

export async function createPost(payload: PostFormPayload) {
  const response = await apiClient.post<ApiResponse<PostItem>>(
    "/api/admin/posts",
    payload,
  );
  return response.data.data;
}

export async function updatePost(
  id: number,
  payload: Omit<PostFormPayload, "code">,
) {
  const response = await apiClient.put<ApiResponse<PostItem>>(
    `/api/admin/posts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deletePost(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/posts/${id}`,
  );
  return response.data.data;
}
