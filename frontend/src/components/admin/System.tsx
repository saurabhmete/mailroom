import { useQuery } from "@tanstack/react-query";

import { api } from "../../api/client";
import { timeAgo } from "../../lib/labels";
import { Alert, Card, Spinner } from "../ui";

/** The one signal that tells a working system from a silently broken one: reminders that are due but not delivered. */
export function System() {
  const status = useQuery({
    queryKey: ["admin", "status"],
    queryFn: async () => {
      const { data } = await api.GET("/admin/status");
      if (!data) throw new Error("Could not load the status.");
      return data;
    },
    refetchInterval: 60_000,
  });
  if (status.isPending) return <Spinner label="Checking" />;
  if (status.isError) return <Alert>Could not load the status.</Alert>;
  const { reminders_overdue: overdue, oldest_overdue_since: since } = status.data;
  return overdue > 0 ? (
    <Alert>
      <strong>
        {overdue} {overdue === 1 ? "reminder is" : "reminders are"} due but not delivered
      </strong>
      {since && ` (the oldest since ${timeAgo(since)})`}. The background worker may have stopped. Check the server.
    </Alert>
  ) : (
    <Card>
      <p className="font-semibold text-emerald-700 dark:text-emerald-300">Reminders are on schedule.</p>
      <p className="text-sm text-slate-600 dark:text-slate-300">Nothing is waiting to be delivered.</p>
    </Card>
  );
}
