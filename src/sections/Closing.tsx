import type { Report } from "../types";
import { Section } from "./Section";
import { Card } from "../components/ui/card";

export function Closing({ r }: { r: Report }) {
  return (
    <>
      <Section
        id="plug-in"
        step="6. Where it fits"
        title="It sits between the raw estimate and the ROI page"
        lede="No new data source is needed: the raw per-task estimate, the task class and team already exist in Nebuly. The only new input is a short list of timed tasks, which can be rough ranges."
      >
        <div className="grid grid-cols-3 gap-4">
          <Card className="p-5">
            <p className="font-medium">In</p>
            <p className="mt-1 text-[14px] text-muted">
              Raw time estimate, taxonomy class and team per interaction; hourly cost per team; AI spend; a few timed tasks as ranges.
            </p>
          </Card>
          <Card className="p-5">
            <p className="font-medium">Out</p>
            <p className="mt-1 text-[14px] text-muted">
              Calibrated minutes per task with 80% and 95% ranges; hours, value and ROI as p10 / p50 / p90 per team and use case; the next
              tasks worth timing.
            </p>
          </Card>
          <Card className="p-5">
            <p className="font-medium">Run it</p>
            <p className="mt-1 font-mono text-[13px] leading-relaxed text-muted">
              python3 -m timecal calibrate
              <br />
              --tasks tasks.csv --labels timed.csv
            </p>
            <p className="mt-2 text-[13px] text-faint">Python standard library only. A fit takes well under a second.</p>
          </Card>
        </div>
      </Section>

      <Section id="limits" step="7. Limits" title="What this does not show" lede="Measured where possible, stated plainly where not.">
        <ul className="max-w-[820px] list-disc space-y-2 pl-5 text-[15px] text-muted">
          <li>
            SWE-bench time labels are annotator guesses in four coarse ranges, not stopwatch times, and cover one kind of work (Python bug
            fixes). Calibration accuracy on enterprise tasks is shown only on simulated data.
          </li>
          <li>
            The simulated judge follows the published direction of bias (compressed, too long on short tasks). If a real judge errs in a way the
            model can't express, such as error that grows with task length, the ROI range will be too narrow until more timings arrive.
          </li>
          <li>
            Timings must be honest samples. If people time only easy tasks, the fit inherits that bias. The active picker asks for specific
            tasks partly for this reason.
          </li>
          <li>
            Time a person would take is not time saved: Workday's research finds almost half of the time saved goes into fixing AI output. A
            rework factor per class would slot into the same model.
          </li>
          <li>
            Nebuly's own estimator is proprietary, so Claude Sonnet stands in for it here. This is an unofficial demo built from public
            information, with {r.swebench.judge_source.judge} cached judge answers so it runs offline.
          </li>
        </ul>
      </Section>

      <footer className="border-t border-line py-8 text-[13px] text-faint">
        Data: SWE-bench Verified (princeton-nlp on Hugging Face; SWE-bench is MIT licensed). Anthropic Economic Index, release 2026-01-15
        (CC-BY). Not affiliated with or endorsed by Nebuly.
      </footer>
    </>
  );
}
