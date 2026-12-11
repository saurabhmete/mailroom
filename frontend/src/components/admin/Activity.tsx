import { useQuery } from "@tanstack/react-query";

import { api } from "../../api/client";
import { timeAgo } from "../../lib/labels";
import { Alert, Card, Spinner } from "../ui";

const ACTIONS: Record<string, string> = {
  login_ok: "Signed in",
  login_failed: "Failed sign-in",
  login_locked: "Locked after failed sign-ins",
  logout_all: "Signed out on all devices",
  password_changed: "Changed their password",
  password_reset: "Password reset",
  user_created: "Account created",
  user_updated: "Account changed",
  user_deleted: "Account deleted",
  orphans_adopted: "Took over unowned letters",
};

/** Sign-ins and account changes, newest first. Never contains passwords or letter content. */
export function Activity() {
  const log = useQuery({
    queryKey: ["admin", "audit"],
    queryFn: async () => {
      const { data } = await api.GET("/admin/audit", { params: { query: { limit: 100 } } });
      if (!data) throw new Error("Could not load the activity.");
      return data;
    },
  });
  if (log.isPending) return <Spinner label="Loading activity" />;
  if (log.isError) return <Alert>Could not load the activity.</Alert>;
  if (log.data.length === 0) return <Card>Nothing has happened yet.</Card>;
  return (
    <ul className="space-y-2">
      {log.data.map((e) => (
        <li key={e.id} className="rounded-xl bg-white p-3 text-sm shadow-sm ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-800">
          <div className="flex justify-between gap-3">
            <span className={`font-semibold ${e.action === "login_failed" || e.action === "login_locked" ? "text-red-700 dark:text-red-300" : ""}`}>
              {ACTIONS[e.action] ?? e.action}
            </span>
            <span className="shrink-0 text-slate-500" title={new Date(e.at).toLocaleString()}>
              {timeAgo(e.at)}
            </span>
          </div>
          <p className="text-slate-600 dark:text-slate-300">
            {e.target ? `@${e.target}` : ""} {e.detail ?? ""}
          </p>
        </li>
      ))}
    </ul>
  );
}
