import { Card } from "../components/ui";

/** Stands in for screens that arrive in later steps (see docs/frontend-design.md section 6). */
export function Placeholder({ title, step }: { title: string; step: string }) {
  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="mb-4 text-2xl font-bold">{title}</h1>
      <Card>
        <p className="text-slate-600 dark:text-slate-300">This screen is built in step {step}.</p>
      </Card>
    </div>
  );
}
