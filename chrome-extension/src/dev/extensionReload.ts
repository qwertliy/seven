const RELOAD_POLL_INTERVAL_MS = 1000;

let lastVersion: number | null = null;
let reloadTimer: ReturnType<typeof setInterval> | undefined;

async function fetchDevVersion() {
  const response = await fetch(import.meta.env.VITE_EXTENSION_RELOAD_URL, {
    cache: "no-store",
  });
  if (!response.ok) {
    return null;
  }
  const data = (await response.json()) as { version?: number };
  return typeof data.version === "number" ? data.version : null;
}

/**
 * Starts the development-only extension reload loop.
 */
export function startExtensionDevReload() {
  if (import.meta.env.VITE_EXTENSION_DEV_RELOAD !== "true") {
    return;
  }

  if (reloadTimer !== undefined) {
    return;
  }

  const checkForUpdate = async () => {
    try {
      const version = await fetchDevVersion();
      if (!version) {
        return;
      }
      if (lastVersion === null) {
        lastVersion = version;
        return;
      }
      if (version !== lastVersion) {
        lastVersion = version;
        chrome.runtime.reload();
      }
    } catch {
      // The dev server may be restarting; the next poll will reconnect.
    }
  };

  void checkForUpdate();
  reloadTimer = globalThis.setInterval(checkForUpdate, RELOAD_POLL_INTERVAL_MS);
}
