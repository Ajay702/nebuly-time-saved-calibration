import type { Report } from "../types";
import { Section } from "./Section";
import { Card } from "../components/ui/card";
import { fmtPct } from "../lib/utils";

const W = 560;
const H = 300;
const L = 44;
const B = 34;
const T = 10;
const R = 14;

function short(task: string, n = 64) {
  const s = task.charAt(0).toUpperCase() + task.slice(1).replace(/\.$/, "");
  return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s;
}

export function NextLabels({ r }: { r: Report }) {
  const lab = r.labelling;
  const xs = lab.active.map((p) => p.n);
  const xmax = xs[xs.length - 1];
  const sx = (n: number) => L + ((n - lab.start) / (xmax - lab.start)) * (W - L - R);
  const sy = (v: number) => T + (1 - v) * (H - T - B);
  const path = (pts: { n: number; p50: number }[]) => pts.map((p, i) => `${i ? "L" : "M"}${sx(p.n)},${sy(p.p50)}`).join("");
  const area = (pts: { n: number; p25: number; p75: number }[]) =>
    pts.map((p, i) => `${i ? "L" : "M"}${sx(p.n)},${sy(p.p75)}`).join("") +
    [...pts].reverse().map((p) => `L${sx(p.n)},${sy(p.p25)}`).join("") +
    "Z";
  const half = lab.labels_to_halve;
  return (
    <Section
      id="next"
      step="4. Keeping it cheap"
      title="Time the tasks that shrink the ROI range fastest"
      lede="Each new timing is chosen for how much it narrows the ROI interval: busy, well-paid classes with few timings come first, and tasks whose estimate sits where a range label is informative. Random timing spends labels on classes that barely move the total."
    >
      <div className="grid grid-cols-[1fr_1fr] gap-5">
        <Card className="p-5">
          <p className="text-sm text-muted">
            ROI interval width, relative to {lab.start} timed tasks. Median over {lab.seeds} simulated orgs, band = middle half.
          </p>
          <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" role="img" aria-label="Interval width against number of timed tasks">
            {[0.25, 0.5, 0.75, 1].map((v) => (
              <g key={v}>
                <line x1={L} x2={W - R} y1={sy(v)} y2={sy(v)} stroke={v === 0.5 ? "#b9b7b0" : "#ecebe6"} strokeDasharray={v === 0.5 ? "4 3" : undefined} />
                <text x={L - 8} y={sy(v) + 4} textAnchor="end" className="fill-faint text-[13px]">
                  {v.toFixed(2)}
                </text>
              </g>
            ))}
            {xs.filter((n) => n % 20 === 10 || n === lab.start).map((n) => (
              <text key={n} x={sx(n)} y={H - 12} textAnchor="middle" className="fill-faint text-[13px]">
                {n}
              </text>
            ))}
            <path d={area(lab.random)} fill="#6b6d73" fillOpacity={0.12} />
            <path d={area(lab.active)} fill="#1d4f91" fillOpacity={0.14} />
            <path d={path(lab.random)} fill="none" stroke="#6b6d73" strokeWidth={2} />
            <path d={path(lab.active)} fill="none" stroke="#1d4f91" strokeWidth={2.5} />
            <text x={sx(xs[3])} y={sy(lab.random[3].p50) - 10} className="fill-muted text-[13px]">
              random
            </text>
            <text x={sx(xs[2]) - 4} y={sy(lab.active[2].p50) + 22} className="fill-accent text-[13px] font-medium">
              chosen
            </text>
          </svg>
          <p className="tabular text-sm text-muted">
            Timed tasks to halve the range: <span className="font-medium text-accent">{Math.round(half.active.mean)} chosen</span> vs{" "}
            {Math.round(half.random.mean)} random (mean), {fmtPct(lab.saving_of_means)} fewer (95% CI{" "}
            {fmtPct(lab.saving_ci[0])} to {fmtPct(lab.saving_ci[1])}).
          </p>
        </Card>
        <Card className="p-5">
          <p className="text-sm text-muted">Next 10 tasks to time in the example org (after 50 random timings)</p>
          <ul className="mt-3 divide-y divide-line">
            {r.org.next.map((t) => (
              <li key={t.task} className="py-2.5">
                <div className="flex items-baseline justify-between gap-4">
                  <p className="text-[14px] leading-snug">{short(t.task)}</p>
                  <p className="tabular shrink-0 text-[14px] font-medium">
                    {t.picks} {t.picks === 1 ? "task" : "tasks"}
                  </p>
                </div>
                <p className="tabular text-[13px] text-faint">
                  {t.team} · {t.volume.toLocaleString("en-US")} interactions, {t.labels_so_far} timed so far · removes {fmtPct(t.share)} of the ROI variance
                </p>
              </li>
            ))}
          </ul>
          <p className="tabular mt-2 text-[13px] text-faint">Together: {fmtPct(r.org.next_total_share)} of the current ROI variance (expected).</p>
        </Card>
      </div>
    </Section>
  );
}
