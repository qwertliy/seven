# 数据权限Tab改造为可编辑模式

## 功能点

将「权限管理」页面「数据权限」Tab 从只读展示改造为支持直接编辑并保存，实现与角色卡片弹窗一致的配置能力。

## 涉及文件

- `frontend/src/pages/PermissionPage/index.tsx`
- `frontend/src/pages/PermissionPage/index.css`

## 主要代码逻辑

### DataPermissionsTab 组件改造

**新增 Props**
- `onSaved: (msg: string) => void` — 保存成功后触发 toast 通知

**新增状态**
- `savedRulesMap` — 已保存的规则缓存（按角色ID索引）
- `draftRules` — 当前编辑草稿（模块code → 范围值）
- `isSaving` — 保存中标识
- `error` — 错误信息

**关键逻辑**
1. 切换角色时，优先从 `savedRulesMap` 缓存恢复草稿，避免重复请求
2. `isDirty` 计算：对比草稿与已保存规则，键数量或值不同则为 dirty
3. 保存时过滤掉「等于角色默认范围」的条目，只保存真正的覆盖配置
4. 保存成功后更新 `savedRulesMap` 缓存，通过 `onSaved` 触发 toast

**UI 变更**
- 矩阵头部分为左右两栏：左侧显示角色名+默认范围，右侧显示「有未保存修改」提示和「保存配置」按钮
- 保存按钮仅在 `isDirty && !isSaving` 时可点击
- 每行模块显示「已自定义 / 继承默认」badge + 下拉选择器 + 重置按钮（与 DataPermissionModal 一致）
- 添加角色默认范围说明信息栏

### CSS 新增样式

- `.perm-data-matrix-header` — 改为 flexbox 双栏布局
- `.perm-data-matrix-header-left` / `.perm-data-matrix-header-right` — 左右分区
- `.perm-data-unsaved-hint` — 橙色「有未保存修改」提示文字

## API 变更

无新增接口，复用已有接口：
- `GET /api/auth/roles/{id}/data-permissions`
- `PUT /api/auth/roles/{id}/data-permissions`
