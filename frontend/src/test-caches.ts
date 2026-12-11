/** An in-memory CacheStorage for tests (jsdom has none). */
const ORIGIN = "https://app.test";
const keyOf = (r: Request | string) => (typeof r === "string" ? new URL(r, ORIGIN).href : new URL(r.url, ORIGIN).href);

export class FakeCache {
  store = new Map<string, Response>();
  constructor(private fetcher?: (request: Request) => Promise<Response>) {}
  async add(request: Request | string) {
    if (!this.fetcher) throw new Error("this FakeCache has no network to add() from");
    const response = await this.fetcher(typeof request === "string" ? new Request(new URL(request, ORIGIN).href) : request);
    this.store.set(keyOf(request), response);
  }
  async match(request: Request | string) {
    return this.store.get(keyOf(request))?.clone();
  }
  async put(request: Request | string, response: Response) {
    this.store.set(keyOf(request), response);
  }
  async keys() {
    return [...this.store.keys()].map((url) => new Request(url));
  }
  async delete(request: Request | string) {
    return this.store.delete(keyOf(request));
  }
}

export class FakeCaches {
  caches = new Map<string, FakeCache>();
  constructor(private fetcher?: (request: Request) => Promise<Response>) {}
  async open(name: string) {
    if (!this.caches.has(name)) this.caches.set(name, new FakeCache(this.fetcher));
    return this.caches.get(name)!;
  }
  async keys() {
    return [...this.caches.keys()];
  }
  async delete(name: string) {
    return this.caches.delete(name);
  }
  async match(request: Request | string) {
    for (const cache of this.caches.values()) {
      const hit = await cache.match(request);
      if (hit) return hit;
    }
    return undefined;
  }
}
