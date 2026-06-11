export async function sendRuntimeMessage<T = unknown>(message: unknown): Promise<T | null> {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(message, (response) => {
      const err = chrome.runtime.lastError;
      if (err) {
        resolve(null);
        return;
      }
      resolve(response as T);
    });
  });
}
