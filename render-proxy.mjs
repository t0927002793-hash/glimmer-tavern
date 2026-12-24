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

const server = http.createServer((req, res) => {
  const api = isApiPath(req.url);
  const headers = { ...req.headers };
  const remote = req.socket.remoteAddress || "127.0.0.1";
  headers["x-forwarded-for"] = headers["x-forwarded-for"]
    ? `${headers["x-forwarded-for"]}, ${remote}`
    : remote;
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
    const rawHeaders = [];
    for (let i = 0; i < req.rawHeaders.length; i += 2) {
      rawHeaders.push(`${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}`);
    }
    const remote = socket.remoteAddress || "127.0.0.1";
    if (!req.headers["x-forwarded-for"]) {
      rawHeaders.push(`X-Forwarded-For: ${remote}`);
    }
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
