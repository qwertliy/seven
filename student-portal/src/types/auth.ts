export type StudentUser = {
  id: number;
  studentNo: string;
  studentName: string;
  avatar?: string | null;
  phone: string;
  idCardNo?: string;
  gender?: string;
  age?: number;
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  email?: string | null;
  idCardOcrStatus?: string;
  idCardOcrAt?: string;
  materialStatus?: string;
};

export type StudentToken = {
  accessToken: string;
  refreshToken: string;
  tokenType: "Bearer";
  expiresIn: number;
  refreshExpiresIn: number;
};
