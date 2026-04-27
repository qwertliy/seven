import { apiClient } from "./client";
import type { FileAsset } from "./storage";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type OptionItem = {
  id: number;
  name: string;
};

export type StageOption = {
  code: string;
  label: string;
};

export type CrmMetaOptions = {
  users: OptionItem[];
  opportunityStages: StageOption[];
  projectStages: StageOption[];
};

export type EnterpriseItem = {
  id: number;
  enterpriseName: string;
  unifiedSocialCreditCode?: string;
  industry?: string;
  companySize?: string;
  province?: string;
  city?: string;
  address?: string;
  customerLevel?: string;
  contactName?: string;
  contactPhone?: string;
  ownerId?: number;
  ownerName?: string;
  primaryContactId?: number;
  status: string;
  remark?: string;
  updatedAt?: string;
  opportunityCount?: number;
  projectCount?: number;
  metrics?: {
    activeContractCount: number;
    totalContractValue: number;
    activeProjectCount: number;
    totalTraineeCount: number;
  };
};

export type EnterpriseContactItem = {
  id: number;
  enterpriseId: number;
  name: string;
  position?: string;
  department?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  communicationPreference?: string;
  isPrimary: boolean;
  contactFrequency: number;
  remark?: string;
  updatedAt?: string;
};

