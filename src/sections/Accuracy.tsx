import { useState } from "react";
import type { Report } from "../types";
import { Section } from "./Section";
import { Card } from "../components/ui/card";
import { ToggleGroup, ToggleGroupItem } from "../components/ui/toggle-group";
import { fmtMin, fmtPct } from "../lib/utils";

const factor = (mae: number) => `${Math.exp(mae).toFixed(2)}x`;
const RANGE: Record<string, string> = { "<15m": "under 15 min", "15m-1h": "15 min to 1 h", "1-4h": "1 to 4 h", ">4h": "over 4 h" };

export function Accuracy({ r }: { r: Report }) {
  const sw = r.swebench;
  const [n, setN] = useState("50");
  const c = sw.calibrated.find((x) => String(x.n_labels) === n)!;
  const ex = sw.example;
  const rows = [
    { name: "Flat 15 minutes", sub: "Nebuly's documented default before calibration", acc: sw.baselines.flat.bucket_acc, accCi: sw.baselines.flat.bucket_acc_ci, mae: sw.baselines.flat.log_mae, cov: null },
    { name: "Raw judge", sub: "one number per task, as shown today", acc: sw.baselines.raw.bucket_acc, accCi: sw.baselines.raw.bucket_acc_ci, mae: sw.baselines.raw.log_mae, cov: null },
    { name: `Calibrated, ${n} timed tasks`, sub: "censored fit + conformal range", acc: c.bucket_acc, accCi: c.bucket_acc_ci, mae: c.log_mae, cov: c.cov80 },
  ];
  return (
    <Section
      id="fix"
      step="2. The fix"
      title="A few timed tasks, given as ranges, correct the bias"
      lede="Fit how true time relates to the raw estimate from a handful of human-timed tasks, pooled across task classes so sparse classes borrow strength. Timings can be ranges like '15 min to 1 h': the fit uses a censored likelihood, not made-up midpoints."
    >
      <div className="grid grid-cols-[1.55fr_1fr] gap-5">
        <Card className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <p className="text-sm text-muted">5-fold cross-validation, {sw.repeats} label draws per fold. Timed tasks:</p>
            <ToggleGroup type="single" value={n} onValueChange={(v) => v && setN(v)} aria-label="Timed tasks">
              {["25", "50", "100"].map((v) => (
                <ToggleGroupItem key={v} value={v} className="w-12">
                  {v}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          </div>
          <table className="tabular w-full text-[14px]">
            <thead>
              <tr className="border-b border-line text-left text-[11px] uppercase tracking-wide text-faint">
                <th className="pb-2 font-medium">Estimate</th>
                <th className="pb-2 font-medium">Right range</th>
                <th className="pb-2 font-medium">Typical error</th>
                <th className="pb-2 font-medium">80% range covers</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={row.name} className={i < 2 ? "border-b border-line" : ""}>
                  <td className="py-3 pr-3">
                    <p className={i === 2 ? "font-medium text-accent" : "font-medium"}>{row.name}</p>
                    <p className="text-[13px] text-faint">{row.sub}</p>
                  </td>
                  <td className="py-3 pr-3">
                    {fmtPct(row.acc)}
                    <span className="block text-[13px] text-faint">
                      {fmtPct(row.accCi[0])} to {fmtPct(row.accCi[1])}
                    </span>
                  </td>
                  <td className="py-3 pr-3">
                    off by {factor(row.mae)}
                  </td>
                  <td className="py-3">
                    {row.cov ? (
                      <>
                        {fmtPct(row.cov.expected)}
                        <span className="block text-[13px] text-faint">width {row.cov.median_width_x.toFixed(1)}x low to high</span>
                      </>
                    ) : (
                      <span className="text-faint">no range given</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-4 text-[13px] text-faint">
            Calibration slope (true on estimate, 1.0 is ideal): raw judge {sw.slope_raw.toFixed(2)}, calibrated {sw.slope_cal.toFixed(2)}.
            Coverage with range labels can't be read off directly: {fmtPct(c.cov80.expected)} is the model-based estimate; the label
            range overlaps the interval {fmtPct(c.cov80.overlap)} of the time (upper bound).
          </p>
        </Card>

        {ex ? (
          <Card className="flex flex-col p-5">
            <p className="text-sm text-muted">One issue, before and after</p>
            <p className="mt-2 font-medium leading-snug">{ex.title}</p>
            <p className="mt-1 font-mono text-[13px] text-faint">
              {ex.id} · {ex.files} files, {ex.lines} lines changed
            </p>
            <dl className="tabular mt-5 grid grid-cols-[auto_1fr] gap-x-6 gap-y-3 text-[15px]">
              <dt className="text-muted">Raw judge</dt>
              <dd>{fmtMin(ex.raw)}</dd>
              <dt className="text-muted">Calibrated</dt>
              <dd className="font-medium text-accent">
                {fmtMin(ex.cal)} <span className="font-normal text-muted">(80%: {fmtMin(ex.lo80)} to {fmtMin(ex.hi80)})</span>
              </dd>
              <dt className="text-muted">Annotated</dt>
              <dd>{RANGE[ex.truth] ?? ex.truth}</dd>
            </dl>
            <p className="mt-auto pt-5 text-[13px] text-faint">
              Still in the wrong range on {sw.n_misses_100} of 500 issues at 100 timed tasks. Calibration removes the systematic error,
              not a misread issue: a 2-line matplotlib fix the judge put at 75 min stays wrong. More misses in the README.
            </p>
          </Card>
        ) : (
          <Card className="flex items-center justify-center p-5 text-sm text-muted">No worked example in this run.</Card>
        )}
      </div>
    </Section>
  );
}
