import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { BarChart } from "../components/BarChart";
import { UsageCard } from "../components/UsageCard";
import { Alert, Card, Choice, ChoiceButton, PageHeader, Spinner } from "../components/ui";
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
    <div className="space-y-5">
      <PageHeader title="Costs" lede="What your confirmed letters have cost, year by year." />

      {categories.length === 0 ? (
        <div className="px-1 py-10">
          <p className="font-serif text-xl">Nothing here yet.</p>
          <p className="mt-1 max-w-md text-ink-2">
            When you confirm a utility statement, a tax notice or a health insurance change, its amounts are added to your cost
            history and charted here.
          </p>
        </div>
      ) : (
        <>
          <Choice label="Category">
            {categories.map((c) => (
              <ChoiceButton key={c} active={c === category} onClick={() => setPicked(c)}>
                {costCategoryLabel(c)}
              </ChoiceButton>
            ))}
          </Choice>

          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <h2 className="font-serif text-xl font-medium">{category ? costCategoryLabel(category) : ""}</h2>
              <Choice label="Group by">
                {(["year", "month"] as const).map((g) => (
                  <ChoiceButton key={g} active={group === g} onClick={() => setGroup(g)}>
                    {g === "year" ? "By year" : "By month"}
                  </ChoiceButton>
                ))}
              </Choice>
            </div>
            <BarChart
              title={`${category ? costCategoryLabel(category) : "Costs"} ${group === "year" ? "per year" : "per month"}`}
              bars={points.map((p) => ({ label: p.period, value: p.amount }))}
              format={formatEuro}
            />
            <table className="w-full text-sm">
              <caption className="sr-only">Amounts per period</caption>
              <thead className="text-left text-ink-3">
                <tr>
                  <th scope="col" className="py-1 font-medium">Period</th>
                  <th scope="col" className="py-1 text-right font-medium">Amount</th>
                  <th scope="col" className="py-1 text-right font-medium">Records</th>
                </tr>
              </thead>
              <tbody>
                {points.map((p) => (
                  <tr key={p.period} className="border-t border-line">
                    <th scope="row" className="py-2 text-left font-normal">{p.period}</th>
                    <td className="py-2 text-right">{formatEuro(p.amount)}</td>
                    <td className="py-2 text-right">{p.records}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-xs text-ink-3">
              Positive amounts are what you pay; green bars are money you got back. A bar sits at the end of the period the letter covers.
            </p>
          </Card>

          <UsageCard group={group} />

          <Card className="space-y-2">
            <h2 className="font-serif text-xl font-medium">Where the figures come from</h2>
            {records.isPending && <Spinner label="Loading records" />}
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
