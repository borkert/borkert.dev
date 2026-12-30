---
title: "Bitspec: training-free speculative decoding in 25 MB of RAM"
description: "Architecture and benchmarks for Bitspec on Minimodels' Skyfall inference server: exact n-gram hash tables plus a 64-byte SimHash POPCNT cascade in 24.9 MiB of CPU RAM per session. 203.21 tok/s overall on 50 real-trace prompts (+12.2% vs vLLM 0.36.0, +13.5% vs SGLang 1.0.1) in 3.1 GiB VRAM on an RTX 5060 Ti."
author: Chris Borkert
---

*By Chris Borkert · December 30, 2026*

Bitspec is a training-free CPU drafter built into Minimodels' Skyfall inference server. It runs in 24.9 MiB of RAM per session with no draft model and no extra VRAM, pairing open-addressed exact n-gram hash tables with a ring buffer of 64-byte SimHash signatures, then sending up to `k=8` draft tokens to the target model for a single `q = k + 1` verification pass on the GPU.

Exact prompt lookup breaks whenever a renamed key, changed integer, or refactored identifier interrupts a 3-token or 4-token suffix. Bitspec recovers those near-matches on CPU using hardware `POPCNT` while keeping lookup latency around 5 to 11 us per query, under 0.13% of an 8.3 ms decode step.

## Architecture

![Bitspec v2 cascade architecture](/assets/bitspec-cascade-arch.png)

Each query walks a 4-tier cascade from highest precision to lowest, stopping at the first tier that produces a continuation:

1. Tier 1a: Exact 4-gram (`O(1)` open-addressed hash lookup)
2. Tier 1b: Exact 3-gram (`O(1)` open-addressed hash lookup)
3. Tier 2: 64-byte SimHash (linear scan over `2K` slots using `POPCNT`, Hamming distance `d <= 120` out of 512 bits)
4. Tier 3: Exact 2-gram (`O(1)` open-addressed hash lookup)

Each SimHash signature packs `8 x uint64` (512 bits) computed over an 8-token suffix window with exponentially increasing weights `{2, 3, 4, 6, 9, 13, 19, 28}` so recent tokens dominate similarity without requiring an exact match.

Placing Tier 2 SimHash before Tier 3 exact 2-gram keeps fuzzy recall intact on structured output. Short 2-token syntax pairs like quotes, colons, and braces collide frequently in JSON and YAML and preempt valid near-matches when checked first. On `structured_edit`, putting 2-gram after SimHash scored `505.27 tok/s` with `113` accepted SimHash tokens, compared to `486.85 tok/s` and `50` accepted tokens with 2-gram before SimHash. For open-ended prose where fuzzy drafts rarely verify, an adaptive cooldown skips SimHash for 6 steps after 2 consecutive zero-acceptance drafts.

The rolling session index splits memory into `512K` exact hash slots and `2K` fuzzy SimHash slots (`24.90 MiB/session`). Two design rules govern that split:

- Exact tables need capacity on long contexts. At 100K+ tokens, a `64K` exact table collides enough to drop 4-gram share from 72.2% to 56.1% and cut revisit speed by 14.1%. Raising exact capacity to `512K` avoids those collisions; doubling again to `1M` adds only 0.37% throughput while doubling RAM to `48.90 MiB`.
- The fuzzy ring works best small. On a 115,083-token repo trace with a 512K exact table, `2K` fuzzy slots ran at `348.3 tok/s` with `2.84 us/q` miss latency. Growing the ring to `32K` dropped throughput to `344.5 tok/s` and pushed miss latency to `41.01 us/q` because stale near-matches fail verification and lengthen the linear scan.

In persistent mode (`Bitspec v2`), `-1` sentinel tokens mark prompt boundaries inside the shared index so n-grams never span across unrelated prompts. The index clears at session boundaries to keep state isolated per session.

## Benchmarks

![Real-trace decode throughput chart](/assets/bitspec-real-trace-chart.png)

All numbers below come from one offline Linux host with an NVIDIA GeForce RTX 5060 Ti (`16,311 MiB` VRAM, `sm_120`, 448 GB/s bandwidth) running `Qwen/Qwen2.5-1.5B-Instruct` in BF16 at greedy `T=0`, `max_new_tokens=192`, `k=8`, `B=1`, and a 2,048-token context limit. The suite contains 50 real-trace prompts (5 suites of 10 sequential prompts grounded in repo code, docs, structured templates, and tool-call traces). During this GPU run, Skyfall Bitspec v2 used 512K exact and 8K fuzzy slots (`25.33 MiB` CPU RAM); the default configuration is 512K exact and 2K fuzzy (`24.90 MiB`).

