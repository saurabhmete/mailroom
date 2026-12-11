import { FakeCaches } from "../test-caches";
import { takeSharedPhotos } from "./shared";

it("returns the shared photos in order and empties the cache as it reads them", async () => {
  const caches = new FakeCaches();
  vi.stubGlobal("caches", caches);
  const cache = await caches.open("shared-photos");
  // each entry carries its own content type, which is how the order is observed below
  await cache.put("/shared/10", new Response("ten", { headers: { "content-type": "image/x-ten" } }));
  await cache.put("/shared/2", new Response("two", { headers: { "content-type": "image/x-two" } }));
  await cache.put("/shared/0", new Response("zero", { headers: { "content-type": "image/x-zero" } }));
  const files = await takeSharedPhotos();
  expect(files.map((f) => f.type)).toEqual(["image/x-zero", "image/x-two", "image/x-ten"]); // numeric order, not alphabetical
  expect(files[0]!.name).toBe("shared-1.jpg");
  expect(await cache.keys()).toEqual([]); // not kept on the device
});

it("returns nothing when there is nothing shared", async () => {
  vi.stubGlobal("caches", new FakeCaches());
  expect(await takeSharedPhotos()).toEqual([]);
});

it("returns nothing, without throwing, where CacheStorage does not exist (plain http)", async () => {
  vi.stubGlobal("caches", undefined);
  expect(await takeSharedPhotos()).toEqual([]);
});
