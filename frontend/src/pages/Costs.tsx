import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { BarChart } from "../components/BarChart";
import { UsageCard } from "../components/UsageCard";
import { Alert, Card, Spinner } from "../components/ui";
import { costCategoryLabel, formatDate, formatEuro } from "../lib/labels";

type Group = "year" | "month";
const PREFERRED = ["utility_total", "heating", "health_premium", "tax_payment"];

export function Costs() {
  const [picked, setPicked] = useState<string | null>(null);
  const [group, setGroup] = useState<Group>("year");

  const overview = useQuery({
    queryKey: ["costs", "summary", "all", group],
    queryFn: async () => {
      const { data } = await api.GET("/costs/summary", { params: { query: { group } } });
      if (!data) throw new Error("Could not load your costs.");
      return data;
    },
  });
  const categories = overview.data?.categories ?? [];
  const category = picked && categories.includes(picked) ? picked : (PREFERRED.find((c) => categories.includes(c)) ?? categories[0] ?? null);
  const points = (overview.data?.series ?? []).filter((p) => p.category === category);

  const records = useQuery({
    queryKey: ["costs", "records", category],
    enabled: category !== null,
    queryFn: async () => {
      const { data } = await api.GET("/costs", { params: { query: { category: category ?? undefined } } });
      if (!data) throw new Error("Could not load the records.");
      return data;
    },
  });

  if (overview.isPending) return <Spinner label="Loading your costs" />;
  if (overview.isError) return <Alert>{overview.error.message}</Alert>;

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">Costs</h1>

      {categories.length === 0 ? (
        <Card>
          <p className="text-slate-600 dark:text-slate-300">
            Nothing here yet. When you confirm a utility statement, a tax notice or a health insurance change, its amounts are
            added to your cost history and charted here.
          </p>
        </Card>
      ) : (
        <>
          <div role="group" aria-label="Category" className="flex flex-wrap gap-2">
            {categories.map((c) => (
              <button
                key={c}
                type="button"
                aria-pressed={c === category}
                onClick={() => setPicked(c)}
                className={
                  "min-h-11 rounded-full px-4 text-sm font-medium ring-1 " +
                  (c === category ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-700 ring-slate-300 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-600")
                }
              >
                {costCategoryLabel(c)}
              </button>
            ))}
          </div>

          <Card className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">{category ? costCategoryLabel(category) : ""}</h2>
              <div role="group" aria-label="Group by" className="flex gap-1">
                {(["year", "month"] as const).map((g) => (
                  <button
                    key={g}
                    type="button"
                    aria-pressed={group === g}
                    onClick={() => setGroup(g)}
                    className={"min-h-11 rounded-lg px-3 text-sm ring-1 " + (group === g ? "bg-slate-900 text-white ring-slate-900 dark:bg-slate-100 dark:text-slate-900" : "ring-slate-300 dark:ring-slate-600")}
                  >
                    {g === "year" ? "By year" : "By month"}
                  </button>
                ))}
              </div>
            </div>
            <BarChart
              title={`${category ? costCategoryLabel(category) : "Costs"} ${group === "year" ? "per year" : "per month"}`}
              bars={points.map((p) => ({ label: p.period, value: p.amount }))}
              format={formatEuro}
            />
            <table className="w-full text-sm">
              <caption className="sr-only">Amounts per period</caption>
              <thead className="text-left text-slate-500 dark:text-slate-400">
                <tr>
                  <th scope="col" className="py-1 font-medium">Period</th>
                  <th scope="col" className="py-1 text-right font-medium">Amount</th>
                  <th scope="col" className="py-1 text-right font-medium">Records</th>
                </tr>
              </thead>
              <tbody>
                {points.map((p) => (
                  <tr key={p.period} className="border-t border-slate-100 dark:border-slate-800">
                    <th scope="row" className="py-2 text-left font-normal">{p.period}</th>
                    <td className="py-2 text-right">{formatEuro(p.amount)}</td>
                    <td className="py-2 text-right">{p.records}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Positive amounts are what you pay; green bars are money you got back. A bar sits at the end of the period the letter covers.
            </p>
          </Card>

          <UsageCard group={group} />

          <Card className="space-y-2">
            <h2 className="text-lg font-semibold">Where the figures come from</h2>
            {records.isPending && <Spinner label="Loading records" />}
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {records.data?.items.map((r) => (
                <li key={r.id} className="flex items-baseline justify-between gap-3 py-2">
                  <span>
                    <Link to={`/documents/${r.document_id}`} className="font-medium text-brand-700 underline dark:text-brand-500">
                      {r.sender ?? "Letter"}
                    </Link>
                    <span className="block text-xs text-slate-500 dark:text-slate-400">
                      {r.label} · {formatDate(r.effective_date)}
                    </span>
                  </span>
                  <span className="whitespace-nowrap">{formatEuro(r.amount)}</span>
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}
    </div>
  );
}
