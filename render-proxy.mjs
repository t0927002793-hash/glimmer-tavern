import http from "node:http";
import net from "node:net";

const PORT = Number(process.env.PORT || 10000);
const API_HOST = "127.0.0.1";
const API_PORT = 8000;
const WEB_HOST = "127.0.0.1";
const WEB_PORT = 3000;

// Cloudflare 官方代理網段（IPv4 & IPv6），避免從 X-Forwarded-For 誤抓 Cloudflare 邊緣共用 IP
const CLOUDFLARE_IPV4_CIDRS = [
  "173.245.48.0/20",
  "103.21.244.0/22",
  "103.22.200.0/22",
  "103.31.4.0/22",
  "141.101.64.0/18",
  "108.162.192.0/18",
  "190.93.240.0/20",
  "188.114.96.0/20",
  "197.234.240.0/22",
  "198.41.128.0/17",
  "162.158.0.0/15",
  "104.16.0.0/13",
  "104.24.0.0/14",
  "172.64.0.0/13",
  "131.0.72.0/22",
];

const CLOUDFLARE_IPV6_CIDRS = [
  "2400:cb00::/32",
  "2606:4700::/32",
  "2803:f800::/32",
  "2405:b500::/32",
  "2405:8100::/32",
  "2a06:98c0::/29",
  "2c0f:f248::/32",
];

function isApiPath(url = "/") {
  return url.startsWith("/api/") || url === "/api" || url.startsWith("/static/");
}

function normalizeIp(raw = "") {
  const s = String(raw || "").trim();
  if (!s) return "";
  return s.startsWith("::ffff:") ? s.slice(7) : s;
}

function ipv4ToInt(ip) {
  const parts = ip.split(".");
  if (parts.length !== 4) return null;
  let acc = 0;
  for (const p of parts) {
    if (!/^\d{1,3}$/.test(p)) return null;
    const n = Number(p);
    if (n < 0 || n > 255) return null;
    acc = (acc * 256) + n;
  }
  return acc >>> 0;
}

function ipv6ToBigInt(ip) {
  const clean = ip.toLowerCase().split("%")[0];
  if (!clean.includes(":")) return null;
  const halves = clean.split("::");
  if (halves.length > 2) return null;
  const left = halves[0] ? halves[0].split(":") : [];
  const right = halves.length === 2 && halves[1] ? halves[1].split(":") : [];
  const missing = halves.length === 2 ? 8 - (left.length + right.length) : 0;
  if (missing < 0 || (halves.length === 1 && left.length !== 8)) return null;
  const groups = [...left, ...Array(missing).fill("0"), ...right];
  if (groups.length !== 8) return null;
  let acc = 0n;
  for (const g of groups) {
    if (!/^[0-9a-f]{1,4}$/.test(g)) return null;
    acc = (acc << 16n) + BigInt(parseInt(g, 16));
  }
  return acc;
}

const CF_V4_PARSED = CLOUDFLARE_IPV4_CIDRS.map((cidr) => {
  const [base, prefixStr] = cidr.split("/");
  const prefix = Number(prefixStr);
  const mask = prefix === 0 ? 0 : ((0xffffffff << (32 - prefix)) >>> 0);
  return { net: (ipv4ToInt(base) & mask) >>> 0, mask };
});

const CF_V6_PARSED = CLOUDFLARE_IPV6_CIDRS.map((cidr) => {
  const [base, prefixStr] = cidr.split("/");
  const prefix = Number(prefixStr);
  const mask = prefix === 0 ? 0n : (((1n << BigInt(prefix)) - 1n) << BigInt(128 - prefix));
  return { net: ipv6ToBigInt(base) & mask, mask };
});

function isValidIp(ip) {
  const clean = normalizeIp(ip);
  return Boolean(clean && net.isIP(clean) !== 0);
}

function isCloudflareIp(ip) {
  const clean = normalizeIp(ip);
  const ver = net.isIP(clean);
  if (ver === 4) {
    const num = ipv4ToInt(clean);
    if (num === null) return false;
    return CF_V4_PARSED.some(({ net: n, mask }) => ((num & mask) >>> 0) === n);
  }
  if (ver === 6) {
    const num = ipv6ToBigInt(clean);
    if (num === null) return false;
    return CF_V6_PARSED.some(({ net: n, mask }) => (num & mask) === n);
  }
  return false;
}

function isPrivateOrLoopbackIp(ip) {
  const clean = normalizeIp(ip);
  if (!clean || net.isIP(clean) === 0) return true;
  if (clean === "127.0.0.1" || clean === "::1" || clean === "localhost") return true;
  if (clean.startsWith("10.") || clean.startsWith("192.168.") || clean.startsWith("127.")) return true;
  if (clean.startsWith("169.254.")) return true;
  if (/^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./.test(clean)) return true;
  if (/^172\.(1[6-9]|2\d|3[0-1])\./.test(clean)) return true;
  const low = clean.toLowerCase();
  if (low.startsWith("fc") || low.startsWith("fd") || low.startsWith("fe80:")) return true;
  return false;
}

