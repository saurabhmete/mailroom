import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type components } from "../api/client";
import { StatusPill } from "../components/StatusPill";
import { Alert, Button, Card, Spinner } from "../components/ui";
import { docTypeLabel, formatDate, friendlyError, isPending, isStale, timeAgo, type DocumentStatus } from "../lib/labels";

type Summary = components["schemas"]["DocumentSummary"];

const PAGE_SIZE = 20;

const FILTERS: { key: string; label: string; statuses?: DocumentStatus[] }[] = [
  { key: "all", label: "All" },
  { key: "review", label: "Needs review", statuses: ["needs_review"] },
  { key: "working", label: "In progress", statuses: ["uploaded", "processing"] },
  { key: "failed", label: "Failed", statuses: ["failed"] },
  { key: "confirmed", label: "Confirmed", statuses: ["confirmed"] },
];

export function Inbox() {
  const [filterKey, setFilterKey] = useState("all");
  const statuses = FILTERS.find((f) => f.key === filterKey)?.statuses;

  const list = useInfiniteQuery({
    queryKey: ["documents", filterKey],
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET("/documents", {
        params: { query: { ...(statuses ? { status: statuses } : {}), limit: PAGE_SIZE, offset: pageParam } },
      });
      if (!data) throw new Error("Could not load your letters.");
      return data;
    },
    getNextPageParam: (last, all) => {
      const loaded = all.reduce((n, page) => n + page.items.length, 0);
      return loaded < last.total ? loaded : undefined;
    },
    // While anything is still being read, keep asking so it turns into a result without a manual refresh.
    refetchInterval: (query) =>
      query.state.data?.pages.some((p) => p.items.some((i) => isPending(i.status))) ? 4000 : false,
  });

  const waiting = useQuery({
    queryKey: ["documents", "count", "needs_review"],
    queryFn: async () => {
      const { data } = await api.GET("/documents", { params: { query: { status: ["needs_review"], limit: 1 } } });
      return data?.total ?? 0;
    },
    refetchInterval: 30_000,
  });

  const items = list.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Inbox</h1>
        <Link
          to="/add"
          className="inline-flex min-h-11 items-center rounded-lg bg-brand-700 px-4 text-sm font-semibold text-white shadow-sm hover:bg-brand-800"
        >
          Add letter
        </Link>
      </div>

      <div role="tablist" aria-label="Filter letters" className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            role="tab"
            aria-selected={filterKey === f.key}
            onClick={() => setFilterKey(f.key)}
            className={`min-h-9 shrink-0 rounded-full px-3.5 text-sm font-medium ${
              filterKey === f.key
                ? "bg-brand-700 text-white"
                : "bg-white text-slate-700 ring-1 ring-slate-300 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-700"
            }`}
          >
            {f.label}
            {f.key === "review" && (waiting.data ?? 0) > 0 && (
              <span className="ml-1.5 rounded-full bg-amber-500 px-1.5 text-xs font-bold text-white">{waiting.data}</span>
            )}
          </button>
        ))}
      </div>

      {list.isPending && <Spinner label="Loading your letters" />}
      {list.isError && (
        <Alert>
          Could not load your letters.{" "}
          <button className="font-semibold underline" onClick={() => list.refetch()}>
            Try again
          </button>
        </Alert>
      )}
      {list.isSuccess && items.length === 0 && <EmptyState filtered={filterKey !== "all"} />}

      <ul className="space-y-3">
        {items.map((item) => (
          <li key={item.id}>
            <LetterRow item={item} />
          </li>
        ))}
      </ul>

      {list.hasNextPage && (
        <Button variant="secondary" className="w-full" busy={list.isFetchingNextPage} onClick={() => list.fetchNextPage()}>
          Load more
        </Button>
      )}
    </div>
  );
}

function LetterRow({ item }: { item: Summary }) {
  const title = item.sender ?? (isPending(item.status) ? "Reading your letter…" : "Unknown sender");
  const detail = [item.doc_type ? docTypeLabel(item.doc_type) : null, formatDate(item.letter_date) || null]
    .filter(Boolean)
    .join(" · ");
  return (
    <Link
      to={`/documents/${item.id}`}
      className="flex gap-3 rounded-2xl bg-white p-3 shadow-sm ring-1 ring-slate-200 hover:ring-brand-500 dark:bg-slate-900 dark:ring-slate-800"
    >
      <img
        src={`/documents/${item.id}/pages/1/thumbnail`}
        alt=""
        loading="lazy"
        className="h-[72px] w-14 shrink-0 rounded-md bg-slate-200 object-cover dark:bg-slate-800"
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <p className="truncate font-semibold">{title}</p>
          <StatusPill status={item.status} />
        </div>
        {detail && <p className="truncate text-sm text-slate-600 dark:text-slate-300">{detail}</p>}
        {item.status === "failed" && item.error && (
          <p className="mt-0.5 line-clamp-2 text-xs text-red-700 dark:text-red-300">{friendlyError(item.error)}</p>
        )}
        {isPending(item.status) && isStale(item.updated_at) && (
          <p className="mt-0.5 text-xs text-red-700 dark:text-red-300">Taking much longer than usual. Open it for options.</p>
        )}
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {item.page_count} {item.page_count === 1 ? "page" : "pages"} · {timeAgo(item.created_at)}
          {item.is_synthetic && <span className="ml-2 rounded bg-slate-200 px-1.5 py-0.5 dark:bg-slate-800">test data</span>}
        </p>
      </div>
    </Link>
  );
}

function EmptyState({ filtered }: { filtered: boolean }) {
  return (
    <Card className="text-center">
      <p className="font-semibold">{filtered ? "Nothing here." : "No letters yet."}</p>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
        {filtered ? "No letters match this filter." : "Photograph a letter and Mailroom will read it for you."}
      </p>
      {!filtered && (
        <Link to="/add" className="mt-3 inline-block font-semibold text-brand-700 dark:text-brand-500">
          Add your first letter
        </Link>
      )}
    </Card>
  );
}
