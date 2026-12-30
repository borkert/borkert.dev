---
title: "BitSpec: training-free speculative decoding in 25 MB of RAM"
description: "Benchmarking BitSpec (exact n-gram hash tables plus a 64-byte SimHash POPCNT fallback) against vLLM 0.36.0 and SGLang 1.0.1 on Qwen2.5-1.5B-Instruct BF16 on an RTX 5060 Ti: 203.21 tok/s overall on 50 real-trace prompts (+12.2% vs vLLM, +13.5% vs SGLang), 3.1 GiB VRAM, and two bugs caught along the way."
author: Chris Borkert
---

*By Chris Borkert · December 30, 2026*

Speculative decoding usually asks for a second model. You pick a smaller draft model, load its weights into VRAM, keep its tokenizer aligned with the target, and give up memory budget before generating a single token. Prompt lookup decoding skips the draft model by copying continuations straight out of the prompt or prior output. That works well until a renamed key, changed integer, or refactored identifier breaks the exact 3-token or 4-token suffix match.

BitSpec tries to recover those broken matches for free on the CPU. It keeps three open-addressed hash tables for exact 4-gram, 3-gram, and 2-gram lookups alongside a ring buffer of 64-byte (8 x uint64) SimHash signatures computed over an 8-token suffix window with exponentially increasing weights `{2, 3, 4, 6, 9, 13, 19, 28}`. On a query, it checks exact tables first, then scans the SimHash ring with hardware `POPCNT` (`__builtin_popcountll`) against a Hamming distance cutoff of 120 out of 512 bits. The lookup order is `4g -> 3g -> SimHash -> 2g`.

Putting 2-gram behind SimHash was not my first guess, and testing it backward showed why it matters. On a 98.83 tok/s CUDA-graphed runner, running 2-gram before SimHash dropped `structured_edit` from 491.04 tok/s (no 2-gram tier at all) down to 486.85 tok/s. Short 2-token syntax pairs like quotes, colons, and braces match spuriously in JSON and YAML, stealing 15 fuzzy hits and cutting SimHash accepted tokens from 113 to 50. Moving 2-gram behind SimHash kept all 30 fuzzy hits (113 accepted tokens) and lifted `structured_edit` to 505.27 tok/s. On open-ended prose where fuzzy drafts keep missing, an adaptive cooldown skips SimHash for 6 steps after 2 consecutive zero-acceptance drafts.

---

## The numbers on an RTX 5060 Ti

Everything ran on one offline Linux box (`lin`) with an NVIDIA GeForce RTX 5060 Ti (16,311 MiB VRAM, `sm_120`, 448 GB/s memory bandwidth, driver 620.73.04) at `$0.00` cloud spend. The model is `Qwen/Qwen2.5-1.5B-Instruct` in BF16, greedy `T=0`, `max_new_tokens=192`, draft length `k=8`, batch size `B=1`.

On the earlier 12-prompt sweep (2,169 emitted tokens, `max_seq=1024`), my static-KV runner (`a5_gemv_bthd`, named BitSpec Fast) beat `vLLM 0.36.0`'s best tuned n-gram config (`min=2, max=4, k=8`):

| Stack (`n=12`, BF16) | `no_spec` tok/s | Spec overall tok/s (speedup) | `structured_edit` | `rag_code_refactor` | `free_form_prose` | Exact match | Capture / init | Peak VRAM |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `vLLM 0.36.0` (ngram) | 117.51 | 235.14 (2.001x) | 532.14 | 294.96 | 138.45 | 6/12 | 33.80 to 86.12 s | 12,892 to 14,332 MiB |
| BitSpec Fast (`a5_gemv_bthd`) | 122.76 | 247.96 (2.020x) | 604.78 | 317.91 | 142.54 | 9/12 | 1.09 s | 3,019.3 MiB |