export type OpportunityItem = {
  id: number;
  opportunityName: string;
  enterpriseId: number;
  enterpriseName?: string;
  ownerId: number;
  ownerName?: string;
  source?: string;
  opportunityType?: string;
  certificateType?: string;
  estimatedAmount?: number;
  quoteAmount?: number;
  estimatedPeople?: number;
  probability?: number;
  stage: string;
  stageLabel?: string;
  stageStatus: string;
  currentStageEnteredAt?: string;
  expectedCloseDate?: string;
  needBidding: boolean;
  biddingStatus?: string;
  status: string;
  winAt?: string;
  lostAt?: string;
  lostReason?: string;
  competitorName?: string;
  reactivatable: boolean;
  lastFollowTime?: string;
  nextFollowTime?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ProjectItem = {
  id: number;
  projectName: string;
  projectCode?: string;
  enterpriseId: number;
  enterpriseName?: string;
  ownerId: number;
  ownerName?: string;
  projectType: string;
  projectStage: string;
  projectStageLabel?: string;
  stageStatus: string;
  currentStageEnteredAt?: string;
  status: string;
  estimatedAmount?: number;
  actualAmount?: number;
  serviceTypes: string[];
  estimatedPeople?: number;
  actualPeople?: number;
  estimatedPeriod?: string;
  startDate?: string;
  plannedEndDate?: string;
  actualEndDate?: string;
  progressPercentage: number;
  budget?: number;
  actualCost?: number;
  profit?: number;
  profitRate?: number;
  teamMembers: number[];
  milestones: Array<Record<string, unknown>>;
  deliverables: Array<Record<string, unknown>>;
  closureSummary?: string;
  description?: string;
  lastFollowTime?: string;
  nextFollowTime?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type FollowRecordItem = {
  id: number;
  bizType: string;
  bizId: number;
  stageCode?: string;
  recordType: string;
  followWay?: string;
  content: string;
  nextAction?: string;
  nextFollowTime?: string;
  attachments: FileAsset[];
  fromStage?: string;
  toStage?: string;
  createdBy: number;
  creatorName?: string;
  creatorAvatar?: string;
  createdAt?: string;
};

export type OpportunityContactItem = {
  id: number;
  opportunityId: number;
  contactId: number;
  contactName: string;
  position?: string;
  department?: string;
  phone?: string;
  email?: string;
  roleType?: string;
  influenceLevel?: string;
  attitude?: string;
  relationshipLevel?: string;
  isKeyPerson: boolean;
  isInsideSource: boolean;
  intelligenceNote?: string;
  updatedAt?: string;
};

export type OpportunityBiddingItem = {
  id: number;
  opportunityId: number;
  biddingName: string;
  tenderNo?: string;
  tenderCompany?: string;
  biddingType?: string;
  budgetAmount?: number;
  bidDeadline?: string;
  bidAmount?: number;
  status: string;
  statusLabel?: string;
  result?: string;
  tenderRequirements?: string;
  biddingDocuments: FileAsset[];
  competitors: Array<Record<string, unknown>>;
  lostReview?: Record<string, unknown>;
  isPeriodic: boolean;
  nextExpectedBiddingDate?: string;
  syncedLibraryId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type BiddingListItem = OpportunityBiddingItem & {
  enterpriseId?: number;
  opportunityName?: string;
  enterpriseName?: string;
  ownerId?: number;
  ownerName?: string;
  projectId?: number;
  projectName?: string;
  projectCode?: string;
  contractId?: number;
  contractNo?: string;
};

export type BiddingLibraryItem = {
  id: number;
  enterpriseId: number;
  enterpriseName?: string;
  projectType: string;
  biddingCycle?: string;
  biddingCycleLabel?: string;
  historicalBiddingMonths: number[];
  historicalBiddingMonthsLabel?: string;
  lastBiddingDate?: string;
  lastWinner?: string;
  estimatedAmountRange?: string;
  reminderDaysAdvance: number;
  reminderRecipients: number[];
  reminderRecipientNames: string[];
  relatedBids: number[];
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ContractItem = {
  id: number;
  contractNo: string;
  contractName?: string;
  contractType?: string;
  enterpriseId?: number;
  enterpriseName?: string;
  projectId?: number;
  projectName?: string;
  amount?: number;
  paidAmount?: number;
  currency?: string;
  signMethod?: string;
  status: string;
  statusLabel?: string;
  signDate?: string;
  startDate?: string;
  endDate?: string;
  autoRenew: boolean;
  ownerId?: number;
  ownerName?: string;
  attachments: FileAsset[];
  approvalSummary?: {
    hasApproval: boolean;
    instance?: {
      id: number;
      instanceNo: string;
      status: string;
      currentNodeName?: string;
    } | null;
    canSubmit?: boolean;
    canEdit?: boolean;
    historyCount?: number;
    latestTask?: {
      id: number;
      status: string;
      assigneeName?: string;
      nodeName?: string;
    } | null;
  };
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type FollowSummaryItem = {
  stageCode: string;
  label: string;
  count: number;
};

export type EnterpriseListResponse = {
  items: EnterpriseItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    activeCount: number;
    highValueCount: number;
    totalContractValue: number;
  };
};

export type OpportunityListResponse = {
  items: OpportunityItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    pipelineAmount: number;
    openCount: number;
    wonRate: number;
  };
  stageSummary: FollowSummaryItem[];
};

export type ProjectListResponse = {
  items: ProjectItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    deliveryCount: number;
    closureCount: number;
    estimatedAmount: number;
  };
  stageSummary: FollowSummaryItem[];
};

export type BiddingListResponse = {
  items: BiddingListItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    inProgressCount: number;
    wonCount: number;
    wonRate: number;
    lostCount: number;
  };
};

export type BiddingLibraryListResponse = {
  items: BiddingLibraryItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    yearlyCount: number;
    biYearlyCount: number;
    focusThisMonthCount: number;
  };
  reminders: BiddingLibraryItem[];
};

export type ContractListResponse = {
  items: ContractItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    signedCount: number;
    pendingCount: number;
    expiringCount: number;
  };
};

export type EnterpriseDetailResponse = {
  enterprise: EnterpriseItem;
  contacts: EnterpriseContactItem[];
  opportunities: OpportunityItem[];
  projects: ProjectItem[];
  recentFollowRecords: FollowRecordItem[];
  summary: {
    opportunityCount: number;
    projectCount: number;
    wonOpportunityCount: number;
    activeProjectCount: number;
    activeContractCount: number;
    totalContractValue: number;
    totalTraineeCount: number;
  };
};

export type OpportunityDetailResponse = {
  opportunity: OpportunityItem;
  enterprise: EnterpriseItem;
  contacts: OpportunityContactItem[];
  biddings: OpportunityBiddingItem[];
  relatedProjects: ProjectItem[];
  followRecords: FollowRecordItem[];
  followSummary: FollowSummaryItem[];
};

export type ProjectDetailResponse = {
  project: ProjectItem;
  enterprise: EnterpriseItem;
  relatedOpportunities: OpportunityItem[];
  followRecords: FollowRecordItem[];
  followSummary: FollowSummaryItem[];
};

