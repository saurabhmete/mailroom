import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { api, type Me } from "../api/client";
import { useMe } from "../auth";
import { Alert, Button, Field } from "../components/ui";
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
    <div className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-between px-6 py-12 md:max-w-md md:justify-center md:gap-14">
      <div>
        <h1 className="font-serif text-[2.5rem] font-medium leading-none tracking-[-0.02em]">Mailroom</h1>
        <p className="mt-4 max-w-[17rem] text-[1.0625rem] leading-snug text-ink-2">
          Photograph a letter. Mailroom reads it, finds the deadlines and keeps track of what it costs.
        </p>
      </div>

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
        <p className="pt-2 text-[0.8125rem] text-ink-3">Self-hosted: your letters stay on your own server.</p>
      </form>
    </div>
  );
}
