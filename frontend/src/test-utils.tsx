import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

import { App } from "./App";

type Handler = (request: Request) => Response | Promise<Response>;

export const json = (body: unknown, init: ResponseInit = {}) =>
  new Response(JSON.stringify(body), { headers: { "content-type": "application/json" }, ...init });

export const USER = { id: "u1", username: "maria", display_name: "Maria K.", role: "user", language: "en", must_change_password: false };
export const ADMIN = { ...USER, id: "u2", username: "boss", display_name: "Boss", role: "admin" };

/** Replace fetch with a table of "METHOD /path" -> handler. Unlisted calls fail loudly, so a screen cannot quietly
 *  start depending on an endpoint a test did not expect. Returns the mock so tests can inspect the calls. */
export function mockApi(routes: Record<string, Handler>) {
  const fetchMock = vi.fn(async (input: Request) => {
    const key = `${input.method} ${new URL(input.url).pathname}`;
    const handler = routes[key];
    if (!handler) return json({ detail: `no mock for ${key}` }, { status: 500 });
    return handler(input);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const callsTo = (fetchMock: ReturnType<typeof mockApi>, key: string) =>
  fetchMock.mock.calls.filter(([req]) => `${req.method} ${new URL(req.url).pathname}` === key);

export function renderApp(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
