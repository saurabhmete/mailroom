import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api, detailOf, type Me } from "../api/client";
import { useMe } from "../auth";
import { isInstalled, useInstallPrompt } from "../lib/pwa";
import { Alert, Button, Card, Field } from "../components/ui";

export function Settings() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState<string | null>(null);
  const [confirmingAll, setConfirmingAll] = useState(false);
  const { canInstall, install } = useInstallPrompt();
  const shownName = name ?? me?.display_name ?? "";

  const meta = useQuery({
    queryKey: ["meta"],
    queryFn: async () => (await api.GET("/meta")).data ?? null,
    staleTime: 5 * 60_000,
  });

  const rename = useMutation({
    mutationFn: async (display_name: string) => {
      const { data, error } = await api.PATCH("/auth/me", { body: { display_name } });
      if (!data) throw new Error(detailOf(error) ?? "Could not save your name.");
      return data;
    },
    onSuccess: (updated) => {
      queryClient.setQueryData<Me | null>(["me"], updated);
      setName(null);
    },
  });

  /** Whatever way the session ends, nothing from this person may stay in memory for the next one. */
  const leave = () => {
    queryClient.clear();
    queryClient.setQueryData<Me | null>(["me"], null);
    // CacheStorage exists only on secure (HTTPS) pages; on plain HTTP the name is not even defined.
    if (typeof caches !== "undefined") void caches.delete("shared-photos");
    navigate("/login", { replace: true });
  };
  const signOut = useMutation({
    mutationFn: async () => void (await api.POST("/auth/logout")),
    onSettled: leave,
  });
  const signOutEverywhere = useMutation({
    mutationFn: async () => {
      const { response } = await api.POST("/auth/logout-all");
      if (!response.ok) throw new Error("Could not sign out everywhere. Please try again.");
    },
    onSuccess: leave,
  });

  function saveName(event: FormEvent) {
    event.preventDefault();
    if (shownName.trim()) rename.mutate(shownName.trim());
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Settings</h1>

      <Card>
        <form onSubmit={saveName} className="space-y-3">
          <h2 className="font-semibold">Your name</h2>
          <Field label="Display name" value={shownName} onChange={(e) => setName(e.target.value)} maxLength={100} required />
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Signed in as <strong>@{me?.username}</strong> · {me?.role === "admin" ? "administrator" : "member"}. Your username and role are
            changed by an administrator.
          </p>
          {rename.isError && <Alert>{rename.error.message}</Alert>}
          <Button type="submit" busy={rename.isPending} disabled={name === null || !name.trim() || name.trim() === me?.display_name}>
            Save name
          </Button>
        </form>
      </Card>

      <Card className="space-y-3">
        <h2 className="font-semibold">Security</h2>
        <Link to="/change-password" className="block font-medium text-brand-700 dark:text-brand-500">
          Change password
        </Link>
        {!confirmingAll ? (
          <Button variant="secondary" onClick={() => setConfirmingAll(true)}>
            Sign out on all devices
          </Button>
        ) : (
          <div className="space-y-2">
            <p className="text-sm">This ends every sign-in of your account, on this phone and everywhere else. You will need to sign in again.</p>
            <div className="flex gap-3">
              <Button variant="secondary" className="flex-1" onClick={() => setConfirmingAll(false)}>
                Cancel
              </Button>
              <Button variant="danger" className="flex-1" busy={signOutEverywhere.isPending} onClick={() => signOutEverywhere.mutate()}>
                Sign out everywhere
              </Button>
            </div>
            {signOutEverywhere.isError && <Alert>{signOutEverywhere.error.message}</Alert>}
          </div>
        )}
        <Button variant="secondary" busy={signOut.isPending} onClick={() => signOut.mutate()}>
          Sign out
        </Button>
      </Card>

      {!isInstalled() && (
        <Card className="space-y-2">
          <h2 className="font-semibold">Install the app</h2>
          {canInstall ? (
            <>
              <p className="text-sm text-slate-600 dark:text-slate-300">
                Put Mailroom on your home screen. It opens like an app, shows unread alerts on its icon, and you can share photos to it
                from your gallery.
              </p>
              <Button onClick={() => void install()}>Install Mailroom</Button>
            </>
          ) : window.isSecureContext ? (
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Use your browser&rsquo;s menu and choose &ldquo;Add to Home screen&rdquo; or &ldquo;Install app&rdquo;.
            </p>
          ) : (
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Installing needs a secure (https) address. This page was opened over plain http, so the browser will not offer it.
            </p>
          )}
        </Card>
      )}

      {meta.data && (
        <Card className="space-y-1">
          <h2 className="font-semibold">About this server</h2>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {meta.data.provider_allows_real_letters
              ? "Real letters are accepted: the reading service is set up for private documents."
              : "Only test letters are accepted right now: the reading service is not cleared for private documents."}
          </p>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            A letter can have up to {meta.data.max_pages} pages.
          </p>
        </Card>
      )}
    </div>
  );
}
