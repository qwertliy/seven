# 方向编辑回填与接口错误文案修复总结

## 1. 本次修改的功能点

- 修复方向编辑弹窗中“所属等级”未正确默认选中的问题。
- 修复前端表单保存失败时优先显示后端接口返回的业务 message，而不是 Axios 默认的状态码报错文案。

## 2. 涉及的文件列表

- `frontend/src/pages/CertificateBasicConfigPage/index.tsx`
- `frontend/src/api/client.ts`

## 3. 主要代码逻辑说明

- `CertificateBasicConfigPage/index.tsx`
  - 方向编辑弹窗在回填记录后，联动校验逻辑改为直接读取表单当前值，而不是依赖首帧 `useWatch` 的旧值。
  - 避免编辑态刚打开时 `workTypeId` 尚未同步到 watch，但联动逻辑已先执行，从而把 `workLevelId` 清空。
- `api/client.ts`
  - 为 Axios 响应拦截器增加统一错误包装逻辑。
  - 当后端返回 `{ code, message, details }` 时，前端抛出的 `Error.message` 优先使用接口 `message`。
  - 这样页面里的 `error instanceof Error ? error.message : ...` 可以直接展示例如“同一工种和等级下方向名称已存在”等真实业务提示。

## 4. API 变更记录

- 本次未修改任何接口路径、请求参数或响应结构。
- 仅优化前端对错误响应的消费方式，确保业务 message 正确展示。
