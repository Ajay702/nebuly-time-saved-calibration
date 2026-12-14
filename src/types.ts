export type Q = { p10: number; p50: number; p90: number };
export type Totals = { hours: number; value: number; roi: number };
export type Band = { hours: Q; value: Q; roi: Q };

export interface Coverage {
  inside: number;
  overlap: number;
  expected: number;
  expected_ci: [number, number];
  median_width_x: number;
}

export interface CalibratedRow {
  n_labels: number;
  bucket_acc: number;
  bucket_acc_ci: [number, number];
  log_mae: number;
  log_mae_ci: [number, number];
  cov80: Coverage;
  cov80m: Coverage;
  cov95: Coverage;
  cov95m: Coverage;
}

export interface Report {
  quick: boolean;
  seconds: number;
  swebench: {
    n_tasks: number;
    judge_source: { judge: number; fallback: number };
    judge_model: string;
    by_bucket: { bucket: string; lo: number | null; hi: number | null; n: number; p10: number; p50: number; p90: number }[];
    compression_slope: number;
    slope_raw: number;
    slope_cal: number;
    baselines: Record<"flat" | "raw", { bucket_acc: number; bucket_acc_ci: [number, number]; log_mae: number; log_mae_ci: [number, number] }>;
    calibrated: CalibratedRow[];
    mae_diff_50_vs_raw: number;
    mae_diff_50_vs_raw_ci: [number, number];
    repeats: number;
    points: { id: string; b: number; raw: number; cal: number }[];
    misses: { id: string; repo: string; title: string; truth: string; raw: number; cal: number; gap: number; lines: number }[];
    n_misses_100: number;
    example: { id: string; repo: string; title: string; truth: string; raw: number; cal: number; lo80: number; hi80: number; files: number; lines: number } | null;
  };
  coverage: {
    orgs: number;
    labels: number;
    coverage: number;
    coverage_ci: [number, number];
    naive_coverage: number;
    naive_coverage_ci: [number, number];
    median_rel_width: number;
    abs_err: Record<"flat" | "raw" | "cal", { median: number; ci: [number, number] }>;
  };
  labelling: {
    seeds: number;
    start: number;
    step: number;
    stop: number;
    active: { n: number; p25: number; p50: number; p75: number }[];
    random: { n: number; p25: number; p50: number; p75: number }[];
    labels_to_halve: Record<"active" | "random", { median: number; mean: number }>;
    censored_at: number;
    saving_mean: number;
    saving_ci: [number, number];
    saving_of_means: number;
  };
  org: {
    interactions: number;
    classes: number;
    rates: Record<string, number>;
    spend: Record<string, number>;
    true: Record<string, Totals>;
    raw: Record<string, Totals>;
    flat: Record<string, Totals>;
    by_labels: { n: number; corr: Record<string, Band>; naive: Record<string, Band> }[];
    aei: {
      task: string;
      team: string;
      n: number;
      labels: number;
      aei: { mean: number; lo: number; hi: number };
      cal: Q;
      raw_mean: number;
      true_mean: number;
      flag: boolean;
      truth_outside: boolean;
    }[];
    next: { task: string; team: string; picks: number; share: number; raw_lo: number; raw_hi: number; labels_so_far: number; volume: number }[];
    next_total_share: number;
  };
}
