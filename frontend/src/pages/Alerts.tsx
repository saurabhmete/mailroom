import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { api, type components } from "../api/client";
import { Alert, Button, Card, Spinner } from "../components/ui";
import { timeAgo } from "../lib/labels";

type Item = components["schemas"]["NotificationOut"];

export function Alerts() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const list = useQuery({
    queryKey: ["notifications", "list"],
    queryFn: async () => {
      const { data } = await api.GET("/notifications", { params: { query: { limit: 50 } } });
      if (!data) throw new Error("Could not load alerts.");
      return data;
    },
    refetchInterval: 60_000,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notifications"] });

  const markRead = useMutation({
    mutationFn: async (id: string) => {
      const { response } = await api.POST("/notifications/{notification_id}/read", { params: { path: { notification_id: id } } });
      if (!response.ok) throw new Error("Could not mark it as read.");
    },
    onSuccess: refresh,
  });
  const markAll = useMutation({
    mutationFn: async () => {
      const { response } = await api.POST("/notifications/read-all");
      if (!response.ok) throw new Error("Could not mark them as read.");
    },
    onSuccess: refresh,
  });

  const open = (item: Item) => {
    if (!item.read_at) markRead.mutate(item.id);
    if (item.document_id) navigate(`/documents/${item.document_id}`);
  };

  const items = list.data?.items ?? [];
  const unread = list.data?.unread_count ?? 0;

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Alerts</h1>
        {unread > 0 && (
          <Button variant="secondary" className="min-h-10" busy={markAll.isPending} onClick={() => markAll.mutate()}>
            Mark all read
          </Button>
        )}
      </div>

      {list.isPending && <Spinner label="Loading alerts" />}
      {list.isError && (
        <Alert>
          Could not load alerts.{" "}
          <button className="font-semibold underline" onClick={() => list.refetch()}>
            Try again
          </button>
        </Alert>
      )}
      {(markRead.isError || markAll.isError) && <Alert>Something went wrong. Please try again.</Alert>}
      {list.isSuccess && items.length === 0 && (
        <Card className="text-center">
          <p className="font-semibold">No alerts.</p>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Reminders about your deadlines will appear here.</p>
        </Card>
      )}

      <ul className="space-y-3">
        {items.map((item) => (
          <li key={item.id}>
            <button
              onClick={() => open(item)}
              className={`block w-full rounded-2xl p-4 text-left shadow-sm ring-1 ${
                item.read_at
                  ? "bg-white ring-slate-200 dark:bg-slate-900 dark:ring-slate-800"
                  : item.priority === "high"
                    ? "bg-red-50 ring-red-300 dark:bg-red-950 dark:ring-red-800"
                    : "bg-brand-50 ring-brand-500 dark:bg-slate-800 dark:ring-brand-600"
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <p className={item.read_at ? "font-medium" : "font-bold"}>
                  {!item.read_at && (
                    <>
                      <span className="sr-only">Unread:</span>{" "}
                    </>
                  )}
                  {item.title}
                </p>
                <span className="shrink-0 text-xs text-slate-500">{timeAgo(item.created_at)}</span>
              </div>
              <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">{item.body}</p>
              {item.document_id && <p className="mt-2 text-xs font-semibold text-brand-700 dark:text-brand-500">Open the letter →</p>}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
