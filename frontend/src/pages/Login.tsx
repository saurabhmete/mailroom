import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { api, type Me } from "../api/client";
import { useMe } from "../auth";
import { Alert, Button, Card, Field } from "../components/ui";
import { retryMessage } from "../lib/format";

export function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  if (me && !me.must_change_password) return <Navigate to="/" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const { data, response } = await api.POST("/auth/login", { body: { username: username.trim(), password } });
      if (response.status === 429) setError(retryMessage(response.headers.get("Retry-After")));
      else if (response.status === 401) setError("Wrong username or password.");
      else if (response.status === 403) setError("The server refused this request. Open Mailroom from its own address.");
      else if (data) {
        queryClient.setQueryData<Me | null>(["me"], data);
        navigate(data.must_change_password ? "/change-password" : from, { replace: true });
      } else setError("Something went wrong. Please try again.");
    } catch {
      setError("Could not reach the server. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-center px-4 py-10">
      <h1 className="mb-1 text-center text-3xl font-bold text-brand-700 dark:text-brand-500">Mailroom</h1>
      <p className="mb-6 text-center text-sm text-slate-500 dark:text-slate-400">Your letters, read and tracked.</p>
      <Card>
        <form onSubmit={submit} className="space-y-4">
          <Field
            label="Username"
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
          <Field
            label="Password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          {error && <Alert>{error}</Alert>}
          <Button type="submit" busy={busy} className="w-full">
            Sign in
          </Button>
        </form>
      </Card>
    </div>
  );
}
