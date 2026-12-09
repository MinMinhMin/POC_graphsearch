# Cascades, distillation, constrained output and graph grounding: fewer LLM calls and fewer wrong or reversed relations in KG question parsing

Scope: ways to (1) call gpt-4o-mini less often for question parsing and (2) cut wrong-relation and wrong-direction errors when it maps a question to a relation chain. Target system: Vietnamese questions, Neo4j, 23 relation types. A regex rule parser runs first; otherwise the LLM emits a {entity, relation chain + direction} plan and code compiles it to Cypher. 77% of free-form questions currently reach the LLM.

Source-quality legend: [peer] = peer-reviewed venue; [preprint] = arXiv only; [vendor] = vendor or blog claim; [secondary] = survey or aggregator quoting another paper.

Budget note: the research stopped at about 20 tool calls. Numbers marked "abstract-level" were checked against search snippets or abstracts only, not the full tables.

---

## Q1. Cascades and routing: reported accuracy-vs-cost trade-offs, and how the routing signal is computed

### Takeaway
Published cascades and routers report 2x to more than 10x cost cuts at about 95–100% of big-model quality. The headline figures (FrugalGPT "up to 98%", RouteLLM "85% on MT-Bench") are best-case points on benchmarks, and typical savings are smaller. In every paper the routing signal is one of four things:
- (a) a learned scorer over the query and/or the cheap model's answer: FrugalGPT, Hybrid LLM, RouteLLM;
- (b) the cheap model's own token-level uncertainty;
- (c) a self-verification or meta-verifier score;
- (d) active-learning uncertainty such as margin or committee disagreement: Cache & Distil.

The system here already has a cascade: rules first, then the LLM. The bigger lever is to add a middle tier (a learned small parser or classifier) with a calibrated deferral score.

