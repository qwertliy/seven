# 课程中心功能梳理

本文档用于了解当前课程管理模块下“课程中心”的实现范围，仅整理课程体系、课程列表、课程分类三部分。

## 1. 功能范围

课程中心当前由三类页面组成：

- 课程体系：按证书组织课程体系树，维护科目、章节，并将课程绑定到具体章节。
- 课程列表：维护课程基础信息，支持分页查询、新增、编辑、上下架、导出、查看详情。
- 课程分类：维护课程分类树，支持两级分类、新增、编辑、删除，并统计分类下课程数。

前端入口统一挂在教育模块导航中：

- `/education/course-system`：课程体系
- `/education/courses`：课程列表
- `/education/courses/:id`：课程详情
- `/education/course-categories`：课程分类

路由均通过 `frontend/src/router/index.tsx` 懒加载注册，并在 `frontend/src/components/auth/permission.ts` 接入页面权限校验。

## 2. 前端文件

课程体系：

- `frontend/src/pages/education/CourseSystemPage/index.tsx`
- `frontend/src/pages/education/CourseSystemPage/index.css`
- `frontend/src/api/courseSystem.ts`

课程列表与详情：

- `frontend/src/pages/education/EducationCourseListPage/index.tsx`
- `frontend/src/pages/education/EducationCourseListPage/index.css`
- `frontend/src/pages/education/EducationCourseDetailPage/index.tsx`
- `frontend/src/pages/education/EducationCourseDetailPage/index.css`
- `frontend/src/api/educationCourses.ts`

课程分类：

- `frontend/src/pages/education/EducationCourseCategoryPage/index.tsx`
- `frontend/src/pages/education/EducationCourseCategoryPage/index.css`
- `frontend/src/api/educationCourseCategories.ts`

导航与页面注册：

- `frontend/src/components/admin/adminNavigation.ts`
- `frontend/src/components/admin/pageRegistry.ts`
- `frontend/src/components/auth/permission.ts`
- `frontend/src/router/index.tsx`

## 3. 后端文件

接口入口：

- `backend/app/api/admin/education_courses.py`

业务服务：

- `backend/app/services/education_courses.py`

请求结构：

- `backend/app/schemas/education_course.py`

数据模型：

- `backend/app/models/product.py`
- `backend/app/models/__init__.py`

权限种子：

- `backend/app/services/bootstrap.py`
- `backend/alembic/versions/20260604_0079_add_education_courses.py`
- `backend/alembic/versions/20260604_0080_seed_course_system_permissions.py`

表/字段中文注释：

- `backend/app/db/comments.py`

## 4. 数据库调整

本次课程中心涉及 3 张核心表。

### 4.1 education_courses

课程中心课程表，用于课程列表和课程详情。

主要字段：

- `course_code`：课程编码，系统自动生成。
- `course_name`：课程名称。
- `category_name`：课程分类名称。
- `course_type`：课程类型，当前支持 `RECORDED`、`LIVE`、`OFFLINE`。
- `price`：课程价格。
- `lesson_count`：课时数。
- `student_count`：学员数。
- `teacher_id` / `teacher_name`：讲师信息。
- `status`：课程状态，当前支持 `DRAFT`、`ON_SHELF`、`OFF_SHELF`。
- `is_trial`：是否引流课。
- `remark`：备注/课程简介。
- 审计字段：`created_at`、`updated_at`、`created_by`、`updated_by`、`is_deleted`。

迁移来源：

- `backend/alembic/versions/20260604_0079_add_education_courses.py`

### 4.2 education_course_categories

课程中心分类表，用于课程分类页面，也被课程列表表单/筛选复用。

主要字段：

- `category_code`：分类编码，系统自动生成。
- `category_name`：分类名称。
- `parent_id`：上级分类 ID，目前业务限制最多两级。
- `icon_key`：分类图标标识。
- `sort`：排序值。
- `status`：状态，当前支持 `ACTIVE`、`DISABLED`。
- `remark`：备注。
- 审计字段：`created_at`、`updated_at`、`created_by`、`updated_by`、`is_deleted`。

迁移来源：

- `backend/alembic/versions/20260604_0079_add_education_courses.py`

### 4.3 education_course_chapter_bindings

课程章节绑定表，用于真实记录“课程体系章节”和“课程列表课程”的绑定关系。

主要字段：

- `course_id`：课程 ID，关联 `education_courses.id`。
- `subject_id`：科目 ID，关联 `question_bank_subjects.id`。
- `chapter_id`：章节 ID，关联 `question_bank_chapters.id`。
- `sort`：同一章节下课程排序。
- `status`：绑定状态，当前使用 `ACTIVE` / `DISABLED`。
- `remark`：备注。
- 审计字段：`created_at`、`updated_at`、`created_by`、`updated_by`、`is_deleted`。

约束与索引：

- 唯一约束：`course_id + chapter_id`。
- 索引：`course_id`、`subject_id`、`chapter_id`、`status`。

迁移来源：

- `backend/alembic/versions/20260604_0080_seed_course_system_permissions.py`

