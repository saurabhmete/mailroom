import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { BarChart } from "./BarChart";
import { Card, Spinner } from "./ui";
import { costCategoryLabel, formatDate, formatNumber } from "../lib/labels";

/** Consumption (kWh, m³, ...) from confirmed utility statements. A chart only ever adds up one unit, so kWh are never
 *  mixed with m³; the unit picker is how you move between them. */
export function UsageCard({ group }: { group: "year" | "month" }) {
  const [pickedUnit, setPickedUnit] = useState<string | null>(null);
  const [pickedCategory, setPickedCategory] = useState<string | null>(null);

  const summary = useQuery({
    queryKey: ["consumption", "summary", group],
    queryFn: async () => {
      const { data } = await api.GET("/consumption/summary", { params: { query: { group } } });
      if (!data) throw new Error("Could not load your usage.");
      return data;
    },
  });
  const units = summary.data?.units ?? [];
  const unit = pickedUnit && units.includes(pickedUnit) ? pickedUnit : (units[0] ?? null);
  const ofUnit = (summary.data?.series ?? []).filter((p) => p.unit === unit);
  const categories = [...new Set(ofUnit.map((p) => p.category))];
  const category = pickedCategory && categories.includes(pickedCategory) ? pickedCategory : null; // null = all of this unit

  const periods = [...new Set(ofUnit.map((p) => p.period))].sort();
  const bars = periods.map((period) => ({
    label: period,
    value: ofUnit.filter((p) => p.period === period && (!category || p.category === category)).reduce((sum, p) => sum + p.quantity, 0),
  }));

  const records = useQuery({
    queryKey: ["consumption", "records", unit, category],
    enabled: unit !== null,
    queryFn: async () => {
      const { data } = await api.GET("/consumption", { params: { query: { unit: unit ?? undefined, category: category ?? undefined } } });
      if (!data) throw new Error("Could not load the usage records.");
      return data;
    },
  });

  if (summary.isPending) return <Spinner label="Loading your usage" />;
  if (summary.isError || units.length === 0) return null; // no usage yet: say nothing rather than show an empty chart

  const chip = (active: boolean) =>
    "min-h-11 rounded-full px-4 text-sm font-medium ring-1 " +
    (active ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-700 ring-slate-300 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-600");

  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold">Usage</h2>
      <div role="group" aria-label="Unit" className="flex flex-wrap gap-2">
        {units.map((u) => (
          <button key={u} type="button" aria-pressed={u === unit} onClick={() => { setPickedUnit(u); setPickedCategory(null); }} className={chip(u === unit)}>
            {u}
          </button>
        ))}
      </div>
      <div role="group" aria-label="Usage category" className="flex flex-wrap gap-2">
        <button type="button" aria-pressed={category === null} onClick={() => setPickedCategory(null)} className={chip(category === null)}>
          All
        </button>
        {categories.map((c) => (
          <button key={c} type="button" aria-pressed={c === category} onClick={() => setPickedCategory(c)} className={chip(c === category)}>
            {costCategoryLabel(c)}
          </button>
        ))}
      </div>
      <BarChart
        title={`${category ? costCategoryLabel(category) : "All usage"} in ${unit} ${group === "year" ? "per year" : "per month"}`}
        bars={bars}
        format={(n) => `${formatNumber(n)} ${unit}`}
      />
      <table className="w-full text-sm">
        <caption className="sr-only">Usage per period</caption>
        <thead className="text-left text-slate-500 dark:text-slate-400">
          <tr>
            <th scope="col" className="py-1 font-medium">Period</th>
            <th scope="col" className="py-1 text-right font-medium">Usage</th>
          </tr>
        </thead>
        <tbody>
          {bars.map((b) => (
            <tr key={b.label} className="border-t border-slate-100 dark:border-slate-800">
              <th scope="row" className="py-2 text-left font-normal">{b.label}</th>
              <td className="py-2 text-right">{formatNumber(b.value)} {unit}</td>
            </tr>
          ))}
        </tbody>
      </table>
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
            <span className="whitespace-nowrap">{formatNumber(r.quantity)} {r.unit}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
