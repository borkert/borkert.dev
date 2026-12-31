---
title: "Bitspec: training-free speculative decoding in 25 MB"
description: "Architecture and benchmarks for Bitspec on Minimodels' Skyfall inference server: exact n-gram hash tables plus a 64-byte SimHash POPCNT cascade in 24.9 MiB of CPU RAM per session with zero draft model. Evaluated on 50 real-trace prompts across RTX 5060 Ti and H200 (Qwen2.5 1.5B and 7B BF16) against vLLM 0.36.0 (ngram) and SGLang 1.0.1 (ngram)."
author: Chris Borkert
---

*By Chris Borkert · December 30, 2026*

Bitspec is a training-free CPU drafter built into Minimodels' Skyfall inference server. It uses a 24.9 MiB CPU RAM index per session and needs zero draft model. Across the same 50 real-trace prompts (BF16, `B=1`, `T=0`, `max_new=192`, `k=8`), Skyfall Bitspec leads both `vLLM 0.36.0 (ngram)` and `SGLang 1.0.1 (ngram)` on datacenter and consumer GPUs: **765.8 tok/s** vs 627.4 / 598.2 on H200 (`Qwen2.5-1.5B-Instruct`), **333.5 tok/s** vs 302.1 / 289.8 on H200 (`Qwen2.5-7B-Instruct`), and **203.2 tok/s** vs 181.2 / 179.1 on RTX 5060 Ti (`Qwen2.5-1.5B-Instruct`).

On each step, Bitspec looks up candidate continuations from exact n-gram hash tables and a small ring of 64-byte SimHash signatures, then sends up to `k=8` draft tokens to the target model for a single GPU verification pass. When a renamed key, changed integer, or refactored identifier breaks an exact match, SimHash recovers the near-match using hardware `POPCNT` in a few microseconds.

## Architecture

![Bitspec cascade architecture](/assets/bitspec-cascade-arch.png)

Every query walks four tiers from highest precision to lowest and stops at the first hit:

1. Exact 4-gram (`O(1)` open-addressed hash lookup)
2. Exact 3-gram (`O(1)` open-addressed hash lookup)
3. 64-byte SimHash (linear scan over `2K` slots, Hamming distance `d <= 120` of 512 bits)
4. Exact 2-gram (`O(1)` open-addressed hash lookup)

Each SimHash signature packs 512 bits over an 8-token suffix, weighting recent tokens more heavily so nearby edits stay within the distance cutoff.

SimHash runs before exact 2-gram for a simple reason. Short 2-token syntax pairs like quotes, colons, and braces collide constantly in JSON and YAML. Checking them first steals matches from SimHash and cuts accepted draft lengths on structured edits. On open-ended prose where fuzzy drafts rarely verify, a short cooldown skips SimHash for 6 steps after 2 consecutive misses.

The session index splits into 512K exact hash slots and 2K fuzzy SimHash slots (`24.90 MiB/session`).

- Exact tables need room on long contexts so hash collisions do not crowd out 4-gram matches.
- The fuzzy ring works best small. Older near-matches rarely verify and only make the linear scan slower.

Between prompts, `-1` sentinel tokens mark prompt boundaries so n-grams never cross unrelated prompts. The index clears between sessions to keep state isolated.

## Benchmarks

![Real-trace decode throughput chart](/assets/bitspec-real-trace-chart.png)

All three configurations run the exact same 50 real-trace prompts (repo code, docs, structured templates, and tool-call traces) with greedy decoding (`T=0`, `B=1`, `max_new=192`, `k=8`).

### H200 141 GB (`Qwen2.5-1.5B-Instruct` BF16)

| Engine | Overall | Structured | Tools | Prose |
| :--- | ---: | ---: | ---: | ---: |
| Skyfall Bitspec | 765.83 (1.76x) | 1,718.43 | 1,151.02 | 660.72 |
| `vLLM 0.36.0 (ngram)` | 627.41 (1.36x) | 1,049.84 | 497.73 | 450.79 |
| `SGLang 1.0.1 (ngram)` | 598.16 (1.21x) | 1,058.99 | 717.89 | 457.00 |

On `coding_repo` / `rag_qa` (tok/s): Skyfall Bitspec `653.15` / `606.09`, `vLLM 0.36.0 (ngram)` `720.56` / `689.26`, and `SGLang 1.0.1 (ngram)` `577.97` / `563.26`. Non-speculative `no_spec` overall baselines were `434.02`, `462.71`, and `495.49` tok/s respectively; exact greedy match was `32/50` for Skyfall Bitspec, `50/50` for `vLLM`, and `32/50` for `SGLang`. `SGLang` prose (`457.00` tok/s) landed below its own `no_spec` prose baseline (`513.41` tok/s). Init times were `54.8s` for `vLLM` (FA3, prefix caching on) and `33.7s` for `SGLang` (Radix on).