注意：本地数据库曾存在 Alembic 历史版本缺失问题，实际本地环境可能使用过 SQLAlchemy `create(checkfirst=True)` 方式补建绑定表；正式环境仍应以 Alembic 迁移为准。

## 5. 复用关系

课程体系不是独立新造一套科目/章节表，而是复用题库结构：

- 复用证书表：`certificates`
- 复用题库表：`question_banks`
- 复用题库科目表：`question_bank_subjects`
- 复用题库章节表：`question_bank_chapters`

课程体系页面以证书为中心展示：

1. 选择证书。
2. 若证书没有课程体系题库，通过接口自动创建一个系统题库。
3. 科目和章节实际落到题库科目/章节表。
4. 课程与章节的关系落到 `education_course_chapter_bindings`。

课程列表复用课程分类：

- 新增/编辑课程时，课程分类选项来自 `GET /api/admin/education/courses/categories`。
- 该接口优先读取启用的课程分类，同时补充已有课程里的分类名称，避免历史课程分类丢失。

课程详情复用课程体系绑定：

- 课程详情接口会读取 `education_course_chapter_bindings`，再联表题库章节、科目、题库、证书，展示课程已绑定的章节和证书。

## 6. 接口清单

### 6.1 课程体系接口

`GET /api/admin/education/course-system/tree`

- 权限：`education:course-system:menu`
- 用途：返回按证书组织的课程体系树。
- 返回：证书、系统题库、科目、章节、章节关联课程数。

`POST /api/admin/education/course-system/certificates/{certificate_id}/ensure-bank`

- 权限：`education:course-system:subject:create`
- 用途：为证书初始化课程体系题库。
- 复用：创建 `question_banks` 记录。
- 操作日志：已接入。

`POST /api/admin/education/course-system/banks/{bank_id}/subjects`

- 权限：`education:course-system:subject:create`
- 用途：新增课程体系科目。
- 复用：题库科目新增逻辑。
- 操作日志：已接入。

`PUT /api/admin/education/course-system/subjects/{subject_id}`

- 权限：`education:course-system:subject:update`
- 用途：编辑课程体系科目。
- 复用：题库科目编辑逻辑。
- 操作日志：已接入。

`POST /api/admin/education/course-system/banks/{bank_id}/chapters`

- 权限：`education:course-system:chapter:create`
- 用途：新增课程体系章节。
- 复用：题库章节新增逻辑。
- 操作日志：已接入。

`PUT /api/admin/education/course-system/chapters/{chapter_id}`

- 权限：`education:course-system:chapter:update`
- 用途：编辑课程体系章节。
- 复用：题库章节编辑逻辑。
- 操作日志：已接入。

`GET /api/admin/education/course-system/chapters/{chapter_id}/courses`

- 权限：`education:course-system:menu`
- 用途：查询章节已绑定课程。
- 数据来源：`education_course_chapter_bindings` + `education_courses`。

`PUT /api/admin/education/course-system/chapters/{chapter_id}/courses`

- 权限：`education:course-system:course-bind`
- 用途：替换章节关联课程。
- 数据写入：`education_course_chapter_bindings`。
- 操作日志：已接入，记录章节、前后课程 ID 列表。

### 6.2 课程列表接口

`GET /api/admin/education/courses`

- 权限：`education:course:menu`
- 用途：课程分页列表。
- 支持筛选：`keyword`、`categoryName`、`courseType`、`status`、`page`、`pageSize`。
- 排序：创建时间倒序、ID 倒序。

`GET /api/admin/education/courses/stats`

- 权限：`education:course:menu`
- 用途：课程列表统计卡片。
- 返回：课程总数、已上架、已下架、学员总数。

`GET /api/admin/education/courses/categories`

- 权限：`education:course:menu`
- 用途：课程列表筛选和表单中的课程分类选项。
- 复用：读取课程分类表，同时兼容已有课程分类名称。

`GET /api/admin/education/courses/{course_id}`

- 权限：`education:course:menu`
- 用途：课程详情页。
- 返回：课程基础信息、统计、关联章节、关联证书。
- 复用：课程体系绑定表和题库/证书表。

`POST /api/admin/education/courses`

- 权限：`education:course:create`
- 用途：新增课程。
- 数据写入：`education_courses`。
- 操作日志：已接入，业务服务记录课程对象和字段变更摘要。

`PUT /api/admin/education/courses/{course_id}`

- 权限：`education:course:update`
- 用途：编辑课程。
- 数据写入：`education_courses`。
- 操作日志：已接入，业务服务记录课程对象和字段变更摘要。

`PUT /api/admin/education/courses/{course_id}/on-shelf`

- 权限：`education:course:on-shelf`
- 用途：课程上架。
- 操作日志：已接入。

`PUT /api/admin/education/courses/{course_id}/off-shelf`

- 权限：`education:course:off-shelf`
- 用途：课程下架。
- 操作日志：已接入。

`GET /api/admin/education/courses/export`

- 权限：`education:course:export`
- 用途：导出课程列表 CSV。
- 操作日志：已接入，记录查询和导出数量。

### 6.3 课程分类接口

`GET /api/admin/education/course-categories/tree`

