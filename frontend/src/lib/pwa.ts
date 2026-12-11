import { useEffect, useState } from "react";

/** Register the service worker (production builds, secure pages only: browsers refuse it on plain http, which is fine). */
export function registerServiceWorker() {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/app/sw.js", { scope: "/app/" }).catch(() => {
      /* the app works without it; it just cannot start offline or receive shared photos */
    });
  });
}

/** Whether the browser currently has a network connection. */
export function useOnline(): boolean {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  return online;
}

type InstallEvent = Event & { prompt: () => Promise<void> };

/** Chrome offers "install" through an event it fires when the app qualifies; keep it so a button can trigger it later. */
export function useInstallPrompt() {
  const [event, setEvent] = useState<InstallEvent | null>(null);
  useEffect(() => {
    const capture = (e: Event) => {
      e.preventDefault(); // stop the browser's own mini-bar, we show our own button
      setEvent(e as InstallEvent);
    };
    const installed = () => setEvent(null);
    window.addEventListener("beforeinstallprompt", capture);
    window.addEventListener("appinstalled", installed);
    return () => {
      window.removeEventListener("beforeinstallprompt", capture);
      window.removeEventListener("appinstalled", installed);
    };
  }, []);
  return {
    canInstall: event !== null,
    install: async () => {
      if (!event) return;
      await event.prompt();
      setEvent(null);
    },
  };
}

/** Show the unread count on the installed app's icon, where the platform supports it. */
export function useAppBadge(count: number) {
  useEffect(() => {
    const nav = navigator as Navigator & { setAppBadge?: (n: number) => Promise<void>; clearAppBadge?: () => Promise<void> };
    const done = count > 0 ? nav.setAppBadge?.(count) : nav.clearAppBadge?.();
    done?.catch(() => {});
  }, [count]);
}

/** Running as an installed app rather than in a browser tab. */
export const isInstalled = () => window.matchMedia?.("(display-mode: standalone)").matches ?? false;
