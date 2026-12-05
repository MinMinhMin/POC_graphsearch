# LLM cost and latency control for a high-concurrency NL-to-structured-query feature (short question in, small JSON plan out)

Retrieval date for all provider pages below: 2026-12-04. The fetch tool summarizes pages with a small model, so figures were read through a summarizer. Figures that I could not check against a primary page are marked UNVERIFIED. Arithmetic and inferences are labelled as such.

## 1. Caching: exact-match, normalized, semantic (GPTCache, Redis, LangChain); hit rates; risks; what to cache

### Takeaway
Semantic caches can save a lot when queries repeat, but published studies show that a single global similarity threshold gives no correctness guarantee. Similar-but-different questions can return a wrong cached answer. For a query-planning feature, the safest layers are exact and normalized-question caching, with a schema/version in the key. Semantic caching should be optional, conservative, and gated by validation.

### Cited Findings
- vCache (arXiv 2502.03771): "static thresholds do not give formal correctness guarantees". Its authors propose a learned per-cached-prompt threshold under a user-set error bound, and report up to 12.5x higher hit rates and 26x lower error rates than static-threshold and fine-tuned-embedding baselines. — [vCache v5](https://arxiv.org/html/2502.03771v5)
- vCache states the core failure mode as "two prompts may be close in embedding space yet require different responses". In its appendix, mean similarity was 0.84 for incorrect hits versus 0.85 for correct hits, and the optimal per-embedding thresholds ranged from 0.71 to 1.0. — [vCache v5](https://arxiv.org/html/2502.03771v5)
- vCache measured figures (SemCacheLMArena, E5-large-v2, GPT-4o mini): a static threshold of 0.99 gave a 2.5% error rate and 37% hit rate; vCache at delta=0.02 gave 0.5% error and 41% hit rate; at delta=0.05 gave 2.0% error and 54% hit rate. A separate run reached a 57% hit rate with error below 0.5%. — [vCache v5](https://arxiv.org/html/2502.03771v5)
- vCache, classification workload (SemCacheClassification, vLLM): at delta=0.01 the hit rate was 18.1% with 0.4% error; at delta=0.03 the hit rate was 40.2% with 1.4% error. — [vCache v5](https://arxiv.org/html/2502.03771v5)
- vCache reports that GPTCache's error rate had not converged and was still rising, so its results may overstate GPTCache's performance. — [vCache v5](https://arxiv.org/html/2502.03771v5)
- The vCache benchmarks are open-ended chat prompts (LM-Arena), classification prompts, and web-search queries, not structured-query planning. — [vCache v5](https://arxiv.org/html/2502.03771v5)
- GPTCache's README headline says "Slash Your LLM API Costs by 10x" and "Boost Speed by 100x". The page gives no supporting data and links to a sample benchmark for measuring your own results. — [GPTCache GitHub](https://github.com/zilliztech/GPTCache)
- GPTCache modules: embedding generator, cache storage (SQLite, Postgres, Redis and others), vector store (FAISS, Milvus, Qdrant, PGVector and others), cache manager (LRU/FIFO/LFU/RR eviction), and a similarity evaluator (vector distance, ONNX duplicate-detection model, exact match, numpy norm). The README says semantic caches can produce false hits and false misses. — [GPTCache GitHub](https://github.com/zilliztech/GPTCache)
- GPTCache's maintainers say they no longer add support for new LLM APIs or models and recommend the generic get/set API. The project is described as in "swift development" and the API may change. Eviction counts entries, not memory, which can cause out-of-memory errors. — [GPTCache GitHub](https://github.com/zilliztech/GPTCache)
- GPT Semantic Cache (arXiv 2411.05276) swept thresholds from 0.6 to 0.9 and reported 0.8 as the best balance, with hit rates up to 68.8% and positive-hit rates above 97%. Source: a search-engine summary only. The PDF could not be parsed, so I did not check the numbers against the paper. UNVERIFIED. — [arXiv 2411.05276](https://arxiv.org/pdf/2411.05276)
- MeanCache (arXiv 2403.02694): the best threshold depends on the embedding model (0.78 for one model). GPTCache's default of 0.7 produced 233 false hits on 700 unique queries versus 89 for MeanCache. Source: search-engine summary only. UNVERIFIED. — [arXiv 2403.02694](https://arxiv.org/pdf/2403.02694)
- Redis LangCache docs: a managed semantic cache, in preview. The docs' savings formula is monthly output-token spend x hit rate, with an example of $200 spend, 60% output tokens and a 50% hit rate giving about $60 per month. The docs call it a rough estimate. — [Redis LangCache docs](https://redis.io/docs/latest/develop/ai/langcache)
- The Redis docs also warn that a threshold that is too low returns incorrect answers and one that is too high reduces hits. — [Redis blog](https://redis.io/blog/how-to-cache-semantic-search/)
- Redis marketing figures of "up to 90% cost savings" and "up to 15x faster" for cache hits appeared only in LinkedIn reposts. I did not find them on Redis's own pages. UNVERIFIED best-case claims. — [search result: Redis LangCache posts](https://redis.io/docs/latest/develop/ai/langcache)
- A Redis blog cites "up to 68.8% fewer API calls and 40-50% lower response latency" from semantic caching in general, which appears to come from the same GPT Semantic Cache study. Its cost example assumes a 30-40% hit rate, which is an illustration. — [Redis blog](https://redis.io/blog/how-to-cache-semantic-search/)
- Practitioner blogs claim production semantic-cache hit rates of about 20-45%. These are low-rigor sources. — [DEV Community](https://dev.to/gauravdagde/llm-semantic-caching-the-95-hit-rate-myth-and-what-production-data-actually-shows-8ga)
- OpenAI's latency guide says to "skip the model when possible": use code or templates for answers you already know. — [OpenAI latency guide](https://developers.openai.com/api/docs/guides/latency-optimization)
- I did not retrieve LangChain's cache documentation (InMemoryCache, SQLite, Redis, semantic caches). Not covered.

### Inferences
- (Inference) For a question-to-query-plan step, a wrong cache hit would execute the wrong query and return a confidently wrong answer. The vCache evidence that correct and incorrect hits overlap in similarity supports not trusting an embedding threshold alone. A high-risk case is two questions that differ only by an entity name, number, date or negation.
- (Inference) Recommended order of layers:
  1. Exact-match cache on the normalized question (Unicode normalization, casing, whitespace, punctuation), keyed together with schema version, prompt version, model id and any user-scope or locale fields.
  2. Optional semantic cache that is only a candidate generator: reuse a cached plan only if entities and numbers extracted from the question match the cached ones, or if the plan passes validation against the schema.
  3. LLM call.
- (Inference) Cache the plan (the small JSON), not the final answer. Plans are user-independent and can have a long TTL. Final answers depend on graph data (stale) and on the user (permissions, personalization) and should not be shared across users or be cached with long TTLs.
- (Inference) Do not cache failures, rate-limit errors, timeouts, truncated or schema-invalid outputs, or low-confidence plans. Invalidate on schema, prompt or model changes by including their versions in the key.
- (Inference) Hit rate on a closed-domain feature may be higher than the open-chat benchmarks because questions repeat (popular questions, UI-suggested questions), but no source I found measures this. Measure it by logging normalized-question frequency.

### Gaps
- No published hit-rate or error-rate data for caching structured-query plans (text-to-SQL or text-to-Cypher). All numbers above are from chat, classification or search-query workloads.
- Verified numbers for GPT Semantic Cache and MeanCache (PDF not readable here).
- LangChain cache documentation was not retrieved.
- Redis 90% and 15x claims not found on a primary Redis page.

## 2. Provider prompt caching (OpenAI, Anthropic, Google) and prompt structure

### Takeaway
All three providers cache the longest matching prefix, so the prompt should be a static system prompt plus schema first and the variable question last. The minimum-length thresholds matter here: a ~600-token prompt is below OpenAI's 1,024 and Google's 2,048-4,096 minimums, and only Anthropic Haiku 5.5 (512-token minimum) can cache it. A larger few-shot or schema block would cross the thresholds.

### Cited Findings
- OpenAI: for GPT-5.6 and later, a cacheable prefix needs 1,024 visible input tokens. For earlier models the minimum varies with request settings such as tools, images, output schemas, reasoning effort and verbosity. — [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)
- OpenAI: cached input is "discounted up to 95%". Reads cost 0.1x the normal input rate on most GPT-5.6+ models and 0.05x on GPT-6.2 Astra, GPT-6.2 Sol, GPT-6.1 Sol and GPT-6.1 Terra. Cache writes cost extra on GPT-5.6+: 1.25x for the default 30-minute lifetime, or 2.5x for 12 hours. — [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)
- OpenAI retention: GPT-5.6+ uses `prompt_cache_options.ttl` of "30m" (default) or "12h" (Responses API only). Earlier models use `prompt_cache_retention` of `in_memory` (about 5-10 minutes of inactivity, up to one hour) or `24h`. — [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)
- OpenAI routing: caches live on individual machines, and traffic above about 15 requests per minute for one prefix can overflow to other machines. Routing depends on load, a hash of the initial tokens, and `prompt_cache_key`. Caches are not shared across organizations. The page's example deployments reported token cache-hit rates of about 70% and above 90%, presented as illustrative. — [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)
- OpenAI latency guide: put stable instructions, examples and tool definitions first; keep the prefix unchanged and append new content; check `usage.input_tokens_details.cached_tokens`. The page gives no latency percentage for caching. — [OpenAI latency guide](https://developers.openai.com/api/docs/guides/latency-optimization)
- Anthropic minimum cacheable lengths: 512 tokens for Fable 5.2/5.1/5, Mythos, Opus 5.5, Opus 5, Sonnet 5.5 and Haiku 5.5; 1,024 for Sonnet 5, Sonnet 4.6, Opus 4.8; 2,048 for Opus 4.7; 4,096 for Opus 4.6, Opus 4.5 and Haiku 4.5. Shorter prompts are processed without caching and without an error. — [Anthropic prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Anthropic TTL and prices: 5-minute default (refreshed at no cost on each use), 1-hour optional. Write multipliers are 1.25x (5 min) and 2x (1 hour); reads are 0.1x by default (0.05x on Opus 5.5 and Sonnet 5.5, 0.025x on Fable/Mythos 5.1 and 5.2). Caching pays off after one read for the 5-minute TTL and after two reads for the 1-hour TTL. — [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- Anthropic structure: the cache hierarchy is tools, then system, then messages, and a change at one level invalidates that level and everything after it. Up to 4 explicit breakpoints per request, or one top-level `cache_control` for automatic caching. Pre-warming with `max_tokens: 0` moves the write ahead of the user's request. — [Anthropic prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Google: implicit caching is on by default for Gemini 2.5 and newer, with no storage fees or write surcharge. Minimum input is 4,096 tokens for Gemini 3.8 Flash, 3.6 Flash, 3.1 Pro Preview and the Gemini 4 models, and 2,048 for Gemini 2.5 models. I did not find minimums for the Flash-Lite models on the page. Discount is 90% for 3.8 Flash and 3.6 Flash, and 95% for Gemini 4. Entries are best-effort, up to 24 hours in RAM. — [Gemini caching docs](https://aistudio.google.com/docs/caching)
- Google structure: order content from static to volatile; keep `system_instruction`, `tools` and `thinking_level` identical; put timestamps, request IDs and the user question in the final message; sort JSON keys; send requests with shared prefixes close together in time; track `total_cached_tokens / total_input_tokens`. — [Gemini caching docs](https://aistudio.google.com/docs/caching)
- Explicit Gemini caching has a storage charge per 1M tokens per hour: $0.50 for 3.8/3.6 Flash (rising to $1.00 from Jan 1 2027), $1.00 for 3-flash-preview, 3.5-flash-lite, 3.1-flash-lite and 2.5-flash-lite. — [Gemini pricing](https://aistudio.google.com/docs/pricing)

### Inferences
- (Inference) With a ~600-token prompt, the schema and instructions are probably the largest static part, and only Haiku 5.5 would cache it as is. For OpenAI (1,024) and Gemini (2,048-4,096) the static prefix would need padding with useful content (more schema description, few-shot examples) to reach the threshold. Whether that pays off depends on the discounted rate for the extra tokens and on accuracy gains from the examples.
- (Inference) At high concurrency on OpenAI, one shared prefix above about 15 requests per minute may spread across machines. Using a few `prompt_cache_key` values per the guidance above can help, but the page says keys do not guarantee a hit.
- (Inference) With a 5-minute Anthropic TTL, a steady stream of requests keeps the cache warm for free; low-traffic periods will pay repeated write premiums, so the 1-hour TTL may be better for bursty traffic.

### Gaps
- No provider page gave a measured latency reduction from prompt caching for short prompts.
- Minimum cache sizes for Gemini Flash-Lite models and for OpenAI models older than GPT-5.6 were not stated in what I read. The Gemini caching page was summarized, and the last part of the Gemini pricing page (about 11,800 characters) was not read.

## 3. Routing and cascades: rules first, cheap model first, escalation

### Takeaway
Published results support large savings from cascades and routers: FrugalGPT reports up to 98% cost reduction at GPT-4-level accuracy, and RouteLLM reports more than 2x cost reduction in some cases without quality loss. Both were evaluated on general tasks, not structured-query generation, so treat the figures as upper bounds.

### Cited Findings
- FrugalGPT (arXiv 2305.05176): matches the best single LLM (for example GPT-4) with up to 98% lower cost, or improves accuracy over GPT-4 by 4% at equal cost. Its three strategies are prompt adaptation, LLM approximation and LLM cascade; the cascade learns which combination of LLMs to use per query. — [FrugalGPT abstract](https://arxiv.org/abs/2305.05176)
- RouteLLM (arXiv 2406.18665): routers trained on human preference data choose between a stronger and a weaker LLM at inference time, cutting costs "by over 2 times in certain cases" without compromising response quality. The routers kept their performance when the model pair was swapped at test time. The abstract gives no percentage of quality retained. — [RouteLLM abstract](https://arxiv.org/abs/2406.18665)
- OpenAI advises using the smallest model that meets the quality target "including on difficult cases", and using code or templates when the answer is already known. — [OpenAI latency guide](https://developers.openai.com/api/docs/guides/latency-optimization)
- Price ratios between tiers (see section 6): for example Claude Haiku 5.5 at $0.10/$0.50 per MTok versus Sonnet 5.5 at $2/$10 per MTok, a 20x difference; OpenAI gpt-5-nano at $0.05/$0.40 versus gpt-5.4-mini at $0.75/$4.50. — [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing); [OpenAI pricing](https://developers.openai.com/api/docs/pricing)

### Inferences
- (Inference) A workable cascade for NL-to-query planning: (1) exact/normalized cache; (2) rules or templates for the most common question patterns (regex or intent classifier that fills a ready-made plan); (3) cheap small model with a JSON schema; (4) deterministic validation of the plan (JSON schema, known labels/relationship types/properties, parameter types, EXPLAIN or dry-run, row-count sanity); (5) on validation failure or low confidence, retry once with the error message, then escalate to a larger model. Unlike FrugalGPT's learned scorer, plan validation is a cheap, objective signal, so no learned confidence model is needed.
- (Inference) Expected cost with an escalation rate p: cost = (1-p) x cheap + p x (cheap + large). If the large model is 20x the price and p is 10%, the blended cost is about 3x the cheap model alone, still well below always using the large model (20x). This is my arithmetic, not a published figure.
- (Inference) The escalation rate has to be measured on real traffic. No source gives one for structured-query generation.

### Gaps
- No published cascade or router results specifically for text-to-SQL or text-to-Cypher were retrieved.
- Benchmark names and quality-retention percentages for RouteLLM were not in the abstract; I did not read the full paper.

## 4. Smaller or fine-tuned models (7B-class), accuracy versus large models, serving, hardware

### Takeaway
Fine-tuning 7B-8B models on synthetic Text2Cypher data raised accuracy substantially on in-distribution tests, and a 2026 paper claims small fine-tuned models rival much larger proprietary ones. Evidence that they match frontier models on a new, private schema is thin, and comparisons across papers are not like-for-like.

### Cited Findings
- SynthCypher / Auto-Cypher (arXiv 2412.12612, NAACL 2025): on its synthetic Text2Cypher test split, using an LLM-as-judge exact-match metric (GPT-4o scored a prediction 1 if the requested information appeared in the execution results), the base instruct-tuned Llama-3.1-8B scored 30.9 and 71.4 after fine-tuning on SynthCypher; Mistral-7B 31.1 and 69.4; Qwen2-7B 14.6 and 67.1; Code-Llama-7B 38.5 and 67.1; Code-Qwen-2.5-7B 50.85 and 70.1. The table's other column (Instruct) shows baselines of 27.7-40.2. The paper's table has no GPT-4o or other large-model row. — [Auto-Cypher / SynthCypher](https://arxiv.org/html/2412.12612v2)
- The SynthCypher dataset has 29.8k instances, validated by execution against synthetic Neo4j databases, and the dataset card warns synthetic data may not reflect real-world distributions. — [search result: SynthCypher on Hugging Face](https://huggingface.co/datasets/ServiceNow-AI/SynthCypher); [paper](https://arxiv.org/html/2412.12612v2)
- Neo4j Text2Cypher (2024) dataset: 44,387 instances combined from public datasets. All fine-tuned models improved over baselines in Google-BLEU and ExactMatch. The best execution-based results were fine-tuned GPT-4o and GPT-4o-mini with an ExactMatch ratio above 30 percent. Neo4j's own Gemma-2-9B-it fine-tune was released as a demonstration, not a production solution, and was trained without hyperparameter tuning. Train and test come from the same distribution. — [arXiv 2412.10064](https://arxiv.org/abs/2412.10064); [Neo4j blog](https://neo4j.com/blog/developer/fine-tuned-text2cypher-2024-model/)
- Neo4j's benchmark blog (per a search summary) says fine-tuned models had not yet matched the closed models on execution-based evaluation. UNVERIFIED (I did not fetch that page). — [Neo4j benchmark blog](https://neo4j.com/developer-blog/benchmarking-neo4j-text2cypher-dataset)
- CYQUARK (arXiv 2606.14325): an automatic synthetic-data method for fine-tuning small models for Text-to-Cypher, claimed to let them "rival much larger proprietary models" on the major benchmarks. The abstract has no numbers. A search summary quotes about 74.25 average accuracy for a 4B model versus about 78.5 for Claude/GPT-5.5, and 71.51 for a 0.8B model; I could not verify these figures and the summary noted inconsistent model naming. — [CYQUARK abstract](https://arxiv.org/abs/2606.14325)
- CypherTurn (arXiv 2609.36987, per a search summary): Neo4j's Gemma-2-9B Text2Cypher model scored near zero on a multi-turn benchmark because of output-format failures. UNVERIFIED (not fetched). — [CypherTurn](https://arxiv.org/pdf/2609.36987)
- vLLM supports JSON-schema constrained decoding on its OpenAI-compatible server (`vllm serve <model>`), via `response_format={"type":"json_schema",...}` or `extra_body={"structured_outputs":{"json":schema}}`; backends are `auto`, `xgrammar` and `guidance`. The old `guided_json` field was removed in v0.12.0. — [vLLM structured outputs docs](https://docs.vllm.ai/en/latest/features/structured_outputs.html)
- vLLM V1 structured-output overhead (Red Hat/vLLM article): initialization is non-blocking; with fewer than 100 cached schemas, time per output token was only marginally higher than unconstrained; XGrammar did best on reused schemas and Guidance had lower time to first token for dynamic or multi-tenant schemas. No numbers given. — [Red Hat developer article](https://developers.redhat.com/articles/2025/06/03/structured-outputs-vllm-guiding-ai-responses)
- An older vLLM GitHub issue (2024) reported guided JSON at about 70 generation tokens/s versus about 800 unguided at high concurrency on an H100. It is likely outdated because the engine changed. A 2026 arXiv paper (2611.10845) reportedly measured a 1.05x-1.27x throughput slowdown from JSON constraints on Qwen3-8B and Llama-3.1-8B; I saw only a snippet. — [vLLM issue 3567](https://github.com/vllm-project/vllm/issues/3567); [arXiv 2611.10845 (UNVERIFIED)](https://arxiv.org/pdf/2611.10845)

### Inferences
- (Inference) Reported accuracy gains are on in-distribution synthetic or public datasets. A feature on a private graph schema would need its own fine-tuning set and an execution-based evaluation. The 71.4 vs 30.9 jump in SynthCypher shows that fine-tuning matters more than base-model choice for these small models.
- (Inference) Rough memory arithmetic, not from a source: a 7B model needs about 14 GB for FP16 weights (7e9 x 2 bytes), about 7 GB at 8-bit and about 4 GB at 4-bit, plus KV cache, so a single 24 GB GPU is plausible for FP16 or quantized serving. Throughput per GPU for a ~600-token prompt and ~60-token output was not found and must be benchmarked.
- (Inference) Self-hosting adds fixed GPU, operations and monitoring costs. Against the API prices in section 6 (about $0.05-0.09 per 1,000 questions on the cheapest models), self-hosting only pays off at very high volume or for data-control reasons. This is my reasoning from the cited prices.

### Gaps
- No direct, like-for-like comparison of a fine-tuned 7B model against a current frontier or small commercial model on text-to-Cypher (execution accuracy) that I could verify.
- Hardware sizing and throughput for vLLM and Ollama (tokens per second, concurrent requests per GPU) were not found in a source; the memory figures above are my own arithmetic. I found no source for Ollama specifics and did not research it.

## 5. Operational controls: rate limits, budgets, queues, timeouts, retries, circuit breakers, token limits, observability

### Takeaway
Provider docs give concrete guidance on 429/503 handling, `Retry-After`, backoff with jitter, and setting `max_tokens` close to the expected output. Circuit-breaker, quota and per-user budget practices come mostly from gateway vendors and blogs.

### Cited Findings
- OpenAI rate limits are measured as RPM, RPD, TPM, TPD (and others), per organization and per project, and whichever is hit first applies. The token estimate uses the larger of `max_tokens` and the request size, so an oversized `max_tokens` can use up TPM. — [OpenAI rate limits](https://developers.openai.com/api/docs/guides/rate-limits)
- OpenAI error handling: a 429 `slow_down` means traffic rose too quickly even within limits; 503 `server_is_overloaded` means temporary overload. Check status and `error.code`: quota and billing errors need user action and should not be retried. Once traffic reaches about 1M input TPM, raise it by no more than 50% every 15 minutes. — [OpenAI rate limits](https://developers.openai.com/api/docs/guides/rate-limits)
- OpenAI retry guidance: treat `Retry-After` as a floor and add random jitter; fall back to exponential backoff when the header is missing; cap attempts and total retry time; disable the SDK's built-in retries or count them to avoid nested retry loops; failed requests still count toward the per-minute limit; if the delay exceeds your retry budget, defer the request. — [OpenAI rate limits](https://developers.openai.com/api/docs/guides/rate-limits)
- OpenAI batching: combine tasks into one request if RPM is the bottleneck but TPM has room; use the Batch API for non-urgent work. — [OpenAI rate limits](https://developers.openai.com/api/docs/guides/rate-limits)
- Anthropic: Batch API gives a 50% discount on input and output tokens, and stacks with prompt caching. Rate limits scale by tier (Start, Build, Scale). Usage can be tracked in the Console. Cost-optimization advice: use appropriate models (Haiku for simple tasks), prompt caching, batching, and usage monitoring. — [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- Gemini batch tier is half the standard price (for example 2.5-flash-lite input $0.05 versus $0.10). — [Gemini pricing](https://aistudio.google.com/docs/pricing)
- Anthropic: `max_tokens` is a hard cutoff that can truncate mid-output; it is "usually most appropriate for multiple-choice or short-answer responses". Tool use adds system-prompt tokens (286 for Haiku 5.5 with `auto`, 406 with `any`/`tool`). — [Anthropic latency guide](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency); [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- OpenAI latency guide: record input, cached input and output tokens with each timing; track p50 and p95; check `service_tier`; on Responses API `max_output_tokens` caps reasoning and visible output together, so a low cap can leave a response incomplete. — [OpenAI latency guide](https://developers.openai.com/api/docs/guides/latency-optimization)
- Anthropic returns `cache_creation_input_tokens` and `cache_read_input_tokens` in `usage`, which allows per-request cost accounting. — [Anthropic prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching); [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- Circuit breakers (secondary sources, vendor and blog level): retries handle brief blips, a breaker handles sustained failure, and a fallback model serves traffic while the breaker is open. Without a breaker, each call waits for a timeout (often 30-60 s) and the concurrency pool fills up. One blog suggests LLM breakers need a longer rolling window (60-120 s), a failure threshold of 50-70% and a 30-60 s reset time; it is a single source without clear authority. A 60 s timeout with four attempts can hold a request four minutes plus backoff. — [Portkey blog](https://portkey.ai/blog/retries-fallbacks-and-circuit-breakers-in-llm-apps/); [MLflow article](https://mlflow.org/articles/api-error-handling-llm); [DEV Community](https://dev.to/portkey/retries-fallbacks-and-circuit-breakers-in-llm-apps-what-to-use-when-18oh)
- LiteLLM proxy documentation (per-user/team/key budgets and TPM/RPM limits) could not be read: the fetch returned empty pages twice. Not covered. — [LiteLLM docs](https://docs.litellm.ai/docs/proxy/users)

### Inferences
- (Inference) Suggested controls for this feature:
  - per-user and per-IP rate limits (token bucket) in front of the LLM call, plus a global concurrency cap (semaphore) sized below the provider's RPM/TPM;
  - a bounded queue with a short wait and a fast "busy" response, so load is shed instead of piling up;
  - a total deadline per request (a timeout per attempt, at most one or two retries with jittered backoff honoring `Retry-After`), with the retry count shared across layers;
  - a per-user daily token or cost budget plus a global daily spend alarm and hard stop;
  - `max_tokens` just above the largest valid plan (about 60 tokens expected, so 150-300 would be an assumption to tune);
  - a circuit breaker per provider/model that falls back to the cache, a rules-only path, or a second provider;
  - a log line per request with model, prompt version, input/cached/output tokens, computed cost, latency (TTFT and total), cache layer hit, and whether validation or escalation occurred.
- (Inference) Request coalescing (single-flight) for identical in-flight normalized questions avoids paying twice during bursts.

### Gaps
- LiteLLM budget and rate-limit documentation could not be retrieved.
- No source with measured effects of specific breaker thresholds for LLM APIs; the numbers above are from a blog.
- I did not retrieve current Anthropic or Google rate-limit tables.

## 6. Current API prices for small models and cost per 1,000 questions

### Takeaway
As of 2026-12-04, the cheapest small-model listings are about $0.05-0.10 per MTok input and $0.40-0.50 per MTok output (gpt-5-nano, gpt-6-luna, Claude Haiku 5.5, Gemini 2.5 Flash-Lite). For 600 input and 60 output tokens that is about $0.05-0.09 per 1,000 questions before caching. Mid-small tiers cost 3-20x more.

### Cited Findings
Price pages (retrieved 2026-12-04):
- OpenAI: https://developers.openai.com/api/docs/pricing (redirected from platform.openai.com/docs/pricing). The page shows no "last updated" date; the latest date it mentions is July 30, 2026. Standard tier, USD per 1M tokens (input / cached input / output): gpt-5.4-mini 0.75 / 0.075 / 4.50; gpt-5.4-nano 0.20 / 0.02 / 1.25; gpt-5-mini 0.25 / 0.025 / 2.00; gpt-5-nano 0.05 / 0.005 / 0.40; gpt-4.1-mini 0.40 / 0.10 / 1.60; gpt-4o-mini 0.15 / 0.075 / 0.60; gpt-6-luna 0.10 / 0.01 / 0.50; gpt-5.6-luna 0.20 / 0.02 / 1.20. The summarizer returned a subset of the page, so other models may exist. — [OpenAI pricing](https://developers.openai.com/api/docs/pricing)
- Anthropic: https://platform.claude.com/docs/en/about-claude/pricing (redirected from docs.anthropic.com). Per MTok (input / 5m write / 1h write / cache read / output): Haiku 5.5 (prompts up to 100k tokens) 0.10 / 0.125 / 0.20 / 0.01 / 0.50; Haiku 5.5 (prompts over 100k) 0.50 / 0.625 / 1 / 0.05 / 2.50; Haiku 4.5 1 / 1.25 / 2 / 0.10 / 5; Sonnet 5.5 2 / 2.50 / 4 / 0.10 / 10; Sonnet 5 2 / 2.50 / 4 / 0.20 / 10 (the page says the $2/$10 price became the standard price and the planned September 1, 2026 increase will not occur); Opus 5.5 4 / 5 / 8 / 0.20 / 20. Batch for Haiku 5.5 is $0.05 input / $0.25 output. Claude 4.7 and later models use a tokenizer that produces about 30% more tokens for the same text than earlier ones. — [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- Google: https://aistudio.google.com/docs/pricing (redirected from ai.google.dev/gemini-api/docs/pricing). Standard tier, USD per 1M tokens (input / output including thinking / cached input): gemini-2.5-flash-lite 0.10 / 0.40 / 0.01; gemini-3.1-flash-lite 0.25 / 1.50 / 0.025; gemini-3.5-flash-lite 0.30 / 2.50 / 0.03; gemini-3-flash-preview 0.50 / 3.00 / 0.05; gemini-3.6-flash and gemini-3.8-flash 0.75 / 3.75 / 0.075 through Dec 31 2026, then 1.50 / 7.50 / 0.15 from Jan 1 2027. Batch tier is half of standard. The last ~11,800 characters of the page were not read. — [Gemini pricing](https://aistudio.google.com/docs/pricing)
- Model-speed claims: Anthropic's latency page names Claude Haiku 5.5 as the fastest model for speed-critical applications, with `effort` ("low" is cheapest and fastest) as its main speed/cost control. — [Anthropic latency guide](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency)

Cost per 1,000 questions (my arithmetic, no caching: 600,000 input tokens and 60,000 output tokens, using the standard prices above; assumes the stated token counts after each provider's tokenizer and no hidden reasoning or thinking tokens):

| Model | Input cost | Output cost | Total per 1,000 questions |
|---|---|---|---|
| gpt-5-nano | $0.030 | $0.024 | $0.054 |
| gemini-2.5-flash-lite | $0.060 | $0.024 | $0.084 |
| Claude Haiku 5.5 | $0.060 | $0.030 | $0.090 |
| gpt-6-luna | $0.060 | $0.030 | $0.090 |
| gpt-4o-mini | $0.090 | $0.036 | $0.126 |
| gpt-5.4-nano | $0.120 | $0.075 | $0.195 |
| gemini-3.1-flash-lite | $0.150 | $0.090 | $0.240 |
| gpt-5-mini | $0.150 | $0.120 | $0.270 |
| gpt-4.1-mini | $0.240 | $0.096 | $0.336 |
| gemini-3.5-flash-lite | $0.180 | $0.150 | $0.330 |
| gemini-3.8-flash (to Dec 31 2026; double from Jan 1 2027) | $0.450 | $0.225 | $0.675 |
| gpt-5.4-mini | $0.450 | $0.270 | $0.720 |
| Claude Haiku 4.5 | $0.600 | $0.300 | $0.900 |
| Claude Sonnet 5.5 | $1.200 | $0.600 | $1.800 |

- Arithmetic with caching, Haiku 5.5 (my calculation): if 500 of the 600 input tokens are a cached prefix read at $0.01/MTok, input is 500,000 x $0.01/1M + 100,000 x $0.10/1M = $0.005 + $0.010 = $0.015, so the total is $0.045 per 1,000 questions (half the uncached cost), before the one-time cache writes. For gpt-5-nano the cached input rate is $0.005/MTok but the 1,024-token minimum means a 600-token prompt would not qualify.
- Arithmetic with a 30% cache hit rate on whole-question caching (my calculation): cost scales by 0.7, for example $0.090 becomes $0.063 per 1,000 questions on Haiku 5.5.
- Arithmetic at scale (my calculation): at $0.09 per 1,000 questions, 1 million questions cost about $90; at $1.80 (Sonnet 5.5) about $1,800.

### Inferences
- (Inference) At these small-model prices, the per-question token cost is a fraction of a cent. Output tokens are 25-45% of the bill in the table even though they are 10% of the volume, because the output price is 4-8x the input price.
- (Inference) Reasoning or "thinking" tokens on Gemini (billed as output) and on Claude/OpenAI reasoning-capable models may multiply the output cost several times unless thinking is disabled or set to low effort. This could dominate the cost, but I have no measured figures for this task.
- (Inference) The price cliff on Gemini 3.6/3.8 Flash on Jan 1 2027 (2x) and Haiku 5.5's pricing tier above 100k-token prompts show prices change frequently, so the cost model should read prices from configuration.

### Gaps
- The pricing pages carry no explicit retrieval-stable date, except for the date I retrieved them (2026-12-04). Prices for regional or priority tiers were not captured.
- The OpenAI page was summarized in part; other small models may be missing. I did not capture Google's Gemini 4 or other newer small models' prices.
- Tokenizer differences mean 600 tokens for one provider is not exactly 600 for another; no conversion factor besides Anthropic's "about 30%" was found.

## 7. Latency of small-model JSON calls; streaming and trade-offs

### Takeaway
I found no official, current measured latency for small models producing short JSON. The vendor docs give qualitative levers (smaller model, fewer output tokens, caching, streaming), and the only measured numbers are from one individual's blog tests, so latency has to be measured on your own traffic. For a ~60-token structured output, streaming gives little user-visible benefit because the plan is only useful once complete.

### Cited Findings
- OpenAI: measure TTFT and end-to-end latency at p50 and p95 on representative traffic; "Measure where users wait before changing the model or prompt." Reduce output tokens by asking for only the fields the application uses and computing known values in code; use a lower `reasoning.effort` for routine extraction or classification; use a smaller model such as `gpt-6-luna` for focused tasks. — [OpenAI latency guide](https://developers.openai.com/api/docs/guides/latency-optimization)
- OpenAI: streaming lets users read before generation finishes; if output is moderated before display, buffer enough text to check it; combine steps in one request where possible, and run independent lookups concurrently. Fast mode or Ultrafast mode can reduce latency at a premium price. — [OpenAI latency guide](https://developers.openai.com/api/docs/guides/latency-optimization)
- Anthropic: Haiku 5.5 is named the fastest model; fewer input and output tokens means faster responses; `max_tokens` sets a hard limit; streaming "can significantly improve the perceived responsiveness"; first engineer a prompt that works well, then optimize latency. — [Anthropic latency guide](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency)
- Anthropic: Fast mode gives up to 2.5x higher output tokens per second at premium pricing, available only for Fable 5.2, Mythos 5.2, Opus 5.5 and Opus 5 (not for small models and not with Batch). — [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- Anthropic: caching improves time-to-first-token mainly for long documents, and the page gives no specific latency figures. — [Anthropic prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Individual developer test (one run, one server location, not an official benchmark): Claude Haiku 4.5 first token in 597 ms on a medium-length prompt versus about 2,400 ms for GPT-4.1 Mini. Source is a secondary blog snippet; the article page itself returned 404 when I fetched it. UNVERIFIED. — [DEV Community](https://dev.to/kunal_d6a8fea2309e1571ee7/5-llm-apis-tested-for-latency-real-data-2026-3e4o)
- Artificial Analysis defines Time to First Token as seconds from request to first token, and for reasoning models its time-to-first-answer-token includes reasoning time. I did not retrieve per-model TTFT values for Haiku, Flash-Lite or nano models. — [Artificial Analysis methodology](https://artificialanalysis.ai/methodology/performance-benchmarking)
- A Portuguese-language article cites Google's claim that Gemini 3.1 Flash-Lite is 2.5x faster on time to first answer token than 2.5 Flash, and Artificial Analysis showing Gemini 3.5 Flash-Lite at 350 output tokens per second. Secondary; UNVERIFIED. — [horadecodar.com.br](https://horadecodar.com.br/?p=43587)
- Constrained JSON decoding on self-hosted vLLM adds modest overhead on current versions (see section 4), so using a JSON schema does not necessarily slow responses much. — [Red Hat developer article](https://developers.redhat.com/articles/2025/06/03/structured-outputs-vllm-guiding-ai-responses)

### Inferences
- (Inference) Generation time is roughly proportional to output tokens at a given tokens-per-second rate. For 60 output tokens at, say, 100-350 tokens/s (350 is the unverified Flash-Lite figure above), decoding would take roughly 0.2-0.6 s on top of the time to first token; I have no verified TTFT, so the overall figure needs measuring. These are illustrative arithmetic, not measurements.
- (Inference) Streaming reduces perceived latency for prose but little for a JSON plan that is executed only when complete. It may still help to start work early (for example, begin parsing, or kick off a speculative database query on the first field), but the OpenAI guide warns to do this only if wrong guesses are cheap.
- (Inference) Cutting the output (short field names, no explanations, no reasoning) and disabling or lowering thinking are the largest latency and cost levers for this workload, together with cache hits that avoid the call entirely (about 0 ms model time).
- (Inference) Per-request timeouts should be set from measured p95/p99 values with a hedge or fallback, not from vendor claims.

### Gaps
- No verified, dated, per-model TTFT or tokens-per-second data for the small models above (Haiku 5.5, gpt-5-nano, gpt-6-luna, Gemini Flash-Lite) for short JSON output. The Artificial Analysis leaderboard pages were not fetched directly.
- No source quantifying the latency effect of OpenAI or Google prompt caching on short prompts.
- No measurement of structured-output (JSON-schema) mode latency on the hosted APIs.
