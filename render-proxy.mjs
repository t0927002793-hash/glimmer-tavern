import http from "node:http";
import net from "node:net";

const PORT = Number(process.env.PORT || 10000);
const API_HOST = "127.0.0.1";
const API_PORT = 8000;
const WEB_HOST = "127.0.0.1";
const WEB_PORT = 3000;

function isApiPath(url = "/") {
  return url.startsWith("/api/") || url === "/api" || url.startsWith("/static/");
}

function normalizeIp(raw = "") {
  const s = String(raw || "").trim();
  if (!s) return "";
  return s.startsWith("::ffff:") ? s.slice(7) : s;
}

function isPrivateOrLoopbackIp(ip) {
  const clean = normalizeIp(ip);
  if (!clean) return true;
  if (clean === "127.0.0.1" || clean === "::1" || clean === "localhost") return true;
  if (clean.startsWith("10.") || clean.startsWith("192.168.") || clean.startsWith("127.")) return true;
  if (clean.startsWith("169.254.") || clean.startsWith("100.64.")) return true;
  if (/^172\.(1[6-9]|2\d|3[0-1])\./.test(clean)) return true;
  const low = clean.toLowerCase();
  if (low.startsWith("fc") || low.startsWith("fd") || low.startsWith("fe80:")) return true;
  return false;
}

function extractEdgeClientIp(headers, remoteAddress) {
  const singleHeaders = ["cf-connecting-ip", "true-client-ip", "x-render-client-ip"];
  for (const key of singleHeaders) {
    const val = headers[key];
    const first = normalizeIp(Array.isArray(val) ? val[0] : val);
    if (first) return first;
  }
  const xffRaw = headers["x-forwarded-for"];
  const xff = Array.isArray(xffRaw) ? xffRaw.join(",") : String(xffRaw || "");
  if (xff) {
    const parts = xff.split(",").map((p) => normalizeIp(p)).filter(Boolean);
    for (let i = parts.length - 1; i >= 0; i -= 1) {
      if (!isPrivateOrLoopbackIp(parts[i])) {
        return parts[i];
      }
    }
    if (parts.length > 0) return parts[parts.length - 1];
  }
  return normalizeIp(remoteAddress) || "127.0.0.1";
}

const server = http.createServer((req, res) => {
  const api = isApiPath(req.url);
  const headers = { ...req.headers };
  delete headers["x-glimmer-real-ip"];
  const remote = req.socket.remoteAddress || "127.0.0.1";
  const verifiedIp = extractEdgeClientIp(req.headers, remote);
  headers["x-glimmer-real-ip"] = verifiedIp;
  headers["x-forwarded-for"] = verifiedIp;
  if (!headers["x-forwarded-proto"]) headers["x-forwarded-proto"] = "https";

  const upstream = http.request(
    {
      host: api ? API_HOST : WEB_HOST,
      port: api ? API_PORT : WEB_PORT,
      method: req.method,
      path: req.url,
      headers,
    },
    (upRes) => {
      res.writeHead(upRes.statusCode || 502, upRes.headers);
      upRes.pipe(res);
    },
  );

  upstream.on("error", () => {
    if (!res.headersSent) {
      res.writeHead(502, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ detail: "服務啟動中，請稍候再試" }));
    } else {
      res.end();
    }
  });

  req.pipe(upstream);
});

server.on("upgrade", (req, socket, head) => {
  const api = isApiPath(req.url);
  const targetPort = api ? API_PORT : WEB_PORT;
  const targetHost = api ? API_HOST : WEB_HOST;
  const upstream = net.connect(targetPort, targetHost, () => {
    const remote = socket.remoteAddress || "127.0.0.1";
    const verifiedIp = extractEdgeClientIp(req.headers, remote);
    const rawHeaders = [];
    for (let i = 0; i < req.rawHeaders.length; i += 2) {
      const name = req.rawHeaders[i];
      const low = name.toLowerCase();
      if (low === "x-glimmer-real-ip" || low === "x-forwarded-for") continue;
      rawHeaders.push(`${name}: ${req.rawHeaders[i + 1]}`);
    }
    rawHeaders.push(`X-Glimmer-Real-Ip: ${verifiedIp}`);
    rawHeaders.push(`X-Forwarded-For: ${verifiedIp}`);
    upstream.write(`${req.method} ${req.url} HTTP/${req.httpVersion}\r\n${rawHeaders.join("\r\n")}\r\n\r\n`);
    if (head && head.length > 0) upstream.write(head);
    upstream.pipe(socket);
    socket.pipe(upstream);
  });

  upstream.on("error", () => socket.destroy());
  socket.on("error", () => upstream.destroy());
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`[render-proxy] listening on 0.0.0.0:${PORT} -> api:${API_PORT} web:${WEB_PORT}`);
});
