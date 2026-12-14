// Throttled client error reporter. Sends a small JSON payload to the
// backend's public /api/error/report endpoint. Uses raw fetch (not the
// axios instance) so we don't inject auth headers into a public route.

import { API_URL } from "./consts";

const REPORTED = new Map(); // key -> last sent timestamp (ms)
const THROTTLE_MS = 60_000;
const KEY_LIMIT = 200; // cap the map so it doesn't grow forever

const trimMap = () => {
  if (REPORTED.size <= KEY_LIMIT) return;
  const cutoff = REPORTED.size - KEY_LIMIT;
  let i = 0;
  for (const k of REPORTED.keys()) {
    if (i++ >= cutoff) break;
    REPORTED.delete(k);
  }
};

const getBuild = () =>
  [...document.scripts]
    .map(({ src }) => src.match(/\/static\/js\/main\.([\da-f]+)\.js(?:$|\?)/))
    .find(Boolean)?.[1];

const sourceWithoutQuery = (source) => {
  if (!source) return undefined;
  try {
    const url = new URL(source, window.location.origin);
    return url.origin === window.location.origin ? url.pathname : url.origin;
  } catch (_) {
    return undefined;
  }
};

const getExternalScriptOrigins = () =>
  [
    ...new Set(
      [...document.scripts]
        .filter((script) => script.src)
        .map((script) => new URL(script.src).origin)
        .filter(
          (origin) => origin !== window.location.origin && origin !== "null"
        )
    ),
  ].slice(0, 8);

export const reportClientError = (payload = {}) => {
  try {
    const message = String(payload.message || "unknown");
    const stack = payload.stack || "";
    const endpoint = payload.endpoint || window.location.pathname;
    const firstFrame = stack.split("\n")[1] || payload.source || "";
    const key = `${endpoint}|${message}|${firstFrame}`;
    const last = REPORTED.get(key) || 0;
    if (Date.now() - last < THROTTLE_MS) return;
    REPORTED.set(key, Date.now());
    trimMap();

    const body = JSON.stringify({
      source: "frontend",
      endpoint,
      message,
      stack,
      user_agent: typeof navigator !== "undefined" ? navigator.userAgent : "",
      context: {
        build: getBuild(),
        source: sourceWithoutQuery(payload.source),
        script_origins:
          message === "Script error." ? getExternalScriptOrigins() : undefined,
        code: payload.error?.code,
        status: payload.error?.response?.status,
        request_id: payload.error?.response?.headers?.["x-railway-request-id"],
      },
      user_email: payload.user_email,
      user_role: payload.user_role,
    });

    fetch(`${API_URL}error/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      keepalive: true,
    }).catch(() => {});
  } catch (_) {
    // swallow — error reporting must never raise
  }
};

export default reportClientError;
