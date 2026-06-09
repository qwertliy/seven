const MOBILE_PHONE_PATTERN = /^1[3-9]\d{9}$/;

/** Return an input value containing only the first 11 mobile-phone digits. */
export function normalizePhoneInput(value: string) {
  return value.replace(/\D/g, "").slice(0, 11);
}

/** Return whether a value is a valid mainland China mobile phone number. */
export function isValidMobilePhone(value: string) {
  return MOBILE_PHONE_PATTERN.test(value);
}
