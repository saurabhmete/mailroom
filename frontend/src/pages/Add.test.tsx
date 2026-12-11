import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { shrinkImage } from "../lib/images";
import { takeSharedPhotos } from "../lib/shared";
import { UploadError, uploadLetter } from "../lib/upload";
import { json, mockApi, renderApp, USER } from "../test-utils";

vi.mock("../lib/images", () => ({ shrinkImage: vi.fn(async (file: File) => new Blob([file.name], { type: "image/jpeg" })) }));
vi.mock("../lib/shared", () => ({ takeSharedPhotos: vi.fn(async () => []) }));
vi.mock("../lib/upload", async (original) => ({ ...(await original<typeof import("../lib/upload")>()), uploadLetter: vi.fn() }));

const photo = (name: string) => new File([name], name, { type: "image/jpeg" });
const META = { max_pages: 10, max_upload_bytes: 15 * 1024 * 1024, provider_allows_real_letters: true };

function setup(meta: Record<string, unknown> = META, path = "/add") {
  mockApi({
    "GET /auth/me": () => json(USER),
    "GET /meta": () => json(meta),
    "GET /documents/new-id": () => json({ id: "new-id", status: "uploaded", is_synthetic: false, doc_type: null, extraction: null, reviewed: null, pages: [], deadlines: [] }),
    "GET /documents": () => json({ items: [], total: 0 }),
  });
  renderApp(path);
}

const addPhotos = async (...names: string[]) =>
  userEvent.upload(await screen.findByTestId("gallery-input"), names.map(photo));

beforeEach(() => {
  vi.mocked(uploadLetter).mockReset(); // braces matter: a returned function would be run by Vitest as a cleanup callback
});

it("starts empty, with the send button disabled", async () => {
  setup();
  expect(await screen.findByRole("button", { name: "Add at least one page" })).toBeDisabled();
  expect(screen.getByText("0 of 10 pages")).toBeInTheDocument();
});

