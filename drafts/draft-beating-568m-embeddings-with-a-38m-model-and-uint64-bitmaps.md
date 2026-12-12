---
title: "Beating 560M-Class Embedding Models with a 38M Domain Encoder and uint64 Bitmaps"
description: "On 51,634 U.S. Code sections and 800 held-out queries, a 38.1M domain-tuned encoder beats 568M BAAI/bge-m3 on both accuracy (71.0% vs. 69.4% top-1) and latency (2.0x faster). Across all 35.2 million passages of English Wikipedia, 64-byte uint64 bitmaps plus NVMe mmap reranking cut pinned index RAM from 72.1 GB to 2.25 GB (32x smaller) at 11.4 ms median search latency."
---

*December 2026*

I built two public search demos to test how far a small embedding model and bitwise integer scans can be pushed before reaching for heavy vector databases:

- **Live U.S. Code Search and Chat (51,634 federal statutes):** [alternative-ricky-principle-arab.trycloudflare.com](https://alternative-ricky-principle-arab.trycloudflare.com)
- **Live Full English Wikipedia Search (35,206,650 passages across 6.41M articles):** [image-missile-chicago-suppliers.trycloudflare.com](https://image-missile-chicago-suppliers.trycloudflare.com)

The hard part of legal and encyclopedic search is the vocabulary gap between how people ask questions and how source text is written. A user types "Can an airline bump me from an oversold flight without paying me?" or "Can my boss fire me for talking about my paycheck?", while the relevant statute talks about concerted activities or unfair labor practices and never uses the word "bump." Before handing three or five passages to a language model to write a cited answer, a fast matcher has to pull the right paragraphs out of tens of thousands or tens of millions in a few milliseconds.

The standard recipe is to drop in a 560M-to-600M-parameter general embedding model such as BAAI/bge-m3 (568M)[^2] or Qwen3-Embedding-0.6B (596M)[^5] and keep 1024-dimensional FP16 vectors in memory. That works well at 50,000 rows, where the vector table is 100 MB. At 35 million passages, those same 1024-dimensional FP16 vectors take **72.1 GB of pinned RAM**, overflowing a 64 GB server before a language model even loads.

I wanted to test two practical questions. First, on a specialized corpus like the United States Code[^1], can a model roughly 15 times smaller (38.1M parameters), trained for 10 minutes on how statutes cite one another, beat a 568M general embedder on both accuracy and speed? Second, when scaling up 680x to all **35,206,650 passages of English Wikipedia**, how do 64-byte (8 x uint64) binary bitmaps plus cold NVMe SSD reranking stack up against six popular open-weight embedding models from Alibaba, BAAI, Microsoft/intfloat, Nomic, Qwen, and Snowflake?

On the 800-query U.S. Code benchmark, the **38.1M domain encoder** beat 568M BAAI/bge-m3 in pure vector search (**71.0% vs. 69.4% top-1**, **0.7651 vs. 0.7470 MRR@10**, **2.03x faster** under paired GPU load, and half the index memory) and reached **72.0% top-1** (**0.7809 MRR@10**) when paired with a **0.90 ms** sparse keyword lookup. On the 35.2-million-passage Wikipedia build, packing corpus-whitened 33.4M embeddings into **64-byte (8 x uint64) fingerprints** shrank pinned RAM from **72.10 GB down to 2.25 GB (32x smaller)**, preserved **100% of the model's exact dense top-1 accuracy** (71.6% vs. 71.6% on the 100,000-passage multi-vendor slice, beating 596M Qwen3-Embedding-0.6B at 71.2%), indexed all 35.2 million passages in **29.4 minutes** on a single GPU, and answered full-Wikipedia queries in **11.36 ms median latency** on an Apple M5 Ultra Mac Studio (~8.3 ms uncontended).

---

## Teaching a 38M encoder how statutes link together

For the U.S. Code matcher, I started from Snowflake's Apache-2.0 arctic-embed-s checkpoint (33.2M backbone parameters, 384 dimensions)[^3] and added a 5M parameter projection and asymmetric query-predictor head outputting 512 dimensions (38.1M active query parameters total). Out of the box, the untuned 33.2M model scored **66.1% top-1** (0.7239 MRR@10) and trailed 568M bge-m3 on the 400 plain-English scenario questions (**43.3% vs. 49.0% top-1**).

To teach it federal statutory structure without leaking anything from the evaluation set, all 800 test target sections and 300 validation sections were held out completely, leaving 50,534 sections for training (verified at zero exact, 7-gram, or 8-gram overlap against the 800 test queries). Most of the training signal came directly from Congress's own cross-references. Federal laws constantly cite other laws ("except as provided in section 1343 of title 18"). Blanked-out citations yielded 29,715 natural context-to-target pairs where one paragraph describes the situation governed by another statute, supplemented by 2,891 plain-English scenario and topic queries generated on the training sections.

Two training choices made that 10-minute run (1,000 steps, 585 seconds on M5 Ultra MPS, $0 cloud spend) pay off:

1. **Same-subchapter hard negatives.** General embedders miss most often when 30 sections inside the same tax or criminal chapter share 80% of their vocabulary. Every training batch contrasted each query against lookalike statutes from the exact same subchapter alongside top keyword confusers.
2. **Isotropic spread regularization (SIGReg).**[^4] Small models fine-tuned on a narrow domain tend to pack thousands of vectors into a narrow cone. Penalizing uneven variance across random 1D projections forced neighboring statutes to spread evenly across all 512 output dimensions, which also makes 1-bit sign quantization work cleanly later.

---

## U.S. Code benchmark (51,634 sections, 800 locked queries)

<figure class="figure-box">
  <img src="/assets/charts/uscode_38m_domain_vs_568m.png?v=1" alt="Figure 1: U.S. Code 51,634-section statutory retrieval accuracy and latency Pareto comparing TF-IDF, untuned 33.2M, 568M BAAI/bge-m3, and our trained 38.1M domain encoder, 80-byte bitmap, and 0.90 ms BM25+ hybrid">
  <figcaption class="figcaption"><strong>Figure 1. U.S. Code Statutory Search (51,634 Sections, 800 Held-Out Queries, Apple M5 Ultra).</strong> Fine-tuning the 38.1M encoder for 10 minutes on statutory cross-references lifts plain-English scenario top-1 accuracy from 43.3% to 51.8% (beating 568M BAAI/bge-m3 at 49.0%) while running 2.03x faster under paired GPU load (8.16 ms vs. 16.56 ms median).</figcaption>
</figure>

All configurations below were scored on the same 51,634 U.S. Code sections and 800 held-out queries (400 keyword-heavy queries and 400 plain-English scenario questions with statutory jargon removed) on an Apple M5 Ultra. Fusion weights and bitmap candidate budgets were chosen strictly on the disjoint 300-query validation split.

| Configuration | Params | Index Build | Index RAM | Overall R@1 | Overall R@5 | Scenario R@1 | Overall MRR@10 | Query p50 (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **TF-IDF** (word 1-2 + char 3-4 sparse CSR) | 0M | 26.0 s | 353.2 MB | 54.9% | 71.0% | 30.5% | 0.6210 | 72.60 |
| **Fast BM25+ Inverted Index Only** (CPU CSC) | 0M | 22.4 s | 121.7 MB | 52.1% | 67.1% | 24.3% | 0.5858 | 0.90 |
| **Untuned arctic-embed-s** (0-step baseline) | 33.2M | 39.7 s | 37.8 MB | 66.1% | 80.4% | 43.3% | 0.7239 | 3.88 (7.75 load) |
| **BAAI/bge-m3** (zero-shot FP16 MPS) | 567.8M | 170.0 s | 100.9 MB | 69.4% | 82.4% | 49.0% | 0.7470 | 10.32 (16.56 load) |
| **Trained 38.1M Domain Encoder** (dense only) | **38.1M** | **38.5 s** | **50.4 MB** | **71.0%** | **83.9%** | **51.8%** | **0.7651** | **5.71 (8.16 load)** |
| **Trained 38.1M + 80-Byte uint64 Bitmap** (top 1,024) | **38.1M** | 40.6 s | 55.4 MB* | 70.9% | 83.9% | 51.5% | 0.7640 | 9.85 (load) |
| **Trained 38.1M + 0.90 ms BM25+ Hybrid** | **38.1M** | 60.9 s | 172.1 MB | **72.0%** | **86.1%** | **52.8%** | **0.7809** | **7.60 (9.22 load)** |

*\*The 51k-row U.S. Code bitmap benchmark kept both the 4.13 MB bitmap table and the 50.4 MB dense matrix in RAM before moving cold rerank vectors to NVMe mmap for the 35.2M Wikipedia engine below.*

To verify that the accuracy gain came from the trained weights rather than XML chapter headers, I also re-indexed the trained 38.1M model on the exact plain-text strings used by bge-m3 (section heading, title, and body only, with zero chapter metadata). It scored **71.3% top-1** and **0.7721 MRR@10**, beating 568M bge-m3 by 2.5 MRR points on byte-identical text.

---

## What the 0.90 ms keyword lookup and uint64 bitmaps actually buy you

It helps to be candid about where sparse keyword fusion and binary bitmaps help at 51,000 documents versus where they only pay off at tens of millions.

The **0.90 ms keyword boost** in the hybrid row is a field-weighted BM25+ compressed-sparse-column matrix (weighting section headings 3.2x, chapter headings 2.2x, and body text 1.0x across words, light word stems, bigrams, and 4-character prefixes). Multiplying a query against only its active posting lists takes **0.90 ms** on CPU and lifts top-1 accuracy from 71.0% to **72.0%** (86.1% top-5) by catching exact statutory terms and multi-digit section numbers like 1983 or 1343. The cost is memory: that sparse matrix takes **121.7 MB of RAM** on top of the 50.4 MB dense vectors (**172.1 MB total**), which is 1.7x more index RAM than bge-m3's 100.9 MB dense table even though the neural encoder is 15x smaller.

The **uint64 bitmap** packs each passage's semantic direction into 64 bytes (8 x uint64, or 512 bits) by whitening and rotating the dense embedding onto an even-variance frame and recording 1 bit per dimension (1 if positive, 0 if non-positive), optionally appending 16 bytes (2 x uint64) of hashed rare title stems on statutory text. On U.S. Code, scanning 80-byte bitmaps (4.13 MB total) to keep the top 1,024 statutes retained **97.75% of the true answers** and scored **0.7640 MRR@10**. At 51,634 rows, though, a bitmap prefilter does not make queries faster: you still run the 38.1M query encoder (~5.5 ms) to produce the query's sign bits, and an M5 Ultra already multiplies a query vector against a 50.4 MB FP16 matrix in under 0.2 ms.

Bitmaps stop being an optional prefilter and change the entire storage architecture once the corpus grows 680x larger.

---

## Scaling to all 35,206,650 passages of English Wikipedia

To test real corpus scale, I downloaded the English Wikipedia dump (wikimedia/wikipedia 20231101.en, **6,406,966 indexed articles**)[^6] and stream-chunked every article into **35,206,650 passages** (~75 words per passage, stored in an 18.54 GB flat binary file on external NVMe SSD with zero passage text held in RAM).

<figure class="figure-box">
  <img src="/assets/charts/wikipedia_35m_multivendor_bitmaps.png?v=1" alt="Figure 2: Multi-vendor English Wikipedia benchmark across 7 embedding models on 500 held-out queries and pinned index RAM at 35,206,650 passages">
  <figcaption class="figcaption"><strong>Figure 2. English Wikipedia at 35.2 Million Passages (6.41M Articles).</strong> Left: zero-shot retrieval accuracy across seven open-weight embedders on a shared 100,000-passage Wikipedia slice (500 held-out queries plus 4,487 hard same-article sibling distractors). Right: pinned RAM required to hold all 35,206,650 passage vectors in memory, dropping 32.0x from 72.10 GB (1024d FP16) to 2.25 GB with 64-byte uint64 bitmaps and cold NVMe SSD mmap reranking.</figcaption>
</figure>

Instead of holding 27 GB to 72 GB of floating-point vectors in RAM, the live Wikipedia engine splits search into two tiers:

```
# 1. Encode the incoming question with the 33.4M model and pack 512 whitened sign bits
q_vec  = encode_arctic_s_33m(query_text)             # 4.92 ms p50 on M5 Ultra (~3.14 ms idle)
q_bits = pack_whitened_512_bits(q_vec @ W_zca_512)   # 64 bytes (8 x uint64)

# 2. Tier 1 (In-RAM): 28-thread C11 + ARM64 NEON XOR + hardware POPCNT over all 35,206,650 rows
top_512_ids = neon_popcnt_top_512(ram_bitmaps_2_25gb, q_bits)        # 5.58 ms p50 (4.66 ms idle)

# 3. Tier 2 (Cold NVMe SSD): mmap MADV_RANDOM gather of 512 INT8 vectors (196 KB read, 0 GB RAM)
top_10_ids  = nvme_mmap_int8_rerank(ssd_embs_13_5gb, top_512_ids, q_vec)  # 0.32 ms p50
passages    = pread_passage_texts(ssd_passages_18_5gb, top_10_ids)        # 0.26 ms p50
```

Using a single rented NVIDIA RTX PRO 6000 Server GPU, encoding all **35,206,650 Wikipedia passages** into 64-byte bitmaps (2.253 GB) and cold INT8 rerank vectors (13.52 GB) finished in **29.4 minutes** (1,765.9 seconds sustained at **19,937 passages/sec**, under $1 of GPU time). Those files were streamed back onto an external NVMe drive attached to the Mac Studio, where only the **2.253 GB bitmap array** stays in RAM.

### Multi-vendor benchmark across 7 open-weight embedding models

To see what you gain and what you give up against larger models from across the open-weight ecosystem, I benchmarked six popular dense embedders alongside untuned Snowflake arctic-embed-s (33.4M, zero Wikipedia fine-tuning) on the exact same **500 held-out Wikipedia queries** (58 curated OpenQA questions, 200 entity-masked discovery queries, and 242 fine-grained paragraph queries). Because holding six separate 72 GB indexes in RAM is impractical, all seven models were first compared head-to-head on a shared **100,000-passage stratified Wikipedia slice** containing all 500 target passages plus 4,487 hard sibling paragraphs from the same articles (with zero overlap against the 100,000 random passages used to fit the ZCA whitening matrix).

| Model / Retrieval Engine | Params | 35.2M Pinned RAM | 1x GPU Throughput (35.2M Build) | Query Encode p50 | 100k Slice R@1 | 100k Slice R@5 | 100k Slice MRR@10 | 100k Article R@1 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **BAAI/bge-m3** (1024d FP16) | 568M | 72.10 GB (32x) | 2,588 p/s (3.78 h) | 5.57 ms | **80.2%** | 94.2% | **0.8598** | 93.0% |
| **Snowflake/arctic-embed-l-v2.0** (1024d FP16) | 568M | 72.10 GB (32x) | 2,570 p/s (3.80 h) | 5.40 ms | 79.4% | **95.2%** | 0.8552 | 93.0% |
| **Alibaba-NLP/gte-ModernBERT-base** (768d BF16) | 149M | 54.08 GB (24x) | 3,034 p/s (3.22 h) | 6.30 ms | 76.0% | 93.4% | 0.8291 | 92.8% |
| **intfloat/e5-large-v2** (1024d FP16) | 335M | 72.10 GB (32x) | 2,624 p/s (3.73 h) | 5.39 ms | 73.2% | 94.0% | 0.8224 | **93.2%** |
| **nomic-ai/nomic-embed-text-v1.5** (768d FP16) | 137M | 54.08 GB (24x) | 2,625 p/s (3.73 h) | 4.45 ms | 73.0% | 92.4% | 0.8092 | 90.2% |
| **Qwen/Qwen3-Embedding-0.6B** (1024d BF16) | 596M | 72.10 GB (32x) | 901 p/s (10.86 h) | 13.15 ms | 71.2% | 91.4% | 0.7973 | 89.8% |
| **Snowflake/arctic-embed-s** (384d Dense Exact Ref) | 33.4M | 27.04 GB (12x) | 14,929 p/s (0.66 h) | 3.09 ms | 71.6% | 91.6% | 0.8009 | 90.6% |
| **Ours: 33.4M + 64B uint64 POPCNT + SSD mmap** | **33.4M** | **2.25 GB (1x)** | **19,937 p/s (0.49 h)** | **3.09 ms (4.92 M5U)** | **71.6%** | **92.0%** | **0.8025** | **90.6%** |

*\*Throughput and single-query encode latencies in the table above were measured on the same NVIDIA RTX PRO 6000 Server GPU for uniform hardware parity across all seven checkpoints; the M5 Ultra stage-by-stage latencies over all 35.2 million rows are detailed below.*

Three results stand out in the multi-vendor table:

1. **Zero accuracy loss from 64-byte bitmap filtering plus INT8 SSD reranking.** Comparing the bottom two rows, replacing exact 384-dimensional FP16 search (27.04 GB at Wikipedia scale) with a 64-byte (8 x uint64) Hamming scan plus top-512 INT8 mmap reranking lost **0.0% top-1 accuracy** (71.6% vs. 71.6% Passage R@1, 92.0% vs. 91.6% R@5, and 90.6% vs. 90.6% Article R@1). Whitening the 384-dimensional embeddings onto a 512-bit frame produced balanced bits (mean activation 0.4994, mean pairwise bit correlation 0.0224), so 512 sign bits preserve angular neighborhoods faithfully.
2. **Beating a 596M embedder at 1/18th the parameters and 1/32nd the RAM.** Even zero-shot without Wikipedia fine-tuning, the 33.4M bitmap engine edged out 596M Qwen3-Embedding-0.6B on every retrieval metric (71.6% vs. 71.2% Passage R@1, 90.6% vs. 89.8% Article R@1) while indexing **22x faster** (29.4 minutes vs. 10.86 hours) and using **32x less RAM** (2.25 GB vs. 72.10 GB). It also matched 137M nomic-embed-text-v1.5 on Article R@1 (90.6% vs. 90.2%) and Passage R@5 (92.0% vs. 92.4%) at **24x less RAM** (2.25 GB vs. 54.08 GB).
3. **The honest gap against 568M zero-shot leaders.** Without domain fine-tuning on Wikipedia, the untuned 33.4M encoder trails 568M BAAI/bge-m3 (80.2% Passage R@1, 93.0% Article R@1) and 568M arctic-embed-l-v2.0 (79.4% Passage R@1, 93.0% Article R@1) by 7.8 to 8.6 points on strict single-paragraph R@1, though the gap narrows to **2.4 points on Article R@1** (90.6% vs. 93.0%) and **2.2 to 3.2 points on Passage R@5** (92.0% vs. 94.2% to 95.2%), which is the window typically handed to a language model in retrieval-augmented generation. If you want those extra points back on a specific corpus, the U.S. Code experiment shows the path: 10 minutes of in-domain contrastive + SIGReg fine-tuning pushed the same 33M-to-38M architecture past 568M bge-m3.

### Full 35,206,650-passage latency and recall on Apple M5 Ultra

Running the same 500 queries against the **entire 35,206,650-passage English Wikipedia index** on the Mac Studio (measured while a separate 4B model training job was actively sharing the GPU and memory bus, alongside standalone kernel timings):

| Pipeline Stage across 35,206,650 Passages | Mechanism on Apple M5 Ultra | Median p50 (Under GPU Load) | Uncontended Peak | Pinned RAM |
| :--- | :--- | ---: | ---: | ---: |
| **1. Query Encode + 512-Bit Pack** | 33.4M compiled FP16 encoder + ZCA sign pack | 4.92 ms | 3.14 ms | 0.07 GB (model) |
| **2. Full 35.2M Bitmap Scan** | 28-thread C11 + ARM64 NEON byte popcount (128B-aligned) | 5.58 ms | **4.66 ms** (481 GB/s) | **2.253 GB** (64 B/row) |
| **3. Top-512 Exact Rerank** | 16-thread NVMe mmap (MADV_RANDOM) INT8 cosine (196 KB read) | 0.32 ms | 0.24 ms | **0.00 GB** (13.52 GB SSD) |
| **4. Top-10 Passage Text Fetch** | Parallel POSIX pread on flat binary offsets + passages | 0.26 ms | 0.22 ms | **0.00 GB** (18.54 GB SSD) |
| **End-to-End 35.2M Search** | **All 6,406,966 English Wikipedia articles** | **11.36 ms** (19.47 ms p95) | **~8.3 ms** | **2.253 GB index** |

Across all 35,206,650 passages, Stage-1 bitwise POPCNT pruned the corpus by **68,763x** (from 35.2 million rows down to 512) in **5.58 ms** while retaining **86.2%** of the exact ground-truth target paragraphs. After the 0.32 ms NVMe SSD rerank, the live engine found the right Wikipedia article in the top 10 on **81.6%** of queries (63.0% Article R@1, 74.6% exact passage R@10 across all 35.2M paragraphs, and **91.7% R@10** on within-article paragraph disambiguation) while leaving 97% of the machine's memory free for language models and application traffic.

## References

[^1]: Office of the Law Revision Counsel of the U.S. House of Representatives, *United States Code XML Release Point 119-154* (public domain, 51,634 sections parsed across all 54 Titles), <https://uscode.house.gov/download/download.shtml>.
[^2]: Jianlv Chen, Shitao Xiao, Peitian Zhang, Kun Luo, Defu Lian, and Zheng Liu, *BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation* (arXiv:2402.03216, MIT License, 2024), <https://huggingface.co/BAAI/bge-m3>.
[^3]: Luke Merrick, Danmei Xu, Gaurav Nuti, and Daniel Campos, *Arctic-Embed: Scalable, Efficient, and Accurate Text Embedding Models* (arXiv:2405.05374, Apache-2.0 License, 2024), <https://huggingface.co/Snowflake/snowflake-arctic-embed-s> and <https://huggingface.co/Snowflake/snowflake-arctic-embed-l-v2.0>.
[^4]: Randall Balestriero and Yann LeCun, *Sketched Isotropic Gaussian Regularization (SIGReg)* (2025).
[^5]: Qwen Team, Alibaba, Microsoft/intfloat, and Nomic AI open-weight embedding baselines: <https://huggingface.co/Qwen/Qwen3-Embedding-0.6B>, <https://huggingface.co/Alibaba-NLP/gte-ModernBERT-base>, <https://huggingface.co/intfloat/e5-large-v2>, and <https://huggingface.co/nomic-ai/nomic-embed-text-v1.5>.
[^6]: Wikimedia Foundation, *English Wikipedia Dump (wikimedia/wikipedia 20231101.en, CC-BY-SA 3.0 / GFDL)*, <https://huggingface.co/datasets/wikimedia/wikipedia>.