function maskIpForLog(ip) {
  const clean = normalizeIp(ip);
  if (net.isIP(clean) === 4) {
    const p = clean.split(".");
    return `${p[0]}.${p[1]}.${p[2]}.x`;
  }
  if (net.isIP(clean) === 6) {
    return `${clean.split(":").slice(0, 3).join(":")}::x`;
  }
  return "unknown";
}

function extractEdgeClientIpWithMeta(headers, remoteAddress) {
  const cfRaw = headers["cf-connecting-ip"];
  const cfVal = normalizeIp(Array.isArray(cfRaw) ? cfRaw[0] : cfRaw);
  const xffRaw = headers["x-forwarded-for"];
  const xff = Array.isArray(xffRaw) ? xffRaw.join(",") : String(xffRaw || "");
  const xffParts = xff ? xff.split(",").map((p) => normalizeIp(p)).filter(Boolean) : [];
  const cfPresent = Boolean(cfVal);
  let cfSkipped = 0;

  // 1. 優先信任 Cloudflare 邊緣驗證的真實用戶 IP（須為有效公網且非 Cloudflare 代理段）
  if (cfVal && isValidIp(cfVal) && !isPrivateOrLoopbackIp(cfVal) && !isCloudflareIp(cfVal)) {
    return { ip: cfVal, source: "cf-connecting-ip", xffHops: xffParts.length, cfPresent, cfSkipped, isCfIp: false };
  }

  // 2. 次優先 true-client-ip / x-render-client-ip
  for (const key of ["true-client-ip", "x-render-client-ip"]) {
    const val = headers[key];
    const first = normalizeIp(Array.isArray(val) ? val[0] : val);
    if (first && isValidIp(first) && !isPrivateOrLoopbackIp(first) && !isCloudflareIp(first)) {
      return { ip: first, source: key, xffHops: xffParts.length, cfPresent, cfSkipped, isCfIp: false };
    }
  }

  // 3. X-Forwarded-For 由右往左掃描：跳過內網 IP 與 Cloudflare 代理網段，取最右側真實用戶 IP
  if (xffParts.length > 0) {
    for (let i = xffParts.length - 1; i >= 0; i -= 1) {
      const candidate = xffParts[i];
      if (!isValidIp(candidate) || isPrivateOrLoopbackIp(candidate)) continue;
      if (isCloudflareIp(candidate)) {
        cfSkipped += 1;
        continue;
      }
      return { ip: candidate, source: "xff-rightmost-non-cf", xffHops: xffParts.length, cfPresent, cfSkipped, isCfIp: false };
    }
    // 4. 退路：最右側非內網 IP
    for (let i = xffParts.length - 1; i >= 0; i -= 1) {
      if (isValidIp(xffParts[i]) && !isPrivateOrLoopbackIp(xffParts[i])) {
        return {
          ip: xffParts[i],
          source: "xff-rightmost-fallback",
          xffHops: xffParts.length,
          cfPresent,
          cfSkipped,
          isCfIp: isCloudflareIp(xffParts[i]),
        };
      }
    }
  }

  const fallback = normalizeIp(remoteAddress) || "127.0.0.1";
  return {
    ip: fallback,
    source: "socket",
    xffHops: xffParts.length,
    cfPresent,
    cfSkipped,
    isCfIp: isCloudflareIp(fallback),
  };
}

function maybeLogClientIp(url = "/", meta) {
  const pathOnly = String(url || "/").split("?")[0];
  if (pathOnly === "/api/v1/lounge/status" || pathOnly === "/api/v1/lounge/ws-call") {
    console.log(
      `[client-ip] path=${pathOnly} source=${meta.source} ip=${maskIpForLog(meta.ip)} xff_hops=${meta.xffHops} cf_present=${meta.cfPresent} cf_skipped=${meta.cfSkipped} is_cf_ip=${meta.isCfIp}`,
    );
  }
}

const server = http.createServer((req, res) => {
  const api = isApiPath(req.url);
  const headers = { ...req.headers };
  delete headers["x-glimmer-real-ip"];
  const remote = req.socket.remoteAddress || "127.0.0.1";
  const meta = extractEdgeClientIpWithMeta(req.headers, remote);
  maybeLogClientIp(req.url, meta);
  headers["x-glimmer-real-ip"] = meta.ip;
  headers["x-forwarded-for"] = meta.ip;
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
    const meta = extractEdgeClientIpWithMeta(req.headers, remote);
    maybeLogClientIp(req.url, meta);
    const rawHeaders = [];
    for (let i = 0; i < req.rawHeaders.length; i += 2) {
      const name = req.rawHeaders[i];
      const low = name.toLowerCase();
      if (low === "x-glimmer-real-ip" || low === "x-forwarded-for") continue;
      rawHeaders.push(`${name}: ${req.rawHeaders[i + 1]}`);
    }
    rawHeaders.push(`X-Glimmer-Real-Ip: ${meta.ip}`);
    rawHeaders.push(`X-Forwarded-For: ${meta.ip}`);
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
