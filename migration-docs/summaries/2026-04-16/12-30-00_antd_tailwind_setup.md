# 引入 Ant Design + Tailwind CSS v4 改造

## 功能点

- 安装并配置 antd v6（中文化、主题色对齐）
- 配置 Tailwind CSS v4 `@theme` 设计令牌（与项目原有 CSS 变量保持一致）
- 配置 `@/` 路径别名（vite + tsconfig 双端）
- 处理 antd 与 Tailwind CSS v4 的样式层级冲突

## 涉及文件

| 文件 | 变更说明 |
|------|---------|
| `src/main.tsx` | 引入 `ConfigProvider`，配置主题色和组件尺寸 |
| `src/index.css` | 新增 `@layer base, antd` 防止 Tailwind reset 影响 antd；新增 `@theme` 设计令牌 |
| `vite.config.ts` | 新增 `@/` 路径别名 |
| `tsconfig.app.json` | 新增 `paths` 配置支持 `@/` 别名 |

## 主要代码逻辑

### ConfigProvider 主题配置（main.tsx）

antd 的 `ConfigProvider` 使用 Design Token 体系，通过 `theme.token` 将项目原有 CSS 变量值注入：

- `colorPrimary: "#4a90e2"` — 主色
- `colorSuccess/Warning/Error` — 状态色
- `borderRadius: 6` — 圆角
- `fontSize: 14` — 基础字号
- `Button.paddingInlineSM: 20` / `controlHeightSM: 32` — 对齐原有 `.btn-sm` 规格

### Tailwind v4 样式层冲突处理

Tailwind v4 的 preflight（`@layer base`）会 reset `button`、`input` 等元素，导致 antd 组件样式被覆盖。

解决方案：在 `@import "tailwindcss"` 后立即声明 `@layer base, antd`，将 `antd` 层显式放在 `base` 层之后，确保 antd 组件样式不被 Tailwind reset 覆盖。

### @theme 设计令牌

为 `components/ui/` 下的 Radix 组件（Button、Select、Checkbox）提供所需的 Tailwind 颜色令牌，颜色值与项目 `:root` 变量完全一致，保证视觉风格不变。

## 后续使用指南

### antd 组件（推荐用于表单、弹窗、表格等复杂场景）

```tsx
import { Select, Modal, Table, Button, Tag } from 'antd'

// Select 示例（替代原生 <select>）
<Select
  size="small"
  value={form.dataScope}
  onChange={(val) => setForm({ ...form, dataScope: val })}
  options={DATA_SCOPE_OPTIONS}
  style={{ width: '100%' }}
/>
```

### components/ui/ 组件（轻量场景，Tailwind 样式）

```tsx
import { Button } from '@/components/ui/button'
import { Select, SelectTrigger, SelectContent, SelectItem, SelectValue } from '@/components/ui/select'
import { Checkbox } from '@/components/ui/checkbox'
```

### 原有 Bootstrap 类（保持不变）

`.btn`、`.btn-primary`、`.btn-sm`、`form-control`、`form-select`、`d-flex`、`gap-2` 等 Bootstrap 类继续有效，无需修改。

## API 变更记录

无后端 API 变更，纯前端基础设施改造。
