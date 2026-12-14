import { useState } from "react";
import type { Report } from "../types";
import { Section } from "./Section";
import { Card } from "../components/ui/card";
import { ToggleGroup, ToggleGroupItem } from "../components/ui/toggle-group";
import { fmtInt, fmtMoney, fmtPct, fmtRoi } from "../lib/utils";

const W = 1000;
const LEFT = 300;
const RIGHT = 30;
const ROW = 46;

export function RoiRange({ r }: { r: Report }) {
  const org = r.org;
  const [n, setN] = useState("50");
  const b = org.by_labels.find((x) => String(x.n) === n)!;
  const truth = org.true.Total.roi;
  const corr = b.corr.Total.roi;
  const naive = b.naive.Total.roi;
  const max = Math.max(corr.p90, truth, org.raw.Total.roi) * 1.12;
  const sx = (v: number) => LEFT + (v / max) * (W - LEFT - RIGHT);
  const ticks = Array.from({ length: Math.floor(max / 5) + 1 }, (_, i) => i * 5);
  const rows: { label: string; sub: string; p50: number; lo?: number; hi?: number; strong?: boolean }[] = [
    { label: "Flat 15-minute default", sub: "one point, no range", p50: org.flat.Total.roi },
    { label: "Raw judge", sub: "one point, no range", p50: org.raw.Total.roi },
    { label: "Calibrated, errors assumed independent", sub: "the naive way to add error bars", p50: naive.p50, lo: naive.p10, hi: naive.p90 },
    { label: "Calibrated, class-level error modelled", sub: "p10 to p90", p50: corr.p50, lo: corr.p10, hi: corr.p90, strong: true },
  ];
  const H = rows.length * ROW + 44;
  const teams = Object.keys(org.rates).sort();
  const cov = r.coverage;
  return (
    <Section
      id="roi"
      step="3. The result"
      title="The headline ROI becomes an honest range"
      lede={
        <>
          A simulated enterprise where true times are known: {fmtInt(org.interactions)} interactions in a month, {org.classes} task classes, five
          teams, a judge with the published bias, timings given only as ranges. The judge's error is shared within a class, so it must be
          modelled per class or the range is confidently wrong.
        </>
      }
    >
      <Card className="p-5">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-sm text-muted">Return on AI spend for the whole org (value / spend). Timed tasks:</p>
          <ToggleGroup type="single" value={n} onValueChange={(v) => v && setN(v)} aria-label="Timed tasks">
            {["25", "50", "100"].map((v) => (
              <ToggleGroupItem key={v} value={v} className="w-12">
                {v}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="ROI estimates against the true ROI">
          {ticks.map((t) => (
            <g key={t}>
              <line x1={sx(t)} x2={sx(t)} y1={16} y2={rows.length * ROW + 12} stroke="#ecebe6" />
              <text x={sx(t)} y={rows.length * ROW + 34} textAnchor="middle" className="fill-faint text-[13px]">
                {t}x
              </text>
            </g>
          ))}
          {rows.map((row, i) => {
            const y = i * ROW + ROW / 2 + 16;
            const color = row.strong ? "#1d4f91" : "#6b6d73";
            return (
              <g key={row.label}>
                <text x={0} y={y - 3} className={row.strong ? "fill-accent text-[14px] font-medium" : "fill-ink text-[14px]"}>
                  {row.label}
                </text>
                <text x={0} y={y + 14} className="fill-faint text-[12.5px]">
                  {row.sub}
                </text>
                {row.lo !== undefined && row.hi !== undefined && (
                  <rect x={sx(row.lo)} y={y - 7} width={Math.max(sx(row.hi) - sx(row.lo), 2)} height={14} rx={3} fill={color} fillOpacity={row.strong ? 0.22 : 0.3} style={{ transition: "all 500ms" }} />
                )}
                <circle cx={sx(row.p50)} cy={y} r={5} fill={color} style={{ transition: "cx 500ms" }} />
                <text x={sx(row.hi ?? row.p50) + 10} y={y + 5} className="tabular fill-ink text-[13px]">
                  {row.lo !== undefined ? `${fmtRoi(row.lo)} to ${fmtRoi(row.hi!)}` : fmtRoi(row.p50)}
                </text>
              </g>
            );
          })}
          <line x1={sx(truth)} x2={sx(truth)} y1={14} y2={rows.length * ROW + 8} stroke="#17181b" strokeWidth={1.5} strokeDasharray="4 3" />
          <text x={sx(truth)} y={10} textAnchor="middle" className="fill-ink text-[13px] font-medium">
            true {fmtRoi(truth)}
          </text>
        </svg>
      </Card>

      <div className="mt-5 grid grid-cols-[1.55fr_1fr] gap-5">
        <Card className="p-5">
          <p className="mb-2 text-sm text-muted">Net value per month (hours x team rate - AI spend), {n} timed tasks</p>
          <table className="tabular w-full text-[14px]">
            <thead>
              <tr className="border-b border-line text-left text-[11px] uppercase tracking-wide text-faint">
                <th className="pb-2 font-medium">Team</th>
                <th className="pb-2 font-medium">Raw judge</th>
                <th className="pb-2 font-medium">Calibrated, p10 to p90</th>
                <th className="pb-2 font-medium">True</th>
              </tr>
            </thead>
            <tbody>
              {[...teams, "Total"].map((t) => {
                const c = b.corr[t].value;
                const tv = org.true[t].value;
                const inside = c.p10 <= tv && tv <= c.p90;
                return (
                  <tr key={t} className={t === "Total" ? "font-medium" : "border-b border-line"}>
                    <td className="py-1.5 pr-3">{t === "Total" ? "All teams" : t}</td>
                    <td className="py-1.5 pr-3 text-muted">{fmtMoney(org.raw[t].value)}</td>
                    <td className="py-1.5 pr-3">
                      {fmtMoney(c.p10)} to {fmtMoney(c.p90)}
                    </td>
                    <td className="py-1.5">
                      {fmtMoney(tv)} {!inside && <span className="text-[13px] font-normal text-faint">outside</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
        <Card className="p-5">
          <p className="text-sm text-muted">Across {cov.orgs} simulated orgs, {cov.labels} timed tasks each</p>
          <dl className="tabular mt-3 space-y-3 text-[14px]">
            <div>
              <dt className="text-muted">p10 to p90 range held the true ROI</dt>
              <dd className="text-[18px] font-semibold">
                {fmtPct(cov.coverage)}{" "}
                <span className="text-[13px] font-normal text-faint">
                  95% CI {fmtPct(cov.coverage_ci[0])} to {fmtPct(cov.coverage_ci[1])}, target 80%
                </span>
              </dd>
            </div>
            <div>
              <dt className="text-muted">Same, with independent-error bars</dt>
              <dd className="text-[18px] font-semibold">{fmtPct(cov.naive_coverage)}</dd>
            </div>
            <div>
              <dt className="text-muted">Typical ROI error of the point estimate</dt>
              <dd>
                flat default {fmtPct(cov.abs_err.flat.median)}, raw judge {fmtPct(cov.abs_err.raw.median)},{" "}
                <span className="font-medium text-accent">calibrated p50 {fmtPct(cov.abs_err.cal.median)}</span>
              </dd>
            </div>
          </dl>
        </Card>
      </div>
    </Section>
  );
}
