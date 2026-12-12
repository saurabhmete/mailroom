import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { api, type components } from "../api/client";
import { Alert, Button, PageHeader, Spinner } from "../components/ui";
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
    <div className="space-y-5">
      <PageHeader
        title="Alerts"
        lede={list.isSuccess ? (unread > 0 ? `${unread} unread.` : "You are up to date.") : undefined}
        action={
          unread > 0 ? (
            <Button variant="secondary" className="min-h-10" busy={markAll.isPending} onClick={() => markAll.mutate()}>
              Mark all read
            </Button>
          ) : undefined
        }
      />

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
        <div className="px-1 py-10">
          <p className="font-serif text-xl">No alerts.</p>
          <p className="mt-1 max-w-sm text-ink-2">Reminders about your deadlines will appear here.</p>
        </div>
      )}

      {items.length > 0 && (
        <ul className="group">
          {items.map((item) => (
            <li key={item.id}>
              <button onClick={() => open(item)} className="flex w-full gap-3 px-4 py-3.5 text-left transition-colors hover:bg-sunken/60">
                <span className={`mt-2 size-2 shrink-0 rounded-full ${item.read_at ? "bg-transparent" : item.priority === "high" ? "bg-danger" : "bg-accent"}`} aria-hidden />
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline justify-between gap-3">
                    <span className={item.read_at ? "font-normal text-ink-2" : "font-semibold"}>
                      {!item.read_at && (
                        <>
                          <span className="sr-only">Unread:</span>{" "}
                        </>
                      )}
                      {item.title}
                    </span>
                    <span className="num shrink-0 text-[0.8125rem] text-ink-3">{timeAgo(item.created_at)}</span>
                  </span>
                  <span className="mt-0.5 block text-sm text-ink-2">{item.body}</span>
                  {item.document_id && <span className="mt-1.5 block text-[0.8125rem] font-medium text-accent">Open the letter →</span>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