### Cited Findings
- **FrugalGPT** [peer: ICML 2023 workshop, later TMLR 2024]. A learned cascade over several LLM APIs. A trained scorer judges each cheaper model's answer, and the query escalates if the score is below a learned threshold. The abstract says it "can match the performance of the best individual LLM (e.g. GPT-4) with up to 98% cost reduction or improve the accuracy over GPT-4 by 4% with the same cost." — [arXiv 2305.05176](https://arxiv.org/abs/2305.05176); [TMLR version](https://lchen001.github.io/papers/2024_FrugalGPT_TMLR.pdf)
  - The 98% is a best-case operating point. A routing survey notes that the same paper's more detailed case study matches GPT-4 at about one fifth of GPT-4's cost. — [search summary of a routing survey, arXiv 2404.13082](https://arxiv.org/pdf/2404.13082v2.pdf) [secondary]
- **Hybrid LLM** (Ding et al., ICLR 2024) [peer]. A router (a fine-tuned small encoder) predicts query difficulty: whether the small model's answer will be close in quality to the large model's. The quality target is a knob that can be changed at test time. Reported results:
  - "up to 40% fewer calls to the large model, with no drop in response quality";
  - in one setting, about 22% of queries go to Llama-2-13B with less than 1% quality drop (BART score).
  - [arXiv 2404.14618](https://arxiv.org/abs/2404.14618v1); [ICLR proceedings](https://proceedings.iclr.cc/paper_files/paper/2024/hash/b47d93c99fa22ac0b377578af0a1f63a-Abstract-Conference.html)
- **RouteLLM** (LMSYS/Berkeley, ICLR 2025) [peer]. Routers trained on human preference data from Chatbot Arena. Router types: similarity-weighted ranking, matrix factorization, a BERT classifier, and a causal-LLM classifier.
  - Cost cuts versus GPT-4 alone: more than 85% on MT-Bench, 45% on MMLU, 35% on GSM8K, at about 95% of GPT-4 quality. The paper-level claim is "over 2x" cost reduction without quality loss.
  - Adding LLM-judge labels to the training data "leads to significant improvements across all routers". One augmentation used only about 1,500 in-domain labelled samples, under 2% of the training data.
  - [arXiv 2406.18665](https://arxiv.org/html/2406.18665v4); [LMSYS blog](https://www.lmsys.org/blog/2024-07-01-routellm)
  - The blog also claims parity with commercial routers at over 40% lower cost. [vendor/author claim]
- **Token-level uncertainty cascades** (Gupta et al., ICLR 2024) [peer]. For generation tasks, deferral uses the small model's sequence probability and related token-level scores. A plain average of token logprobs is a weak deferral rule because it is biased by output length. Quantile-based aggregates, or a small learned post-hoc deferral model on these features, do better. — [arXiv 2404.10136](https://arxiv.org/pdf/2404.10136) (method level only; the exact tables were not re-read)
- **Cascade depth / deferral scores** (2026 preprint). Compares mean negentropy, probability margin, and a learned combination of logprob features as deferral scores. — [arXiv 2605.06350](https://arxiv.org/pdf/2605.06350) [preprint; numbers not extracted]
- **Proxy-confidence cascades** [preprint]. Argue that the small model's confidence alone is a limited signal and train a meta-model on signals from both small and large models. — [arXiv 2504.19391](https://arxiv.org/html/2504.19391v2)
- **Verbalized vs logprob confidence.** The evidence conflicts:
  - A cascade for automated scoring, routed on verbalized confidence, reached kappa 0.802 against 0.819 for the large LM, at 76% lower cost and 61% lower latency. — [arXiv 2604.19781](https://arxiv.org/html/2604.19781) [preprint]
  - A classification study found that reading logprobs over verbalized digits gives about the same quality as verbalized sampling (0.736 vs 0.734) in one call (1.7x cost) instead of several (6.8x). — [arXiv 2608.04899](https://arxiv.org/pdf/2608.04899) [preprint]
  - Another 2026 paper argues the calibration advantage of verbalized confidence is often overstated and depends on protocol choices. — [arXiv 2603.17839](https://arxiv.org/pdf/2603.17839) [preprint]
- **AutoMix** (Madaan et al., 2023/NeurIPS 2024) adds few-shot self-verification by the small model, plus a POMDP-based meta-verifier that decides whether to escalate. — [arXiv 2310.12963](https://arxiv.org/abs/2310.12963). Its headline ">50% cost reduction" was NOT confirmed in this session (see Gaps).

### Inferences
- **Routing signal for this system.** The cheapest strong signal for "can tier k answer?" is the margin between the top-1 and top-2 candidate plans, from either a small classifier's softmax or gpt-4o-mini's logprobs on an enumerated relation choice (see Q3). Sentence-level verbalized confidence is less reliable.
  - Inference: the output space is small (23 relations × 2 directions × up to 3 hops). That makes it much closer to classification, where Cache & Distil and the margin results apply, than to free generation.
- **Escalation can also be triggered by graph-execution checks** (empty result, type mismatch; see Q3). This signal is cheap and has no counterpart in general-purpose router papers.
- **Thresholds must be tuned on held-out data.** With the bench discipline in use (tune on dev only), set the deferral threshold on dev for a target error rate. Then report "% LLM calls avoided" and "accuracy delta" on test. This follows the Hybrid LLM "quality knob" framing.
- **Benchmarks differ from this task.** RouteLLM-style routers trained on chat preferences do not transfer to a Vietnamese domain parser. Only the method (train on your own logged LLM-vs-small outcomes) is reusable.

### Gaps
- AutoMix's exact cost-saving figure could not be verified (the search did not return its abstract).
- No paper found that reports cascade or router savings specifically for KBQA or text-to-Cypher plan generation. All numbers are from chat, QA, classification or math benchmarks.
- No study found that compares logprob and verbalized confidence specifically as cascade-deferral signals for structured semantic parsing.

---

## Q2. Distillation: training a small parser on logged LLM parses (and user feedback), data volumes, and active learning

### Takeaway
"Neural caching" means a student trained online on the LLM's own outputs, with an active-learning policy deciding when to call the LLM. It works for classification-like tasks with only hundreds to a few thousand LLM labels. Margin Sampling and Query-by-Committee beat random selection. Embedding-similarity selection, the GPTCache-style approach, was worst.

For KBQA, using an LLM to synthesize training data for a small parser reaches about 93% of fully supervised performance (FlexKBQA). A KG-specialized model as small as 0.5B, fine-tuned for path generation, beats zero-shot 70B models (GCR). Execution filtering of LLM-produced labels is the standard way to keep noise out.

### Cited Findings
- **Cache & Distil / neural caching** (Ramírez et al., Findings ACL 2024) [peer].
  - Setup: the student is T5-base with LoRA rank 16; the teacher is text-davinci-003 used zero-shot; there are 4 classification tasks of about 6k–10.6k examples each.
  - Data volume: the student starts from N=100 to 1,000 LLM labels and is retrained every 1,000 requests (every 100 requests gives similar results).
  - Online accuracy (AUC averaged over budgets, with retraining):

    | Policy | Online accuracy |
    |---|---|
    | Margin Sampling | 0.757 |
    | Query-by-Committee | 0.755 |
    | Front-loading | 0.745 |
    | Entropy | 0.741 |
    | Coreset (embedding similarity, the GPTCache-like policy) | 0.739 (worst) |
    | Random | 0.728 |

  - Filtering out wrong LLM labels with an oracle added only about 0.01 online and about 0.02 final accuracy, so confirmation bias from noisy teacher labels was a small effect.
  - Caveats: simulated i.i.d. stream, classification only, one teacher. The authors expect distribution shift to widen the gaps.
  - [arXiv 2310.13561](https://arxiv.org/html/2310.13561v1); [ACL Anthology](https://aclanthology.org/2024.findings-acl.704)
- **FlexKBQA** (AAAI 2024) [peer].
  1. Sample executable programs (SPARQL) from the KB.
  2. Have an LLM verbalize them into natural-language questions.
  3. Fine-tune a lightweight parser on these pairs.
  4. Run execution-guided self-training on unlabeled real user questions: keep only pseudo-labels whose execution answers agree with the LLM's own reasoning. This step closes the synthetic-vs-real distribution gap.
  - Result: about 93% of fully supervised performance on GrailQA, WebQSP and KQA Pro from a few-shot start.
  - [arXiv 2308.12060](https://arxiv.org/html/2308.12060v2); [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/29823)
- **GCR** (ICML 2025) [peer]. A small "KG-specialized" LM fine-tuned to generate relation paths. WebQSP Hit/F1 by model:

  | KG-specialized model | WebQSP Hit / F1 |
  |---|---|
  | Qwen2-0.5B | 87.5 / 60.0 |
  | Qwen2-1.5B | 89.2 / 63.0 |
  | Qwen2-7B | 92.3 / 72.7 |
  | Llama-3.1-8B | 92.7 / 73.1 |

  The paper says the fine-tuned 0.5B model outperforms zero-shot Llama-3.1-70B. — [arXiv 2410.13080](https://arxiv.org/html/2410.13080v1)
- **RouteLLM's data result** applies here too: about 1,500 in-domain labels (under 2% of the router's training data) gave significant router gains. — [arXiv 2406.18665](https://arxiv.org/html/2406.18665v4)
- **Hybrid LLM** trains its router from logged outcome pairs (small-model vs large-model answer quality per query). This is the same "log and learn" loop applied to routing instead of answering. — [arXiv 2404.14618](https://arxiv.org/abs/2404.14618v1)

### Inferences
- **The logging loop that fits this system:**
  1. Log every LLM plan with its normalized, entity-masked question.
  2. Keep only plans that execute non-empty and pass type checks, plus any user thumbs-up. This mirrors FlexKBQA's execution filter.
  3. Train a small model whose output is a plan label (relation chain + directions), not free text.
  - Inference: the label space is a few hundred chain templates at most. A multilingual encoder (e.g. a PhoBERT- or XLM-R-sized classifier) plus margin-based deferral is the closest analogue to the Cache & Distil setup.
- **Pick what to label by margin.** When choosing which logged items to send for human checking or to the LLM, prefer low-margin items (Margin Sampling) or items where two student checkpoints disagree (QBC). Cache & Distil found embedding-similarity selection the weakest.
- **Synthetic data from the graph** (FlexKBQA-style): enumerate valid 1–3-hop typed paths from the Neo4j schema, then have the LLM write Vietnamese paraphrases. This addresses "less dependence on hand-written rules" and gives coverage of rare relations before any real traffic exists.
- **Expected volume.** Inference from Cache & Distil and RouteLLM: a few hundred to a few thousand filtered examples should be enough for a classifier-style student to take over the common templates. This is not proven for Vietnamese KG parsing.

### Gaps
- No published study found on distilling LLM parses into a small parser specifically for Cypher or relation-chain plans. No public numbers on how fast the takeover rate grows over time in production.
- No source found that uses explicit end-user feedback (thumbs up or down) as a distillation filter for KBQA. Only execution-based filters were found.

---

## Q3. Output constraints and graph grounding: which measurably reduce wrong or reversed relations

### Takeaway
The strongest evidence is for **making invalid choices impossible rather than unlikely**:
- GCR's KG-Trie constrained decoding raises faithful (graph-existing) reasoning paths to 100%, against 48.1% without constraints on CWQ.
- Pangu's "discriminate, don't generate" design (an LM scores KB-valid candidates enumerated by a symbolic agent) set KBQA records with BERT-base and enabled 10-shot KBQA.
- Hop-by-hop selection among relations that actually exist at the current node (StructGPT, Interactive-KBQA, ToG) is the common agentic pattern. It is costlier per question (ToG: 11.6 LLM calls and about 7k tokens per question).

Direction errors are a recognized, often *silent* failure: queries run but return wrong or doubled results. The fixes are schema-triple validation and repair, which LangChain and Neo4j ship.

JSON-schema or enum constraints raise format adherence to about 100%. They help on classification-like choices but can hurt free-form reasoning.

### Cited Findings
- **GCR** (ICML 2025) [peer]. Reasoning paths within L hops of the question entities are retrieved by BFS, tokenized, and stored in a prefix tree (KG-Trie). Decoding is restricted to valid prefixes, so only paths that exist can be generated.
  - Faithfulness: 100% of paths are faithful with the constraint. Without it, CWQ's faithful ratio falls to 48.1%, even though its answer hit rate barely changes, and WebQSP accuracy and faithfulness both drop.
  - Accuracy: WebQSP Hit 92.6 vs 85.7 for RoG. CWQ Hit 75.8 with GPT-4o-mini as the reasoning LLM.
  - Hops: L=2 works best; the trie is 0.5 MB at L=1 and 7.5 MB at L=4.
  - Efficiency: 2 LLM calls and 231 tokens per question, versus ToG's 11.6 calls and 7,069 tokens.
  - The paper cites prior evidence that RoG still has about 33% hallucinated-path errors.
  - [arXiv 2410.13080](https://arxiv.org/html/2410.13080v1)
  - A related method, **DoG**, applies a dynamic vocabulary constraint so each decoding step forms a valid triple. — [arXiv 2410.18415](https://arxiv.org/pdf/2410.18415)
- **Pangu** (ACL 2023) [peer]. A symbolic agent incrementally builds only KB-valid partial plans, and an LM *scores* candidates instead of generating them, because "direct LM generation fails badly" in a large environment.
  - BERT-base with Pangu set a new state of the art on standard KBQA datasets.
  - With Codex and only 10 labelled examples it beat all prior methods on GraphQ.
  - [arXiv 2212.09736](https://arxiv.org/abs/2212.09736); [ACL Anthology](https://aclanthology.org/2023.acl-long.270)
- **Interactive-KBQA** (2024/2025) [peer, ACL 2024]. The LLM agent calls tools against the KB. One of them, `SearchGraphPatterns`, returns and ranks the predicates actually attached to the current entity, so the model picks from real relations at that node. Only 2 annotated exemplars per question type are needed. — [arXiv 2402.15131](https://arxiv.org/html/2402.15131v3)
- **Similarity ranking alone misses relations.** SELF-KBQA notes that methods which rank candidate relations mainly by semantic similarity can overlook the crucial relation. This matches the "colleague → collaborates_with" failure mode. — [search summary; AAAI paper](https://ojs.aaai.org/index.php/AAAI/article/view/29848/31476) [details not re-read]
- **Converse and inverse relations are a known LLM weakness.** The ConvRe benchmark finds LLMs fall back on shortcut learning when relation direction is flipped. A 2026 preprint builds a benchmark for inverse-relation directionality. — [arXiv 2310.05163](https://arxiv.org/html/2310.05163v1) [peer, EMNLP 2023]; [arXiv 2608.03512](https://arxiv.org/pdf/2608.03512) [preprint]
- **Text-to-Cypher direction errors.** These are not specific to this system:
  - CypherGuard: queries can parse, follow the schema and execute, yet silently return wrong results. Example: an undirected pattern matches each relationship twice and doubles counts. — [arXiv 2610.41755](https://arxiv.org/pdf/2610.41755) [preprint]
  - VeriCypher: wrong edge direction, missing constraints and entity mismatch are common on relationship-heavy templates. — [arXiv 2511.08274](https://arxiv.org/pdf/2511.08274) [preprint]
  - PIPE-Cypher: treats relationship direction as a core correctness gate because direction "can invert the meaning". — [arXiv 2606.08481](https://arxiv.org/html/2606.08481) [preprint]
  - LangChain's Cypher corrector and a Neo4j-community direction competition validate and repair directions against a schema of (Start, REL, End) triples. — [cypher-direction-competition](https://github.com/bSharpCyclist/cypher-direction-competition) [community/vendor]
- **Format constraints.** "Let Me Speak Freely?" (EMNLP 2024 Industry) [peer]:
  - Strict formats such as JSON mode degrade *reasoning* tasks.
  - On *classification* tasks JSON mode was competitive or better, which the authors attribute to it constraining the answer space and reducing answer-selection and parsing errors.
  - [arXiv 2408.02442](https://arxiv.org/html/2408.02442v3)
  - OpenAI reports that `gpt-4o-2024-08-06` with Structured Outputs scored 100% schema adherence on its complex-schema eval, against under 40% for gpt-4-0613 with prompting alone. — [OpenAI, "Introducing Structured Outputs in the API", Aug 2024](https://openai.com/index/introducing-structured-outputs-in-the-api/) [vendor; not re-fetched this session]
- **Format errors are frequent without constraints.** KB-Coder reports a logical-form format error rate above 15% for few-shot GPT-3.5-turbo on GrailQA. — [search summary, arXiv 2309.04695](https://arxiv.org/html/2309.04695v2)

### Inferences
- **Directed options with glosses.** Present each hop's options as directed, typed choices with a Vietnamese gloss, built from the schema. Example: `WORKS_FOR(Person→Organization) "làm việc tại"` and `WORKS_FOR⁻¹(Organization→Person) "nhân viên của"`.
  - Constrain the JSON schema field to an `enum` of exactly those options valid from the current node type.
  - This turns direction into part of the label, so "reversed direction" becomes a choice between two explicit options instead of a free bit.
  - Inference from Pangu, GCR and the "JSON helps classification" finding; not directly measured for this exact design.
- **Composite relations as first-class options.** Errors like "colleague → collaborates_with" are often semantically close distractors. Adding a derived option such as `colleague := works_for · works_for⁻¹` to the lexicon/enum, with its gloss, removes the need for the LLM to compose it.
  - Inference: this is the same idea as Pangu's candidate enumeration. The semantic layer (lexicon.yaml/derive.py) is the natural home for it.
- **Hop-by-hop over existing relations.** Per-hop choices among relations that exist at the resolved node can be done *without* extra LLM calls in a single plan call:
  - pre-compute the 2-hop typed path set from the resolved entity's label (GCR's L=2 sweet spot);
  - give the LLM that path menu, or constrain to it.
  - The Interactive-KBQA/ToG-style multi-call loop is only worth it for the residual hard cases, since ToG costs about 6x the calls of GCR in the GCR table.
- **Execution-guided repair, done in code.** In priority order:
  1. Type-check each hop against the schema (start label × relation × end label). This catches "wrong relation from an Organization node".
  2. If the result is empty, try the direction-flipped variant and the top-2 alternative relation from the enum logprobs. Accept only if exactly one variant is non-empty and type-valid.
  3. Otherwise re-ask the LLM once with the failure reason.
  - None of these needs extra LLM calls except step 3.

### Gaps
- No controlled study found that isolates the effect of natural-language glosses on relation options, or of "direction encoded in the label vs a separate direction field", on direction-error rate.
- No quantitative before/after numbers for LangChain's Cypher direction corrector were found; it is a tool, not an evaluation.
- The text-to-Cypher papers (CypherGuard, VeriCypher, PIPE-Cypher) were seen only as search snippets. Their quantitative error breakdowns were not extracted.

---

## Q4. Self-consistency and voting; when question decomposition helps or hurts for 2–3 hop questions

### Takeaway
For structured parsing, self-consistency gives small gains (about 0.4 to 5.5 points on text-to-SQL) at k times the cost. It is most useful when votes are grouped by *execution result*, not by string. For a cost-reduction goal, a cheaper "vote" is to read the top-k enum logprobs from one call and verify them against the graph.

Decomposition helps on complex compositional KBQA when sub-steps are grounded (Chain-of-Question, CompKBQA), but it adds error propagation, and its benefit shrinks with stronger models. For 2–3 hop chains that one structured plan can express, decomposition mostly adds calls.

### Cited Findings
- **DAIL-SQL**: adding self-consistency gave about +0.4% on Spider. Its voting is over SQL structure. — [secondary: survey arXiv 2406.08426](https://arxiv.org/pdf/2406.08426) [secondary]
- **Execution-based voting**:
  - C3 drops erroring candidates and votes on execution results. — [arXiv 2307.07306](https://arxiv.org/pdf/2307.07306)
  - MCS-SQL generates SQL from several diverse prompts and picks by most-frequent execution result. — [survey summary, arXiv 2406.08426](https://arxiv.org/pdf/2406.08426)
  - CSC-SQL's corrective self-consistency improves BIRD-dev execution accuracy by 0.72–5.54 points over plain self-consistency. — [arXiv 2505.13271](https://arxiv.org/html/2505.13271v2) [preprint]
  - OpenSearch-SQL: voting "consistently raises the performance ceiling". — [arXiv 2502.14913](https://arxiv.org/pdf/2502.14913)
- **Original self-consistency** (Wang et al., ICLR 2023) showed large gains on *arithmetic/commonsense reasoning with chain-of-thought* (e.g. GSM8K). — [arXiv 2203.11171](https://arxiv.org/abs/2203.11171) (the gains do not transfer one-to-one to short structured outputs; see the text-to-SQL figures above)
- **Decomposition: error propagation.** GenDec argues sequential decompose-then-answer pipelines are fragile because a wrong sub-answer steers the final answer. — [arXiv 2402.11166](https://arxiv.org/html/2402.11166v1)
- **Decomposition: shrinking returns.** A 2026 study across nine models finds the gains from decomposed prompting over direct prompting shrink for frontier models. Decomposition mainly helps models say "I don't know" rather than fixing knowledge gaps. — [arXiv 2602.04853](https://arxiv.org/html/2602.04853v1) [preprint; closed-book text QA, not KBQA]
- **Decomposition: KBQA gains when grounded.**
  - Chain-of-Question (Findings ACL 2024) uses progressive decomposition to guide KBQA semantic parsing and reports state-of-the-art results. — [ACL Anthology 2024.findings-acl.283](https://aclanthology.org/2024.findings-acl.283.pdf)
  - CompKBQA (EMNLP 2025) decomposes by *component* (skeleton, entity, relation) to cut relation errors in generated logical forms. — [EMNLP 2025](https://aclanthology.org/anthology-files/pdf/emnlp/2025.emnlp-main.16.pdf)
- **Cost of iterative per-hop LLM reasoning**: ToG used 11.6 LLM calls and 7,069 tokens per WebQSP question, with Hit 75.1. GCR used 2 calls and 231 tokens, with Hit 92.6. — [arXiv 2410.13080](https://arxiv.org/html/2410.13080v1)

### Inferences
- **Self-consistency at k=3–5** would multiply gpt-4o-mini cost and latency (or need parallel calls) for, by analogy with text-to-SQL, likely low single-digit accuracy gains. That runs against the goal of fewer calls.
  - A cheaper alternative: one call with logprobs on the enum'd relation tokens. Take the top-2/top-3 candidate chains, execute each in Neo4j, and choose the type-valid, non-empty one. This is "execution-guided re-ranking" at k=1 cost.
  - Reserve true multi-sample voting for low-margin cases only.
- **Decomposition for 2–3 hops.** Use structural decomposition (component-level, à la CompKBQA): resolve the entity, choose hop 1 from the node's relations, then choose hop 2 from hop-1's target type. Do this *in code within one plan*, not as separate LLM sub-questions. Free-text sub-question decomposition is mainly worth it for questions with branches or constraints (intersections, comparisons, counts), not linear chains.

### Gaps
- No KBQA-specific controlled ablation found comparing direct vs decomposed prompting by hop count (2 vs 3) and model size.
- No self-consistency numbers found specifically for relation-path or plan generation over a KG (only text-to-SQL and CoT reasoning).

---

## Q5. Semantic caching of question → plan (entity-masked key): hit rates and pitfalls

### Takeaway
Independent evidence says naive semantic caches with a single global cosine threshold produce many wrong hits:
- up to 99% false positives at threshold 0.7 in a banking-FAQ benchmark;
- 15% false matches at 0.80 vs 3% at 0.90 for code embeddings.

Realistic production hit rates are about 20–45%, and claims above 60% come from curated data or vendors. vCache (ICLR 2026) learns a per-entry threshold under a user-set error bound, with large gains over static thresholds. Its guarantee is relative to the LLM's answer, not ground truth.

Caching *plans* keyed on entity-masked, normalized questions sits between template caching and semantic caching. It avoids caching entity-specific answers but inherits the near-paraphrase/opposite-meaning risk ("A làm cho ai" vs "ai làm cho A").

### Cited Findings
- **vCache** (ICLR 2026) [peer]. The user sets a maximum error rate δ, and the cache learns an online per-cached-prompt similarity threshold to maximize hits under that bound. Reported gains versus static-threshold and fine-tuned-embedding baselines changed between versions:
  - v4: up to 2x hits, 6x fewer errors;
  - v5/ICLR: up to 12.5x hits, 26x fewer errors.
  - [arXiv 2502.03771](https://arxiv.org/html/2502.03771v5); [ICLR 2026 poster](https://iclr.cc/virtual/2026/poster/10006471)
- **Independent critique of vCache** [preprint]. A re-implementation notes that vCache's guarantee bounds disagreement with the LLM, not error against gold labels. Removing the confidence band raises hit rate to about 85% but increases stale or wrong answers. — [search summary; arXiv 2610.17544](https://arxiv.org/pdf/2610.17544) / [arXiv 2602.13165](https://arxiv.org/pdf/2602.13165) (exact attribution between these two not confirmed)
- **Static thresholds** "result in either low cache hit or high error rates". — [vCache, arXiv 2502.03771](https://arxiv.org/html/2502.03771v5)
- **Threshold vs false matches**: 15% false matches between semantically different queries at cosine 0.80 with dense embeddings, 3% at 0.90. — [arXiv 2510.26835](https://arxiv.org/pdf/2510.26835v1.pdf) [preprint]
- **Banking-FAQ benchmark** (InfoQ, 1,000 real queries): with a standard 0.7 threshold, the false-positive rate reached 99% for some embedding models. The authors conclude cache design (e.g. intent partitioning, re-ranking) matters more than the embedding model. — [InfoQ](https://www.infoq.com/articles/reducing-false-positives-retrieval-augmented-generation) [practitioner]
- **Intent partitioning**: without it, about 98% "hits" but nearly all unsafe cross-intent reuses. With per-intent partitions, 13–38% hits and zero unsafe hits. — [DEV: PromptCache part II](https://dev.to/tasenikol/promptcache-part-ii-when-high-cache-hit-rates-become-dangerous-204) [practitioner blog]
- **Typical hit rates**: about 20% (vendor figure for RAG), about 45% (repetitive student Q&A), 61–69% on curated academic data. A realistic production range is about 20–45%. — [DEV analysis](https://dev.to/gauravdagde/llm-semantic-caching-the-95-hit-rate-myth-and-what-production-data-actually-shows-8ga) [practitioner, aggregating vendor/academic numbers]
  - A single-practitioner claim of 67% hits with 0.8% false positives after 3 months has no published method. — [VentureBeat](https://venturebeat.com/orchestration/why-your-llm-bill-is-exploding-and-how-semantic-caching-can-cut-it-by-73) [anecdotal]
- **Cache & Distil**: embedding-similarity ("coreset", the GPTCache-like approach) was the *worst* policy for deciding when to reuse past LLM labels. — [arXiv 2310.13561](https://arxiv.org/html/2310.13561v1)

### Inferences
- **Key on structure, not embeddings.** Inference: the safest high-hit variant for this system is an *exact* or near-exact cache on a canonical form, not raw embedding similarity. Build the key from:
  1. entity span masked to `<PERSON>`/`<ORG>`/`<LOC>`;
  2. Vietnamese normalization (lowercase, diacritics kept, tokenized with the existing vn_nlp, stop-particles removed).
  - Only then optionally add an embedding fallback, with a high threshold, partitioned by the masked entity *type* and by detected intent/answer type.
  - Exact template matches have near-zero false-positive risk. Embedding near-misses are where direction flips hide.
- **Validate every hit against the graph.** Before reuse, check that the cached chain's first hop is type-valid for the *new* entity's label and that execution is non-empty. If not, fall through to the LLM. This makes the cache self-repairing, in the spirit of vCache's verification.
- **The cache becomes the student's dataset.** Every validated (masked question → plan) pair is a distillation example (Q2). A cache hit rate in the 20–45% production range would remove a corresponding share of the current 77% LLM traffic. This is inferred, not measured; real hit rate depends on how templated the users' questions are.
- **Direction-flip pitfall.** Paraphrases differing only in argument order ("X là sếp của ai" vs "ai là sếp của X") embed very closely but need reversed direction. The key must keep the masked entity's *position* and the wh-word's position, not just a bag of tokens.

### Gaps
- No peer-reviewed study found on caching *semantic parses/plans* (as opposed to final answers) with entity masking, and no hit-rate data for KBQA or text-to-SQL query logs.
- No Vietnamese-specific semantic-cache evaluation found.
- The vendor numbers above (Portkey/Redis/GPTCache-style "20%" and similar) were seen only via secondary aggregation; vendor docs were not fetched.
