# 工种维度接口修复与产品管理菜单归位总结

## 1. 本次修改的功能点

- 修复 `backend/app/api/admin/work_dimensions.py` 中工种、等级、方向列表接口的 500 问题。
- 修复证书详情/新增/编辑接口中的运行时错误，避免证书页面联调时继续报 500。
- 新增“产品管理”父菜单权限，将“证书管理”“基础配置”统一挂载到该菜单下。
- 调整前端后台导航，把证书相关入口从“考试管理”拆出，归入新的“产品管理”菜单。
- 修复权限分配弹窗对多级菜单的展示与勾选逻辑，支持父菜单 -> 子菜单 -> 按钮权限的层级分配。

## 2. 涉及的文件列表

- `backend/app/api/admin/work_dimensions.py`
- `backend/app/api/admin/certificates.py`
- `backend/app/services/bootstrap.py`
- `backend/alembic/versions/20260420_0006_add_product_management_parent_menu.py`
- `frontend/src/components/admin/adminNavigation.ts`
- `frontend/src/pages/PermissionPage/index.tsx`

## 3. 主要代码逻辑说明

- `work_dimensions.py`
  - 将路由函数与 service 函数重名问题拆开，使用 `*_service` 别名调用真实业务函数，避免运行时递归/参数冲突导致 500。
  - 为公开路由补充了简要注释，保持接口职责清晰。
- `certificates.py`
  - 修复证书详情路由与 service 同名冲突。
  - 补齐 `WorkType / WorkLevel / WorkDirection` 导入，确保新增、编辑、状态更新接口在序列化返回时不再抛异常。
- `bootstrap.py`
  - 将 `product:menu` 加入权限种子。
  - 把 `certificate:menu` 和 `certificate-basic-config:menu` 调整为 `product:menu` 的子菜单，保持权限中心结构与前端导航一致。
- `20260420_0006_add_product_management_parent_menu.py`
  - 为已执行过前序迁移的数据库补一个前向迁移：创建“产品管理”父菜单、回挂两个证书子菜单，并给 `SUPER_ADMIN` 自动授权。
- `adminNavigation.ts`
  - 在“教务管理”下新增“产品管理”菜单组，包含“证书管理”“基础配置”两个入口。
- `PermissionPage/index.tsx`
  - 将权限分组从“只支持一层子菜单”调整为递归收集后代节点。
  - 勾选单个权限时自动补齐所有祖先菜单，保证多级菜单授权关系正确。
  - 根据层级深度增加缩进，便于在角色权限弹窗中识别父子关系。

## 4. API 变更记录

- 保持现有接口路径不变：
  - `GET /api/admin/work-types`
  - `GET /api/admin/work-levels`
  - `GET /api/admin/work-directions`
  - `GET /api/admin/certificates/{certificate_id}`
- 本次未修改上述接口的请求/响应结构，仅修复了会触发 500 的实现问题。
- 新增数据库权限菜单编码：
  - `product:menu`
- `certificate:menu`、`certificate-basic-config:menu` 的权限层级发生调整，父级改为 `product:menu`。
