import swSource from "../public/sw.js?raw";
import { FakeCaches } from "./test-caches";

/** Runs the REAL public/sw.js in a sandbox with a fake cache, so what is tested is what ships. */
const ORIGIN = "https://app.test";

type Handler = (event: unknown) => void;
type FakeRequest = { url: string; method: string; mode?: string; formData?: () => Promise<FormData> };

function boot() {
  const listeners: Record<string, Handler> = {};
  const SHELL_HTML = '<!doctype html><script type="module" src="/app/assets/index-abc.js"></script><link rel="stylesheet" href="/app/assets/index-def.css">';
  const pathOf = (input: FakeRequest | Request | string) => new URL(typeof input === "string" ? input : input.url, ORIGIN).pathname;
  const network = vi.fn(async (request: FakeRequest | Request | string) => {
    const path = pathOf(request);
    return new Response(path === "/app/" ? SHELL_HTML : `network:${path}`, { status: 200 });
  });
  const caches = new FakeCaches((request) => network(request));
  const self = {
    location: { origin: ORIGIN },
    addEventListener: (type: string, fn: Handler) => (listeners[type] = fn),
    skipWaiting: vi.fn(async () => {}),
    clients: { claim: vi.fn(async () => {}) },
  };
  // In a real worker, relative URLs resolve against the worker's own address; Node's Request/Response need absolute ones.
  class SwRequest extends Request {
    constructor(input: string | Request, init?: RequestInit) {
      super(typeof input === "string" ? new URL(input, ORIGIN).href : input, init);
    }
  }
  // jsdom's File is not the Node Blob that Response accepts, so test files are tiny stand-ins carrying their own bytes.
  class SwResponse extends Response {
    constructor(body?: BodyInit | { content: string } | null, init?: ResponseInit) {
      super(body && typeof body === "object" && "content" in body ? body.content : (body as BodyInit | null | undefined), init);
    }
    static redirect(url: string | URL, status?: number) {
      return Response.redirect(new URL(url, ORIGIN).href, status);
    }
  }
  const caches_ = Object.assign(caches, {}) as unknown as CacheStorage;
  new Function("self", "caches", "fetch", "Request", "Response", swSource)(self, caches_, network, SwRequest, SwResponse);

  const wait = async (type: "install" | "activate") => {
    let pending: Promise<unknown> = Promise.resolve();
    listeners[type]!({ waitUntil: (p: Promise<unknown>) => (pending = p) });
    await pending;
  };
  const fetchEvent = (request: FakeRequest) => {
    let reply: Promise<Response> | undefined;
    listeners.fetch!({ request, respondWith: (p: Promise<Response>) => (reply = Promise.resolve(p)) });
    return reply; // undefined = the worker did not touch this request
  };
  return { self, caches, network, wait, fetchEvent };
}

const get = (path: string, mode?: string): FakeRequest => ({ url: `${ORIGIN}${path}`, method: "GET", mode });

