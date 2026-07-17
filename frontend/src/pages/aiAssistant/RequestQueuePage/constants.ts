import type { KnowledgeSourceItem, QueueFilters } from "./types";

export const initialFilters: QueueFilters = {
  keyword: "",
  status: "ALL",
};

export const knowledgeSources: KnowledgeSourceItem[] = [
  {
    id: "KS001",
    name: "消防中级报名材料清单 v3",
    category: "资料审核",
    hitCount: 42,
    confidenceFloor: "60%",
    updatedAt: "2026-07-16T09:20:00+08:00",
    status: "ENABLED",
  },
  {
    id: "KS002",
    name: "退费与费用规则 2026-07",
    category: "费用规则",
    hitCount: 36,
    confidenceFloor: "80%",
    updatedAt: "2026-07-15T18:10:00+08:00",
    status: "REVIEW",
  },
  {
    id: "KS003",
    name: "线下实操课预约容量规则",
    category: "教务约课",
    hitCount: 31,
    confidenceFloor: "65%",
    updatedAt: "2026-07-15T10:30:00+08:00",
    status: "ENABLED",
  },
  {
    id: "KS004",
    name: "老师答疑标准回复与风险表达",
    category: "老师答疑",
    hitCount: 27,
    confidenceFloor: "70%",
    updatedAt: "2026-07-14T16:05:00+08:00",
    status: "ENABLED",
  },
];
