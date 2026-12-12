import { NavLink, Outlet } from "react-router-dom";

import { useMe } from "../auth";
import { useUnreadCount } from "../lib/notifications";
import { useAppBadge, useOnline } from "../lib/pwa";
import { Alert, cx } from "./ui";

/** One hand-drawn set: 1.6 stroke, round caps, 24 grid. Kept small and plain on purpose. */
const glyph = (d: string) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" className="size-[1.375rem]" aria-hidden>
    <path d={d} />
  </svg>
);
const ICON = {
  inbox: glyph("M3.5 6.5h17v11h-17Z M3.75 7.25 12 13l8.25-5.75"),
  due: glyph("M4.5 5.5h15v14h-15Z M4.5 9.5h15 M8.5 3.5v3 M15.5 3.5v3 M9 14l2 2 4-4"),
  add: glyph("M12 5.5v13 M5.5 12h13"),
  costs: glyph("M5.5 19.5V13 M12 19.5V5.5 M18.5 19.5v-9"),
  alerts: glyph("M6.5 16.5V11a5.5 5.5 0 0 1 11 0v5.5l1.5 1.5h-14Z M10 20.5h4"),
  admin: glyph("M12 3.5 19 6v5.5c0 4-2.8 7-7 9-4.2-2-7-5-7-9V6Z"),
};

const ITEMS = [
  { to: "/", label: "Inbox", end: true, icon: ICON.inbox },
  { to: "/due", label: "Due", end: false, icon: ICON.due },
  { to: "/add", label: "Add", end: false, icon: ICON.add },
  { to: "/costs", label: "Costs", end: false, icon: ICON.costs },
  { to: "/alerts", label: "Alerts", end: false, icon: ICON.alerts },
];

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("") || "?";

/** Page frame: a tab bar on phones (Add is the raised centre button, because photographing a letter is the main job),
 *  a sidebar from tablet width up. */
export function Avatar({ className = "" }: { className?: string }) {
  const { data: me } = useMe();
  return (
    <NavLink to="/settings" aria-label="Settings" className={cx("grid size-9 place-items-center rounded-full bg-sunken text-xs font-semibold text-ink-2 ring-1 ring-line", className)}>
      {initials(me?.display_name || me?.username || "")}
    </NavLink>
  );
}

export function Shell() {
  const { data: me } = useMe();
  const unread = useUnreadCount().data ?? 0;
  const online = useOnline();
  useAppBadge(unread);
  const name = me?.display_name || me?.username || "";

  // One element is both the phone tab and the desktop sidebar row; no class sets `display` twice, so nothing fights.
  const itemClass = (isActive: boolean, isAdd: boolean) =>
    cx(
      "flex flex-1 flex-col items-center gap-0.5 pb-1 pt-2 text-[0.6875rem] font-medium transition-colors",
      "md:flex-none md:flex-row md:gap-3 md:rounded-[var(--radius-control)] md:px-3 md:py-2 md:text-[0.9375rem]",
      isAdd
        ? "text-ink md:mb-3 md:bg-ink md:text-canvas md:hover:opacity-90"
        : isActive
          ? "text-ink md:bg-sunken"
          : "text-ink-3 hover:text-ink md:text-ink-2 md:hover:bg-sunken/60",
    );
  const adminClass = ({ isActive }: { isActive: boolean }) =>
    cx(
      "hidden items-center gap-3 rounded-[var(--radius-control)] px-3 py-2 text-[0.9375rem] font-medium transition-colors md:flex",
      isActive ? "bg-sunken text-ink" : "text-ink-2 hover:bg-sunken/60",
    );

  return (
    <div className="min-h-dvh md:flex">
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-10 flex items-end border-t border-line bg-canvas/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:static md:w-60 md:shrink-0 md:flex-col md:items-stretch md:gap-0.5 md:border-r md:border-t-0 md:bg-canvas md:px-4 md:py-6"
      >
        <div className="hidden px-3 pb-5 font-serif text-[1.375rem] font-medium tracking-[-0.01em] md:block">
          Mailroom
        </div>
        {ITEMS.map((item) => {
          const isAdd = item.to === "/add";
          return (
            <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => itemClass(isActive, isAdd)}>
              {isAdd ? (
                <>
                  <span className="grid size-11 -translate-y-1.5 place-items-center rounded-full bg-ink text-canvas md:size-auto md:translate-y-0 md:bg-transparent">{item.icon}</span>
                  <span className="-mt-1.5 md:mt-0">{item.label}</span>
                </>
              ) : (
                <>
                  <span className="relative">
                    {item.icon}
                    {item.to === "/alerts" && unread > 0 && (
                      <span aria-label={`${unread} unread`} className="absolute -right-2 -top-1.5 grid min-w-4 place-items-center rounded-full bg-danger px-1 text-[0.625rem] font-bold leading-4 text-canvas">
                        {unread > 9 ? "9+" : unread}
                      </span>
                    )}
                  </span>
                  <span>{item.label}</span>
                </>
              )}
            </NavLink>
          );
        })}
        {me?.role === "admin" && (
          <NavLink to="/admin" className={adminClass}>
            {ICON.admin}
            <span>Admin</span>
          </NavLink>
        )}
        <div className="hidden flex-1 md:block" />
        <NavLink to="/settings" aria-label="Settings" className={({ isActive }) => cx("hidden items-center gap-3 rounded-[var(--radius-control)] px-3 py-2 md:flex", isActive ? "bg-sunken" : "hover:bg-sunken/60")}>
          <span className="grid size-8 place-items-center rounded-full bg-sunken text-xs font-semibold text-ink-2 ring-1 ring-line">{initials(name)}</span>
          <span className="min-w-0 text-left">
            <span className="block truncate text-sm font-medium">{name}</span>
            <span className="block text-xs text-ink-3">Settings</span>
          </span>
        </NavLink>
      </nav>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 pb-28 pt-7 md:px-10 md:pb-12 md:pt-10">
        {!online && (
          <div className="mb-4">
            <Alert tone="warn">You are offline. What you see may be out of date, and nothing can be saved or sent until you are back online.</Alert>
          </div>
        )}
        <div className="fade-in">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
