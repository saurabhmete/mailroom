import { useState } from "react";

import { Button } from "../ui";

/** A password an administrator hands to someone. Shown once: it is not stored anywhere in readable form. */
export function TemporaryPassword({ who, password, onDone }: { who: string; password: string; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(password);
      setCopied(true);
    } catch {
      setCopied(false); // clipboard blocked: the password is still on screen to read out or type
    }
  }
  return (
    <div role="status" className="space-y-2 rounded-xl bg-amber-50 p-4 ring-1 ring-amber-300 dark:bg-amber-950 dark:ring-amber-800">
      <p className="font-semibold">Temporary password for {who}</p>
      <p className="select-all break-all rounded-lg bg-white px-3 py-2 font-mono text-lg dark:bg-slate-900" data-testid="temporary-password">
        {password}
      </p>
      <p className="text-sm">
        Give it to them now. It is shown <strong>only once</strong>, and they must choose their own password when they sign in.
      </p>
      <div className="flex gap-2">
        <Button variant="secondary" className="min-h-10" onClick={copy}>
          {copied ? "Copied" : "Copy"}
        </Button>
        <Button className="min-h-10" onClick={onDone}>
          I have passed it on
        </Button>
      </div>
    </div>
  );
}
