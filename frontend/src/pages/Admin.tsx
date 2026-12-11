import { useState } from "react";
import { Navigate } from "react-router-dom";

import { useMe } from "../auth";
import { Activity } from "../components/admin/Activity";
import { People } from "../components/admin/People";
import { System } from "../components/admin/System";

const TABS = [
  { key: "people", label: "People" },
  { key: "activity", label: "Activity" },
  { key: "system", label: "System" },
] as const;

/** For administrators only (the server enforces it too; this keeps everyone else from seeing a screen that would only say no). */
export function Admin() {
  const { data: me } = useMe();
  const [tab, setTab] = useState<(typeof TABS)[number]["key"]>("people");
  if (me && me.role !== "admin") return <Navigate to="/" replace />;
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Admin</h1>
      <div role="tablist" aria-label="Admin sections" className="flex gap-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={`min-h-9 rounded-full px-4 text-sm font-medium ${
              tab === t.key ? "bg-brand-700 text-white" : "bg-white text-slate-700 ring-1 ring-slate-300 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-700"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "people" && <People />}
      {tab === "activity" && <Activity />}
      {tab === "system" && <System />}
    </div>
  );
}
