import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { json, mockApi, renderApp, USER } from "./test-utils";

const META = { max_pages: 10, max_upload_bytes: 1, provider_allows_real_letters: true };

function setup(unread = 0) {
  mockApi({
    "GET /auth/me": () => json(USER),
    "GET /meta": () => json(META),
    "GET /notifications": () => json({ items: [], unread_count: unread }),
  });
}

const setSecure = (value: boolean) => Object.defineProperty(window, "isSecureContext", { value, configurable: true });
const setStandalone = (matches: boolean) =>
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("standalone") ? matches : false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));

afterEach(() => setSecure(true));

describe("offline", () => {
  it("tells people when the connection is gone, and removes the notice when it returns", async () => {
    setup();
    renderApp("/settings");
    await screen.findByRole("heading", { name: "Settings" });
    expect(screen.queryByText(/You are offline/)).not.toBeInTheDocument();
    act(() => void window.dispatchEvent(new Event("offline")));
    expect(await screen.findByRole("status")).toHaveTextContent(/You are offline.*nothing can be saved/);
    act(() => void window.dispatchEvent(new Event("online")));
    await waitFor(() => expect(screen.queryByText(/You are offline/)).not.toBeInTheDocument());
  });

  it("notices at start-up when there is no connection", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    setup();
    renderApp("/settings");
    expect(await screen.findByText(/You are offline/)).toBeInTheDocument();
    vi.restoreAllMocks();
  });
});

describe("the badge on the installed app's icon", () => {
  const badge = () => {
    const setAppBadge = vi.fn(async () => {});
    const clearAppBadge = vi.fn(async () => {});
    Object.assign(navigator, { setAppBadge, clearAppBadge });
    return { setAppBadge, clearAppBadge };
  };

  it("shows the number of unread alerts", async () => {
    const b = badge();
    setup(3);
    renderApp("/settings");
    await waitFor(() => expect(b.setAppBadge).toHaveBeenCalledWith(3));
  });

  it("is cleared when everything has been read", async () => {
    const b = badge();
    setup(0);
    renderApp("/settings");
    await waitFor(() => expect(b.clearAppBadge).toHaveBeenCalled());
    expect(b.setAppBadge).not.toHaveBeenCalled();
  });
});

describe("installing", () => {
  it("offers a button once the browser says the app can be installed, and uses the browser's own prompt", async () => {
    setup();
    renderApp("/settings");
    await screen.findByText("Install the app");
    expect(screen.queryByRole("button", { name: "Install Mailroom" })).not.toBeInTheDocument();

    const prompt = vi.fn(async () => {});
    const event = Object.assign(new Event("beforeinstallprompt", { cancelable: true }), { prompt });
    act(() => void window.dispatchEvent(event));
    expect(event.defaultPrevented).toBe(true); // our button replaces the browser's own banner
    await userEvent.click(await screen.findByRole("button", { name: "Install Mailroom" }));
    expect(prompt).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.queryByRole("button", { name: "Install Mailroom" })).not.toBeInTheDocument());
  });

  it("removes the offer once the app has been installed", async () => {
    setup();
    renderApp("/settings");
    await screen.findByText("Install the app");
    act(() => void window.dispatchEvent(Object.assign(new Event("beforeinstallprompt", { cancelable: true }), { prompt: vi.fn() })));
    await screen.findByRole("button", { name: "Install Mailroom" });
    act(() => void window.dispatchEvent(new Event("appinstalled")));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Install Mailroom" })).not.toBeInTheDocument());
  });

  it("explains how to install by hand when the browser has not offered it", async () => {
    setSecure(true);
    setup();
    renderApp("/settings");
    expect(await screen.findByText(/Add to Home screen/)).toBeInTheDocument();
  });

  it("explains that a plain-http address cannot be installed", async () => {
    setSecure(false);
    setup();
    renderApp("/settings");
    expect(await screen.findByText(/needs a secure \(https\) address/)).toBeInTheDocument();
  });

  it("says nothing about installing when already running as the installed app", async () => {
    setStandalone(true);
    setup();
    renderApp("/settings");
    await screen.findByRole("heading", { name: "Settings" });
    expect(screen.queryByText("Install the app")).not.toBeInTheDocument();
  });
});
