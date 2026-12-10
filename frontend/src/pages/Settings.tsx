import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api, type Me } from "../api/client";
import { useMe } from "../auth";
import { Button, Card } from "../components/ui";

export function Settings() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);

  async function signOut() {
    setBusy(true);
    try {
      await api.POST("/auth/logout");
    } finally {
      queryClient.clear(); // nothing from this person may linger in memory for the next one
      queryClient.setQueryData<Me | null>(["me"], null);
      navigate("/login", { replace: true });
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Settings</h1>
      <Card className="space-y-1">
        <p className="font-semibold">{me?.display_name}</p>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          @{me?.username} · {me?.role === "admin" ? "administrator" : "member"}
        </p>
      </Card>
      <Card className="flex flex-col gap-3">
        <Link to="/change-password" className="font-medium text-brand-700 dark:text-brand-500">
          Change password
        </Link>
        <Button variant="secondary" onClick={signOut} busy={busy}>
          Sign out
        </Button>
      </Card>
    </div>
  );
}
