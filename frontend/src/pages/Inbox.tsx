import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type components } from "../api/client";
import { Avatar } from "../components/Shell";
import { StatusPill } from "../components/StatusPill";
import { Alert, Button, PageHeader, Segmented, Spinner } from "../components/ui";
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

  const waitingCount = waiting.data ?? 0;
  const lede = waiting.isSuccess
    ? waitingCount === 0
      ? "Nothing is waiting for you."
      : `${waitingCount} ${waitingCount === 1 ? "letter needs" : "letters need"} your review.`
    : undefined;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Inbox"
        lede={lede}
        action={
          <>
            <Avatar className="md:hidden" />
            <Link
            to="/add"
            className="hidden min-h-11 items-center rounded-[var(--radius-control)] bg-ink px-4 text-[0.9375rem] font-medium text-canvas hover:opacity-90 md:inline-flex"
          >
            Add letter
            </Link>
          </>
        }
      />

      <Segmented
        label="Filter letters"
        value={filterKey}
        onChange={setFilterKey}
        options={FILTERS.map((f) => ({
          value: f.key,
          label: (
            <>
              {f.label}
              {f.key === "review" && waitingCount > 0 && <span className="num ml-1.5 text-warn">{waitingCount}</span>}
            </>
          ),
        }))}
      />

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

      {items.length > 0 && (
        <ul className="group">
          {items.map((item) => (
            <li key={item.id}>
              <LetterRow item={item} />
            </li>
          ))}
        </ul>
      )}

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
    <Link to={`/documents/${item.id}`} className="flex gap-3.5 px-4 py-3.5 transition-colors hover:bg-sunken/60 active:bg-sunken">
      <img
        src={`/documents/${item.id}/pages/1/thumbnail`}
        alt=""
        loading="lazy"
        className="h-[3.75rem] w-[2.75rem] shrink-0 rounded-[3px] bg-sunken object-cover ring-1 ring-line-strong"
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-3">
          <p className="truncate font-medium">{title}</p>
          <span className="num shrink-0 text-[0.8125rem] text-ink-3">{timeAgo(item.created_at)}</span>
        </div>
        {detail && <p className="truncate text-sm text-ink-2">{detail}</p>}
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5">
          <StatusPill status={item.status} />
          <span className="text-[0.8125rem] text-ink-3">
            {item.page_count} {item.page_count === 1 ? "page" : "pages"}
            {item.is_synthetic && " · test data"}
          </span>
        </div>
        {item.status === "failed" && item.error && <p className="mt-1 line-clamp-2 text-[0.8125rem] text-danger">{friendlyError(item.error)}</p>}
        {isPending(item.status) && isStale(item.updated_at) && (
          <p className="mt-1 text-[0.8125rem] text-danger">Taking much longer than usual. Open it for options.</p>
        )}
      </div>
    </Link>
  );
}

function EmptyState({ filtered }: { filtered: boolean }) {
  return (
    <div className="px-1 py-10">
      <p className="font-serif text-xl">{filtered ? "Nothing here." : "No letters yet."}</p>
      <p className="mt-1 max-w-sm text-ink-2">
        {filtered ? "No letters match this filter." : "Photograph a letter and Mailroom reads it, finds the deadlines and keeps track of the costs."}
      </p>
      {!filtered && (
        <Link to="/add" className="mt-4 inline-flex min-h-11 items-center rounded-[var(--radius-control)] bg-ink px-4 font-medium text-canvas">
          Add your first letter
        </Link>
      )}
    </div>
  );
}
