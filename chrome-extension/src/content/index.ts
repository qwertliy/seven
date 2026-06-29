import { fillFireLogin, fillFireRegister, fillFireSignupMaterials, fillFireSignupProfile } from "./fireSignupForm";
import type { FireLoginCredential, FireRegisterCredential, FireSignupProfile } from "../types/chromePlugin";

const runtimeState = globalThis as typeof globalThis & { __jhEduFireContentScriptInstalled?: boolean };

if (!runtimeState.__jhEduFireContentScriptInstalled) {
  runtimeState.__jhEduFireContentScriptInstalled = true;

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === "PING_CONTENT_SCRIPT") {
      sendResponse({ ok: true });
      return false;
    }
    if (message?.type === "FILL_FIRE_LOGIN") {
      sendResponse(fillFireLogin(message.payload as FireLoginCredential));
      return false;
    }
    if (message?.type === "FILL_FIRE_REGISTER") {
      sendResponse(fillFireRegister(message.payload as FireRegisterCredential));
      return false;
    }
    if (message?.type === "FILL_FIRE_SIGNUP_PROFILE") {
      fillFireSignupProfile(message.payload as FireSignupProfile)
        .then(sendResponse)
        .catch((error) => {
          sendResponse({
            ok: false,
            message: error instanceof Error ? error.message : "填写报名资料失败",
            results: [],
          });
        });
      return true;
    }
    if (message?.type === "FILL_FIRE_SIGNUP_MATERIALS") {
      fillFireSignupMaterials(message.payload as FireSignupProfile)
        .then(sendResponse)
        .catch((error) => {
          sendResponse({
            ok: false,
            message: error instanceof Error ? error.message : "上传报名资料失败",
            results: [],
          });
        });
      return true;
    }
    return false;
  });
}
