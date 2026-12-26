const backendOrigin = process.env.TWIGGY_BACKEND_URL ?? "http://127.0.0.1:8000";
const forwardedResponseHeaders = [
  "cache-control",
  "content-type",
  "location",
  "retry-after",
  "vary",
  "www-authenticate",
];

type RouteContext = { params: Promise<{ path: string[] }> };

async function forward(request: Request, context: RouteContext): Promise<Response> {
  const { path } = await context.params;
  if (path.length === 0) {
    return Response.json({ error: { code: "invalid_path", message: "API path is required" } }, { status: 400 });
  }
  if (path.some((segment) => segment === "." || segment === "..")) {
    return Response.json({ error: { code: "invalid_path", message: "API path is invalid" } }, { status: 400 });
  }

  let target: URL;
  try {
    const origin = new URL(backendOrigin);
    if (!new Set(["http:", "https:"]).has(origin.protocol) || origin.username || origin.password) {
      throw new Error("invalid backend origin");
    }
    const encodedPath = path.map((segment) => encodeURIComponent(segment)).join("/");
    target = new URL(`/api/${encodedPath}${new URL(request.url).search}`, origin);
  } catch {
    return Response.json({ error: { code: "backend_unavailable", message: "Twiggy API configuration is invalid" } }, { status: 500 });
  }

  const headers = new Headers();
  for (const name of ["accept", "authorization", "content-type", "cookie", "x-request-id"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  try {
    const body = request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer();
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual",
      signal: request.signal,
    });

    const responseHeaders = new Headers();
    for (const name of forwardedResponseHeaders) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    for (const cookie of upstream.headers.getSetCookie()) {
      responseHeaders.append("set-cookie", cookie);
    }
    responseHeaders.set("cache-control", "no-store");

    return new Response(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch {
    return Response.json(
      { error: { code: "backend_unavailable", message: "Twiggy is not responding. Try again in a moment." } },
      { status: 502, headers: { "cache-control": "no-store" } },
    );
  }
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;
