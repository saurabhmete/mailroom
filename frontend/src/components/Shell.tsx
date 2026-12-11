import { NavLink, Outlet } from "react-router-dom";

import { useMe } from "../auth";
import { useUnreadCount } from "../lib/notifications";
import { useAppBadge, useOnline } from "../lib/pwa";

const icon = (d: string) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="size-6" aria-hidden>
    <path strokeLinecap="round" strokeLinejoin="round" d={d} />
  </svg>
);

const ITEMS = [
  { to: "/", label: "Inbox", end: true, svg: icon("M2.25 13.5h3.86a2.25 2.25 0 0 1 2.012 1.244l.256.512a2.25 2.25 0 0 0 2.013 1.244h3.218a2.25 2.25 0 0 0 2.013-1.244l.256-.512a2.25 2.25 0 0 1 2.013-1.244h3.859M2.25 13.5V6.75A2.25 2.25 0 0 1 4.5 4.5h15a2.25 2.25 0 0 1 2.25 2.25v6.75M2.25 13.5v3.75A2.25 2.25 0 0 0 4.5 19.5h15a2.25 2.25 0 0 0 2.25-2.25V13.5") },
  { to: "/add", label: "Add", end: false, svg: icon("M12 4.5v15m7.5-7.5h-15") },
  { to: "/due", label: "Due", end: false, svg: icon("M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 0 1 2.25-2.25h13.5A2.25 2.25 0 0 1 21 7.5v11.25m-18 0A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75m-18 0v-7.5A2.25 2.25 0 0 1 5.25 9h13.5A2.25 2.25 0 0 1 21 11.25v7.5") },
  { to: "/costs", label: "Costs", end: false, svg: icon("M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 0 1 3 19.875v-6.75ZM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 0 1-1.125-1.125V8.625ZM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 0 1-1.125-1.125V4.125Z") },
  { to: "/alerts", label: "Alerts", end: false, svg: icon("M14.857 17.082a23.848 23.848 0 0 0 5.454-1.31A8.967 8.967 0 0 1 18 9.75V9A6 6 0 0 0 6 9v.75a8.967 8.967 0 0 1-2.312 6.022c1.733.64 3.56 1.085 5.455 1.31m5.714 0a24.255 24.255 0 0 1-5.714 0m5.714 0a3 3 0 1 1-5.714 0") },
  { to: "/settings", label: "Settings", end: false, svg: icon("M10.343 3.94c.09-.542.56-.94 1.11-.94h1.093c.55 0 1.02.398 1.11.94l.149.894c.07.424.384.764.78.93.398.164.855.142 1.205-.108l.737-.527a1.125 1.125 0 0 1 1.45.12l.773.774c.39.389.44 1.002.12 1.45l-.527.737c-.25.35-.272.806-.107 1.204.165.397.505.71.93.78l.893.15c.543.09.94.559.94 1.109v1.094c0 .55-.397 1.02-.94 1.11l-.894.149c-.424.07-.764.383-.929.78-.165.398-.143.854.107 1.204l.527.738c.32.447.269 1.06-.12 1.45l-.774.773a1.125 1.125 0 0 1-1.449.12l-.738-.527c-.35-.25-.806-.272-1.203-.107-.398.165-.71.505-.781.929l-.149.894c-.09.542-.56.94-1.11.94h-1.094c-.55 0-1.019-.398-1.11-.94l-.148-.894c-.071-.424-.384-.764-.781-.93-.398-.164-.854-.142-1.204.108l-.738.527c-.447.32-1.06.269-1.45-.12l-.773-.774a1.125 1.125 0 0 1-.12-1.45l.527-.737c.25-.35.272-.806.108-1.204-.165-.397-.506-.71-.93-.78l-.894-.15c-.542-.09-.94-.56-.94-1.109v-1.094c0-.55.398-1.02.94-1.11l.894-.149c.424-.07.765-.383.93-.78.165-.398.143-.854-.108-1.204l-.526-.738a1.125 1.125 0 0 1 .12-1.45l.773-.773a1.125 1.125 0 0 1 1.45-.12l.737.527c.35.25.807.272 1.204.107.397-.165.71-.505.78-.929l.15-.894Z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z") },
];

const linkClass = ({ isActive }: { isActive: boolean }) =>
  [
    "flex flex-col items-center gap-0.5 rounded-lg px-3 py-1.5 text-xs font-medium md:flex-row md:gap-3 md:px-3 md:py-2 md:text-sm",
    isActive
      ? "text-brand-700 dark:text-brand-500 md:bg-brand-50 md:dark:bg-slate-800"
      : "text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100",
  ].join(" ");

/** Page frame: a bottom tab bar on phones, a sidebar from tablet width up. */
export function Shell() {
  const { data: me } = useMe();
  const unread = useUnreadCount().data ?? 0;
  const online = useOnline();
  useAppBadge(unread);
  return (
    <div className="min-h-dvh md:flex">
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:static md:w-56 md:flex-col md:justify-start md:gap-1 md:border-r md:border-t-0 md:p-4 dark:border-slate-800 dark:bg-slate-900/95"
      >
        <div className="hidden px-3 pb-4 text-lg font-bold text-brand-700 md:block dark:text-brand-500">Mailroom</div>
        {ITEMS.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={linkClass}>
            <span className="relative">
              {item.svg}
              {item.to === "/alerts" && unread > 0 && (
                <span
                  aria-label={`${unread} unread`}
                  className="absolute -right-2 -top-1.5 grid min-w-4 place-items-center rounded-full bg-red-600 px-1 text-[10px] font-bold leading-4 text-white"
                >
                  {unread > 9 ? "9+" : unread}
                </span>
              )}
            </span>
            <span>{item.label}</span>
          </NavLink>
        ))}
        {me?.role === "admin" && (
          <NavLink to="/admin" className={linkClass}>
            {icon("M9 12.75 11.25 15 15 9.75m-3-7.036A11.959 11.959 0 0 1 3.598 6 11.99 11.99 0 0 0 3 9.749c0 5.592 3.824 10.29 9 11.623 5.176-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751h-.152c-3.196 0-6.1-1.248-8.25-3.285Z")}
            <span>Admin</span>
          </NavLink>
        )}
      </nav>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-28 pt-6 md:pb-10">
        {!online && (
          <div role="status" className="mb-4 rounded-lg bg-amber-100 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            You are offline. What you see may be out of date, and nothing can be saved or sent until you are back online.
          </div>
        )}
        <Outlet />
      </main>
    </div>
  );
}