That `no_spec` baseline mattered more than the draft logic. On the first run against Hugging Face eager decoding (38.28 tok/s), BitSpec's relative speedup matched vLLM's to within 1.2% overall. Raw throughput only caught up after replacing an explicit BF16 attention mask (which skipped FlashAttention and scanned all 1,024 KV slots) with Triton FlashDecoding, fused RoPE and KV writes, fused residual add with RMSNorm, packed SwiGLU, a two-stage fused `lm_head` plus argmax, and custom Triton BF16 GEMV kernels for `M=1`. On `gate_up` (55 MB, larger than the 32 MB L2 cache), Triton GEMV dropped latency from 145.58 us to 133.30 us (92.2% MBU). End to end, `a5_gemv_bthd` hit 84.6% MBU (8.15 ms/tok) against a 6.89 ms/tok (145.1 tok/s) pure weight-read roofline.

To check whether those numbers held up on messier prompts, I ran a 50-prompt real-trace suite (`traces.json`: 5 suites of 10 sequential prompts grounded in repo code, docs, structured templates, and tool-call traces, `max_seq=2048`). This time I added `SGLang 1.0.1` (`NGRAM`, `k=8`, BFS, Radix ON) alongside `vLLM 0.36.0` (prefix caching ON), and added BitSpec v2, which keeps the index persistent across sequential prompts in a session (`exact=512K, fuzzy=8K` during this GPU run):

| Engine (`n=50`, BF16) | Overall tok/s (speedup) | `general_structured` | `coding_repo` | `rag_qa` | `agent_tool_calls` | `general_prose` | Exact match | Capture / init | Peak VRAM |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BitSpec v2 (persistent) | 203.21 (1.700x) | 416.40 | 187.59 | 190.36 | 267.83 | 152.45 | 31/50 | 1.75 s (4.24 s total) | 3,114.7 MiB |
| BitSpec v1 (ephemeral) | 194.57 (1.628x) | 336.90 | 200.09 | 192.50 | 178.02 | 149.52 | 31/50 | 1.75 s (4.24 s total) | 3,114.7 MiB |
| `vLLM 0.36.0` (ngram) | 181.18 (1.551x) | 317.81 | 183.60 | 184.02 | 168.26 | 137.59 | 31/50 | 32.38 s | 13,000.0 MiB |
| `SGLang 1.0.1` (`NGRAM`) | 179.09 (1.526x) | 326.79 | 179.38 | 170.41 | 223.07 | 131.36 | 29/50 | 62.31 s | 14,065.0 MiB |

The `no_spec` baselines here were 119.53 tok/s for BitSpec Fast, 117.34 for `SGLang 1.0.1`, and 116.82 for `vLLM 0.36.0`. Persistent BitSpec v2 beat vLLM by 12.2% and SGLang by 13.5% overall. Repeated structure drove the lead: `general_structured` reached +31.0% vs vLLM (+27.4% vs SGLang), and `agent_tool_calls` reached +59.2% vs vLLM (+20.1% vs SGLang). Prose stayed ahead of ephemeral v1 (152.45 vs 149.52 tok/s).

Persistence lost ground on suites that jump across unrelated files. On `coding_repo` (-6.2% vs v1) and `rag_qa` (-1.1% vs v1), cross-prompt lookup latency rose from roughly 5 us to 8.89 to 10.56 us and produced occasional false-positive drafts. BitSpec v2 still beat vLLM and SGLang on both suites, used 25.33 MiB of CPU RAM for the `512K/8K` index, and kept lookup cost under 0.13% of an 8.3 ms decode step.

---

## Two lessons I learned the hard way

### A smaller fuzzy buffer won

When moving from per-prompt indexes to a persistent session index, I assumed a bigger SimHash ring would catch more cross-prompt near-matches. A CPU-only causal sweep (`exact_cap` from 64K to 1M, `fuzzy_cap` from 2K to 32K) across `traces.json` and a 115,083-token repo stress test (`stress_120k`) showed the opposite.

At 100K+ tokens, the exact hash table needs room. A 64K exact table suffered collisions that dropped `exact4` share from 72.2% to 56.1% and cut post-100K revisit speed from 760.7 to 653.6 tok/s (-14.1%). Upgrading to 512K recovered nearly all of it; going to 1M added only 0.37% overall (348.3 to 349.6 tok/s) while doubling RAM from 24.90 to 48.90 MiB.

