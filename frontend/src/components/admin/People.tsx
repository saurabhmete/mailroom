import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api, detailOf, type components } from "../../api/client";
import { useMe } from "../../auth";
import { timeAgo } from "../../lib/labels";
import { Alert, Button, Card, Field, Select, Spinner } from "../ui";
import { TemporaryPassword } from "./TemporaryPassword";

type Person = components["schemas"]["AdminUserOut"];
type Handed = { who: string; password: string };

class Problem extends Error {}

export function People() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const [handed, setHanded] = useState<Handed | null>(null);
  const [adding, setAdding] = useState(false);

  const users = useQuery({
    queryKey: ["admin", "users"],
    queryFn: async () => {
      const { data } = await api.GET("/admin/users");
      if (!data) throw new Problem("Could not load the people.");
      return data;
    },
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["admin"] });

  const change = useMutation({
    mutationFn: async ({ id, body }: { id: string; body: { role?: "admin" | "user"; is_active?: boolean } }) => {
      const { error, response } = await api.PATCH("/admin/users/{user_id}", { params: { path: { user_id: id } }, body });
      if (!response.ok) throw new Problem(detailOf(error) ?? "That change was refused.");
    },
    onSuccess: refresh,
  });
  const reset = useMutation({
    mutationFn: async (person: Person) => {
      const { data, error } = await api.POST("/admin/users/{user_id}/reset-password", { params: { path: { user_id: person.id } }, body: {} });
      if (!data) throw new Problem(detailOf(error) ?? "Could not reset the password.");
      return { who: person.display_name, password: data.temporary_password };
    },
    onSuccess: (result) => {
      setHanded(result);
      return refresh();
    },
  });
  const remove = useMutation({
    mutationFn: async (person: Person) => {
      const { response, error } = await api.DELETE("/admin/users/{user_id}", {
        params: { path: { user_id: person.id }, query: { confirm: person.username } },
      });
      if (!response.ok) throw new Problem(detailOf(error) ?? "Could not delete this account.");
    },
    onSuccess: refresh,
  });

  const problem = (change.error ?? reset.error ?? remove.error) as Error | null;

  return (
    <div className="space-y-4">
      {handed && <TemporaryPassword who={handed.who} password={handed.password} onDone={() => setHanded(null)} />}
      {problem && <Alert>{problem.message}</Alert>}

      {!adding ? (
        <Button onClick={() => setAdding(true)}>Add a person</Button>
      ) : (
        <AddPerson
          onCancel={() => setAdding(false)}
          onCreated={(result) => {
            setAdding(false);
            if (result) setHanded(result);
            void refresh();
          }}
        />
      )}

      {users.isPending && <Spinner label="Loading people" />}
      {users.isError && <Alert>Could not load the people.</Alert>}
      <ul className="space-y-3">
        {users.data?.map((person) => (
          <li key={person.id}>
            <PersonCard
              person={person}
              isMe={person.id === me?.id}
              busy={change.isPending || reset.isPending || remove.isPending}
              onRole={() => change.mutate({ id: person.id, body: { role: person.role === "admin" ? "user" : "admin" } })}
              onActive={() => change.mutate({ id: person.id, body: { is_active: !person.is_active } })}
              onReset={() => reset.mutate(person)}
              onDelete={() => remove.mutate(person)}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function AddPerson({ onCancel, onCreated }: { onCancel: () => void; onCreated: (handed: Handed | null) => void }) {
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<"user" | "admin">("user");
  const [password, setPassword] = useState("");
  const create = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/admin/users", {
        body: { username: username.trim(), display_name: displayName.trim() || null, role, password: password || null },
      });
      if (!data) throw new Problem(detailOf(error) ?? "Could not create the account.");
      return data;
    },
    onSuccess: (created) => onCreated(created.temporary_password ? { who: created.display_name, password: created.temporary_password } : null),
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }
  return (
    <Card>
      <form onSubmit={submit} className="space-y-3">
        <h2 className="font-semibold">Add a person</h2>
        <Field label="Username" autoCapitalize="none" autoCorrect="off" value={username} onChange={(e) => setUsername(e.target.value)} required hint="3-32 letters, digits, dots, dashes or underscores." />
        <Field label="Display name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
        <Select label="Role" value={role} onChange={(e) => setRole(e.target.value as "user" | "admin")} hint="Administrators manage people. They cannot read other people's letters.">
          <option value="user">Member</option>
          <option value="admin">Administrator</option>
        </Select>
        <Field label="Initial password" type="text" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} hint="Leave empty to generate a random one. Either way they must change it at first sign-in." />
        {create.isError && <Alert>{create.error.message}</Alert>}
        <div className="flex gap-3">
          <Button type="button" variant="secondary" className="flex-1" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="submit" className="flex-1" busy={create.isPending}>
            Create account
          </Button>
        </div>
      </form>
    </Card>
  );
}