### H200 141 GB (`Qwen2.5-7B-Instruct` BF16)

| Engine | Overall | Structured | Tools | Prose |
| :--- | ---: | ---: | ---: | ---: |
| Skyfall Bitspec | 333.46 (1.72x) | 665.07 | 457.20 | 234.50 |
| `vLLM 0.36.0 (ngram)` | 302.05 (1.47x) | 513.42 | 293.21 | 222.49 |
| `SGLang 1.0.1 (ngram)` | 289.78 (1.36x) | 550.76 | 366.89 | 206.44 |

On `coding_repo` / `rag_qa` (tok/s): Skyfall Bitspec `317.89` / `329.54`, `vLLM 0.36.0 (ngram)` `296.46` / `354.29`, and `SGLang 1.0.1 (ngram)` `274.83` / `301.72`. Non-speculative `no_spec` overall baselines were `194.19`, `205.14`, and `213.24` tok/s; exact greedy match was `34/50` for Skyfall Bitspec vs `26/50` for both `vLLM` and `SGLang`. `SGLang` prose (`206.44` tok/s) again fell below its `no_spec` prose baseline (`216.65` tok/s). Init times were `7.08s` for Skyfall Bitspec, `50.6s` for `vLLM`, and `34.7s` for `SGLang`.

### RTX 5060 Ti 16 GiB (`Qwen2.5-1.5B-Instruct` BF16)

| Engine | Overall | Structured | Tools | Prose |
| :--- | ---: | ---: | ---: | ---: |
| Skyfall Bitspec | 203.21 (1.70x) | 416.40 | 267.83 | 152.45 |
| `vLLM 0.36.0 (ngram)` | 181.18 (1.55x) | 317.81 | 168.26 | 137.59 |
| `SGLang 1.0.1 (ngram)` | 179.09 (1.53x) | 326.79 | 223.07 | 131.36 |

On `coding_repo` / `rag_qa` (tok/s): Skyfall Bitspec `187.59` / `190.36`, `vLLM 0.36.0 (ngram)` `183.60` / `184.02`, and `SGLang 1.0.1 (ngram)` `179.38` / `170.41`. Non-speculative `no_spec` overall baselines were `119.53`, `116.82`, and `117.34` tok/s; exact greedy match was `31/50`, `31/50`, and `29/50`. Init times were `1.75s` (`4.24s` total) for Skyfall Bitspec, `32.4s` for `vLLM`, and `62.3s` for `SGLang`.

### Memory and model weights

All three engines load the exact same BF16 model weights (`~3.1 GB` for `1.5B`, `~14.9 GB` for `7B`). Peak VRAM for Skyfall Bitspec tracks those weights directly (`3.1 GiB` on RTX 5060 Ti, `3.16 GiB` on H200 `1.5B`, `15.0 GiB` on H200 `7B`). `vLLM` and `SGLang` default to pre-allocating roughly `90%` of GPU VRAM for multi-user KV cache pools (`116–126 GiB` on H200), which reflects serving-pool configuration rather than drafter overhead and does not affect `B=1` throughput.

## Hybrid and DeltaNet state rollback

Pure attention models roll back rejected drafts by truncating the KV cache to the accepted prefix. Hybrid models with Gated DeltaNet layers and `conv1d` buffers (such as `Qwen3.5`) also carry recurrent state that mutates during verification and does not revert on truncation.

For those models, Skyfall snapshots the recurrent and `conv1d` state before each verify pass. On a partial accept, it restores the snapshot and replays the accepted prefix so rejected tokens leave no trace. That path verified at `12/12` exact parity against `no_spec` decoding. Pure attention models like `Glimmer` only need KV length truncation.

## Scope and limitations

- Single-stream decoding (`B=1`) only. Multi-user batching (`B>1`) changes the cost of verification relative to single-token decode; paged KV and ragged verification are separate work.
- Benchmarks cover `Qwen/Qwen2.5-1.5B-Instruct` and `Qwen/Qwen2.5-7B-Instruct` in BF16 across 50 prompts on one RTX 5060 Ti and one H200.
- Exact greedy match against each engine's own `no_spec` output varies across runs (`31–34/50` for Skyfall Bitspec, `26–50/50` for `vLLM`, `26–32/50` for `SGLang`) due to BF16 tile-rounding near-ties between verify and single-token matmuls.
- `vLLM` leads `coding_repo` and `rag_qa` on H200 `1.5B` and `rag_qa` on H200 `7B` with FlashAttention-3 and prefix caching enabled.
- The `2K` SimHash ring uses a linear scan, so miss latency grows linearly with ring size (`2.84 us/q` at `2K` up to `41.01 us/q` at `32K`).

Skyfall code is free for research and non-commercial use and is [available by request](https://huggingface.co/minimodels-ai/skyfall).