describe("lifecycle", () => {
  it("stores the page shell AND the scripts and styles it refers to on install, and takes over straight away", async () => {
    const sw = boot();
    await sw.wait("install");
    expect(await (await sw.caches.open("mailroom-shell-v1")).match("/app/")).toBeDefined();
    const assets = await sw.caches.open("mailroom-assets-v1");
    expect(await (await assets.match("/app/assets/index-abc.js"))!.text()).toBe("network:/app/assets/index-abc.js");
    expect(await assets.match("/app/assets/index-def.css")).toBeDefined();
    expect(sw.self.skipWaiting).toHaveBeenCalled();
  });

  it("can then open offline using only what install stored", async () => {
    const sw = boot();
    await sw.wait("install");
    sw.network.mockRejectedValue(new TypeError("offline"));
    const script = await sw.fetchEvent(get("/app/assets/index-abc.js"))!;
    expect(await script.text()).toContain("index-abc.js");
    expect((await sw.fetchEvent(get("/app/due", "navigate"))!).status).toBe(200);
  });

  it("still installs when one asset cannot be fetched", async () => {
    const sw = boot();
    sw.network.mockImplementation(async (request) => {
      const path = new URL(typeof request === "string" ? request : request.url, ORIGIN).pathname;
      if (path.endsWith(".css")) throw new TypeError("flaky");
      return new Response(path === "/app/" ? '<script src="/app/assets/index-abc.js"></script><link href="/app/assets/index-def.css">' : `network:${path}`);
    });
    await sw.wait("install");
    expect(sw.self.skipWaiting).toHaveBeenCalled();
    expect(await (await sw.caches.open("mailroom-assets-v1")).match("/app/assets/index-abc.js")).toBeDefined();
  });

  it("does not install at all when the shell itself cannot be fetched (so it tries again later)", async () => {
    const sw = boot();
    sw.network.mockRejectedValue(new TypeError("offline"));
    await expect(sw.wait("install")).rejects.toThrow();
    expect(sw.self.skipWaiting).not.toHaveBeenCalled();
  });

  it("on activation removes old versions' caches but leaves the current ones and the share cache alone", async () => {
    const sw = boot();
    for (const name of ["mailroom-shell-v0", "mailroom-assets-v0", "mailroom-shell-v1", "mailroom-assets-v1", "shared-photos", "other-app"]) {
      await sw.caches.open(name);
    }
    await sw.wait("activate");
    expect((await sw.caches.keys()).sort()).toEqual(["mailroom-assets-v1", "mailroom-shell-v1", "other-app", "shared-photos"]);
    expect(sw.self.clients.claim).toHaveBeenCalled();
  });
});

describe("what it must never touch (private letters)", () => {
  it.each([
    "/auth/me",
    "/documents",
    "/documents/d1",
    "/documents/d1/pages/1",
    "/documents/d1/pages/1/thumbnail?size=m",
    "/deadlines",
    "/notifications",
    "/admin/users",
    "/meta",
  ])("passes GET %s straight to the network without keeping a copy", async (path) => {
    const sw = boot();
    expect(sw.fetchEvent(get(path))).toBeUndefined(); // not intercepted at all
    expect(sw.network).not.toHaveBeenCalled();
    expect(await sw.caches.keys()).toEqual([]); // and nothing was stored
  });

  it("ignores every non-GET request except the share target", () => {
    const sw = boot();
    for (const method of ["POST", "PUT", "PATCH", "DELETE"]) {
      expect(sw.fetchEvent({ url: `${ORIGIN}/app/assets/x.js`, method })).toBeUndefined();
      expect(sw.fetchEvent({ url: `${ORIGIN}/documents`, method })).toBeUndefined();
    }
  });

  it("ignores other websites entirely", () => {
    const sw = boot();
    expect(sw.fetchEvent({ url: "https://elsewhere.example/app/assets/x.js", method: "GET" })).toBeUndefined();
  });
});