| Engine | Overall | Structured | Tools | Prose |
| :--- | ---: | ---: | ---: | ---: |
| Skyfall Bitspec v2 | 203.21 (1.70x) | 416.40 | 267.83 | 152.45 |
| Skyfall Bitspec v1 | 194.57 (1.63x) | 336.90 | 178.02 | 149.52 |
| `vLLM 0.36.0` | 181.18 (1.55x) | 317.81 | 168.26 | 137.59 |
| `SGLang 1.0.1` | 179.09 (1.53x) | 326.79 | 223.07 | 131.36 |

On the remaining two suites, throughput (tok/s) was `190.36` / `187.59` for Skyfall Bitspec v2 (`rag_qa` / `coding_repo`), `192.50` / `200.09` for v1, `184.02` / `183.60` for `vLLM 0.36.0`, and `170.41` / `179.38` for `SGLang 1.0.1`.

| Engine | Peak VRAM | Init / capture | Exact match |
| :--- | ---: | ---: | ---: |
| Skyfall Bitspec v2 | 3,114.7 MiB | 1.75 s (4.24 s total) | 31/50 |
| Skyfall Bitspec v1 | 3,114.7 MiB | 1.75 s (4.24 s total) | 31/50 |
| `vLLM 0.36.0` | 13,000.0 MiB | 32.38 s | 31/50 |
| `SGLang 1.0.1` | 14,065.0 MiB | 62.31 s | 29/50 |

`no_spec` baselines were `119.53 tok/s` for Skyfall Bitspec, `117.34 tok/s` for `SGLang 1.0.1` (Radix ON), and `116.82 tok/s` for `vLLM 0.36.0` (prefix caching ON). Persistent `Bitspec v2` leads overall by `+12.2%` over `vLLM 0.36.0` and `+13.5%` over `SGLang 1.0.1`. Recurring structure drives the margin: `+31.0%` vs vLLM and `+27.4%` vs SGLang on `general_structured`, and `+59.2%` vs vLLM and `+20.1%` vs SGLang on `agent_tool_calls`. On suites that jump between unrelated files, `Bitspec v2` trails ephemeral `v1` slightly (`coding_repo` `-6.2%`, `rag_qa` `-1.1%`) due to occasional cross-prompt false positives, while staying ahead of both vLLM and SGLang.

Footprint and startup stay compact because Bitspec adds zero model weights to GPU memory: `3,114.7 MiB` (`3.1 GiB`) VRAM vs `13.0 GiB` for `vLLM` and `14.1 GiB` for `SGLang`, with `1.75 s` CUDA graph capture (`4.24 s` total init) vs `32.38 s` and `62.31 s`.

On the separate 12-prompt kernel benchmark (1,024-token context limit, static KV cache with Triton FlashDecoding and custom BF16 GEMV kernels), Skyfall Bitspec reached `247.96 tok/s` overall (`2.020x`), `604.78 tok/s` on `structured_edit`, and `84.6%` MBU (`8.15 ms/tok` against a `6.89 ms/tok` weight-read roofline) in `3,019.3 MiB` VRAM and `1.09 s` capture, ahead of `vLLM 0.36.0` at `235.14 tok/s` (`532.14` on `structured_edit`).

## Hybrid and DeltaNet state rollback

Pure attention models roll back rejected draft tokens by truncating the KV cache length to the accepted prefix. Hybrid architectures that include Gated DeltaNet layers and `conv1d` buffers (such as `Qwen3.5`) also carry recurrent state that mutates during the `q = k + 1` verify pass and does not revert when KV lengths shrink.

For those models, Bitspec snapshots the pre-verify recurrent and `conv1d` state before verification. When a draft is only partially accepted, it restores the snapshot and replays `[0, commit_len)` so rejected tokens leave zero residual state. That rollback path verified at `12/12` exact parity against `no_spec` decoding. Pure attention models such as `Glimmer` require only KV length truncation.

## Scope and limitations

- All numbers cover single-stream decoding (`B=1`). Concurrent batching changes the cost of `q = k + 1` verification relative to single-token decode.
- The `vLLM 0.36.0` and `SGLang 1.0.1` comparison covers `Qwen/Qwen2.5-1.5B-Instruct` BF16 on one RTX 5060 Ti across `50` real-trace prompts (`12` prompts for the roofline run).
- Exact greedy match against each engine's own `no_spec` output landed at `31/50` for Bitspec v1, Bitspec v2, and `vLLM 0.36.0`, and `29/50` for `SGLang 1.0.1`, due to BF16 tile-rounding near-ties between `seq_len=9` verify and `seq_len=1` decode matmuls.
- The `2K` fuzzy SimHash ring uses a linear scan over `POPCNT` distances, so miss latency scales linearly with ring size (`2.84 us/q` at `2K` up to `41.01 us/q` at `32K`).
