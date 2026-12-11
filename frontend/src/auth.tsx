import { useQuery } from "@tanstack/react-query";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import { api, type Me } from "./api/client";
import { Button, Card, Spinner } from "./components/ui";
import { useOnline } from "./lib/pwa";

/** Who is logged in: the user, or null when nobody is. Cached; login/logout write the result straight into the cache. */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async (): Promise<Me | null> => {
      const { data, response } = await api.GET("/auth/me");
      if (response.status === 401) return null;
      if (!data) throw new Error(`Unexpected answer ${response.status} from /auth/me`);
      return data;
    },
    staleTime: 60_000,
    retry: false,
  });
}

/**
 * Wraps every screen that needs a login. Nobody logged in goes to /login (and comes back afterwards); someone who
 * still has a temporary password is held at /change-password, mirroring the API, which refuses everything else (403).
 */
export function RequireAuth() {
  const { data: me, isPending, isError, refetch, isFetching } = useMe();
  const location = useLocation();

  if (isPending) return <Spinner label="Loading" fullScreen />;
  // Failing to ask "who am I?" is not the same as "nobody is signed in": with no signal, or the server down, sending the
  // person to the sign-in screen would be wrong. Say what is happening instead.
  if (isError) return <Unreachable busy={isFetching} onRetry={() => void refetch()} />;
  if (!me) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (me.must_change_password && location.pathname !== "/change-password") {
    return <Navigate to="/change-password" replace />;
  }
  return <Outlet />;
}

function Unreachable({ onRetry, busy }: { onRetry: () => void; busy: boolean }) {
  const online = useOnline();
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-center px-4 py-10">
      <Card className="space-y-3 text-center">
        <h1 className="text-xl font-bold">Can&rsquo;t reach Mailroom</h1>
        <p className="text-slate-600 dark:text-slate-300">
          {online
            ? "The server did not answer. It may be restarting. Try again in a moment, and tell your administrator if it keeps happening."
            : "You seem to be offline. Your letters are not stored on this device, so reconnect to see them."}
        </p>
        <Button onClick={onRetry} busy={busy}>
          Try again
        </Button>
      </Card>
    </div>
  );
}
