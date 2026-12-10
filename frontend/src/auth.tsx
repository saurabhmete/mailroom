import { useQuery } from "@tanstack/react-query";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import { api, type Me } from "./api/client";
import { Spinner } from "./components/ui";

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
  const { data: me, isPending } = useMe();
  const location = useLocation();

  if (isPending) return <Spinner label="Loading" fullScreen />;
  if (!me) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (me.must_change_password && location.pathname !== "/change-password") {
    return <Navigate to="/change-password" replace />;
  }
  return <Outlet />;
}
