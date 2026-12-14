import type { Report } from "../types";
import { Section } from "./Section";
import { Card } from "../components/ui/card";
import { fmtMin } from "../lib/utils";

const W = 1000;
const LEFT = 400;
const RIGHT = 100;
const ROW = 26;
const MIN = 5;
const MAX = 900;
const sx = (m: number) => LEFT + ((Math.log(Math.min(Math.max(m, MIN), MAX)) - Math.log(MIN)) / (Math.log(MAX) - Math.log(MIN))) * (W - LEFT - RIGHT);

function short(task: string, n = 54) {
  const s = task.charAt(0).toUpperCase() + task.slice(1).replace(/\.$/, "");
  return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s;
}

export function PublicPriors({ r }: { r: Report }) {
  const rows = r.org.aei;
  const flagged = rows.filter((x) => x.flag);
  const right = flagged.filter((x) => x.truth_outside).length;
  const shown = [...flagged, ...rows.filter((x) => !x.flag).sort((a, b) => b.n - a.n).slice(0, Math.max(0, 14 - flagged.length))]
    .sort((a, b) => a.aei.mean - b.aei.mean);
  const H = shown.length * ROW + 34;
  return (
    <Section
      id="priors"
      step="5. A sanity check"
      title="Each task class is checked against public task times"
      lede={
        <>
          Every class maps to an O*NET task in the Anthropic Economic Index, which publishes a mean human-only time with a 95% CI. When a
          class's calibrated range doesn't touch that public range, it's flagged: this org's work differs from the public average, or the
          timings are thin. Here {flagged.length} of {rows.length} classes are flagged, and in {right} of them the true time is indeed
          outside the public range.
        </>
      }
    >
      <Card className="p-5">
        <div className="mb-2 flex items-center gap-6 text-sm text-muted">
          <span className="flex items-center gap-2">
            <span className="inline-block h-[3px] w-5 bg-ink" /> AEI public 95% CI
          </span>
          <span className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-5 rounded-sm bg-accent/30" /> calibrated p10 to p90 (50 timed)
          </span>
          <span className="flex items-center gap-2">
            <span className="inline-block size-2.5 rounded-full border-[1.5px] border-ink" /> true mean (known in simulation)
          </span>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Calibrated class times against public task times">
          {[10, 30, 60, 120, 240, 480].map((t) => (
            <g key={t}>
              <line x1={sx(t)} x2={sx(t)} y1={0} y2={shown.length * ROW} stroke="#ecebe6" />
              <text x={sx(t)} y={shown.length * ROW + 20} textAnchor="middle" className="fill-faint text-[13px]">
                {fmtMin(t)}
              </text>
            </g>
          ))}
          {shown.map((x, i) => {
            const y = i * ROW + ROW / 2;
            return (
              <g key={x.task}>
                <text x={0} y={y + 5} className="fill-ink text-[13.5px]">
                  {short(x.task)}
                </text>
                <rect x={sx(x.cal.p10)} y={y - 6} width={Math.max(2, sx(x.cal.p90) - sx(x.cal.p10))} height={12} rx={2} fill="#1d4f91" fillOpacity={0.28} />
                <rect x={sx(x.aei.lo)} y={y - 1.5} width={Math.max(3, sx(x.aei.hi) - sx(x.aei.lo))} height={3} fill="#17181b" />
                <circle cx={sx(x.true_mean)} cy={y} r={4} fill="white" stroke="#17181b" strokeWidth={1.5} />
                <text x={W - RIGHT + 14} y={y + 5} className={x.flag ? "fill-accent text-[13px] font-medium" : "fill-faint text-[13px]"}>
                  {x.flag ? "flagged" : "consistent"}
                </text>
              </g>
            );
          })}
        </svg>
        <p className="mt-2 text-[13px] text-faint">
          The AEI times are themselves Claude's estimates over millions of conversations, so they are a public prior to check against, not
          ground truth. Showing all flagged classes and the busiest consistent ones.
        </p>
      </Card>
    </Section>
  );
}
