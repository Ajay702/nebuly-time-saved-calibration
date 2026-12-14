import { useEffect, useState } from "react";
import { AlertCircle, Loader2 } from "lucide-react";
import type { Report } from "./types";
import { Button } from "./components/ui/button";
import { Hero } from "./sections/Hero";
import { Compression } from "./sections/Compression";
import { Accuracy } from "./sections/Accuracy";
import { RoiRange } from "./sections/RoiRange";
import { NextLabels } from "./sections/NextLabels";
import { PublicPriors } from "./sections/PublicPriors";
import { Closing } from "./sections/Closing";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; report: Report };

export default function App() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    setState({ kind: "loading" });
    fetch("/data/report.json")
      .then((r) => {
        if (!r.ok) throw new Error(`report.json returned ${r.status}`);
        return r.json();
      })
      .then((report: Report) => live && setState({ kind: "ready", report }))
      .catch((e: Error) => live && setState({ kind: "error", message: e.message }));
    return () => {
      live = false;
    };
  }, [attempt]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-line">
        <div className="mx-auto flex h-12 max-w-[1100px] items-center justify-between px-8 text-sm text-muted">
          <span>
            <span className="font-medium text-ink">Time-saved calibration</span> for Nebuly AI ROI
          </span>
          <span>Unofficial demo, built from public information</span>
        </div>
      </header>

      {state.kind === "loading" && (
        <div className="flex h-[60vh] items-center justify-center gap-2 text-muted">
          <Loader2 className="size-4 animate-spin" /> Loading evaluation results
        </div>
      )}
      {state.kind === "error" && (
        <div className="mx-auto flex h-[60vh] max-w-md flex-col items-center justify-center gap-3 text-center">
          <AlertCircle className="size-5 text-muted" />
          <p className="font-medium">Couldn't load the evaluation results</p>
          <p className="text-sm text-muted">
            {state.message}. Run <code className="font-mono">python3 -m timecal.eval</code>, then{" "}
            <code className="font-mono">npm run dev</code>.
          </p>
          <Button variant="outline" size="sm" onClick={() => setAttempt((a) => a + 1)}>
            Try again
          </Button>
        </div>
      )}
      {state.kind === "ready" && (
        <main className="mx-auto max-w-[1100px] px-8">
          <Hero r={state.report} />
          <Compression r={state.report} />
          <Accuracy r={state.report} />
          <RoiRange r={state.report} />
          <NextLabels r={state.report} />
          <PublicPriors r={state.report} />
          <Closing r={state.report} />
        </main>
      )}
    </div>
  );
}