- 权限：`education:course-category:menu`
- 用途：返回两级课程分类树。
- 返回：分类信息、子分类、课程数量。

`POST /api/admin/education/course-categories`

- 权限：`education:course-category:create`
- 用途：新增课程分类。
- 数据写入：`education_course_categories`。
- 操作日志：已接入。

`PUT /api/admin/education/course-categories/{category_id}`

- 权限：`education:course-category:update`
- 用途：编辑课程分类。
- 操作日志：已接入。

`DELETE /api/admin/education/course-categories/{category_id}`

- 权限：`education:course-category:delete`
- 用途：删除课程分类。
- 业务限制：有子分类或该分类下存在课程时不可删除。
- 操作日志：已接入。

## 7. 权限中心同步

课程列表权限：

- `education:course:menu`
- `education:course:create`
- `education:course:update`
- `education:course:on-shelf`
- `education:course:off-shelf`
- `education:course:export`

课程分类权限：

- `education:course-category:menu`
- `education:course-category:create`
- `education:course-category:update`
- `education:course-category:delete`

课程体系权限：

- `education:course-system:menu`
- `education:course-system:subject:create`
- `education:course-system:subject:update`
- `education:course-system:chapter:create`
- `education:course-system:chapter:update`
- `education:course-system:course-bind`

权限维护位置：

- `backend/app/services/bootstrap.py`
- `backend/alembic/versions/20260604_0079_add_education_courses.py`
- `backend/alembic/versions/20260604_0080_seed_course_system_permissions.py`
- `frontend/src/components/auth/permission.ts`
- `frontend/src/components/auth/PermissionControl` 在页面按钮级控制中使用。

## 8. 页面交互说明

### 8.1 课程体系

页面左侧是证书列表，右侧是该证书下的课程体系树。

主要交互：

- 初始化证书课程体系题库。
- 新增/编辑科目。
- 新增/编辑章节。
- 在章节行点击“课程”，打开绑定弹窗，搜索课程并保存绑定关系。

课程搜索复用课程列表分页接口：

- `fetchEducationCourses({ keyword, page: 1, pageSize: 50 })`
- 后端接口：`GET /api/admin/education/courses`

### 8.2 课程列表

页面包含统计卡片、筛选区、课程表格和编辑抽屉。

主要交互：

- 关键词、分类、状态、类型筛选。
- 分页查询，默认 `pageSize=10`。
- 新增课程。
- 编辑课程。
- 上架/下架课程。
- 导出课程列表。
- 点击课程名称进入课程详情页。

编辑按钮仍保留原来的列表操作栏设定，课程名称点击不再打开编辑抽屉。

### 8.3 课程详情

页面路径：`/education/courses/:id`

展示内容：

- 基本信息：名称、分类、类型、状态、价格、简介。
- 课程章节：展示课程体系中已绑定的科目/章节。
- 课程统计：学员数、课时数、完课率、评分。
- 课程设置：讲师、有效期、学习模式、配套题库、课程编码、创建/更新时间。
- 关联证书：从绑定章节所属题库证书推导。

当前说明：

- 完课率、评分暂无真实业务表支撑，详情接口返回 `null`，前端展示 `-`。
- 原价、有效期暂无课程表字段，前端展示 `-`。
- “编辑课程”会跳回课程列表并打开原有编辑抽屉，避免复制一套编辑逻辑。

### 8.4 课程分类

页面为两栏结构：左侧分类树，右侧分类表单。

主要交互：

- 新增一级分类。
- 新增子分类。
- 编辑分类。
- 删除分类。
- 展示分类下课程数量。

业务限制：

- 课程分类最多两级。
- 有子分类时不能改成子分类。
- 有子分类或已有课程引用时不能删除。

## 9. 操作日志

以下后台写操作已接入统一操作日志：

- 初始化课程体系题库。
- 新增/编辑课程体系科目。
- 新增/编辑课程体系章节。
- 维护章节关联课程。
- 新增/编辑课程。
- 课程上架/下架。
- 课程导出。
- 新增/编辑/删除课程分类。

业务服务中补充了审计对象、中文操作内容和必要的变更摘要。例如课程新增/编辑会记录课程对象和字段变更；章节绑定课程会记录绑定前后的课程 ID 列表。

## 10. 当前注意事项

- 课程体系的科目/章节复用题库模块数据，不应再为课程体系单独新建科目表、章节表。
- 课程分类与课程之间当前通过 `category_name` 关联统计，不是 `category_id` 外键。
- 课程详情中的章节来自 `education_course_chapter_bindings`，如果课程没有绑定章节，详情页会显示“暂未绑定课程章节”。
- 列表分页、筛选参数均传后端，由后端分页查询。
- 前端新增的课程详情页使用中文展示；但仓库中部分早期中文字符串存在编码乱码，本文档不展开处理。

## 11. 本次验证

已执行并通过：

- `D:\program\pathon\python.exe -m py_compile backend\app\services\education_courses.py backend\app\api\admin\education_courses.py`
- `npm.cmd run build:fast`

本地后端已重启，健康检查通过：

- `GET http://127.0.0.1:8000/health`
