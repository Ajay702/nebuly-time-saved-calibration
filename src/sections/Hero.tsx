import type { Report } from "../types";
import { Card } from "../components/ui/card";
import { fmtInt, fmtPct } from "../lib/utils";

export function Hero({ r }: { r: Report }) {
  const sw = r.swebench;
  const c50 = sw.calibrated.find((c) => c.n_labels === 50)!;
  const cov = r.coverage;
  const lab = r.labelling;
  const org = r.org;
  const cal50 = org.by_labels.find((b) => b.n === 50)!.corr.Total.hours;
  return (
    <div className="pb-12 pt-14">
      <h1 className="max-w-[820px] text-[34px] font-semibold leading-[1.18] tracking-[-0.02em]">
        Turn "hours returned" into a range a CFO can check
      </h1>
      <p className="mt-4 max-w-[760px] text-[17px] text-muted">
        Nebuly's ROI is time saved times hourly cost, minus AI spend. The time saved per task comes from an AI estimate, shown
        as one number. Published checks find those estimates biased in ways that don't average out. This layer calibrates the
        raw estimate against a few human-timed tasks, then reports time saved and ROI as p10 / p50 / p90.
      </p>
      <div className="mt-6 flex flex-wrap items-baseline gap-x-3 text-[15px]">
        <span className="text-muted">Example org, one month:</span>
        <span className="tabular font-medium">
          {fmtInt(cal50.p10)} to {fmtInt(cal50.p90)} hours returned
        </span>
        <span className="text-muted">instead of a single "{fmtInt(org.raw.Total.hours)} hours" (true: {fmtInt(org.true.Total.hours)}).</span>
      </div>

      <div className="mt-9 grid grid-cols-3 gap-4">
        <Card className="p-5">
          <p className="text-sm text-muted">Fix-time bucket right, SWE-bench Verified</p>
          <p className="tabular mt-1 text-[22px] font-semibold">
            {fmtPct(sw.baselines.raw.bucket_acc)} <span className="text-faint">→</span> {fmtPct(c50.bucket_acc)}
          </p>
          <p className="mt-1 text-sm text-faint">raw judge vs calibrated with 50 timed tasks</p>
        </Card>
        <Card className="p-5">
          <p className="text-sm text-muted">ROI range holds the true ROI</p>
          <p className="tabular mt-1 text-[22px] font-semibold">
            {fmtPct(cov.coverage)} <span className="text-base font-normal text-faint">target 80%</span>
          </p>
          <p className="mt-1 text-sm text-faint">
            {cov.orgs} simulated orgs; naive error bars: {fmtPct(cov.naive_coverage)}
          </p>
        </Card>
        <Card className="p-5">
          <p className="text-sm text-muted">Timed tasks needed to halve the range</p>
          <p className="tabular mt-1 text-[22px] font-semibold">
            {fmtPct(lab.saving_of_means)} <span className="text-base font-normal text-faint">fewer</span>
          </p>
          <p className="mt-1 text-sm text-faint">
            picking what to time vs timing at random ({Math.round(lab.labels_to_halve.active.mean)} vs{" "}
            {Math.round(lab.labels_to_halve.random.mean)})
          </p>
        </Card>
      </div>
    </div>
  );
}