function PersonCard(props: {
  person: Person;
  isMe: boolean;
  busy: boolean;
  onRole: () => void;
  onActive: () => void;
  onReset: () => void;
  onDelete: () => void;
}) {
  const { person, isMe, busy } = props;
  const [deleting, setDeleting] = useState(false);
  const [typed, setTyped] = useState("");
  return (
    <Card className="space-y-3 !p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate font-semibold">
            {person.display_name} {isMe && <span className="text-sm font-normal text-slate-500">(you)</span>}
          </p>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            @{person.username} · {person.document_count} {person.document_count === 1 ? "letter" : "letters"} ·{" "}
            {person.last_login_at ? `signed in ${timeAgo(person.last_login_at)}` : "never signed in"}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1 text-xs font-semibold">
          <span className="rounded-full bg-slate-200 px-2 py-0.5 dark:bg-slate-800">{person.role === "admin" ? "Administrator" : "Member"}</span>
          {!person.is_active && <span className="rounded-full bg-red-100 px-2 py-0.5 text-red-900 dark:bg-red-950 dark:text-red-200">Inactive</span>}
          {person.must_change_password && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-amber-900 dark:bg-amber-950 dark:text-amber-200">Temporary password</span>}
        </div>
      </div>

      {!deleting ? (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" className="min-h-10" disabled={busy || isMe} onClick={props.onRole}>
            {person.role === "admin" ? "Make member" : "Make administrator"}
          </Button>
          <Button variant="secondary" className="min-h-10" disabled={busy || isMe} onClick={props.onActive}>
            {person.is_active ? "Deactivate" : "Reactivate"}
          </Button>
          <Button variant="secondary" className="min-h-10" disabled={busy} onClick={props.onReset}>
            Reset password
          </Button>
          <Button variant="secondary" className="min-h-10" disabled={busy || isMe} onClick={() => setDeleting(true)}>
            Delete
          </Button>
        </div>
      ) : (
        <div className="space-y-2 rounded-xl border border-red-300 p-3 dark:border-red-800">
          <p className="text-sm">
            This deletes <strong>{person.display_name}</strong>, all {person.document_count} of their letters, their page images,
            deadlines and alerts. It cannot be undone. Type <strong>{person.username}</strong> to confirm.
          </p>
          <Field label="Username to confirm" value={typed} onChange={(e) => setTyped(e.target.value)} autoCapitalize="none" autoCorrect="off" />
          <div className="flex gap-2">
            <Button variant="secondary" className="min-h-10 flex-1" onClick={() => (setDeleting(false), setTyped(""))}>
              Cancel
            </Button>
            <Button variant="danger" className="min-h-10 flex-1" disabled={typed.trim().toLowerCase() !== person.username || busy} onClick={props.onDelete}>
              Delete everything
            </Button>
          </div>
        </div>
      )}
      {isMe && <p className="text-xs text-slate-500">You cannot demote, deactivate or delete yourself. Ask another administrator.</p>}
    </Card>
  );
}
