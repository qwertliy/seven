import type { AiRequestItem, AiRequestStatus } from "./data";

export type ChatMessage = {
  id: number;
  role: "ai" | "user";
  content: string;
  thinking?: boolean;
};

export type QueueFilters = {
  keyword: string;
  type?: string;
  source?: string;
  confidence?: "HIGH" | "LOW";
  owner?: string;
  status?: AiRequestStatus | "ALL";
};

export type DetailState = {
  title: string;
  subtitle?: string;
  rows: AiRequestItem[];
};

export type KnowledgeSourceItem = {
  id: string;
  name: string;
  category: string;
  hitCount: number;
  confidenceFloor: string;
  updatedAt: string;
  status: "ENABLED" | "REVIEW";
};

export type ProcessMode = "execute" | "manual" | "reject";
