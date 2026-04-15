# 第一阶段开发实施方案

## 本次开发记录

### 1. 登录与权限链路接入

- 前端登录页已接入后端 `/api/auth/login`
- 登录成功后前端会持久化：
  - accessToken
  - refreshToken
  - 当前用户信息
- 请求拦截器已支持自动携带 Bearer Token
- 请求遇到 401 时会优先尝试刷新 Token，刷新失败后清空登录态并跳转登录页
- 403 页面“重新登录”按钮已改为先清空本地登录态，再跳转登录页，避免被登录页守卫立即重定向回首页

### 2. 路由守卫与前端权限模型

- 路由守卫已从静态白名单切换为基于 `permissionCodes` 的页面级权限判断
- 当前页面级权限映射如下：
  - `/dashboard` → `dashboard:view`
  - `/crm/leads` → `crm:lead`
  - `/auth/users` → `auth:user`
  - `/auth/roles` → `auth:role`
  - `/auth/permissions` → `auth:permission`
- 已实现统一权限控制组件，用于按钮级权限显隐
- 已实现用户列表行级权限的第一版控制

### 3. 按钮级与行级权限落地

#### 3.1 用户管理页

已接入真实接口并完成以下权限控制：

- 按钮级权限：
  - 导出用户 → `auth:user:export`
  - 新增用户 → `auth:user:create`
  - 编辑用户 → `auth:user:update`
  - 重置密码 → `auth:user:reset-password`
- 行级权限：
  - 拥有 `auth:user:update` 时允许编辑行
  - 无全量编辑权限时，仅允许操作本人数据
  - 重置密码时禁止操作自己
  - 非超级管理员不能重置超级管理员账号密码

#### 3.2 角色管理页

已接入真实接口并完成以下权限控制：

- 新增角色 → `auth:role:create`
- 编辑角色 → `auth:role:update`
- 分配权限 → `auth:role:assign-permissions`
- 数据权限入口 → `auth:role:data-scope`

### 4. 后端权限种子修复

本轮排查到“登录后没有权限”的直接原因是：

- 前端使用的权限码与后端初始化到数据库中的权限码不一致
- 旧种子数据里使用了类似：
  - `auth:dashboard`
  - `/users`
  - `/roles`
  - `/permissions`
- 但前端实际判断的是：
  - `dashboard:view`
  - `auth:user`
  - `auth:role`
  - `auth:permission`
  - 以及多个按钮级权限码

因此本轮已补齐并统一后端初始化逻辑：

- 后端启动时会补齐并修正以下权限种子：
  - `dashboard:view`
  - `crm:lead`
  - `auth:user`
  - `auth:user:create`
  - `auth:user:update`
  - `auth:user:export`
  - `auth:user:reset-password`
  - `auth:role`
  - `auth:role:create`
  - `auth:role:update`
  - `auth:role:assign-permissions`
  - `auth:role:data-scope`
  - `auth:permission`
  - `auth:department`
  - `auth:post`
- 默认超级管理员角色会自动补齐全部权限关联
- 默认 admin 账号会自动绑定默认超级管理员角色
- 已兼容“数据库已存在旧数据”的情况，启动时会更新已有权限定义而不是只在首次创建时插入

### 5. 顶部用户区完善

右上角头像区域已补齐真实用户信息与退出能力：

- 头像字母根据当前登录用户姓名或账号生成
- 用户名显示真实姓名或用户名
- 角色显示优先识别 `SUPER_ADMIN`
- 已增加“退出登录”按钮
- 退出时会：
  - 调用后端 `/api/auth/logout`
  - 无论后端成功与否都清理前端登录态
  - 跳转回登录页

### 6. 前端结构补充

本轮新增或补充了以下前端基础能力模块：

- 登录态存储工具
- 权限判断工具
- 权限控制组件
- 统一获取当前用户信息的 Hook
- 顶部用户区退出逻辑

### 7. 本次改动涉及范围

#### 前端

- 登录页
- 403 页面
- 路由守卫
- 请求拦截器
- 用户管理页
- 角色管理页
- 顶部用户区
- 权限控制基础模块
- 登录相关样式与头部样式

#### 后端

- 权限初始化种子逻辑
- 默认角色权限补齐逻辑
- 默认管理员账号角色绑定逻辑

### 8. 当前未完成项

以下仍属于下一阶段继续推进内容：

- 权限管理页接真实权限树
- 角色数据权限规则管理接口
- 行级权限从前端占位策略升级为后端真实数据范围裁剪
- 部门管理页与岗位管理页
- 线索页接真实数据权限过滤

### 9. 验证情况

前端已完成验证：

- `npm run lint` 通过
- `npm run build` 通过

后端代码层逻辑已补齐，但当前环境未直接完成本地种子执行验证，原因是本地 Python 运行环境缺少后端依赖包，执行初始化脚本时报错缺少 `sqlalchemy`。

如需让数据库立即生效，后端环境安装依赖后执行启动流程或初始化脚本即可触发 `seed_initial_data` 自动补权。
