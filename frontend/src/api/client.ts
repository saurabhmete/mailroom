import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type { components };
export type Me = components["schemas"]["UserOut"];

/**
 * The one HTTP client. Its types come from the API's OpenAPI schema (`npm run gen:api`), so calling an endpoint that
 * does not exist, or reading a field that was renamed, is a compile error instead of a runtime surprise.
 *
 * - `baseUrl` is the page's own origin: the app is served by the API itself, so cookies are same-origin and the
 *   server's Origin check passes. (An absolute URL is also what `Request` needs outside a browser, i.e. in tests.)
 * - `fetch` is looked up at call time, so tests can replace it.
 */
export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "http://localhost" : window.location.origin,
  credentials: "same-origin",
  fetch: (request) => globalThis.fetch(request),
});

/** The server's explanation of an error response, when it sent one. Handles both shapes: {"detail": "text"} and the
 *  validation form {"detail": [{"loc": ["body", "sender"], "msg": "..."}]} (the first problem is reported). */
export function detailOf(error: unknown): string | null {
  if (error && typeof error === "object" && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail[0] && typeof detail[0] === "object") {
      const { loc, msg } = detail[0] as { loc?: unknown[]; msg?: unknown };
      if (typeof msg === "string") {
        const where = Array.isArray(loc) ? loc.filter((p) => p !== "body").join(" › ") : "";
        return where ? `${where}: ${msg}` : msg;
      }
    }
  }
  return null;
}
