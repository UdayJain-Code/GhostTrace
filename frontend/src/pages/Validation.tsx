import { useMutation } from "@tanstack/react-query";
import { Check, Play, X } from "lucide-react";
import { api, type User, type ValidationResult } from "../api";
import { Notice, PageHead } from "../components/ui";

const PLAN = [
  ["Unrelated message", "Shared inbox", "None", "No alert"], ["Renamed original file", "Shared inbox", "File hash", "Alert"],
  ["Marked Jaipur line", "Shared inbox", "Marker", "Alert"], ["Same marked line", "Team folder", "Marker", "Log only"],
  ["Jaipur line without its marker", "Shared inbox", "None", "No alert"],
];

function Mark({ passed, order = 0 }: { passed: boolean; order?: number }) {
  const style = { animationDelay: `${order * 55}ms` };
  return passed ? <span style={style} className="inline-flex items-center gap-1.5 land align-middle font-medium text-ink"><Check className="size-4" strokeWidth={3} />Pass</span>
    : <span style={style} className="inline-flex items-center gap-1.5 land align-middle font-medium text-alert"><X className="size-4" strokeWidth={3} />Fail</span>;
}

export function Validation({ user }: { user: User }) {
  const run = useMutation({ mutationFn: () => api<ValidationResult>("/validation/run", "POST") });
  const data = run.data;
  const all = data ? [...data.cases, ...data.edge_cases] : [];
  const passed = all.filter((c) => c.passed).length;
  return (
    <>
      <PageHead title={data ? `${passed} of ${all.length} checks passed` : "Validation"} actions={user.role === "OWNER" && (
        <button className="btn btn-main" disabled={run.isPending} onClick={() => run.mutate()}><Play className="size-4" />{run.isPending ? "Running" : data ? "Run again" : "Run all checks"}</button>
      )}>
        Runs the five cases from our pitch through the live detection code, using a fresh copy of the Project Aurora brief. The run is undone afterwards, so it adds no incidents.
      </PageHead>
      {user.role !== "OWNER" && <div className="mb-6 max-w-xl"><Notice tone="plain">Only a document owner can run the checks.</Notice></div>}
      {run.error && <div className="mb-6 max-w-xl"><Notice>{run.error.message}</Notice></div>}

      <ul className="panel divide-y divide-line px-4 md:hidden">
        {PLAN.map((p, i) => {
          const c = data?.cases[i];
          return (
            <li key={p[0]} className="flex items-center justify-between gap-4 py-3">
              <span><span className="font-medium text-ink">{p[0]}</span>
                <span className="block text-sm text-mute">{p[1]}. {(c?.actual_match ?? p[2]).replace(/^None$/, "No match")}, {(c?.actual_action ?? p[3]).toLowerCase()}{c && `, ${c.ms.toFixed(1)} ms`}</span></span>
              {c ? <Mark passed={c.passed} /> : <span className="text-sm whitespace-nowrap text-mute">Not run</span>}
            </li>
          );
        })}
      </ul>
      <div className="panel hidden md:block">
        <table className="w-full text-left">
          <caption className="sr-only">The five validation cases</caption>
          <thead className="border-b border-line text-sm text-mute"><tr>{["Test input", "Destination", "Match", "Action", "Result", "Time"].map((h) => <th key={h} scope="col" className="px-4 py-3 font-medium first:pl-5 last:text-right last:pr-5">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-line">
            {PLAN.map((p, i) => {
              const c = data?.cases[i];
              return (
                <tr key={p[0]}>
                  <th scope="row" className="py-3.5 pr-4 pl-5 font-medium text-ink">{p[0]}{i === 4 && <span className="block text-sm font-normal text-mute">Retyped, so it carries no mark. A known miss.</span>}</th>
                  <td className="px-4">{p[1]}</td><td className="px-4">{c?.actual_match ?? p[2]}</td>
                  <td className={`px-4 ${(c?.actual_action ?? p[3]) === "Alert" ? "font-semibold text-alert" : ""}`}>{c?.actual_action ?? p[3]}</td>
                  <td className="px-4">{c ? <Mark passed={c.passed} order={i} /> : <span className="text-mute">Not run</span>}</td>
                  <td className="py-3.5 pr-5 pl-4 text-right whitespace-nowrap">{c ? `${c.ms.toFixed(1)} ms` : ""}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-sm text-mute">{data ? "Match and action are what the system returned. Time covers the full check, including saving the result." : "Match and action show what we expect until you run the checks."}</p>

      {data && (
        <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <section>
            <h2 className="mb-3">Edge cases</h2>
            <ul className="divide-y divide-line border-t border-line">
              {data.edge_cases.map((c, i) => (
                <li key={c.input} className="flex items-center justify-between gap-4 py-2.5"><span><span className="font-medium text-ink">{c.input}</span><span className="block text-sm text-mute">{c.actual}</span></span><Mark passed={c.passed} order={i + 5} /></li>
              ))}
            </ul>
          </section>
          <section>
            <h2 className="mb-3">Lookup speed, measured now</h2>
            <div className="border-t border-line pt-4">
              <p className="text-[2.75rem] leading-none font-medium tracking-[-0.04em] text-ink">{data.lookup.median_ms.toFixed(2)} ms <span className="text-base font-normal tracking-normal text-mute">median</span></p>
              <p className="mt-1">{data.lookup.p95_ms.toFixed(2)} ms at the 95th percentile, over {data.lookup.runs} lookups.</p>
              <p className="mt-3 text-sm text-mute">Finding one marker in {data.lookup.database} with {data.lookup.markers} markers and {data.lookup.files} files registered. That's a small registry. The README has timings up to 100,000 markers.</p>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
