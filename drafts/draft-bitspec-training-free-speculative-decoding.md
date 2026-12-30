---
title: "Bitspec: training-free speculative decoding in 25 MB"
description: "Architecture and benchmarks for Bitspec on Minimodels' Skyfall inference server: exact n-gram hash tables plus a 64-byte SimHash POPCNT cascade in 24.9 MiB of CPU RAM per session. 203.21 tok/s overall on 50 real-trace prompts (+12.2% vs vLLM 0.36.0, +13.5% vs SGLang 1.0.1) in 3.1 GiB VRAM on an RTX 5060 Ti."
author: Chris Borkert
---

*By Chris Borkert · December 30, 2026*

Bitspec is a training-free CPU drafter built into Minimodels' Skyfall inference server. It uses 24.9 MiB of RAM per session and needs no draft model. On 50 real-trace prompts (Qwen2.5-1.5B-Instruct BF16, RTX 5060 Ti), it runs at **203.21 tok/s in 3.1 GiB VRAM**, outpacing speculative decoding in vLLM 0.36.0 (**181.18 tok/s**, 13.0 GiB) and SGLang 1.0.1 (**179.09 tok/s**, 14.1 GiB).

On each step, it looks up candidate continuations from exact n-gram hash tables and a small ring of 64-byte SimHash signatures, then sends up to `k=8` draft tokens to the target model for a single GPU verification pass. When a renamed key, changed integer, or refactored identifier breaks an exact match, SimHash recovers the near-match using hardware `POPCNT` in a few microseconds.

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

In persistent mode, `-1` sentinel tokens mark prompt boundaries so n-grams never cross unrelated prompts. The index clears between sessions to keep state isolated.

## Benchmarks

![Real-trace decode throughput chart](/assets/bitspec-real-trace-chart.png)

All runs below used `Qwen/Qwen2.5-1.5B-Instruct` in BF16 on an RTX 5060 Ti (greedy `T=0`, `B=1`, `k=8`, 2,048-token context) across 50 real-trace prompts covering repo code, docs, structured templates, and tool-call traces.

| Engine | Overall | Structured | Tools | Prose |
| :--- | ---: | ---: | ---: | ---: |
| Skyfall Bitspec (persistent) | 203.21 (1.70x) | 416.40 | 267.83 | 152.45 |
| Skyfall Bitspec (per-prompt) | 194.57 (1.63x) | 336.90 | 178.02 | 149.52 |
| `vLLM 0.36.0` | 181.18 (1.55x) | 317.81 | 168.26 | 137.59 |
| `SGLang 1.0.1` | 179.09 (1.53x) | 326.79 | 223.07 | 131.36 |

On the remaining two suites (`rag_qa` / `coding_repo`), throughput in tok/s was `190.36` / `187.59` for persistent Skyfall Bitspec, `192.50` / `200.09` for per-prompt, `184.02` / `183.60` for `vLLM 0.36.0`, and `170.41` / `179.38` for `SGLang 1.0.1`.

Persistent `Bitspec` leads overall against both `vLLM 0.36.0` and `SGLang 1.0.1`, with the widest margins on repeated structured edits and sequential tool calls. When prompts jump across unrelated files, it trails per-prompt indexing slightly because of occasional cross-prompt false positives, while staying ahead of the other engines.

| Engine | Peak VRAM | Init / capture | Exact match |
| :--- | ---: | ---: | ---: |
| Skyfall Bitspec (persistent) | 3,114.7 MiB | 1.75 s (4.24 s total) | 31/50 |
| Skyfall Bitspec (per-prompt) | 3,114.7 MiB | 1.75 s (4.24 s total) | 31/50 |
| `vLLM 0.36.0` | 13,000.0 MiB | 32.38 s | 31/50 |
| `SGLang 1.0.1` | 14,065.0 MiB | 62.31 s | 29/50 |

Because the drafter lives in CPU RAM, Skyfall keeps GPU memory flat and starts up much faster than the full serving stacks. On a separate 12-prompt kernel benchmark (`structured_edit`, static KV cache with Triton FlashDecoding and BF16 GEMV kernels), Skyfall Bitspec hit `604.78 tok/s` and `84.6%` MBU.

*(During the 50-prompt GPU run, persistent Skyfall Bitspec used 512K exact and 8K fuzzy slots, or 25.33 MiB of CPU RAM. The default is 512K exact and 2K fuzzy.)*

## Hybrid and DeltaNet state rollback

Pure attention models roll back rejected drafts by truncating the KV cache to the accepted prefix. Hybrid models with Gated DeltaNet layers and `conv1d` buffers (such as `Qwen3.5`) also carry recurrent state that mutates during verification and does not revert on truncation.

For those models, Skyfall snapshots the recurrent and `conv1d` state before each verify pass. On a partial accept, it restores the snapshot and replays the accepted prefix so rejected tokens leave no trace. That path verified at `12/12` exact parity against `no_spec` decoding. Pure attention models like `Glimmer` only need KV length truncation.

## Scope and limitations

- Single-stream decoding (`B=1`) only. Larger batch sizes change the cost of verification relative to single-token decode.
- The `vLLM` and `SGLang` comparison covers `Qwen/Qwen2.5-1.5B-Instruct` BF16 on one RTX 5060 Ti across 50 prompts.
- Exact greedy match against each engine's own `no_spec` output landed around `31/50` (`29/50` for `SGLang`) due to BF16 tile-rounding near-ties between verify and single-token matmuls.
- The `2K` SimHash ring uses a linear scan, so miss latency grows linearly with ring size (`2.84 us/q` at `2K` up to `41.01 us/q` at `32K`).

Skyfall code is free for research and non-commercial use and is [available by request](https://huggingface.co/minimodels-ai/skyfall).
