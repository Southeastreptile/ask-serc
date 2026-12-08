// Proxies API paths to the Cloud Run backend. Everything else is static assets.
// Cloudflare Access runs before this Worker, so unauthenticated users never reach it.
const API_PATHS = [/^\/run$/, /^\/api\//, /^\/apps\//];

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!API_PATHS.some((re) => re.test(url.pathname))) {
      return env.ASSETS.fetch(request);
    }

    // Defense in depth: Access should always have set this.
    if (!request.headers.get("Cf-Access-Jwt-Assertion")) {
      return new Response("Unauthorized", { status: 401 });
    }
    if (!env.API_ORIGIN) {
      return new Response("API origin not configured", { status: 503 });
    }

    const target = new URL(url.pathname + url.search, env.API_ORIGIN);
    const headers = new Headers(request.headers);
    headers.delete("host");
    headers.delete("cookie"); // backend authenticates with the JWT header only

    return fetch(target, {
      method: request.method,
      headers,
      body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
      redirect: "manual",
    });
  },
};
