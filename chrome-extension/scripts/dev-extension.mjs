import { createServer } from "node:http";
import { spawn } from "node:child_process";

const HOST = "127.0.0.1";
const PORT = Number.parseInt(process.env.EXTENSION_RELOAD_PORT || "5174", 10);
const BUILD_DEBOUNCE_MS = 250;
let buildVersion = Date.now();
let buildTimer;

function markBuild() {
  clearTimeout(buildTimer);
  buildTimer = setTimeout(() => {
    buildVersion = Date.now();
    console.log(`[extension-dev] build ready: ${buildVersion}`);
  }, BUILD_DEBOUNCE_MS);
}

const reloadServer = createServer((request, response) => {
  response.setHeader("Access-Control-Allow-Origin", "*");
  response.setHeader("Access-Control-Allow-Methods", "GET, OPTIONS");
  response.setHeader("Access-Control-Allow-Headers", "Content-Type");

  if (request.method === "OPTIONS") {
    response.writeHead(204);
    response.end();
    return;
  }

  if (request.url?.startsWith("/version")) {
    response.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
    response.end(JSON.stringify({ version: buildVersion }));
    return;
  }

  response.writeHead(404, { "Content-Type": "application/json; charset=utf-8" });
  response.end(JSON.stringify({ message: "Not found" }));
});

reloadServer.listen(PORT, HOST, () => {
  console.log(`[extension-dev] reload server listening at http://${HOST}:${PORT}`);
  console.log("[extension-dev] load chrome-extension/dist as an unpacked extension.");
});

const vite = spawn(
  "npx",
  ["vite", "build", "--watch", "--mode", "development"],
  {
    cwd: new URL("..", import.meta.url),
    env: {
      ...process.env,
      VITE_EXTENSION_DEV_RELOAD: "true",
      VITE_EXTENSION_RELOAD_URL: `http://${HOST}:${PORT}/version`,
    },
    stdio: ["inherit", "pipe", "pipe"],
  },
);

function pipeAndDetectBuild(stream, target) {
  stream.setEncoding("utf8");
  stream.on("data", (chunk) => {
    target.write(chunk);
    if (chunk.includes("built in")) {
      markBuild();
    }
  });
}

pipeAndDetectBuild(vite.stdout, process.stdout);
pipeAndDetectBuild(vite.stderr, process.stderr);

function shutdown(signal) {
  vite.kill(signal);
  reloadServer.close(() => process.exit(0));
}

vite.on("exit", (code) => {
  reloadServer.close(() => process.exit(code ?? 0));
});

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