it("lists the chosen photos as numbered pages with previews", async () => {
  setup();
  await addPhotos("a.jpg", "b.jpg");
  expect(await screen.findByAltText("Page 1")).toBeInTheDocument();
  expect(screen.getByAltText("Page 2")).toBeInTheDocument();
  expect(screen.getByText("2 of 10 pages")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Send letter (2 pages)" })).toBeEnabled();
});

it("accepts a photo from the camera too, one at a time", async () => {
  setup();
  await userEvent.upload(await screen.findByTestId("camera-input"), photo("shot.jpg"));
  expect(await screen.findByText("1 of 10 pages")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Send letter (1 page)" })).toBeInTheDocument();
});

it("lets the person remove and reorder pages", async () => {
  setup();
  await addPhotos("a.jpg", "b.jpg", "c.jpg");
  await screen.findByAltText("Page 3");
  await userEvent.click(screen.getByRole("button", { name: "Move page 3 up" }));
  await userEvent.click(screen.getByRole("button", { name: "Remove page 1" }));
  expect(screen.getByText("2 of 10 pages")).toBeInTheDocument();
  vi.mocked(uploadLetter).mockResolvedValue({ id: "new-id" });
  await userEvent.click(screen.getByRole("button", { name: /Send letter/ }));
  await waitFor(() => expect(uploadLetter).toHaveBeenCalled());
  const sent = vi.mocked(uploadLetter).mock.calls[0]![0] as Blob[];
  const names = await Promise.all(sent.map((b) => b.text()));
  expect(names).toEqual(["c.jpg", "b.jpg"]); // c moved ahead of b, a was removed
});

it("stops at the server's page limit and says so", async () => {
  setup({ ...META, max_pages: 3 });
  await screen.findByText("0 of 3 pages");
  await addPhotos("1.jpg", "2.jpg", "3.jpg", "4.jpg");
  expect(await screen.findByRole("alert")).toHaveTextContent("at most 3 pages");
  expect(screen.getByText("3 of 3 pages")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Take a photo" })).toBeDisabled();
});

it("warns up front when the server only accepts test letters, until test data is ticked", async () => {
  setup({ ...META, provider_allows_real_letters: false });
  expect(await screen.findByText(/test letters only/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("checkbox", { name: /This is test data/ }));
  expect(screen.queryByText(/test letters only/)).not.toBeInTheDocument();
});

it("shows no such warning when real letters are allowed", async () => {
  setup();
  await screen.findByText("0 of 10 pages");
  expect(screen.queryByText(/test letters only/)).not.toBeInTheDocument();
});

it("sends the prepared pages in order with the test-data flag, then opens the letter", async () => {
  setup();
  vi.mocked(uploadLetter).mockResolvedValue({ id: "new-id" });
  await addPhotos("a.jpg", "b.jpg");
  await userEvent.click(screen.getByRole("checkbox", { name: /This is test data/ }));
  await userEvent.click(screen.getByRole("button", { name: "Send letter (2 pages)" }));
  expect(await screen.findByRole("heading", { name: "Reading your letter…" })).toBeInTheDocument();
  expect(shrinkImage).toHaveBeenCalledTimes(2);
  const [blobs, synthetic] = vi.mocked(uploadLetter).mock.calls[0]!;
  expect(blobs).toHaveLength(2);
  expect(synthetic).toBe(true);
});

it("shows upload progress while sending", async () => {
  setup();
  let finish!: (v: { id: string }) => void;
  vi.mocked(uploadLetter).mockImplementation((_b, _s, onProgress) => {
    onProgress(0.5);
    return new Promise((resolve) => (finish = resolve));
  });
  await addPhotos("a.jpg");
  await userEvent.click(screen.getByRole("button", { name: /Send letter/ }));
  const bar = await screen.findByLabelText("Upload progress");
  expect(bar).toHaveAttribute("value", "50");
  expect(screen.getByRole("button", { name: /Send letter/ })).toBeDisabled();
  finish({ id: "new-id" });
  await screen.findByRole("heading", { name: "Reading your letter…" });
});

it("keeps the pages and explains what went wrong when the server refuses", async () => {
  setup();
  vi.mocked(uploadLetter).mockRejectedValue(new UploadError(415, "page 2: only JPEG and PNG images are supported"));
  await addPhotos("a.jpg", "b.jpg");
  await userEvent.click(screen.getByRole("button", { name: /Send letter/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("page 2: only JPEG and PNG images are supported");
  expect(screen.getByAltText("Page 2")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Send letter/ })).toBeEnabled();
});

it("offers the existing letter when the pages were already uploaded, and can upload anyway", async () => {
  setup();
  vi.mocked(uploadLetter).mockRejectedValueOnce(new UploadError(409, "", "doc-7"));
  await addPhotos("a.jpg");
  await userEvent.click(screen.getByRole("button", { name: /Send letter/ }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("You already uploaded these exact pages");
  expect(screen.getByRole("link", { name: "Open that letter" })).toHaveAttribute("href", "/documents/doc-7");
  vi.mocked(uploadLetter).mockResolvedValue({ id: "new-id" });
  await userEvent.click(screen.getByRole("button", { name: "Upload again anyway" }));
  await waitFor(() => expect(uploadLetter).toHaveBeenCalledTimes(2));
  expect(vi.mocked(uploadLetter).mock.calls[1]![3]).toBe(true);
});

it("reports a photo the browser cannot read", async () => {
  setup();
  vi.mocked(shrinkImage).mockRejectedValueOnce(new Error('Could not read "x.heic". Try taking the photo again.'));
  await addPhotos("x.jpg");
  await userEvent.click(screen.getByRole("button", { name: /Send letter/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent('Could not read "x.heic"');
  expect(uploadLetter).not.toHaveBeenCalled();
});


describe("photos shared into the app from another app", () => {
  it("picks up the shared photos as the first pages, once", async () => {
    vi.mocked(takeSharedPhotos).mockResolvedValueOnce([photo("shared-1.jpg"), photo("shared-2.jpg")]);
    setup(META, "/add?shared=2");
    expect(await screen.findByAltText("Page 2")).toBeInTheDocument();
    expect(screen.getByText("2 of 10 pages")).toBeInTheDocument();
    expect(takeSharedPhotos).toHaveBeenCalledTimes(1);
    await userEvent.upload(await screen.findByTestId("gallery-input"), photo("extra.jpg")); // more can still be added
    expect(await screen.findByText("3 of 10 pages")).toBeInTheDocument();
    expect(takeSharedPhotos).toHaveBeenCalledTimes(1); // the share is not re-read when the address no longer asks for it
  });

  it("does not look for shared photos on an ordinary visit", async () => {
    vi.mocked(takeSharedPhotos).mockClear();
    setup();
    await screen.findByText("0 of 10 pages");
    expect(takeSharedPhotos).not.toHaveBeenCalled();
  });

  it("respects the page limit for shared photos too", async () => {
    vi.mocked(takeSharedPhotos).mockResolvedValueOnce(["1", "2", "3", "4"].map((n) => photo(`${n}.jpg`)));
    setup({ ...META, max_pages: 3 }, "/add?shared=4");
    expect(await screen.findByRole("alert")).toHaveTextContent("at most 3 pages");
    expect(screen.getByText("3 of 3 pages")).toBeInTheDocument();
  });
});