For the fuzzy ring, smaller won at every `exact_cap`. At `exact=512K` on `stress_120k`, expanding `fuzzy_cap` from 2K to 32K dropped `tok/s` from 348.3 to 344.5 while miss latency scaled linearly from 2.84 us/q (2K) to 5.50 (4K), 10.28 (8K), 20.46 (16K), and 41.01 us/q (32K). Large fuzzy rings hold stale near-matches that fail verification and slow down miss scans. Even on `traces.json`, `512K/2K` tied or beat `4K` and `8K` (189.2 vs 188.8 and 189.0 tok/s; 1.10 vs 1.53 and 1.77 us/q). The default I recommend for `skyfall.cpp` is `512K` exact and `2K` fuzzy (24.90 MiB RAM per session).

### The DeltaNet rollback trap

Before wrapping up the 12-prompt tests, I pointed native Skyfall v1.1.38 at a cached hybrid Gated DeltaNet model (`qwen35_4b_4bit`, `model.qwen`) through `/v1/solospec/generate`. Turning on exact n-gram lookup or BitSpec produced fast, silently wrong outputs:

- `no_spec` (97.87 tok/s): `..."port":9443,...,"timeout_ms":5000,"region":"us-east-1"}`
- `exact_ngram_4_d0` (101.51 tok/s): `..."port":9,...,"timeout_ms":5-east-1"}`
- `bitspec_full_d120` (222.83 tok/s): `..."port":9443,...,"timeout_ms":500,"region":"us-east-1"}`

On `free_form_prose`, four rejected drafts pushed the hidden state into an early EOS at token 46 with zero accepted tokens. The bug sat in `Model::trim_cache()` (`skyfall.cpp:1312`). It truncates attention KV lengths after a rejected draft, but it does not snapshot or restore Gated DeltaNet's recurrent matrix or conv1d state. Every rejected draft left stale state behind for the rest of the generation.

Skyfall already defaulted `default_bitspec_here = false` for `model.qwen` and `model.glimmer`, yet `/v1/solospec/generate` still let callers pass `bit_speculative: true`. Until recurrent state stashing is wired into BitSpec rollback, I added `ops::bitspec_supported_for_model(is_qwen, is_glimmer)` and `ops::validate_bitspec_mode(...)` in `skyfall.cpp`, returned `HTTP 400` on forced BitSpec requests for those architectures, closed a missing `!model.glimmer` guard in `use_bitspec_cot`, and added a check to `self_test`. Rebuilt and tested live on the RTX 5060 Ti, `bit_speculative: true` returns `HTTP 400` and `bit_speculative: false` returns `HTTP 200`.

---

## Limits

These results only cover single-stream decoding (`B=1`) of `Qwen/Qwen2.5-1.5B-Instruct` in BF16 on one RTX 5060 Ti. Concurrent batching shifts the cost of `k+1` verification relative to single-token decode, and larger or quantized models change both acceptance rates and bandwidth ceilings.

The prompt suites are small (`n=12` and `n=50`). They verify kernel wins, tier ordering, and persistence trade-offs, not every production workload.

Exact greedy match against each engine's own `no_spec` landed at `31/50` for BitSpec v1, BitSpec v2, and `vLLM 0.36.0`, and `29/50` for `SGLang 1.0.1`. That comes from BF16 tile-rounding near-ties: a `seq_len=9` verify matmul rounds slightly differently from a `seq_len=1` decode matmul and flips an occasional argmax tie.

On the offline host, FlashInfer was disabled for `vLLM`, and vLLM's offline timings include roughly 20 to 30 ms of prefill per prompt. Separately, `torch._scaled_mm` FP8 returned `CUBLAS_STATUS_NOT_SUPPORTED` for `M=1` and `M=9` on `sm_120`, so beating the 6.89 ms/tok BF16 floor requires a custom Triton FP8 or INT8 weight-only GEMV kernel.
