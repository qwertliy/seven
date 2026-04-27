# PermissionPage 改造：使用 antd 组件替换原生实现

## 功能点

将 PermissionPage 中的原生 HTML 元素替换为 antd 组件，提升 UI 质量，同时保持原有页面布局和视觉风格不变。

## 涉及文件

| 文件                                 | 变更说明                                |
| ------------------------------------ | --------------------------------------- |
| `src/pages/PermissionPage/index.tsx` | 全面使用 antd 组件改造，保留原有 CSS 类 |

## 主要替换对比

| 原来                                                       | 现在                                            | 效果                                    |
| ---------------------------------------------------------- | ----------------------------------------------- | --------------------------------------- |
| `<select className="form-select">`                         | `<Select size="small" options={...} />`         | 好看的下拉框，支持搜索、清除等          |
| 手写 modal overlay + 手写 header/footer                    | `<Modal open title=... footer=... />`           | 内置遮罩动画、ESC 关闭、点击外部关闭    |
| `<input type="checkbox" ref={el => el.indeterminate=...}>` | `<Checkbox indeterminate={...} />`              | antd 原生支持 indeterminate，代码更简洁 |
| 手写 toast（fixed 定位 div）                               | `message.useMessage()` + `messageApi.success()` | 官方 toast，支持队列、自动消失          |
| `<button className="btn btn-primary btn-sm">`              | `<Button type="primary" size="small">`          | 统一主题色，loading 状态内置            |

## 保留不变的部分

- 所有 CSS 类名（`.prototype-role-card`、`.prototype-tab-nav`、`perm-*` 等）
- 页面整体布局结构
- `StatusTag` 组件（原有样式）
- 表单 `<input>` 和 `<textarea>` 仍使用 Bootstrap `form-control` 类（antd Input 改动太大）
- 所有业务逻辑代码

## 关键实现细节

### antd Modal 替代手写 modal

```tsx
<Modal
  open
  title="新增角色"
  onCancel={onClose}
  width={480}
  footer={<div className="flex gap-2 justify-end">...</div>}
>
  {/* 表单内容 */}
</Modal>
```

footer 使用自定义内容保持原有按钮布局，`onCancel` 处理关闭逻辑。

### antd Select 替代原生 select

```tsx
<Select
  size="small"
  style={{ width: "100%" }}
  value={form.dataScope}
  onChange={(val) => setForm({ ...form, dataScope: val })}
  options={DATA_SCOPE_OPTIONS}
/>
```

`options` 接收 `{ value, label }` 数组，无需手写 `<option>` 标签。

### message.useMessage() 替代手写 toast

```tsx
const [messageApi, contextHolder] = message.useMessage();
// 在 JSX 中放置 contextHolder
return <div>{contextHolder}...</div>;
// 调用
messageApi.success("操作成功");
```
