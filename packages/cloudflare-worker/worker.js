// Zero-VPS Telegram Bot API Relay for Cloudflare Workers (Free Tier: 100k req/day)
// Deploy at: https://dash.cloudflare.com -> Workers & Pages -> Create Worker
// Optional secret/env var: ALLOWED_BOT_ID (e.g. "1234567890") to block unauthorized bots.

const TELEGRAM_ORIGIN = "https://api.telegram.org";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Health check endpoint
    if (url.pathname === "/" || url.pathname === "/health") {
      return new Response(JSON.stringify({ ok: true, service: "softbotpy-telegram-relay" }), {
        headers: { "content-type": "application/json" },
      });
    }

    // Only allow /bot<id>:<secret>/<method> or /file/bot<id>:<secret>/<path>
    const match = url.pathname.match(/^\/(?:file\/)?bot(\d+):[^/]+\/.+$/);
    if (!match) {
      return new Response(JSON.stringify({ ok: false, error: "INVALID_TELEGRAM_PATH" }), {
        status: 400,
        headers: { "content-type": "application/json" },
      });
    }

    // Optional lock: restrict this Worker exclusively to your own bot ID
    if (env.ALLOWED_BOT_ID && match[1] !== String(env.ALLOWED_BOT_ID).trim()) {
      return new Response(JSON.stringify({ ok: false, error: "BOT_NOT_ALLOWED" }), {
        status: 403,
        headers: { "content-type": "application/json" },
      });
    }

    const target = TELEGRAM_ORIGIN + url.pathname + url.search;
    const headers = new Headers(request.headers);
    headers.delete("host");
    headers.delete("cf-connecting-ip");
    headers.delete("cf-ipcountry");
    headers.delete("cf-ray");

    const init = {
      method: request.method,
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
      redirect: "follow",
    };

    const upstream = await fetch(target, init);
    return new Response(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: upstream.headers,
    });
  },
};
