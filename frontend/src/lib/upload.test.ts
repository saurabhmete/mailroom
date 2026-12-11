import { UploadError, uploadErrorMessage, uploadLetter } from "./upload";

class FakeXHR {
  static last: FakeXHR;
  method = "";
  url = "";
  withCredentials = false;
  status = 0;
  responseText = "";
  body: FormData | null = null;
  upload: { onprogress: ((e: { lengthComputable: boolean; loaded: number; total: number }) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor() {
    FakeXHR.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  send(body: FormData) {
    this.body = body;
  }
  respond(status: number, body: unknown) {
    this.status = status;
    this.responseText = typeof body === "string" ? body : JSON.stringify(body);
    this.onload?.();
  }
}

beforeEach(() => {
  vi.stubGlobal("XMLHttpRequest", FakeXHR);
});

const blob = (name: string) => new Blob([name], { type: "image/jpeg" });

describe("uploadLetter", () => {
  it("posts the pages in order, with the test-data flag, using the session cookie", async () => {
    const promise = uploadLetter([blob("a"), blob("b"), blob("c")], true, () => {});
    const xhr = FakeXHR.last;
    expect(xhr.method).toBe("POST");
    expect(xhr.url).toBe("/documents");
    expect(xhr.withCredentials).toBe(true);
    const files = xhr.body!.getAll("files") as File[];
    expect(files.map((f) => f.name)).toEqual(["page-1.jpg", "page-2.jpg", "page-3.jpg"]);
    expect(xhr.body!.get("synthetic")).toBe("true");
    xhr.respond(201, { id: "doc-1" });
    await expect(promise).resolves.toEqual({ id: "doc-1" });
  });

  it("reports progress as a fraction", async () => {
    const seen: number[] = [];
    const promise = uploadLetter([blob("a")], false, (f) => seen.push(f));
    FakeXHR.last.upload.onprogress?.({ lengthComputable: true, loaded: 25, total: 100 });
    FakeXHR.last.upload.onprogress?.({ lengthComputable: true, loaded: 100, total: 100 });
    FakeXHR.last.upload.onprogress?.({ lengthComputable: false, loaded: 5, total: 0 }); // ignored: unknown size
    FakeXHR.last.respond(201, { id: "x" });
    await promise;
    expect(seen).toEqual([0.25, 1]);
  });

  it("turns the server's refusals into UploadErrors carrying its explanation", async () => {
    const promise = uploadLetter([blob("a")], false, () => {});
    FakeXHR.last.respond(415, { detail: "page 2: only JPEG and PNG images are supported" });
    await expect(promise).rejects.toMatchObject({ status: 415, message: "page 2: only JPEG and PNG images are supported" });
  });

  it("recognises a duplicate and says which letter it matches", async () => {
    const promise = uploadLetter([blob("a")], false, () => {});
    FakeXHR.last.respond(409, { detail: { code: "duplicate", document_id: "doc-7", message: "x" } });
    await expect(promise).rejects.toMatchObject({ status: 409, duplicateOf: "doc-7" });
  });

  it("asks the server to accept a duplicate only when told to", async () => {
    void uploadLetter([blob("a")], false, () => {});
    expect(FakeXHR.last.body?.get("allow_duplicate")).toBeNull();
    void uploadLetter([blob("a")], false, () => {}, true);
    expect(FakeXHR.last.body?.get("allow_duplicate")).toBe("true");
  });

  it("copes with a non-JSON error page from a proxy", async () => {
    const promise = uploadLetter([blob("a")], false, () => {});
    FakeXHR.last.respond(502, "<html>Bad gateway</html>");
    await expect(promise).rejects.toMatchObject({ status: 502 });
  });

  it("rejects on a network failure", async () => {
    const promise = uploadLetter([blob("a")], false, () => {});
    FakeXHR.last.onerror?.();
    await expect(promise).rejects.toMatchObject({ status: 0 });
  });
});

describe("uploadErrorMessage", () => {
  it.each([
    [0, "Could not reach the server"],
    [401, "session has ended"],
    [413, "too large"],
    [415, "not a photo"],
    [500, "server had a problem"],
  ])("explains status %s", (status, text) => {
    expect(uploadErrorMessage(new UploadError(status, ""))).toContain(text);
  });
  it("prefers the server's own words when it gave some", () => {
    expect(uploadErrorMessage(new UploadError(422, "a letter must have between 1 and 10 pages"))).toBe(
      "a letter must have between 1 and 10 pages",
    );
  });
  it("passes through ordinary errors such as unreadable photos", () => {
    expect(uploadErrorMessage(new Error('Could not read "a.heic".'))).toBe('Could not read "a.heic".');
  });
});