export type EnterpriseFormPayload = {
  enterpriseName: string;
  unifiedSocialCreditCode?: string;
  industry?: string;
  companySize?: string;
  province?: string;
  city?: string;
  address?: string;
  customerLevel?: string;
  contactName?: string;
  contactPhone?: string;
  ownerId?: number;
  status: string;
  remark?: string;
};

export type EnterpriseContactFormPayload = {
  enterpriseId: number;
  name: string;
  position?: string;
  department?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  communicationPreference?: string;
  isPrimary: boolean;
  contactFrequency: number;
  remark?: string;
};

export type OpportunityFormPayload = {
  opportunityName: string;
  enterpriseId: number;
  ownerId: number;
  source?: string;
  opportunityType?: string;
  certificateType?: string;
  estimatedAmount?: number;
  quoteAmount?: number;
  estimatedPeople?: number;
  probability?: number;
  expectedCloseDate?: string;
  needBidding: boolean;
  biddingStatus?: string;
  remark?: string;
};

export type StageChangePayload = {
  toStage: string;
  changeReason?: string;
  lostReason?: string;
  competitorName?: string;
  reactivatable?: boolean;
};

export type FollowRecordPayload = {
  followWay?: string;
  content: string;
  nextAction?: string;
  nextFollowTime?: string;
  attachments?: FileAsset[];
};

export type OpportunityContactFormPayload = {
  contactId: number;
  roleType?: string;
  influenceLevel?: string;
  attitude?: string;
  relationshipLevel?: string;
  isKeyPerson: boolean;
  isInsideSource: boolean;
  intelligenceNote?: string;
};

export type OpportunityBiddingFormPayload = {
  biddingName: string;
  tenderNo?: string;
  tenderCompany?: string;
  biddingType?: string;
  budgetAmount?: number;
  bidDeadline?: string;
  bidAmount?: number;
  status: string;
  result?: string;
  tenderRequirements?: string;
  biddingDocuments: FileAsset[];
  competitors: Array<Record<string, unknown>>;
  lostReview?: Record<string, unknown>;
  isPeriodic: boolean;
  nextExpectedBiddingDate?: string;
  remark?: string;
};

export type ContractFormPayload = {
  contractNo: string;
  contractName: string;
  contractType: string;
  enterpriseId?: number;
  projectId?: number;
  amount?: number;
  paidAmount?: number;
  currency: string;
  signMethod?: string;
  status: string;
  signDate?: string;
  startDate?: string;
  endDate?: string;
  autoRenew: boolean;
  ownerId?: number;
  attachments?: FileAsset[];
  remark?: string;
};

export type BiddingLibraryFormPayload = {
  enterpriseId: number;
  projectType: string;
  biddingCycle?: string;
  historicalBiddingMonths: number[];
  lastBiddingDate?: string;
  lastWinner?: string;
  estimatedAmountRange?: string;
  reminderDaysAdvance: number;
  reminderRecipients: number[];
  relatedBids: number[];
  remark?: string;
};

export type BiddingLibraryFromBiddingPayload = {
  biddingCycle?: string;
  historicalBiddingMonths: number[];
  lastWinner?: string;
  estimatedAmountRange?: string;
  reminderDaysAdvance: number;
  reminderRecipients: number[];
  remark?: string;
};

export type BiddingDetailResponse = {
  bidding: BiddingListItem;
  opportunity: OpportunityItem;
  enterprise: EnterpriseItem;
  relatedProjects: ProjectItem[];
  relatedContracts: ContractItem[];
  libraryItem?: BiddingLibraryItem | null;
};

export type ProjectFormPayload = {
  projectName: string;
  projectCode?: string;
  enterpriseId: number;
  ownerId: number;
  projectType: string;
  estimatedAmount?: number;
  actualAmount?: number;
  serviceTypes: string[];
  estimatedPeople?: number;
  actualPeople?: number;
  estimatedPeriod?: string;
  startDate?: string;
  plannedEndDate?: string;
  actualEndDate?: string;
  progressPercentage: number;
  budget?: number;
  actualCost?: number;
  profit?: number;
  profitRate?: number;
  teamMembers: number[];
  milestones?: Array<Record<string, unknown>>;
  deliverables?: Array<Record<string, unknown>>;
  closureSummary?: string;
  description?: string;
  opportunityIds: number[];
  remark?: string;
};