describe("the app's own files", () => {
  it("serves a hashed asset from the network once, then from the cache without asking again", async () => {
    const sw = boot();
    const first = await sw.fetchEvent(get("/app/assets/late-xyz.js"))!;
    expect(await first.text()).toBe("network:/app/assets/late-xyz.js");
    const second = await sw.fetchEvent(get("/app/assets/late-xyz.js"))!;
    expect(await second.text()).toBe("network:/app/assets/late-xyz.js");
    expect(sw.network).toHaveBeenCalledTimes(1);
  });

  it("does not keep an asset request that failed", async () => {
    const sw = boot();
    sw.network.mockResolvedValueOnce(new Response("gone", { status: 404 }));
    await sw.fetchEvent(get("/app/assets/missing.js"))!;
    await sw.fetchEvent(get("/app/assets/missing.js"))!;
    expect(sw.network).toHaveBeenCalledTimes(2); // asked again: the 404 was not stored
  });

  it("opens any app page from the network when online, and keeps the shell for later", async () => {
    const sw = boot();
    const page = await sw.fetchEvent(get("/app/documents/abc", "navigate"))!;
    expect(await page.text()).toBe("network:/app/documents/abc");
    expect(await (await sw.caches.open("mailroom-shell-v1")).match("/app/")).toBeDefined();
  });

  it("opens the stored shell when offline", async () => {
    const sw = boot();
    await sw.fetchEvent(get("/app/", "navigate"))!; // online once: shell is stored
    sw.network.mockRejectedValue(new TypeError("offline"));
    const page = await sw.fetchEvent(get("/app/due", "navigate"))!;
    expect(page.status).toBe(200);
    expect(await page.text()).toContain("<!doctype html>"); // the shell stored earlier
  });

  it("says so plainly when offline with nothing stored yet", async () => {
    const sw = boot();
    sw.network.mockRejectedValue(new TypeError("offline"));
    const page = await sw.fetchEvent(get("/app/", "navigate"))!;
    expect(page.status).toBe(503);
    expect(await page.text()).toMatch(/offline/i);
  });

  it("does not store an error page as the shell", async () => {
    const sw = boot();
    sw.network.mockResolvedValueOnce(new Response("oops", { status: 500 }));
    await sw.fetchEvent(get("/app/", "navigate"))!;
    expect(await (await sw.caches.open("mailroom-shell-v1")).match("/app/")).toBeUndefined();
  });
});

describe("photos shared from another app", () => {
  type Shared = { name: string; type: string; content: string };
  const image = (name: string, type = "image/jpeg"): Shared => ({ name, type, content: name });
  /** A stand-in for the parsed multipart form: all the worker uses is getAll("photos"). */
  const share = (...files: Shared[]) => ({
    url: `${ORIGIN}/app/share`,
    method: "POST",
    formData: async () => ({ getAll: (field: string) => (field === "photos" ? files : []) }) as unknown as FormData,
  });

  it("keeps the images briefly and sends the person to the Add screen", async () => {
    const sw = boot();
    const reply = await sw.fetchEvent(share(image("a.jpg"), image("b.png", "image/png")))!;
    expect(reply.status).toBe(303);
    expect(reply.headers.get("location")).toBe(`${ORIGIN}/app/add?shared=2`);
    const cache = await sw.caches.open("shared-photos");
    expect(await (await cache.match("/shared/0"))!.text()).toBe("a.jpg");
    expect((await cache.match("/shared/1"))!.headers.get("content-type")).toContain("image/png");
  });

  it("drops anything that is not an image", async () => {
    const sw = boot();
    const reply = await sw.fetchEvent(share(image("notes.txt", "text/plain"), image("a.jpg")))!;
    expect(reply.headers.get("location")).toBe(`${ORIGIN}/app/add?shared=1`);
    expect((await (await sw.caches.open("shared-photos")).keys()).length).toBe(1);
  });

  it("never mixes two shares: the older photos are cleared first", async () => {
    const sw = boot();
    await sw.fetchEvent(share(image("old1.jpg"), image("old2.jpg")))!;
    await sw.fetchEvent(share(image("new.jpg")))!;
    const cache = await sw.caches.open("shared-photos");
    expect((await cache.keys()).length).toBe(1);
    expect(await (await cache.match("/shared/0"))!.text()).toBe("new.jpg");
  });

  it("still lands on the Add screen when nothing usable was shared or the body is unreadable", async () => {
    const sw = boot();
    const empty = await sw.fetchEvent(share())!;
    expect(empty.headers.get("location")).toBe(`${ORIGIN}/app/add`);
    const broken = await sw.fetchEvent({ url: `${ORIGIN}/app/share`, method: "POST", formData: async () => Promise.reject(new TypeError("bad")) })!;
    expect(broken.status).toBe(303);
    expect(broken.headers.get("location")).toBe(`${ORIGIN}/app/add`);
  });
});
