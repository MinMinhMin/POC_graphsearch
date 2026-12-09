# Templates vs. free-form Text-to-Cypher for KG QA, and how such systems are evaluated

Research date: 2026-12-04. Source dates are given in each bullet. "Verified" means I read the page or PDF text. "Search-summary" means I only saw a search-engine summary or snippet and did not open the primary page, so check it before quoting. Lines marked "Inference" are my own.

## 1. What Neo4j and the GraphRAG community recommend (2025-2026): Text2Cypher vs. semantic-layer/tool retrievers vs. MCP vs. agentic

### Takeaway
Neo4j's current position (Text2Cypher guide, Feb 2026) is that Text2Cypher is best as an exploratory or fallback tool. Frequent questions should get prewritten, dedicated query tools. Neo4j's own tooling follows this: its GraphRAG Python package lets an LLM route between retrievers, and its MCP server exposes only generic schema and read-Cypher tools. Independent comparative evidence for templates over free-form Cypher is thin. The one head-to-head study found is small (40 questions) and its numbers changed between versions.

### Cited Findings
- Neo4j "Text2Cypher guide" (Alex Gilmore, 9 Feb 2026), verified: "Text2Query works best as either an exploratory or a general fallback tool." Frequent, moderately complex requests may justify "a prewritten query tool". Frequent complex requests "should have their own dedicated tool". The guide does not use the term "semantic layer". — [Neo4j Text2Cypher guide](https://neo4j.com/blog/genai/text2cypher-guide/)
- Same guide, verified:
  - Failure risk rises with question complexity ("so does the chance that the generated query will fail").
  - Large schemas "can overload the context and confuse the LLM".
  - Frontier models "are slower and more expensive and may still struggle with some cases".
  - Recommended practices:
    - Include node labels, relationship types, property names and types, and indexes in the schema.
    - Use few-shot examples with a similarity threshold.
    - Run deterministic validation, such as regex checks for write queries. This "does make our Text2Cypher workflow more rigid".
  — [Neo4j Text2Cypher guide](https://neo4j.com/blog/genai/text2cypher-guide/)
- Neo4j's Text2CypherRetriever announcement (Will Tai, 1 Nov 2024), verified:
  - It claims Text2Cypher is "relatively the most consistent approach for different question variations", based on internal studies. No data or method is published.
  - The generated query is "not guaranteed to be syntactically correct or return correct results".
  - If the query cannot execute, a `Text2CypherRetrievalError` is raised.
  — [Neo4j blog, Effortless RAG with Text2CypherRetriever](https://neo4j.com/blog/developer/effortless-rag-text2cypherretriever/)
- Neo4j GraphRAG Python introduced `ToolsRetriever` (Sept 2025; search-summary, page was 403 to my fetch). It uses an LLM to pick among retrievers (vector, hybrid, Text2Cypher and others) converted to tools via `Retriever.convert_to_tool()`. Source-code docs describe it as "uses an LLM to select appropriate tools for retrieval based on user input". The parameter name differs between a Neo4j blog post (`tools=`) and a third-party skills file (`retrievers=`), so check the current API. — [Source-code docs](https://neo4j.com/docs/neo4j-graphrag-python/current/_modules/neo4j_graphrag/retrievers/tools_retriever.html); [Medium/Neo4j post](https://medium.com/neo4j/introducing-toolsretriever-in-the-neo4j-graphrag-python-package-04d0c3773f62)
- Neo4j's AI page describes a graph retrieval agent that plans with an LLM and calls vector plus graph, Text2Cypher, and "SME Cypher template" retrievers (search-summary). — [neo4j.com/ai](https://neo4j.com/ai/)
- Neo4j GraphAcademy's GraphRAG course says Text2Cypher suits precise, entity-centric questions and aggregations. It struggles with ambiguous language and open-ended questions, and needs good schema understanding (search-summary). — [GraphAcademy retrievers](https://graphacademy.neo4j.com/courses/workshop-graphrag-introduction/3-querying/2-retrievers/)
- The official Neo4j MCP server tools (verified, docs page):
  - `get-schema` (read-only): introspects labels, relationship types and property keys.
  - `read-cypher` (read-only): "Execute arbitrary Cypher (read mode)". It rejects writes, schema/admin operations and PROFILE queries.
  - `write-cypher`: carries the warning "LLM-generated queries can cause harm. Use only in development environments."
  - `list-gds-procedures` (read-only).
  - `NEO4J_MCP_READ_ONLY=true` hides write tools, and read-only mode takes precedence over `--tools` selection.
  - Read-only tools make an extra database round-trip to guarantee they are read-only.
  - So the official MCP server is itself a generic "LLM writes Cypher" interface with guardrails, not a predefined-template interface.
  — [Neo4j MCP tools docs](https://neo4j.com/docs/mcp/current/tools/)
- LangChain's Neo4j "semantic layer" pattern: tools (information, recommendation, memory) wrap fixed Cypher, and the LLM chooses a tool and fills its parameters via OpenAI function calling (search-summary). — [LangChain semantic layer docs](https://python.langchain.com/docs/use_cases/graph/semantic/)
- Neo4j's use of "semantic layer" in 2026 posts mostly means a governed metadata or knowledge layer for agents, not the tool-and-template pattern. Examples are Bratanič's post and a Text-to-SQL agent post. In that Text-to-SQL post, the claimed gains (about 20-30% fewer tokens, about 10-point accuracy gain on complex questions) come from a demo of 3 questions on a small dataset, each run 10 times, and the post is promotional. — [Neo4j: The payload (semantic layer, memory)](https://neo4j.com/blog/genai/the-payload-the-semantic-layer-memory-and-the-loop-that-fills-it/) (search-summary); [Text-to-SQL semantic layer post](https://neo4j.com/blog/agentic-ai/how-a-neo4j-semantic-layer-makes-your-text-to-sql-agent-smarter-and-cheaper/) (verified)
- Neo4j agentic-MCP evaluation (Tomaž Bratanič, 2 Sept 2025), verified:
  - The agent was Claude 3.7 Sonnet with only the generic MCP-Neo4j-Cypher tool.
  - Mean score was 0.71, with about 3.6 tool calls per question.
  - Accuracy dropped sharply on questions with 3 or more hops and on noisy questions (typos, colloquial phrasing).
  - Capping the agent at 10 steps cut the mean to 0.535.
  - Recommendation: expose schema as MCP resources to save a tool call.
  — [Neo4j: Evaluating graph retrieval in MCP agentic systems](https://neo4j.com/blog/developer/evaluating-graph-retrieval-in-mcp-agentic-systems/)
- The only direct comparison I found of domain-specific MCP tools (with Cypher templates) vs. generic text-to-Cypher is Mandarapu and Kunkunuru, "Domain-Specific MCP Tools vs. Generic Text-to-Cypher" (arXiv 2603.15080, Mar 2026; aiDM @ SIGMOD 2026). This is search-summary only:
  - BiomedQA, 40 pharmacology questions: MCP tools 98%, schema-aware text-to-Cypher 85%, standalone GPT-4o 75% (v3).
  - A second benchmark of 139 questions reportedly gave MCP 99% vs. text-to-Cypher 83%.
  - An earlier version (v2) and the project page reported text-to-Cypher at 0/40. Treat the figures as unstable and self-reported.
  - The paper's proposed hybrid is to try MCP tools first and fall back to text-to-Cypher when no tool matches.
  — [arXiv 2603.15080](https://arxiv.org/pdf/2603.15080v3); [project page](https://samyama-ai.github.io/samyama-graph-book/paper6_aidm.html)
- The Neo4j Text2Cypher (2024) dataset paper (Ozsoy et al., arXiv 2412.10064, Dec 2024) gives context on accuracy. The dataset has 44,387 instances (39,554 train, 4,833 test). Baseline execution match for the best models in Neo4j's benchmarking post was only about 30%. — [arXiv 2412.10064](https://arxiv.org/html/2412.10064v1); [Neo4j benchmarking post, 12 Nov 2024](https://neo4j.com/blog/developer/benchmarking-neo4j-text2cypher-dataset/)

### Inferences
- Inference: the practical Neo4j-aligned architecture is a frequency-by-complexity split. Common intents become named tools with parameterized Cypher. Free-form Text2Cypher stays behind a read-only role as a fallback. Neo4j's guide supports this, but I found no Neo4j document that states it as a "templates beat Text2Cypher" claim with data.
- Inference: the "semantic layer" term is overloaded. Neo4j 2026 content uses it for governed metadata. LangChain and the community use it for tool-wrapped Cypher. Notes and a final report should use "tool-based/template retrievers" to avoid ambiguity.
- Inference: the 2026 MCP-vs-text-to-Cypher result is directionally plausible. Templates avoid schema and direction errors by construction. But it is a 40-question, self-reported study with a version-to-version swing from 0% to 85% for the baseline, so it should be treated as weak evidence.

### Gaps
- No independent, large-scale comparison of template/tool retrievers vs. Text2Cypher on the same questions and graph.
- The ToolsRetriever page was not fetchable, so its exact API and guidance come from search summaries.
- I did not open arXiv 2603.15080 myself, so the benchmark details are second-hand.

## 2. Multi-hop handling: how relation chains are planned and how errors compound with hop count

### Takeaway
Accuracy falls as hops increase, and strict step-level correctness falls faster than lenient answer-level scores. The Neo4j MCP agent evaluation shows a sharp drop at 3 or more hops. The multi-hop-specific failure modes in text-to-Cypher are mostly direction, anchoring and path-length errors. I found no controlled KGQA study that gives accuracy by hop count with a clean error-compounding model.

### Cited Findings
- Neo4j agentic MCP eval (Sept 2025): "Accuracy decreased sharply on more complex (three-or-more hop) questions." The agent used about 3.6 tool calls per question, and the cap at 10 steps hurt. Gold answers were LLM-generated and the judge was GPT-4o-mini, so there is bias risk. — [Neo4j blog](https://neo4j.com/blog/developer/evaluating-graph-retrieval-in-mcp-agentic-systems/)
- Reaction-KG Text2Cypher study (arXiv 2601.16038, 22 Jan 2026), verified. It used 1,200 single-step and 1,200 multi-step queries with path lengths 2, 3 and 4, and GPT-4.1-mini at temperature 0. Reported multi-step error types:
  - Endpoint anchoring errors (treating the target as the pathway start).
  - Traversal-direction violations.
  - Pathway-length errors.
  One-shot prompting largely removed zero-shot multi-step failures. A generic validator or checker loop missed about 86-95% of task-specific failures. Per-length numbers are only in figures, not text. — [arXiv 2601.16038](https://arxiv.org/html/2601.16038)
- CypherBench (arXiv 2412.18702 v2, Apr 2025), verified. An error analysis of 50 wrong gpt-4o and 50 wrong llama3.1-8b predictions found common errors: reversed relation direction, entity-linking failures, and patterns not aligned with the question. The benchmark covers 12 graph-matching patterns. — [CypherBench](https://arxiv.org/html/2412.18702v2)
- Hybrid-DMKG (arXiv 2512.00881) reportedly finds that lenient accuracy is roughly flat across hops while a strict metric requiring every intermediate step to be correct declines as hop count rises, and that decomposition mitigates error propagation (search-summary; multimodal KG, not Cypher). — [arXiv 2512.00881](https://arxiv.org/pdf/2512.00881)
- A Fano-style bound paper (arXiv 2509.21199) describes an "accuracy cliff" in single-pass multi-hop reasoning, with cross-step error accumulation. It is about text QA, not KGs (search-summary). — [arXiv 2509.21199](https://arxiv.org/html/2509.21199v2)
- KaLLM 2024 paper "Multi-hop Question Answering over Knowledge Graphs using LLMs" says LLMs struggle to generate queries that capture multi-hop reasoning logic, and proposes few-shot examples showing the reasoning for Cypher and SPARQL (search-summary). — [arXiv 2404.19234](https://arxiv.org/pdf/2404.19234)
- The SAFE paper argues multi-hop benchmarks can overstate performance by rewarding spurious correctness (search-summary). The CypherLens paper also found 7.75% of queries on the Neo4j Twitter dataset flagged as "correct by coincidence" (verified, see section 4).

### Inferences
- Inference: if each hop is a roughly independent decision with success p, a chain of n hops succeeds with about p^n. For example, p=0.9 gives 0.73 at 3 hops. The studies above are consistent with a steep drop but none fits this model, so treat it as a rule of thumb, not a result.
- Inference: for person -> organization -> person chains, the most likely free-form errors are wrong relationship direction, reusing a variable for the wrong node, and not excluding the anchor person from the final result. All three are named in the sources above as multi-hop failure types.
- Inference: a predefined 2-hop template, such as "colleagues via shared organization" with parameters {person, relation type}, takes the planning problem away from the LLM. Only entity resolution and intent choice remain as error sources.

### Gaps
- No published accuracy-by-hop table for text-to-Cypher that I could verify. The reaction-KG paper has it only in figures.
- No source specific to person-organization-person style social/professional graphs.

## 3. Constrained decoding and structured outputs; semantic parsing to an intermediate representation

### Takeaway
There are three guarantee mechanisms:
- JSON-schema or enum structured outputs and function calling, which constrain which labels or relationship types the model can name.
- Grammar-constrained decoding, which can embed the schema in the grammar so only valid labels, relationships and properties can be emitted.
- Graph-grounded token masking (GraphRAFT).

All of these guarantee validity, not correctness. KBQA research has long used logical forms (S-expressions) and query graphs as an intermediate representation, with entity and relation retrieval done afterwards.

### Cited Findings
- GraphRAFT (Neo4j-affiliated, arXiv 2504.05478 v2, revised 12 Nov 2025), verified:
  - It applies a logits processor that masks invalid tokens before softmax, using the graph schema and entities found in the question.
  - It "does not require any formal grammar".
  - It states that labels, relationship types and entities that do not exist in the graph are masked out, so invalid queries are not generated.
  - On STaRK-prime it reports Hit@1 63.71 vs. 40.9 for the best prior baseline. On STaRK-mag it reports 69.64 vs. 65.40.
  - Removing constrained decoding lowered results, most when only 10% of the training data was used.
  - Limits: it needs fine-tuning with question-answer pairs, an LLM plus vector search for entity resolution, and about 18 hours on a 40 GB A100 to reproduce. It was tested only on Cypher and Neo4j, and not on WebQSP or CWQ.
  — [GraphRAFT](https://arxiv.org/html/2504.05478v2)
- Schema-constrained grammar-guided generation of GQL (Melo and Pan, Huawei; ISWC 2025 Companion, Nov 2025), verified from PDF text:
  - Placeholders for node type, property and relation are added to the query-language grammar once, then expanded automatically from the input schema. The result enforces syntax and schema compliance at decoding time, and can also enforce property datatypes.
  - A subset grammar (read-only, no CREATE/UPDATE/DELETE) can be used for QA-only graphs.
  - It cites tools that support custom CFGs: transformersCFG, Synchromesh, Outlines, XGrammar, and llama.cpp GBNF. It also cites prior work reporting a runtime increase from grammar-constrained generation.
  - It is a 5-page position or proposal paper. I saw no accuracy numbers.
  — [CEUR Vol-4085 paper12](https://ceur-ws.org/Vol-4085/paper12.pdf)
- Extending Confidence-Based Text2Cypher with Grammar and Schema Aware Filtering (arXiv 2605.10318, 2026) studies grammar and schema filtering as post-generation steps (search-summary only). — [arXiv 2605.10318](https://arxiv.org/pdf/2605.10318)
- Structured output benchmarks (JSONSchemaBench, Geng et al., arXiv 2501.10868; search-summary):
  - Tested Guidance, Outlines, llama.cpp, XGrammar, OpenAI and Gemini on about 10K real-world JSON schemas.
  - Coverage of schemas varied widely: the best framework supported about twice as many as the worst.
  - Constrained decoding improved downstream task performance by up to about 4%.
  — [JSONSchemaBench](https://arxiv.org/html/2501.10868v3)
- XGrammar (Dong et al., arXiv 2411.15100) uses a byte-level pushdown automaton and splits the vocabulary into precheckable and runtime-checked tokens. It reports up to 100x lower per-token latency for CFG decoding (search-summary). — [XGrammar](https://pdf.arxiv.org/pdf/2411.15100)
- Grammar-constrained SPARQL decoding for KGQA (arXiv 2502.03992) is said to guarantee grammatical correctness in low-resource settings (search-summary). — [arXiv 2502.03992](https://arxiv.org/pdf/2502.03992)
- ChatKBQA (Findings of ACL 2024; arXiv 2310.08975):
  - It fine-tunes open LLMs (Llama-2-7B, ChatGLM2, Baichuan2) to generate an S-expression logical form first. Entities and relations are then replaced by unsupervised phrase-level retrieval over the KB, and the form is converted to SPARQL.
  - It reports state of the art on WebQSP and CWQ. About 74% of test questions have a gold-matching logical form under beam search.
  — [ChatKBQA](https://arxiv.org/html/2310.08975v3) (search-summary)
- CypherBench (Dec 2024 / Apr 2025) argues that many KBQA methods assume entity IDs are given or use custom logical forms that lack grouping and variable-length paths. It instead proposes domain-specific property-graph views of Wikidata with small schemas that fit in an LLM context. Results: claude-3.5-sonnet 61.58% EX, gpt-4o 60.18%, best open model (qwen2.5-72b) 41.87%, models under 10B parameters below 20%. — [CypherBench](https://arxiv.org/html/2412.18702v2)
- GQLBench (ACL 2026; search-summary) reports the best model, gemini-3-flash, at about 35% average execution accuracy across Cypher and ISO GQL. Text2GQL-Bench (arXiv 2602.11745) reports at most about 4% zero-shot EX on ISO-GQL, rising to about 50% with 3-shot. These show that exotic query dialects hurt, a point in favor of restricted or intermediate formats. — [GQLBench via ACL](https://aclanthology.org/2026.acl-long.1476.pdf); [Text2GQL-Bench](https://arxiv.org/html/2602.11745)
- Function calling (LangChain semantic-layer template) restricts the model to selecting a tool and filling its parameters (search-summary). — [LangChain docs](https://python.langchain.com/docs/use_cases/graph/semantic/)

### Inferences
- Inference: for a closed set of intents, a JSON-schema output with enums for intent, relationship type and entity type (via structured outputs or function calling) gives a hard validity guarantee with no custom grammar work. A custom grammar or GraphRAFT-style masking is only needed if the LLM must emit Cypher.
- Inference: none of these mechanisms prevents semantically wrong but valid output, such as a valid label on the wrong direction or the wrong entity. Direction and anchoring errors (section 2) pass schema validation. A query-plan DSL in which direction is implied by the relation definition removes that class of error.
- Inference: entity linking is the shared weak point. CypherBench lists it as a main error category, and GraphRAFT, ChatKBQA and others all add an explicit retrieval or resolution step.
- Inference: query-plan DSLs are not found as named, evaluated systems in the sources I looked at. A DSL is effectively the logical-form idea (ChatKBQA's S-expression, or a JSON plan) compiled deterministically to Cypher.

### Gaps
- I found no head-to-head published comparison on one Cypher benchmark of structured outputs, grammar-constrained decoding, and free-form generation.
- No verified numbers for hosted structured-output features (OpenAI or Anthropic) on KGQA specifically. The JSONSchemaBench numbers are about generic JSON.
- The Melo and Pan paper has no accuracy results. The grammar-filtering paper 2605.10318 is search-summary only.

## 4. Evaluation of text-to-Cypher / KGQA: metrics, gold sets, benchmarks, weaknesses, set size

### Takeaway
Execution-based result comparison is the dominant standard. It is brittle (false negatives from aliases and column order) and also gives false positives (coincidental correctness). Text-similarity and exact-match metrics are weaker still. Published benchmarks have data-quality and coverage problems. Gold sets should be built from queries that execute on the real graph with human-verified answers. Eval-set size should be chosen with a confidence-interval calculation.

### Cited Findings
- CypherLens (Mohammadi et al., PVLDB 19(12), 2026), verified from PDF text. It names five weaknesses of execution accuracy (EA):
  - Metric brittleness: semantically equivalent queries penalized for aliases, column order or projection. In the paper's example, a returned alias differed from the gold column name and scored 0.
  - Cypher does not return fixed tables (nested objects, maps, nodes), so results need normalization.
  - Error opacity (a failure gives no cause).
  - Binary scoring: extra columns score 0, the same as nonsense.
  - Coincidental correctness: on the Neo4j Twitter dataset, 7.75% of queries were flagged as correct-by-coincidence candidates.
  CypherLens adds Exact Match, Soft Match and Dice metrics, a query-type classifier and an LLM error diagnoser. Full benchmarking of its own diagnostic accuracy is left to future work. — [CypherLens PDF](https://www.vldb.org/pvldb/vol19/p4558-mohammadi.pdf)
- CypherBench (v2, Apr 2025), verified. EX treats two result tables as identical if row and column permutations make them equal (from Spider). Its Provenance Subgraph Jaccard Similarity (PSJS) measures overlap of the MATCH subgraph. About 49% of Neo4j Text2Cypher (2024) questions are not tied to any executable graph, so execution metrics cannot be computed for them. — [CypherBench](https://arxiv.org/html/2412.18702v2)
- Neo4j benchmarking post (12 Nov 2024), verified. It used two procedures: translation (text comparison of queries, metric Google-BLEU) and execution (run both queries, compare result strings, metric ExactMatch). Exact match is "affected by simple changes like a newline or an extra space". Best execution matches were about 30% (GPT-4o and a fine-tuned model). — [Neo4j benchmarking post](https://neo4j.com/blog/developer/benchmarking-neo4j-text2cypher-dataset/)
- Neo4j Text2Cypher guide (Feb 2026) names the same two procedures, translation and execution. — [Text2Cypher guide](https://neo4j.com/blog/genai/text2cypher-guide/)
- Agentic evaluation in Neo4j's MCP post scores the final answer rather than the intermediate query. It used about 200 question-answer pairs, grouped by hops and by noise. Gold answers were generated by an LLM (Claude 4.0) with no stated verification, and the judge was GPT-4o-mini. — [Neo4j blog](https://neo4j.com/blog/developer/evaluating-graph-retrieval-in-mcp-agentic-systems/)
- Other benchmarks (search-summary unless stated):
  - AmbiGraph-Eval (arXiv 2508.09631): 560 ambiguous queries.
  - Text2GQL-Bench (arXiv 2602.11745, 2026; page text read in part): argues that template-composed benchmarks like GQLBench "cannot produce multi-step MATCH queries or queries with genuine business semantics". It also says GQLBench lacks coverage of graph-native difficulty, question abstraction and schema aliasing.
  - GQLBench (ACL 2026): about 27K Cypher examples.
  - PIPE-Cypher (arXiv 2606.08481): a generation pipeline with execution validation and an LLM judge.
  - Text2Cypher (2024) dataset: 44,387 instances.
- Eval-set size and statistics:
  - Anthropic's "Adding Error Bars to Evals" (Nov 2024; arXiv 2411.00640) recommends reporting standard error of the mean, using question-level paired differences for model comparisons, and doing power analysis to choose the number of questions. — [arXiv 2411.00640](https://arxiv.org/html/2411.00640v1); [Anthropic engineering post](https://www.anthropic.com/engineering/statistical-approach-to-model-evals) (search-summary)
  - A 2025 position paper (Bowyer, Aitchison, Ivanova) argues CLT-based error bars are too narrow for small, specialized benchmarks (search-summary). I did not capture its URL.
- Reported LLM-as-judge use: Neo4j's MCP evaluation (above) and PIPE-Cypher both use LLM judges. I found no verified study that measures judge agreement with humans for Cypher answers.

### Inferences
- Inference: a gold set for a specific graph should store, per question, the gold Cypher, the expected answer set verified by a human, the hop count, intent class, and whether the question is answerable. Score by comparing normalized result sets, not query text. Also diagnose with CypherLens-style error labels.
- Inference: because of coincidental correctness, a gold set should include some questions where a plausible wrong traversal returns a different answer on the actual data. For example, add decoy edges (the wrong direction, a person with the same name) so that a wrong query visibly fails.
- Inference: sample size arithmetic (standard binomial). With n=100 questions and accuracy 0.8, the 95% half-width is about 8 points. n=400 gives about 4 points. So a few hundred questions is the minimum to distinguish systems that differ by 5 points, and stratifying by hop count and intent needs more. Per-stratum results from small n should be reported with intervals or as descriptive only. I found no source prescribing a specific size for text-to-Cypher.
- Inference: 40-question studies (such as the MCP-vs-text2cypher comparison) cannot support strong conclusions: at n=40 the half-width is about 10-12 points.

### Gaps
- No standard recommended eval-set size for KG QA found.
- No verified evidence on LLM-as-judge reliability for KGQA answers.
- I could not read CypherLens details beyond the demo paper, and some benchmark entries are search-summary only (GQLBench, AmbiGraph-Eval, PIPE-Cypher).

## 5. Multilingual and low-resource considerations, Vietnamese in particular

### Takeaway
I found no published Vietnamese text-to-Cypher or Vietnamese KGQA-with-LLM benchmark. The Vietnamese semantic parsing literature is text-to-SQL (ViText2SQL, 2020) and adjacent areas. It suggests word segmentation and a Vietnamese pretrained model help, and that non-English questions lose accuracy relative to English. No source I found directly compares translate-then-parse with direct parsing for Vietnamese.

### Cited Findings
- ViText2SQL (Nguyen, Dao, Nguyen; Findings of EMNLP, Nov 2020), verified: the first public large-scale Vietnamese text-to-SQL dataset. Automatic Vietnamese word segmentation improves the parsing results of both baselines (EditSQL, IRNet). NPMI helps schema linking. Latent syntactic features from a Vietnamese dependency parser help. Monolingual PhoBERT outperforms multilingual XLM-R. The page I read did not discuss diacritics. — [ACL Anthology](https://aclanthology.org/2020.findings-emnlp.364)
- Vietnamese Spider and BIRD translations exist as Hugging Face datasets (ViSpider with 11,840 items, ViBIRD with 10,962). The datasets are translated, not natively authored (search-summary). — [ViSpider](https://huggingface.co/datasets/hoadm/vispider/blob/main/README.md); [ViBIRD](https://huggingface.co/datasets/hoadm/vibird/blob/main/README.md)
- A VLSP 2025 semantic-parsing challenge study on Vietnamese AMR parsing reported a best F-score of 0.58 with a fine-tuned Qwen3 (search-summary). It is adjacent to KGQA, not the same task. — [VLSP 2025](https://preview.aclanthology.org/ingest-luhme/2025.vlsp-1.34.pdf)
- ViHERMES (arXiv 2602.07361, Feb 2026) is a Vietnamese healthcare-regulation graph-grounded multi-hop QA benchmark, built with LLM-generated QA. It is not a formal graph-query dataset (search-summary). — [ViHERMES](https://arxiv.org/pdf/2602.07361)
- An older ontology-based Vietnamese QA system over DBpedia with a query graph (Bui, 2018, about 900 QA pairs; search-summary) is a pre-LLM baseline. — [arXiv 1911.12267](https://arxiv.org/pdf/1911.12267)
- Multilingual text-to-SQL work (search-summary):
  - MultiSpider (Dou et al.) reports accuracy falling by about 6.1 points on non-English questions.
  - MultiSpider 2.0 (arXiv 2509.24405) describes a substantial multilingual gap across eight languages.
  - IndicDB (arXiv 2604.13686, Apr 2026) reports an execution-accuracy drop per language relative to English (about 64.69% baseline).
  - Dialect2SQL notes that datasets built by translating English ones depend on translation quality.
  — [MultiSpider](https://arxiv.org/pdf/2212.13492); [MultiSpider 2.0](https://arxiv.org/html/2509.24405v1); [IndicDB](https://arxiv.org/pdf/2604.13686); [Dialect2SQL](https://arxiv.org/html/2501.11498v1)

### Inferences
- Inference: for a Vietnamese front end, three decisions matter. (a) Diacritics: users often type without diacritics, which creates ambiguity, so entity matching should normalize via an accent-stripped index while keeping the diacritic form for display. This is my reasoning, not a sourced result. (b) Word segmentation: Vietnamese syllables are space-separated, so multi-syllable words and names need segmentation or n-gram matching. ViText2SQL supports segmentation helping for parsing models. (c) Schema, labels and intents can stay in English and the LLM can map Vietnamese phrases to them, which limits the number of Vietnamese-specific components.
- Inference: constraining the output to an enum-based schema (section 3) reduces the multilingual risk, because the LLM only has to classify the question into a fixed intent set and extract entity strings, not write Cypher in a second language.
- Inference: since no Vietnamese KGQA benchmark exists, a project needs to build its own Vietnamese gold set. Questions should be natively written, with variants with and without diacritics, instead of translated from English.

### Gaps
- No Vietnamese text-to-Cypher, KGQA-with-LLM, or NL-to-graph-query benchmark found.
- No direct translate-then-parse vs. direct-parse comparison for Vietnamese. The multilingual text-to-SQL results are indirect.
- The effect of missing diacritics on LLM parsing was not found in any source.

## 6. Hybrid rules/templates front end plus LLM fallback: when it makes sense and documented limits of rule-based parsers

### Takeaway
Hand-built rule or template parsers are precise on covered questions but fail silently or return nothing on uncovered phrasings, and they get hard to maintain as question complexity grows. Neo4j's own guidance and the MCP-tools-first-then-fallback proposal both point to a hybrid: deterministic handling of frequent intents, generated Cypher only as a guarded fallback.

### Cited Findings
- Hand-crafted templates have restricted coverage, so the method "can be very fragile when unseen question formulations are used". As questions get more complex "the number of possible templates becomes intractable" (biomedical QA survey, arXiv 2111.05937; search-summary). — [arXiv 2111.05937](https://arxiv.org/pdf/2111.05937)
- A query-structural-pattern QA paper (arXiv 1910.09760; search-summary) argues that rule-based dependency-parse-to-query approaches are hard to maintain: "it is extremely difficult to enumerate all the rules and eliminate conflicts among the rules". Template methods are "good in terms of precision" but "suffer the problem of template deficiency in real scenarios". It also cites a PVLDB 2018 observation that "none of the template-based methods can answer the question if the required templates are missing". — [arXiv 1910.09760](https://arxiv.org/pdf/1910.09760)
- QUINT (WWW 2017) frames hand-crafted templates and rules as the main limitation of prior KGQA and learns templates automatically; the NEQA thesis extends this with continuous learning (search-summary). — [QUINT](https://www.ccs.neu.edu/home/mirek/papers/2017-WWW-QUINT.pdf)
- Neo4j's guide supports dedicated tools for frequent requests and Text2Query as fallback (see section 1). — [Text2Cypher guide](https://neo4j.com/blog/genai/text2cypher-guide/)
- The MCP-vs-text-to-Cypher paper proposes MCP tools first and text-to-Cypher fallback when no tool matches (search-summary). — [project page](https://samyama-ai.github.io/samyama-graph-book/paper6_aidm.html)
- Neo4j's validation advice includes deterministic checks (such as regex checks for write queries), which "make our Text2Cypher workflow more rigid". — [Text2Cypher guide](https://neo4j.com/blog/genai/text2cypher-guide/)
- Text2Cypher guard rails in Neo4j's MCP: `read-cypher` rejects writes, schema/admin operations and PROFILE, and read-only mode takes precedence over tool selection. — [Neo4j MCP docs](https://neo4j.com/docs/mcp/current/tools/)

### Inferences
- Inference: a hybrid makes sense when (a) a small set of intents covers most real traffic, (b) wrong answers are costly, and (c) the schema is stable. It makes less sense when questions are exploratory and varied.
- Inference: the key design risk of the hybrid is the router. A rules front end that is too permissive returns a wrong templated answer, and one that is too strict sends everything to the fallback. The router should return "no match" rather than a best guess, and log fallbacks so frequent ones can be promoted to templates. The sources above support the principle (missing template means no answer), but none evaluates router errors directly.
- Inference: a fallback should run through a read-only role, a schema allow-list check (labels and relationship types parsed from the generated query), a row limit and a timeout. I found these only partly in sources (read-only mode, regex checks), so the rest is engineering judgment.
- Inference: evaluation of a hybrid should report coverage (share answered by rules), precision on the rule path, accuracy on the fallback path, and end-to-end accuracy separately.

### Gaps
- The rule-parser limitation sources are older (2017-2019) or surveys seen only through search summaries, and none is about LLM-era Cypher systems specifically.
- No published evaluation of a rules-plus-LLM-fallback router for graph QA that I could verify.
