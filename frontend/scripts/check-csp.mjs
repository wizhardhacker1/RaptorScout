const base = process.argv[2] || "http://127.0.0.1:3000";

function scriptSrc(csp) {
  const part = csp.split(";").map((item) => item.trim()).find((item) => item.startsWith("script-src"));
  if (!part) throw new Error("missing script-src");
  return part;
}

function nonceOf(csp) {
  const match = scriptSrc(csp).match(/'nonce-([^']+)'/);
  if (!match) throw new Error("script-src has no nonce");
  return match[1];
}

async function cspFor(url) {
  const res = await fetch(url, { redirect: "manual" });
  const raw = res.headers.get("content-security-policy");
  if (!raw) throw new Error(`no CSP on ${url}`);
  return { raw, status: res.status, headers: res.headers };
}

const first = await cspFor(`${base}/login`);
const second = await cspFor(`${base}/login`);
const script = scriptSrc(first.raw);
if (script.includes("'unsafe-inline'")) {
  throw new Error("script-src allows unsafe-inline");
}
const nonceA = nonceOf(first.raw);
const nonceB = nonceOf(second.raw);
if (nonceA === nonceB) {
  throw new Error("nonce did not change between requests");
}
const combined = first.headers.get("content-security-policy") || "";
if (combined.split("script-src").length > 2) {
  throw new Error("more than one CSP script-src reached the client");
}
console.log("csp ok", first.status);
