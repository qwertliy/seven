import http from "node:http";
import net from "node:net";
import { URL } from "node:url";

const PORT = Number(process.env.GATEWAY_PORT || 8080);
const ROUTES = [
  { prefix: "/api/auth/", target: "http://127.0.0.1:8000" },
  { prefix: "/api/v2/", target: "http://127.0.0.1:8000" },
  { prefix: "/api/suffix/", target: "http://127.0.0.1:9000" },
];
const FRONTEND_TARGET = "http://127.0.0.1:5173";

function resolveTarget(pathname) {
  return ROUTES.find((route) => pathname.startsWith(route.prefix))?.target || FRONTEND_TARGET;
}

function proxyHttp(req, res) {
  const target = new URL(resolveTarget(new URL(req.url || "/", "http://localhost").pathname));
  const options = {
    hostname: target.hostname,
    port: target.port,
    method: req.method,
    path: req.url,
    headers: {
      ...req.headers,
      host: req.headers.host || "localhost",
      "x-forwarded-for": req.socket.remoteAddress || "",
      "x-real-ip": req.socket.remoteAddress || "",
    },
  };

  const upstream = http.request(options, (upstreamRes) => {
    res.writeHead(upstreamRes.statusCode || 502, upstreamRes.headers);
    upstreamRes.pipe(res);
  });

  upstream.on("error", (error) => {
    res.writeHead(502, { "content-type": "application/json; charset=utf-8" });
    res.end(JSON.stringify({ code: "BAD_GATEWAY", message: error.message }));
  });

  req.pipe(upstream);
}

function proxyUpgrade(req, socket, head) {
  const target = new URL(resolveTarget(new URL(req.url || "/", "http://localhost").pathname));
  const upstream = net.connect(Number(target.port), target.hostname, () => {
    upstream.write(
      `${req.method} ${req.url} HTTP/${req.httpVersion}\r\n` +
        Object.entries(req.headers)
          .map(([key, value]) => `${key}: ${value}`)
          .join("\r\n") +
        "\r\n\r\n",
    );
    if (head.length > 0) {
      upstream.write(head);
    }
    socket.pipe(upstream).pipe(socket);
  });

  upstream.on("error", () => socket.destroy());
}

const server = http.createServer(proxyHttp);
server.on("upgrade", proxyUpgrade);
server.listen(PORT, "0.0.0.0", () => {
  console.log(`dev gateway listening on http://127.0.0.1:${PORT}`);
});
