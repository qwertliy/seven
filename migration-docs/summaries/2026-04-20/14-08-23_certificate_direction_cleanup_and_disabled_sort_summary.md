# 本次修改的功能点

- 去掉证书基础配置中“方向管理”的简称录入、展示与前端下拉拼接展示。
- 调整工种、等级、方向、证书列表的默认排序，未筛选状态时将停用数据统一排到最后。
- 状态切换后改为主动刷新列表，确保页面上的排序结果立即生效。

# 涉及的文件列表

- `/Volumes/BW7400/work/jh-edu/backend/app/schemas/certificates.py`
- `/Volumes/BW7400/work/jh-edu/backend/app/services/certificates.py`
- `/Volumes/BW7400/work/jh-edu/frontend/src/api/certificates.ts`
- `/Volumes/BW7400/work/jh-edu/frontend/src/pages/CertificateBasicConfigPage/index.tsx`
- `/Volumes/BW7400/work/jh-edu/frontend/src/pages/CertificatePage/index.tsx`

# 主要代码逻辑说明

- 后端移除了方向创建/更新请求中的 `shortName` 入参，方向列表序列化结果也不再向前端透出简称字段。
- 方向关键字查询改为仅匹配方向名称，避免“简称”仍参与查询逻辑。
- 在工种、等级、方向、证书查询中增加“停用状态排序权重”，默认先返回启用数据，再按既有业务排序字段排序。
- 前端方向管理弹窗删除简称输入项，方向表格删除简称列，证书页方向下拉选项统一只展示方向名称。
- 前端状态切换操作完成后调用刷新逻辑重新拉取当前列表，保证停用项会马上移动到列表尾部。

# API 变更记录

- `POST /api/admin/work-directions` 请求体不再使用 `shortName`。
- `PUT /api/admin/work-directions/{id}` 请求体不再使用 `shortName`。
- `GET /api/admin/work-directions` 返回数据不再包含 `shortName`。
