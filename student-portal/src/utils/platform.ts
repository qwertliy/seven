import Taro from "@tarojs/taro";

export const ROUTES = {
  login: "/pages/Login/index",
  home: "/pages/Home/index",
  courseLearn: "/pages/CourseLearn/index",
  quizHome: "/pages/QuizHome/index",
  studentService: "/pages/StudentService/index",
  myBooking: "/pages/Booking/index",
  myInvoice: "/pages/Invoice/index",
  mine: "/pages/Mine/index",
  profile: "/pages/Profile/index",
  profileEdit: "/pages/ProfileEdit/index",
  materialProfile: "/pages/MaterialCollection/index",
  materialProfileLegacy: "/pages/MaterialProfile/index",
  materialSuccess: "/pages/MaterialSuccess/index",
};

export const MATERIAL_SUCCESS_STATE_KEY = "student-portal-material-success";
export const STUDENT_PORTAL_SELECTED_ORDER_ID_KEY = "student-portal-selected-order-id";
export const STUDENT_PORTAL_SELECTED_ARCHIVE_KEY = "student-portal-selected-archive";

/** Read a string value from cross-end storage. */
export function getStorageText(key: string) {
  try {
    const value = Taro.getStorageSync<string>(key);
    return typeof value === "string" ? value : "";
  } catch {
    return "";
  }
}

/** Persist a string value into cross-end storage. */
export function setStorageText(key: string, value: string) {
  Taro.setStorageSync(key, value);
}

/** Remove a value from cross-end storage. */
export function removeStorageItem(key: string) {
  try {
    Taro.removeStorageSync(key);
  } catch {
    // Storage removal should not block logout or navigation recovery.
  }
}

/** Show a short native toast on H5 and mini program. */
export function showToast(message: string) {
  Taro.showToast({
    title: message,
    icon: "none",
    duration: 2200,
  });
}

/** Redirect to login and replace the current page when possible. */
export function redirectToLogin() {
  Taro.redirectTo({ url: ROUTES.login }).catch(() => {
    void Taro.reLaunch({ url: ROUTES.login });
  });
}

/** Redirect to the student home page and replace the current page when possible. */
export function redirectToHome() {
  Taro.redirectTo({ url: ROUTES.home }).catch(() => {
    void Taro.reLaunch({ url: ROUTES.home });
  });
}

/** Navigate back with a route fallback for first-page entry. */
export function navigateBack(fallbackUrl = ROUTES.materialProfile) {
  const pages = Taro.getCurrentPages();
  if (pages.length > 1) {
    Taro.navigateBack();
    return;
  }
  void Taro.redirectTo({ url: fallbackUrl });
}

/** Navigate to a page while replacing the current page. */
export function replaceTo(url: string) {
  return Taro.redirectTo({ url });
}

/** Navigate to a page while preserving the current page stack. */
export function navigateTo(url: string) {
  return Taro.navigateTo({ url });
}

/** Build a page URL with query parameters when needed. */
export function buildUrlWithQuery(url: string, query: Record<string, string | number | undefined | null>) {
  const params = Object.entries(query)
    .filter(([, value]) => value !== undefined && value !== null && `${value}` !== "")
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  return params.length ? `${url}?${params.join("&")}` : url;
}

/** Open an image preview using the current platform previewer. */
export function previewImage(url: string, urls: string[] = [url]) {
  if (!url) return;
  void Taro.previewImage({
    current: url,
    urls,
  });
}

/** Resolve API base URL from Taro env. Empty string keeps H5 relative requests. */
export function getApiBaseUrl() {
  return (process.env.TARO_APP_API_BASE_URL || "").trim().replace(/\/$/, "");
}

/** Join API base URL and request path without duplicate or missing slashes. */
export function joinApiUrl(baseUrl: string, path: string) {
  const normalizedBaseUrl = baseUrl.trim().replace(/\/$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${normalizedBaseUrl}${normalizedPath}`;
}

/** Resolve request timeout from Taro env. */
export function getRequestTimeout() {
  return Number(process.env.TARO_APP_REQUEST_TIMEOUT || 30000);
}
