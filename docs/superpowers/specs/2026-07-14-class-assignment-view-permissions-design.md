# 分班管理页签权限化设计

## 目标

将分班管理页面的“待分班管理”“待确认管理”“已分班记录”从同一页面内的固定页签转换为可在权限中心独立配置的视图权限。

## 权限模型

- `education:class-assignment:pending:view`：待分班管理。
- `education:class-assignment:pending-confirm:view`：待确认管理。
- `education:class-assignment:assigned:view`：已分班记录。

三个权限均挂在 `education:class-assignment:menu` 下，类型为 `VIEW`，不新增左侧菜单节点。已有分班管理菜单权限的角色通过幂等迁移和启动补偿自动获得三个视图权限。

## 前后端行为

前端只展示当前用户拥有的页签，默认激活第一个可见页签；统计卡片按可见视图裁剪。列表请求携带既有 `assignmentScope`，后端按 scope 映射并校验对应权限，缺少权限或 scope 无效时拒绝请求。统计接口要求至少一个视图权限，并只返回已授权视图的计数。

## 验证

后端覆盖 scope 到权限码映射、无效 scope 拒绝和统计数据裁剪；执行分班管理定向测试、Python 编译检查、Alembic heads 检查和 git diff 检查。前端使用全量 typecheck 作为辅助检查，仓库既有非本次改动错误需单独处理。
