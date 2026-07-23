// SmartBell Telegram Bot API relay - deploy as a Cloudflare Worker (free tier)
// to bypass networks that DPI-block api.telegram.org (Pi can reach *.workers.dev).
//
// Deploy:
//   1. https://dash.cloudflare.com -> Workers & Pages -> Create -> Worker
//   2. Paste this file as the worker script, click Deploy.
//   3. Copy the workers URL (e.g. https://<name>.<subdomain>.workers.dev).
//   4. Set it in the WebUI: Admin -> Messaging -> Bot API base (relay URL),
//      or backend/.env: TELEGRAM_API_BASE=https://<name>.<subdomain>.workers.dev
//   5. Clear TELEGRAM_PROXY (the relay IS the bypass).
//
// The Worker forwards every /bot<token>/... request straight to api.telegram.org
// and streams the response back. It sees your bot token in transit; deploy it on
// your OWN Cloudflare account. Any other path returns 404.
//
// OPTIONAL shared secret (recommended - stops others using your relay as an open
// proxy): in the Worker dashboard set an environment variable RELAY_SECRET, then
// call the relay with the secret as the FIRST path segment:
//   TELEGRAM_API_BASE=https://<name>.<subdomain>.workers.dev/<RELAY_SECRET>
// _api_url() then produces .../<RELAY_SECRET>/bot<token>/<method>, which the
// Worker validates and strips before forwarding. Leave RELAY_SECRET unset to run
// without it (identical to the classic relay).
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    let path = url.pathname;

    // Shared-secret gate (only enforced when RELAY_SECRET is configured).
    if (env && env.RELAY_SECRET) {
      const prefix = "/" + env.RELAY_SECRET;
      if (path !== prefix && !path.startsWith(prefix + "/")) {
        return new Response("forbidden", { status: 403 });
      }
      path = path.slice(prefix.length) || "/"; // strip the secret before forwarding
    }

    if (!path.startsWith("/bot") && !path.startsWith("/file/bot")) {
      return new Response("SmartBell TG relay - use /bot<token>/method", { status: 404 });
    }

    // Clean header set: keep only content-type; drop the worker's Host and the
    // cf-* / x-forwarded-* headers so nothing leaks upstream to Telegram.
    const headers = new Headers();
    const ct = request.headers.get("content-type");
    if (ct) headers.set("content-type", ct);

    const init = {
      method: request.method,
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
      redirect: "follow",
    };
    return fetch("https://api.telegram.org" + path + url.search, init);
  },
};
