type AdminPageMeta = {
  title: string;
};

export const adminPageMeta: Record<string, AdminPageMeta> = {
  "/dashboard": {
    title: "数据看板",
  },
  "/ai-assistant/config": {
    title: "AI 意图与知识配置",
  },
  "/profile": {
    title: "个人中心",
  },
  "/crm/leads": {
    title: "线索列表",
  },
  "/crm/leads/:id": {
    title: "线索详情",
  },
  "/crm/lead-pool": {
    title: "公海池",
  },
  "/crm/lead-assignments": {
    title: "分配管理",
  },
  "/crm/ai-phone/customer-leads": {
    title: "AI客户线索",
  },
  "/crm/customers": {
    title: "客户列表",
  },
  "/crm/customers/:id": {
    title: "客户详情",
  },
  "/crm/follow-records": {
    title: "跟进记录",
  },
  "/crm/follow-reminders": {
    title: "跟进提醒",
  },
  "/crm/deals": {
    title: "成交列表",
  },
  "/crm/deals/:id": {
    title: "成交详情",
  },
  "/crm/c-contracts": {
    title: "C端合同管理",
  },
  "/crm/c-payments": {
    title: "收款记录",
  },
  "/crm/business-reports": {
    title: "招生看板",
  },
  "/crm/recruitment-targets": {
    title: "招生指标",
  },
  "/crm/enterprises": {
    title: "企业档案",
  },
  "/crm/opportunities": {
    title: "商机管理",
  },
  "/crm/projects": {
    title: "项目管理",
  },
  "/crm/biddings": {
    title: "招投标管理",
  },
  "/crm/biddings/:id": {
    title: "招投标详情",
  },
  "/crm/bidding-library": {
    title: "招标库管理",
  },
  "/crm/contracts": {
    title: "渠道合同",
  },
  "/auth/departments": {
    title: "组织管理",
  },
  "/auth/posts": {
    title: "岗位管理",
  },
  "/auth/users": {
    title: "用户管理",
  },
  "/auth/permissions": {
    title: "权限管理",
  },
  "/system/order-channels": {
    title: "渠道管理",
  },
  "/system/suppliers": {
    title: "供应商管理",
  },
  "/system/order-channels/:id": {
    title: "渠道详情",
  },
  "/ai-phone/employees": {
    title: "AI手机员工",
  },
  "/ai-phone/devices": {
    title: "手机管控",
  },
  "/ai-phone/customer-fields": {
    title: "AI客户参数配置",
  },
  "/ai-phone/customer-lifecycle": {
    title: "客户生命周期管理",
  },
  "/ai-phone/customer-groups": {
    title: "客户分组管理",
  },
  "/ai-phone/customer-channels": {
    title: "渠道管理",
  },
  "/ai-phone/customer-tags": {
    title: "标签管理",
  },
  "/ai/action-pending": {
    title: "待确认动作",
  },
  "/ai-assistant/request-queue": {
    title: "AI请求队列",
  },
  "/settings": {
    title: "系统设置",
  },
  "/education/schedules": {
    title: "排课管理",
  },
  "/education/bookings": {
    title: "预约记录",
  },
  "/education/teaching-plans": {
    title: "教学计划",
  },
  "/education/teaching-service/teaching-plans": {
    title: "教学计划",
  },
  "/education/checkins": {
    title: "签到记录",
  },
  "/education/teaching-service/checkins": {
    title: "签到记录",
  },
  "/education/auto-schedules": {
    title: "自动排课管理",
  },
  "/education/classes": {
    title: "班级列表",
  },
  "/education/class-rules": {
    title: "分班规则",
  },
  "/education/class-assignments": {
    title: "分班管理",
  },
  "/education/teachers": {
    title: "讲师列表",
  },
  "/notifications": {
    title: "通知中心",
  },
  "/operations/activities": {
    title: "活动管理",
  },
  "/operation/coupons": {
    title: "优惠券管理",
  },
  "/operation/notifications": {
    title: "消息通知",
  },
  "/approval/definitions": {
    title: "审批定义",
  },
  "/approval/definitions/:id/designer": {
    title: "审批流程设计",
  },
  "/approval/instances": {
    title: "我的审批",
  },
  "/approval/todo": {
    title: "我的待办",
  },
  "/approval/done": {
    title: "我的已办",
  },
  "/approval/cc": {
    title: "抄送我的",
  },
  "/finance/funds/ledgers": {
    title: "资金流水",
  },
  "/finance/funds/receivables": {
    title: "应收账款",
  },
  "/finance/invoice-applications": {
    title: "开票申请",
  },
  "/finance/payables/refund-applications": {
    title: "退费支出",
  },
  "/finance/payables/rebate-applications": {
    title: "返费支出",
  },
  "/finance/payables/appraisal-fee-applications": {
    title: "鉴定费支出",
  },
  "/finance/payables/supplier-expenses": {
    title: "供应商支出",
  },
  "/education/courses": {
    title: "课程列表",
  },
  "/education/course-system": {
    title: "课程体系",
  },
  "/education/course-categories": {
    title: "课程分类",
  },
  "/education/certificates": {
    title: "证书管理",
  },
  "/education/certificate-basic-config": {
    title: "证书基础配置",
  },
  "/education/product-skus": {
    title: "SKU服务项",
  },
  "/education/course-products": {
    title: "产品套餐",
  },
  "/education/question-banks": {
    title: "题目列表",
  },
  "/education/practice-question-banks": {
    title: "练习题库",
  },
  "/education/question-bank-subjects": {
    title: "科目管理",
  },
  "/education/question-bank-chapters": {
    title: "章节管理",
  },
  "/education/exam-papers": {
    title: "真题库",
  },
  "/education/exam-paper-rules": {
    title: "随机组卷规则",
  },
  "/education/mock-exams/tasks": {
    title: "模考任务",
  },
  "/education/mock-exams/tasks/:id/submissions/:submissionId": {
    title: "作答详情",
  },
  "/education/true-exams": {
    title: "真题考试",
  },
  "/education/mock-exams/scenes": {
    title: "场景管理",
  },
  "/education/mock-exams/scores": {
    title: "模拟考试成绩",
  },
  "/education/mock-exams/review": {
    title: "AI评分复核",
  },
  "/education/mock-exams/wrong-questions": {
    title: "全体学生错题汇总",
  },
  "/education/mock-exams/wrong-questions/:questionId": {
    title: "错题汇总详情",
  },
  "/education/mock-exams/wrong-questions/:questionId/students/:studentId": {
    title: "学员详情",
  },
  "/education/mock-exams/teacher-pad": {
    title: "老师PAD模考",
  },
  "/education/mock-exams/student-pad": {
    title: "学员PAD模考",
  },
  "/education/mock-exams/ai-grading-rules": {
    title: "AI评分规则",
  },
  "/education/students": {
    title: "学员列表",
  },
  "/education/student-orders": {
    title: "学员订单",
  },
  "/education/student-learning-records": {
    title: "学习记录",
  },
  "/education/student-todos": {
    title: "学员待办",
  },
  "/education/students/:id": {
    title: "学员详情",
  },
  "/education/lifecycle": {
    title: "工种生命周期管理",
  },
  "/education/exam-scores": {
    title: "成绩管理",
  },
};
