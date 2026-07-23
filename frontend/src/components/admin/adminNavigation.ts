import { ClipboardCheck, FileText, SlidersHorizontal, type LucideIcon } from "lucide-react";

export type NavigationItem = {
  label: string;
  icon?: string;
  lucideIcon?: LucideIcon;
  badge?: string;
  disabled?: boolean;
  permission?: string;
  anyOf?: string[];
  path?: string;
  children?: NavigationItem[];
};

export type NavigationSection = {
  title: string;
  items: NavigationItem[];
};

export const navigationSections: NavigationSection[] = [
  {
    title: "概览",
    items: [
      {
        label: "数据看板",
        icon: "bi-grid-1x2",
        path: "/dashboard",
      },
      {
        label: "通知中心",
        icon: "bi-bell",
        path: "/notifications",
      },
    ],
  },
  {
    title: "CRM管理",
    items: [
      {
        label: "C端线索",
        icon: "bi-person-lines-fill",
        children: [
          { label: "线索列表", path: "/crm/leads" },
          { label: "公海池", path: "/crm/lead-pool" },
          { label: "分配管理", path: "/crm/lead-assignments" },
        ],
      },
      {
        label: "AI客户线索",
        icon: "bi-person-vcard",
        children: [
          { label: "AI客户线索", path: "/crm/ai-phone/customer-leads" },
        ],
      },
      {
        label: "客户跟进",
        icon: "bi-people",
        children: [
          { label: "客户列表", path: "/crm/customers" },
          { label: "跟进记录", path: "/crm/follow-records" },
          { label: "跟进提醒", path: "/crm/follow-reminders" },
        ],
      },
      {
        label: "成交管理",
        icon: "bi-currency-yen",
        children: [
          { label: "成交列表", path: "/crm/deals" },
          { label: "C端合同", path: "/crm/c-contracts" },
          { label: "收款记录", path: "/crm/c-payments" },
        ],
      },
      {
        label: "业务报表",
        icon: "bi-bar-chart-line",
        children: [
          { label: "招生看板", path: "/crm/business-reports" },
          { label: "招生指标", path: "/crm/recruitment-targets" },
        ],
      },
      {
        label: "B端企业",
        icon: "bi-building",
        children: [
          { label: "企业档案", path: "/crm/enterprises" },
          { label: "项目管理", path: "/crm/projects" },
          { label: "商机管理", path: "/crm/opportunities" },
          { label: "招投标", path: "/crm/biddings" },
          { label: "招标库", path: "/crm/bidding-library" },
          { label: "渠道合同", path: "/crm/contracts" },
        ],
      },
      {
        label: "合伙人",
        icon: "bi-share-nodes",
        children: [
          { label: "合伙人列表", disabled: true },
          { label: "积分明细", disabled: true },
        ],
      },
    ],
  },
  {
    title: "审批中心",
    items: [
      {
        label: "审批定义",
        icon: "bi-diagram-3",
        path: "/approval/definitions",
      },
      { label: "我的审批", icon: "bi-list-check", path: "/approval/instances" },
      { label: "我的待办", icon: "bi-hourglass-split", path: "/approval/todo" },
      { label: "我的已办", icon: "bi-check2-square", path: "/approval/done" },
      { label: "抄送我的", icon: "bi-envelope-paper", path: "/approval/cc" },
    ],
  },
  {
    title: "财务管理",
    items: [
      {
        label: "资金管理",
        icon: "bi-wallet2",
        children: [
          {
            label: "资金流水",
            path: "/finance/funds/ledgers",
            permission: "finance:fund-ledger:menu",
          },
          {
            label: "应收账款",
            path: "/finance/funds/receivables",
            permission: "finance:receivable:menu",
          },
          {
            label: "开票申请",
            path: "/finance/invoice-applications",
            permission: "finance:invoice-application:menu",
          },
        ],
      },
      {
        label: "应付账款",
        icon: "bi-kanban",
        children: [
          {
            label: "退费支出",
            path: "/finance/payables/refund-applications",
            permission: "finance:refund-application:menu",
          },
          {
            label: "返费支出",
            path: "/finance/payables/rebate-applications",
            permission: "finance:rebate-application:menu",
          },
          {
            label: "鉴定费支出",
            path: "/finance/payables/appraisal-fee-applications",
            permission: "finance:appraisal-fee-application:menu",
          },
          {
            label: "供应商支出",
            path: "/finance/payables/supplier-expenses",
            permission: "finance:supplier-expense:menu",
          },
        ],
      },
    ],
  },
  {
    title: "发票管理",
    items: [
      {
        label: "发票管理",
        icon: "bi-receipt",
        children: [
          {
            label: "我的发票",
            path: "/invoices/my-invoices",
          },
        ],
      },
    ],
  },
  {
    title: "课程与练考",
    items: [
      {
        label: "课程中心",
        icon: "bi-play-circle",
        children: [
          { label: "课程体系", path: "/education/course-system" },
          { label: "课程列表", path: "/education/courses" },
          { label: "课程分类", path: "/education/course-categories" },
        ],
      },
      {
        label: "练考基础配置",
        icon: "bi-sliders",
        children: [
          { label: "题目列表", path: "/education/question-banks" },
          {
            label: "科目管理",
            path: "/education/question-bank-subjects",
            permission: "education:question-bank-subject:menu",
          },
          {
            label: "章节管理",
            path: "/education/question-bank-chapters",
            permission: "education:question-bank-chapter:menu",
          },
          { label: "批量导入", disabled: true },
          { label: "随机组卷规则", path: "/education/exam-paper-rules" },
        ],
      },
      {
        label: "题库中心",
        icon: "bi-collection-fill",
        children: [
          {
            label: "题库列表",
            path: "/education/new-question-bank/banks",
            permission: "new-question-bank:bank:menu",
          },
          {
            label: "科目与章节",
            path: "/education/new-question-bank/subjects",
            permission: "new-question-bank:subject:menu",
          },
          {
            label: "题目管理",
            path: "/education/new-question-bank/questions",
            permission: "new-question-bank:question:menu",
          },
          {
            label: "题库规则",
            path: "/education/new-question-bank/rules",
            permission: "new-question-bank:rule:menu",
          },
        ],
      },
      {
        label: "真题库与考试",
        lucideIcon: FileText,
        children: [
          {
            label: "真题库",
            path: "/education/exam-papers",
            permission: "education:exam-paper:menu",
          },
          {
            label: "真题考试",
            path: "/education/true-exams",
            permission: "education:true-exam-task:menu",
          },
        ],
      },
      {
        label: "模拟考试",
        lucideIcon: ClipboardCheck,
        children: [
          {
            label: "模考任务",
            path: "/education/mock-exams/tasks",
            permission: "education:mock-exam-task:menu",
          },
          {
            label: "场景管理",
            path: "/education/mock-exams/scenes",
            permission: "education:mock-exam-scene:menu",
          },
          {
            label: "成绩管理",
            path: "/education/mock-exams/scores",
            permission: "education:mock-exam-score:menu",
          },
          {
            label: "AI评分复核",
            path: "/education/mock-exams/review",
            permission: "education:mock-exam-review:menu",
            badge: "34",
          },
          {
            label: "老师PAD模考",
            path: "/education/mock-exams/teacher-pad",
            permission: "education:mock-exam-pad:menu",
          },
          {
            label: "AI评分规则",
            path: "/education/mock-exams/ai-grading-rules",
            permission: "education:mock-exam:ai-grading-rule:menu",
          },
        ],
      },
      {
        label: "全体学生错题汇总",
        icon: "bi-journal-text",
        path: "/education/mock-exams/wrong-questions",
        permission: "education:mock-exam-wrong-question:menu",
      },
      {
        label: "教学管理",
        icon: "bi-easel2",
        children: [
          { label: "排课管理", path: "/education/schedules" },
          {
            label: "教学计划",
            path: "/education/teaching-plans",
            permission: "education:teaching-plan:menu",
          },
          {
            label: "签到记录",
            path: "/education/checkins",
            permission: "education:checkin:menu",
          },
          {
            label: "预约记录",
            path: "/education/bookings",
            permission: "education:booking-record:menu",
          },
          { label: "自动排课管理", path: "/education/auto-schedules" },
          { label: "讲师列表", path: "/education/teachers" },
        ],
      },
    ],
  },
  {
    title: "教务管理",
    items: [
      {
        label: "学员管理",
        icon: "bi-person-badge",
        children: [
          { label: "学员列表", path: "/education/students" },
          { label: "学员订单", path: "/education/student-orders" },
          { label: "学习记录", path: "/education/student-learning-records" },
          {
            label: "学员待办",
            path: "/education/student-todos",
            permission: "education:student-todo:menu",
          },
          {
            label: "资料审核",
            path: "/education/student-material-reviews",
            permission: "education:student-material-review:menu",
          },
        ],
      },
      {
        label: "教学服务",
        icon: "bi-easel2",
        children: [
          {
            label: "教学计划",
            path: "/education/teaching-service/teaching-plans",
            permission: "education:teaching-service-plan:menu",
          },
          {
            label: "签到记录",
            path: "/education/teaching-service/checkins",
            permission: "education:teaching-service-checkin:menu",
          },
        ],
      },
      {
        label: "班级管理",
        icon: "bi-people",
        children: [
          { label: "班级列表", path: "/education/classes" },
          { label: "分班规则", path: "/education/class-rules" },
          { label: "分班管理", path: "/education/class-assignments" },
        ],
      },
      {
        label: "考试管理",
        icon: "bi-clipboard-check",
        children: [
          { label: "报名管理", disabled: true },
          { label: "成绩管理", path: "/education/exam-scores" },
          { label: "实操考试", disabled: true },
        ],
      },
      {
        label: "产品管理",
        icon: "bi-box-seam",
        children: [
          { label: "证书管理", path: "/education/certificates" },
          {
            label: "基础配置",
            path: "/education/certificate-basic-config",
          },
          { label: "SKU服务项", path: "/education/product-skus" },
          { label: "产品套餐", path: "/education/course-products" },
        ],
      },
      {
        label: "工种生命周期",
        icon: "bi-arrow-repeat",
        path: "/education/lifecycle",
      },
    ],
  },
  {
    title: "AI 助理",
    items: [
      {
        label: "意图与知识配置",
        lucideIcon: SlidersHorizontal,
        path: "/ai-assistant/config",
        permission: "ai-assistant:config:menu",
      },
      {
        label: "待确认动作",
        icon: "bi-check2-square",
        path: "/ai/action-pending",
        badge: "14",
        permission: "ai:action-pending:menu",
      },
      {
        label: "AI请求队列",
        icon: "bi-robot",
        path: "/ai-assistant/request-queue",
        permission: "ai-assistant:request-queue:menu",
        badge: "18",
      },
    ],
  },
  {
    title: "运营管理",
    items: [
      {
        label: "活动管理",
        icon: "bi-megaphone",
        path: "/operations/activities",
      },
      {
        label: "优惠券",
        icon: "bi-ticket-perforated",
        path: "/operation/coupons",
        permission: "operation:coupon:menu",
      },
      {
        label: "消息通知",
        icon: "bi-bell",
        path: "/operation/notifications",
        permission: "operation:notification:menu",
      },
    ],
  },
  {
    title: "AI手机管理",
    items: [
      {
        label: "AI手机管理",
        icon: "bi-phone",
        children: [
          { label: "AI手机员工", path: "/ai-phone/employees", badge: "0" },
          { label: "手机管控", path: "/ai-phone/devices" },
          { label: "AI客户参数配置", path: "/ai-phone/customer-fields" },
        ],
      },
      {
        label: "AI消息管理",
        icon: "bi-chat-dots",
        children: [
          { label: "手机通话记录", path: "/ai-phone/messages/calls" },
          { label: "手机短信记录", path: "/ai-phone/messages/sms" },
          { label: "微信语音记录", path: "/ai-phone/messages/wechat-calls" },
          { label: "面谈拜访记录", path: "/ai-phone/messages/visits" },
        ],
      },
    ],
  },
  {
    title: "系统管理",
    items: [
      { label: "数据报表", icon: "bi-bar-chart", disabled: true },
      { label: "组织管理", icon: "bi-diagram-3", path: "/auth/departments" },
      { label: "岗位管理", icon: "bi-briefcase", path: "/auth/posts" },
      { label: "用户管理", icon: "bi-people-fill", path: "/auth/users" },
      { label: "权限管理", icon: "bi-shield-lock", path: "/auth/permissions" },
      { label: "定时任务管理", icon: "bi-clock", path: "/system/scheduled-jobs" },
      { label: "渠道管理", icon: "bi-diagram-3", path: "/system/order-channels" },
      { label: "供应商管理", icon: "bi-building-gear", path: "/system/suppliers" },
      {
        label: "系统设置",
        icon: "bi-gear",
        path: "/settings",
      },
      { label: "操作日志", icon: "bi-clock-history", path: "/system/operation-logs" },
    ],
  },
];