export async function fetchCrmMetaOptions() {
  const response =
    await apiClient.get<ApiResponse<CrmMetaOptions>>("/api/admin/crm/meta-options");
  return response.data.data;
}

export async function fetchEnterpriseOptions() {
  const response = await apiClient.get<ApiResponse<OptionItem[]>>(
    "/api/admin/crm/enterprises/options",
  );
  return response.data.data;
}

export async function fetchContactOptions(enterpriseId: number) {
  const response = await apiClient.get<ApiResponse<EnterpriseContactItem[]>>(
    "/api/admin/crm/contacts/options",
    { params: { enterpriseId } },
  );
  return response.data.data;
}

export async function fetchEnterprises(params?: {
  keyword?: string;
  status?: string;
  ownerId?: number;
  city?: string;
  industry?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<EnterpriseListResponse>>(
    "/api/admin/crm/enterprises",
    { params },
  );
  return response.data.data;
}

export async function createEnterprise(payload: EnterpriseFormPayload) {
  const response = await apiClient.post<ApiResponse<EnterpriseItem>>(
    "/api/admin/crm/enterprises",
    payload,
  );
  return response.data.data;
}

export async function updateEnterprise(id: number, payload: EnterpriseFormPayload) {
  const response = await apiClient.put<ApiResponse<EnterpriseItem>>(
    `/api/admin/crm/enterprises/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchEnterpriseDetail(id: number) {
  const response = await apiClient.get<ApiResponse<EnterpriseDetailResponse>>(
    `/api/admin/crm/enterprises/${id}`,
  );
  return response.data.data;
}

export async function createEnterpriseContact(payload: EnterpriseContactFormPayload) {
  const response = await apiClient.post<ApiResponse<EnterpriseContactItem>>(
    "/api/admin/crm/contacts",
    payload,
  );
  return response.data.data;
}

export async function updateEnterpriseContact(
  id: number,
  payload: Omit<EnterpriseContactFormPayload, "enterpriseId">,
) {
  const response = await apiClient.put<ApiResponse<EnterpriseContactItem>>(
    `/api/admin/crm/contacts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchOpportunities(params?: {
  keyword?: string;
  stage?: string;
  opportunityType?: string;
  ownerId?: number;
  enterpriseId?: number;
  needBidding?: boolean;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<OpportunityListResponse>>(
    "/api/admin/crm/opportunities",
    { params },
  );
  return response.data.data;
}

export async function createOpportunity(payload: OpportunityFormPayload) {
  const response = await apiClient.post<ApiResponse<OpportunityItem>>(
    "/api/admin/crm/opportunities",
    payload,
  );
  return response.data.data;
}

export async function updateOpportunity(id: number, payload: OpportunityFormPayload) {
  const response = await apiClient.put<ApiResponse<OpportunityItem>>(
    `/api/admin/crm/opportunities/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchOpportunityDetail(id: number) {
  const response = await apiClient.get<ApiResponse<OpportunityDetailResponse>>(
    `/api/admin/crm/opportunities/${id}`,
  );
  return response.data.data;
}

export async function changeOpportunityStage(id: number, payload: StageChangePayload) {
  const response = await apiClient.post<ApiResponse<OpportunityItem>>(
    `/api/admin/crm/opportunities/${id}/change-stage`,
    payload,
  );
  return response.data.data;
}

export async function createOpportunityFollowRecord(
  id: number,
  payload: FollowRecordPayload,
) {
  const response = await apiClient.post<ApiResponse<FollowRecordItem>>(
    `/api/admin/crm/opportunities/${id}/follow-records`,
    payload,
  );
  return response.data.data;
}

export async function createOpportunityContact(
  id: number,
  payload: OpportunityContactFormPayload,
) {
  const response = await apiClient.post<ApiResponse<OpportunityContactItem>>(
    `/api/admin/crm/opportunities/${id}/contacts`,
    payload,
  );
  return response.data.data;
}

export async function updateOpportunityContact(
  id: number,
  payload: OpportunityContactFormPayload,
) {
  const response = await apiClient.put<ApiResponse<OpportunityContactItem>>(
    `/api/admin/crm/opportunity-contacts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function createOpportunityBidding(
  id: number,
  payload: OpportunityBiddingFormPayload,
) {
  const response = await apiClient.post<ApiResponse<OpportunityBiddingItem>>(
    `/api/admin/crm/opportunities/${id}/biddings`,
    payload,
  );
  return response.data.data;
}

export async function updateOpportunityBidding(
  id: number,
  payload: OpportunityBiddingFormPayload,
) {
  const response = await apiClient.put<ApiResponse<OpportunityBiddingItem>>(
    `/api/admin/crm/biddings/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchBiddingDetail(id: number) {
  const response = await apiClient.get<ApiResponse<BiddingDetailResponse>>(
    `/api/admin/crm/biddings/${id}`,
  );
  return response.data.data;
}

export async function fetchBiddings(params?: {
  keyword?: string;
  status?: string;
  biddingType?: string;
  bidDeadline?: string;
  ownerId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<BiddingListResponse>>(
    "/api/admin/crm/biddings",
    { params },
  );
  return response.data.data;
}

export async function fetchBiddingLibrary(params?: {
  keyword?: string;
  biddingCycle?: string;
  projectType?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<BiddingLibraryListResponse>>(
    "/api/admin/crm/bidding-library",
    { params },
  );
  return response.data.data;
}

export async function createBiddingLibrary(payload: BiddingLibraryFormPayload) {
  const response = await apiClient.post<ApiResponse<BiddingLibraryItem>>(
    "/api/admin/crm/bidding-library",
    payload,
  );
  return response.data.data;
}

export async function syncBiddingToLibrary(
  id: number,
  payload: BiddingLibraryFromBiddingPayload,
) {
  const response = await apiClient.post<ApiResponse<BiddingLibraryItem>>(
    `/api/admin/crm/biddings/${id}/sync-library`,
    payload,
  );
  return response.data.data;
}

export async function updateBiddingLibrary(id: number, payload: BiddingLibraryFormPayload) {
  const response = await apiClient.put<ApiResponse<BiddingLibraryItem>>(
    `/api/admin/crm/bidding-library/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchContracts(params?: {
  keyword?: string;
  status?: string;
  contractType?: string;
  signDate?: string;
  ownerId?: number;
  enterpriseId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ContractListResponse>>(
    "/api/admin/crm/contracts",
    { params },
  );
  return response.data.data;
}

export async function createContract(payload: ContractFormPayload) {
  const response = await apiClient.post<ApiResponse<ContractItem>>(
    "/api/admin/crm/contracts",
    payload,
  );
  return response.data.data;
}

export async function updateContract(id: number, payload: ContractFormPayload) {
  const response = await apiClient.put<ApiResponse<ContractItem>>(
    `/api/admin/crm/contracts/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchProjects(params?: {
  keyword?: string;
  projectStage?: string;
  projectType?: string;
  createdDate?: string;
  ownerId?: number;
  enterpriseId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ProjectListResponse>>(
    "/api/admin/crm/projects",
    { params },
  );
  return response.data.data;
}

export async function createProject(payload: ProjectFormPayload) {
  const response = await apiClient.post<ApiResponse<ProjectItem>>(
    "/api/admin/crm/projects",
    payload,
  );
  return response.data.data;
}

export async function updateProject(id: number, payload: ProjectFormPayload) {
  const response = await apiClient.put<ApiResponse<ProjectItem>>(
    `/api/admin/crm/projects/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchProjectDetail(id: number) {
  const response = await apiClient.get<ApiResponse<ProjectDetailResponse>>(
    `/api/admin/crm/projects/${id}`,
  );
  return response.data.data;
}

export async function changeProjectStage(id: number, payload: StageChangePayload) {
  const response = await apiClient.post<ApiResponse<ProjectItem>>(
    `/api/admin/crm/projects/${id}/change-stage`,
    payload,
  );
  return response.data.data;
}

export async function createProjectFollowRecord(id: number, payload: FollowRecordPayload) {
  const response = await apiClient.post<ApiResponse<FollowRecordItem>>(
    `/api/admin/crm/projects/${id}/follow-records`,
    payload,
  );
  return response.data.data;
}
