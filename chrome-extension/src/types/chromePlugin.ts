export type ApiEnvelope<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type PluginUser = {
  id: number;
  username: string;
  name: string;
  mobile?: string;
};

export type LoginResponse = {
  token: {
    accessToken: string;
    refreshToken: string;
    tokenType: string;
    expiresIn: number;
    refreshExpiresIn: number;
  };
  user: PluginUser;
  hasPluginPermission: boolean;
  permissions: string[];
};

export type PluginMeResponse = {
  user: PluginUser;
  hasPluginPermission: boolean;
  permissions: string[];
};

export type PendingStudent = {
  studentId: number;
  orderId: number;
  studentName: string;
  mobileMasked?: string;
  idCardNoMasked?: string;
  courseName?: string;
  certificateName?: string;
  signupStatus: string;
  examStatus?: string;
  examStatusName?: string;
  examRoundNo?: number;
  examPaymentNo?: number;
  examAttemptNo?: number;
  examBatchText?: string;
  lastUpdatedAt?: string;
  missingFields: string[];
};

export type FireOperatorPreRegistrationPayload = {
  preRegistrationNo: string;
  remark?: string;
};

export type FireOperatorExamArrangementPayload = {
  preselectedExamTime?: string | null;
  admissionExamTime?: string | null;
  examSite?: string | null;
  examAddress?: string | null;
  paymentMethod?: string | null;
  admissionTicketNo?: string | null;
  remark?: string | null;
};

export type ExamScoreSubject = {
  id?: number;
  ruleSubjectId?: number;
  subjectType?: string;
  subjectName?: string;
  passScore?: number | null;
  score?: number | null;
  passStatus: string;
  passStatusName?: string;
  examTime?: string | null;
  examTimePeriod?: string | null;
  syncedAt?: string;
  remark?: string | null;
};

export type ExamScoreRecord = {
  arrangementId?: number;
  roundNo: number;
  paymentNo: number;
  attemptNo: number;
  makeupType: string;
  makeupTypeName?: string;
  isMakeup?: boolean;
  isFreeRetake?: boolean;
  preRegistrationNo?: string | null;
  isShortlisted?: boolean;
  shortlistedAt?: string | null;
  preselectedExamTime?: string | null;
  admissionExamTime?: string | null;
  examSite?: string | null;
  examAddress?: string | null;
  admissionTicketNo?: string | null;
  nextAction?: string;
  nextActionName?: string;
  subjects: ExamScoreSubject[];
};

export type ExamScoreDetail = {
  id: number;
  student: { id: number; name: string; phone?: string; idCardNo?: string };
  order: { id: number; orderNo: string; productName: string };
  certificate: { id?: number; certificateName?: string; workTypeId?: number; workTypeName?: string };
  roundNo?: number;
  paymentNo?: number;
  examStatus: string;
  examStatusName: string;
  nextAction?: string;
  nextActionName?: string;
  batches: Array<{
    roundNo: number;
    paymentNo: number;
    preRegistrationNo?: string | null;
    records: ExamScoreRecord[];
  }>;
  records: ExamScoreRecord[];
  lastSyncedAt?: string;
};

export type ExamRuleSubject = {
  id: number;
  subjectCode: string;
  subjectName: string;
  passScore?: number | null;
};

export type ExamRule = {
  id: number;
  workTypeId: number;
  ruleName?: string;
  subjectMode: "SINGLE" | "MULTI";
  subjects: ExamRuleSubject[];
  status: "ACTIVE" | "DISABLED";
};

export type ExamRuleResponse = {
  items: ExamRule[];
  page: number;
  pageSize: number;
  total: number;
};

export type ExamScoreSavePayload = {
  batches: Array<{
    roundNo: number;
    paymentNo?: number;
    attemptNo: number;
    makeupType: string;
    subjects: Array<{
      id?: number;
      ruleSubjectId?: number;
      subjectType?: string;
      subjectName?: string;
      score?: number | null;
      passStatus: string;
      examTime?: string | null;
      examTimePeriod?: string | null;
      remark?: string | null;
    }>;
  }>;
};

export type PendingStudentResponse = {
  items: PendingStudent[];
  page: number;
  pageSize: number;
  total: number;
};

export type RegionValue = {
  province?: string;
  city?: string;
  district?: string;
  codes?: string[];
} | null;

export type SignupFileAsset = {
  name?: string;
  key?: string;
  url?: string;
  visibility?: string;
};

export type FireSignupProfile = {
  studentId: number;
  orderId: number;
  name: string;
  gender?: string;
  genderText?: string;
  idCardNoMasked?: string;
  mobileMasked?: string;
  birthDate?: string;
  age?: number;
  nation?: string;
  personType?: string;
  personTypeText?: string;
  idCardRegion?: RegionValue;
  politicalStatus?: string;
  politicalStatusText?: string;
  idCardAddress?: string;
  idCardFrontFile?: {
    name?: string;
    key?: string;
    url?: string;
    visibility?: string;
  } | null;
  idCardBackFile?: {
    name?: string;
    key?: string;
    url?: string;
    visibility?: string;
  } | null;
  candidateIdentity?: string;
  candidateIdentityText?: string;
  workUnit?: string;
  workStartDate?: string;
  occupation?: string;
  occupationText?: string;
  schoolName?: string;
  educationLevel?: string;
  educationLevelText?: string;
  majorName?: string;
  majorNameText?: string;
  schoolType?: string;
  schoolTypeText?: string;
  graduationDate?: string;
  contactRegion?: RegionValue;
  contactAddress?: string;
  qualification?: string;
  qualificationText?: string;
  educationCertificateFiles?: SignupFileAsset[];
  candidateCommitmentFiles?: SignupFileAsset[];
  otherAttachmentFiles?: SignupFileAsset[];
  photo?: {
    name?: string;
    key?: string;
    url?: string;
    visibility?: string;
  } | null;
  missingFields?: string[];
};

export type FireLoginCredential = {
  studentId: number;
  orderId: number;
  studentName?: string;
  mobile?: string;
  mobileMasked?: string;
  idCardNo?: string;
  loginAccount: string;
  loginPassword: string;
  expiresIn: number;
};

export type FireRegisterCredential = {
  studentId: number;
  orderId: number;
  studentName: string;
  mobile: string;
  mobileMasked?: string;
  idCardNo: string;
  idCardNoMasked?: string;
  loginPassword: string;
  expiresIn: number;
};

export type FillFieldResult = {
  field: string;
  label: string;
  status: "SUCCESS" | "SKIPPED" | "FAILED";
  reason?: string;
};

export type FillPageResponse = {
  ok: boolean;
  message: string;
  results: FillFieldResult[];
};

export type FillLogPayload = {
  targetUrl: string;
  successFields: string[];
  skippedFields: string[];
  failedFields: Array<{ field: string; label: string; reason: string }>;
  clientVersion: string;
};
