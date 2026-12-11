import { useQuery } from "@tanstack/react-query";

import { api } from "../api/client";

/** How many notifications are unread, for the badge. Refreshed every minute, and whenever the app regains focus. */
export function useUnreadCount() {
  return useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: async () => (await api.GET("/notifications", { params: { query: { unread: true, limit: 1 } } })).data?.unread_count ?? 0,
    refetchInterval: 60_000,
  });
}
