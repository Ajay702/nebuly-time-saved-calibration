import { useMemo, useState } from "react";
import type { Report } from "../types";
import { Section } from "./Section";
import { Card } from "../components/ui/card";
import { ToggleGroup, ToggleGroupItem } from "../components/ui/toggle-group";
import { fmtMin } from "../lib/utils";

const W = 1000;
const ROW = 58;
const LEFT = 150;
const RIGHT = 20;
const MIN = 2;
const MAX = 1000;
const LABELS = ["Under 15 min", "15 min to 1 h", "1 to 4 h", "Over 4 h"];
const TICKS = [5, 15, 30, 60, 120, 240, 480];

const sx = (m: number) => LEFT + ((Math.log(Math.min(Math.max(m, MIN), MAX)) - Math.log(MIN)) / (Math.log(MAX) - Math.log(MIN))) * (W - LEFT - RIGHT);

function jitter(id: string) {
  let h = 2166136261;
  for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 16777619);
  return ((h >>> 0) % 1000) / 1000;
}

function median(xs: number[]) {
  const s = [...xs].sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : NaN;
}

export function Compression({ r }: { r: Report }) {
  const sw = r.swebench;
  const [view, setView] = useState<"raw" | "cal">("raw");
  const H = ROW * 4 + 36;
  const medians = useMemo(
    () => [0, 1, 2, 3].map((b) => ({ raw: median(sw.points.filter((p) => p.b === b).map((p) => p.raw)), cal: median(sw.points.filter((p) => p.b === b).map((p) => p.cal)) })),
    [sw.points],
  );
  return (
    <Section
      id="problem"
      step="1. The problem"
      title="The raw time estimate is squeezed toward the middle"
      lede={
        <>
          {sw.n_tasks} real GitHub issues from SWE-bench Verified, each with a human-annotated fix-time range. Claude Sonnet estimated
          every fix time the way an ROI tool would. Quick fixes come out too long and long fixes too short: across the first three
          ranges the judge's medians move about {(sw.compression_slope * 100).toFixed(0)}% as far as the truth does.
        </>
      }
    >
      <Card className="p-5">
        <div className="mb-3 flex items-center justify-between">
          <p className="text-sm text-muted">Each dot is one issue. Shaded band: the human-annotated range. Tick: median.</p>
          <ToggleGroup type="single" value={view} onValueChange={(v) => v && setView(v as "raw" | "cal")} aria-label="Estimate shown">
            <ToggleGroupItem value="raw">Raw judge</ToggleGroupItem>
            <ToggleGroupItem value="cal">Calibrated, 100 timed</ToggleGroupItem>
          </ToggleGroup>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Estimated minutes by annotated fix-time range">
          {TICKS.map((t) => (
            <g key={t}>
              <line x1={sx(t)} x2={sx(t)} y1={0} y2={ROW * 4} stroke="#ecebe6" />
              <text x={sx(t)} y={ROW * 4 + 20} textAnchor="middle" className="fill-faint text-[13px]">
                {fmtMin(t)}
              </text>
            </g>
          ))}
          {sw.by_bucket.map((b, i) => {
            const y0 = i * ROW;
            const x1 = sx(b.lo ?? MIN);
            const x2 = sx(b.hi ?? MAX);
            const pts = sw.points.filter((p) => p.b === i);
            const med = view === "raw" ? medians[i].raw : medians[i].cal;
            return (
              <g key={b.bucket}>
                <rect x={x1} y={y0 + 8} width={x2 - x1} height={ROW - 16} fill="#efede6" rx={3} />
                <text x={0} y={y0 + ROW / 2 - 2} className="fill-ink text-[14px]">
                  {LABELS[i]}
                </text>
                <text x={0} y={y0 + ROW / 2 + 15} className="fill-faint text-[13px]">
                  {b.n} issues
                </text>
                {pts.map((p) => (
                  <circle
                    key={p.id}
                    className="dot"
                    cx={sx(view === "raw" ? p.raw : p.cal)}
                    cy={y0 + 13 + jitter(p.id) * (ROW - 26)}
                    r={2.6}
                    fill={view === "raw" ? "#6b6d73" : "#1d4f91"}
                    fillOpacity={0.5}
                  />
                ))}
                <line x1={sx(med)} x2={sx(med)} y1={y0 + 4} y2={y0 + ROW - 4} stroke="#17181b" strokeWidth={2} className="dot" />
                <text x={sx(med) + 6} y={y0 + 16} className="fill-ink text-[13px] font-medium">
                  {fmtMin(med)}
                </text>
              </g>
            );
          })}
        </svg>
      </Card>
      <p className="mt-4 max-w-[820px] text-sm text-muted">
        This is the pattern Anthropic reported for Claude's task-time estimates ("much more compressed than humans") and METR saw
        in its judge ("usually predicted longer times than humans"). Because the error depends on the kind of task, more traffic does
        not average it away. Calibrated estimates here are out-of-fold: no issue is scored by a model that saw its own label.
      </p>
    </Section>
  );
}
