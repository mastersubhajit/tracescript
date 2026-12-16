# Benchmark

`briefs.jsonl` holds 8 short briefs written for this benchmark.

```bash
python scripts/benchmark_scripts.py --model ollama:gemma3 --briefs benchmarks/briefs.jsonl --out bench
```

Each method is scored only on the text it produced. Failed runs are counted, not dropped.
