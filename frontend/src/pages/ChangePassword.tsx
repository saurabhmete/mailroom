import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api, detailOf, type Me } from "../api/client";
import { useMe } from "../auth";
import { Alert, Button, Card, Field } from "../components/ui";

const MIN_LENGTH = 12; // keep in step with the server's rule (mailroom/security.py)

export function ChangePassword() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const forced = me?.must_change_password ?? false;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    // Checks that need no server: fail fast, without a round trip.
    if (next.length < MIN_LENGTH) return setError(`The new password must be at least ${MIN_LENGTH} characters.`);
    if (next !== repeat) return setError("The two new passwords do not match.");
    if (next === current) return setError("The new password must differ from the current one.");
    setBusy(true);
    try {
      const { data, response, error: problem } = await api.POST("/auth/change-password", {
        body: { current_password: current, new_password: next },
      });
      if (response.status === 400) setError("Your current password is wrong.");
      else if (response.status === 422) setError(detailOf(problem) ?? "That password is not acceptable.");
      else if (data) {
        queryClient.setQueryData<Me | null>(["me"], data);
        navigate("/", { replace: true });
      } else setError("Something went wrong. Please try again.");
    } catch {
      setError("Could not reach the server. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-center px-4 py-10">
      <h1 className="mb-2 text-2xl font-bold">{forced ? "Choose your own password" : "Change password"}</h1>
      {forced && (
        <div className="mb-4">
          <Alert tone="info">You signed in with a temporary password. Pick a new one to continue.</Alert>
        </div>
      )}
      <Card>
        <form onSubmit={submit} className="space-y-4">
          <Field
            label="Current password"
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            required
          />
          <Field
            label="New password"
            type="password"
            autoComplete="new-password"
            hint={`At least ${MIN_LENGTH} characters. A few random words make a good passphrase.`}
            value={next}
            onChange={(e) => setNext(e.target.value)}
            required
          />
          <Field
            label="Repeat new password"
            type="password"
            autoComplete="new-password"
            value={repeat}
            onChange={(e) => setRepeat(e.target.value)}
            required
          />
          {error && <Alert>{error}</Alert>}
          <div className="flex gap-3">
            {!forced && (
              <Button type="button" variant="secondary" onClick={() => navigate(-1)} className="flex-1">
                Cancel
              </Button>
            )}
            <Button type="submit" busy={busy} className="flex-1">
              Save password
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
