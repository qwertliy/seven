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
  status: string;
  roleCodes: string[];
  permissionCodes: string[];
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

export type UserFormPayload = {
  username: string;
  password?: string;
  realName: string;
  phone?: string;
  email?: string;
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
  phone?: string;
  email?: string;
  departmentId?: number;
  postId?: number;
  status: string;
  tokenVersion: number;
  lastLoginAt?: string;
  roleIds: number[];
};

export type UserListResponse = {
  items: UserListItem[];
  page: number;
  pageSize: number;
  total: number;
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
  parentId?: number;
  leader?: string;
  leaderId?: number;
  phone?: string;
  sort: number;
  status: string;
  remark?: string;
};

export type DepartmentFormPayload = {
  code?: string;
  name: string;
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

export async function fetchCurrentUser() {
  const response = await apiClient.get<ApiResponse<LoginUser>>("/api/auth/me");
  return response.data.data;
}

export async function fetchUsers() {
  const response =
    await apiClient.get<ApiResponse<UserListResponse>>("/api/auth/users");
  return response.data.data;
}

export async function createUser(payload: UserFormPayload) {
  const response = await apiClient.post<ApiResponse<LoginUser>>(
    "/api/auth/users",
    payload,
  );
  return response.data.data;
}

export async function updateUser(
  id: number,
  payload: Omit<UserFormPayload, "username" | "password">,
) {
  const response = await apiClient.put<ApiResponse<LoginUser>>(
    `/api/auth/users/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteUser(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/auth/users/${id}`,
  );
  return response.data.data;
}

export async function resetUserPassword(id: number, newPassword: string) {
  const response = await apiClient.post<ApiResponse<{ reset: boolean }>>(
    `/api/auth/users/${id}/reset-password`,
    { newPassword },
  );
  return response.data.data;
}

export async function fetchRoles() {
  const response =
    await apiClient.get<ApiResponse<RoleListItem[]>>("/api/auth/roles");
  return response.data.data;
}

export async function createRole(payload: RoleFormPayload) {
  const response = await apiClient.post<ApiResponse<RoleListItem>>(
    "/api/auth/roles",
    payload,
  );
  return response.data.data;
}

export async function updateRole(
  id: number,
  payload: Omit<RoleFormPayload, "code" | "isSystem">,
) {
  const response = await apiClient.put<ApiResponse<RoleListItem>>(
    `/api/auth/roles/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteRole(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/auth/roles/${id}`,
  );
  return response.data.data;
}

export async function assignRolePermissions(
  id: number,
  permissionIds: number[],
) {
  const response = await apiClient.put<
    ApiResponse<{ roleId: number; permissionIds: number[] }>
  >(`/api/auth/roles/${id}/permissions`, { permissionIds });
  return response.data.data;
}

export async function fetchPermissions() {
  const response = await apiClient.get<ApiResponse<PermissionListItem[]>>(
    "/api/auth/permissions",
  );
  return response.data.data;
}

export async function createPermission(payload: PermissionFormPayload) {
  const response = await apiClient.post<ApiResponse<PermissionListItem>>(
    "/api/auth/permissions",
    payload,
  );
  return response.data.data;
}

export async function updatePermission(
  id: number,
  payload: Omit<PermissionFormPayload, "code">,
) {
  const response = await apiClient.put<ApiResponse<PermissionListItem>>(
    `/api/auth/permissions/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deletePermission(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/auth/permissions/${id}`,
  );
  return response.data.data;
}

export async function fetchDepartments() {
  const response = await apiClient.get<ApiResponse<DepartmentItem[]>>(
    "/api/auth/departments",
  );
  return response.data.data;
}

export async function createDepartment(payload: DepartmentFormPayload) {
  const response = await apiClient.post<ApiResponse<DepartmentItem>>(
    "/api/auth/departments",
    payload,
  );
  return response.data.data;
}

export async function updateDepartment(
  id: number,
  payload: Omit<DepartmentFormPayload, "code">,
) {
  const response = await apiClient.put<ApiResponse<DepartmentItem>>(
    `/api/auth/departments/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteDepartment(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/auth/departments/${id}`,
  );
  return response.data.data;
}

export async function fetchRoleDataPermissions(roleId: number) {
  const response = await apiClient.get<ApiResponse<DataPermissionRule[]>>(
    `/api/auth/roles/${roleId}/data-permissions`,
  );
  return response.data.data;
}

export async function setRoleDataPermissions(
  roleId: number,
  rules: Array<{ module: string; scopeType: string; scopeValue?: string }>,
) {
  const response = await apiClient.put<ApiResponse<DataPermissionRule[]>>(
    `/api/auth/roles/${roleId}/data-permissions`,
    { rules },
  );
  return response.data.data;
}

export async function fetchPosts() {
  const response =
    await apiClient.get<ApiResponse<PostItem[]>>("/api/auth/posts");
  return response.data.data;
}

export async function createPost(payload: PostFormPayload) {
  const response = await apiClient.post<ApiResponse<PostItem>>(
    "/api/auth/posts",
    payload,
  );
  return response.data.data;
}

export async function updatePost(
  id: number,
  payload: Omit<PostFormPayload, "code">,
) {
  const response = await apiClient.put<ApiResponse<PostItem>>(
    `/api/auth/posts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deletePost(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/auth/posts/${id}`,
  );
  return response.data.data;
}
