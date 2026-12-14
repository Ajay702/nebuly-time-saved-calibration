# Data sources and attribution

- **Anthropic Economic Index**, release 2026-01-15, file
  `release_2026_01_15/data/intermediate/aei_raw_1p_api_2025-11-13_to_2025-11-20.csv`
  (https://huggingface.co/datasets/Anthropic/EconomicIndex). Data CC-BY, code MIT, per the dataset card (copied here).
  Used: global `onet_task::human_only_time` mean, 95% CI, median and count for 40 O*NET tasks -> `data/aei_tasks.json`.
- **SWE-bench Verified** (https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified), test split parquet.
  The Hugging Face card carries no licence tag; the SWE-bench project (https://github.com/SWE-bench/SWE-bench) is MIT.
  Used: instance id, repository, difficulty bucket, issue title and patch size -> `data/swebench_verified.json`.
  Issue text and patches were shown to the judge model but are not redistributed in this repository.
- `data/judge_minutes.json` and `cache/judge/` hold Claude Sonnet's answers (minutes per issue).
