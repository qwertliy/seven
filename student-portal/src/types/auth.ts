export type StudentUser = {
  id: number;
  studentNo: string;
  studentName: string;
  phone: string;
  materialStatus?: string;
};

export type StudentToken = {
  accessToken: string;
  refreshToken: string;
  tokenType: "Bearer";
  expiresIn: number;
  refreshExpiresIn: number;
};
