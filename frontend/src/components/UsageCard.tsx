import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { BarChart } from "./BarChart";
import { Card, Choice, ChoiceButton, Spinner } from "./ui";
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

  return (
    <Card className="space-y-4">
      <h2 className="font-serif text-xl font-medium">Usage</h2>
      <div className="space-y-2">
        <Choice label="Unit">
          {units.map((u) => (
            <ChoiceButton key={u} active={u === unit} onClick={() => { setPickedUnit(u); setPickedCategory(null); }}>
              {u}
            </ChoiceButton>
          ))}
        </Choice>
        <Choice label="Usage category">
          <ChoiceButton active={category === null} onClick={() => setPickedCategory(null)}>
            All
          </ChoiceButton>
          {categories.map((c) => (
            <ChoiceButton key={c} active={c === category} onClick={() => setPickedCategory(c)}>
              {costCategoryLabel(c)}
            </ChoiceButton>
          ))}
        </Choice>
      </div>
      <BarChart
        title={`${category ? costCategoryLabel(category) : "All usage"} in ${unit} ${group === "year" ? "per year" : "per month"}`}
        bars={bars}
        format={(n) => `${formatNumber(n)} ${unit}`}
      />
      <table className="w-full text-sm">
        <caption className="sr-only">Usage per period</caption>
        <thead className="text-left text-ink-3">
          <tr>
            <th scope="col" className="py-1 font-medium">Period</th>
            <th scope="col" className="py-1 text-right font-medium">Usage</th>
          </tr>
        </thead>
        <tbody>
          {bars.map((b) => (
            <tr key={b.label} className="border-t border-line">
              <th scope="row" className="py-2 text-left font-normal">{b.label}</th>
              <td className="py-2 text-right">{formatNumber(b.value)} {unit}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="divide-y divide-line">
        {records.data?.items.map((r) => (
          <li key={r.id} className="flex items-baseline justify-between gap-3 py-2">
            <span>
              <Link to={`/documents/${r.document_id}`} className="font-medium text-accent underline">
                {r.sender ?? "Letter"}
              </Link>
              <span className="block text-xs text-ink-3">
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
