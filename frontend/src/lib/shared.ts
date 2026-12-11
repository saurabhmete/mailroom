const SHARE_CACHE = "shared-photos"; // filled by the service worker (public/sw.js) when another app shares photos with us

/** The photos another app shared with Mailroom, in order. They are removed from the cache as they are read, so they are
 *  never kept on the device longer than it takes to get them onto the Add screen. */
export async function takeSharedPhotos(): Promise<File[]> {
  if (typeof caches === "undefined") return [];
  const cache = await caches.open(SHARE_CACHE);
  const requests = [...(await cache.keys())].sort((a, b) => a.url.localeCompare(b.url, undefined, { numeric: true }));
  const files: File[] = [];
  for (const request of requests) {
    const response = await cache.match(request);
    await cache.delete(request);
    if (!response) continue;
    const blob = await response.blob();
    files.push(new File([blob], `shared-${files.length + 1}.jpg`, { type: blob.type || "image/jpeg" }));
  }
  return files;
}
