# Entity/value mapping and query validation-and-repair for LLM-generated Cypher

Method note: about 22 searches/fetches (December 2026). Several PDFs (CypherGuard, LAST-CQ, VLD-Bench) were unreadable when fetched. For those I used arXiv abstract pages or search-result summaries. Where a claim rests only on a search snippet or an abstract, that is stated. Several Neo4j blog pages carry a 2026-06-04 metadata date that looks like a crawl date, so I give the byline date where one was visible. The Neo4j manual page cited below refers to "Neo4j 2026.09/2026.10" (the current release line).

## (a) How user-typed names are mapped to stored values (entity/value linking)

### Takeaway
The documented production pattern is: have the LLM extract entity mentions, resolve each to a stored value via a Lucene full-text index (fuzzy) or a CONTAINS/Levenshtein lookup, and pass the canonical values to Cypher generation. Alternatively, run the lookup after a failed or empty execution. I did not find a Neo4j-published accuracy gain for this step in isolation. The closest quantitative evidence is a text-to-SQL study (value mismatch costs up to 64% execution accuracy) and a Memgraph/CypherBench agentic paper whose loop includes entity correction (+6.8 to +10.2 points).

### Cited Findings
- LangChain's "map values to a database" how-to and its Neo4j full-text template describe the pattern: detect entities in the question, then map them to DB values. Per a search-result summary, the basic version uses CONTAINS and the docs say a fuzzy or full-text index is better for minor misspellings. The template creates a full-text index named "entity" over people/movie names. Source note: I could not open the page itself (the docs URLs redirect to a generic page now), so this rests on the search summary. — [LangChain JS how-to](https://js.langchain.com/docs/how_to/graph_mapping); [LangChain neo4j-cypher-ft template](https://python.langchain.com/v0.2/docs/templates/neo4j-cypher-ft)
- Neo4j's GraphRAG tutorials use LLM entity extraction followed by a fuzzy full-text query over an entity index (search-snippet level). Neo4j's LLM Knowledge Graph Builder stores entities as `:Entity` nodes backed by a Lucene full-text index. — [Neo4j: enhancing RAG accuracy with KGs](https://neo4j.com/blog/developer/enhance-rag-knowledge-graph/); [Neo4j KG Builder intro](https://neo4j.com/blog/developer/llm-knowledge-graph-builder/)
- Neo4j full-text indexes (Lucene) are case-insensitive by default, return approximate matches ranked by score, and accept the Lucene query syntax. The default analyzer is `standard-no-stop-words`. The analyzer is set per index via `fulltext.analyzer`. `db.index.fulltext.listAvailableAnalyzers()` lists the available analyzers. The manual page says that as of Neo4j 2026.09 the preferred query method is the `SEARCH` clause (Cypher 25 only), and `queryNodes()`/`queryRelationships()` are deprecated in Cypher 25 as of 2026.10. — [Neo4j Cypher manual: full-text indexes](https://neo4j.com/docs/cypher-manual/current/indexes/semantic-indexes/full-text-indexes/)
- Entity-correction step in a published agentic Text-to-Cypher pipeline (Multi-Agent GraphRAG, arXiv 2511.08274, Nov 2025, Memgraph backend): when execution errors or returns empty, the pipeline extracts node labels, property values and relationship patterns from the query and checks them against the DB with auxiliary Cypher queries. Unmatched items get replacement candidates by Levenshtein similarity, and an LLM then ranks same-type entities semantically. Example: "corlys velaryon" corrected to "Corlys Velaryon" (similarity 86.66). The paper gives no threshold and the code link is a placeholder. — [arXiv 2511.08274](https://arxiv.org/html/2511.08274v1)
- Reported accuracy gains for that whole agentic loop vs single-shot (LLM-judged answer accuracy on CypherBench, so entity correction is one component among several): Gemini 2.5 Pro 67.00 to 77.23%; GPT-4o 56.07 to 62.86%; Qwen3 Coder 45.73 to 53.40%; GigaChat 2 MAX 41.23 to 51.24%. The paper does not isolate the entity-correction contribution. — [arXiv 2511.08274](https://arxiv.org/html/2511.08274v1)
- Value-linking evidence from text-to-SQL: "Comparison and Analysis of Value Linking in Text-to-SQL Systems" (SIGMOD 2026, Proc. ACM Manag. Data 4(3), June 2026) introduces VLD-Bench with 18 categories of lexical/semantic mismatch between question wording and stored values. It reports up to a 64% drop in end-to-end execution accuracy when values do not match exactly. It also notes that Spider/BIRD mostly contain exact-match values and reports robustness-latency tradeoffs between linking methods (no figures in what I could read). — [DARE Lab PDF (unreadable when fetched; facts from search summary)](https://darelab.athenarc.gr/assets/pdf/value_linking.pdf); [DBScholar entry](https://rmarcus.info/dbscholar/papers/hca0a02a57921b7b5)
- Related text-to-SQL work (search-snippet level only): DIVER (arXiv 2602.12064, Feb 2026, SIGMOD'26) is built around "dynamic interactive value linking". ReToolSQL's trajectories detect an empty result, then retrieve the correct literal by searching stored values, then fix the query. — [DIVER](https://www.arxiv.org/pdf/2602.12064); [ReToolSQL](https://arxiv.org/pdf/2608.27796)
- Schema-prompt evidence relevant to value hints: Neo4j's schema-representation study (blog dated 2025-04-08, Llama-3.1-8B fine-tuned, CypherBench-style data) found that longer prompts gave lower performance. The "Enhanced Schema", which includes example property values, was the longest prompt. Exact-match schema pruning performed best, and NER masking and similarity pruning did not help. No numeric accuracy table was readable. — [Neo4j blog](https://neo4j.com/blog/developer/schema-representation-in-text2cypher/)
- Dataset note: "Mind the Query" (EMNLP 2025 Industry, Nov 2025) offers 27,529 NL-Cypher pairs over 11 graphs with "automated schema, runtime and value checks". No entity-resolution accuracy figures were found on the abstract page. — [ACL Anthology](https://aclanthology.org/2025.emnlp-industry.133/)

### Inferences
- (Inference) Vector/embedding search over names and alias tables are not documented in the Neo4j/LangChain sources I could open for Text2Cypher. They are standard options elsewhere, but I have no citable Cypher-specific evidence for them.
- (Inference) Two placements are evidenced: pre-generation extract-then-lookup (LangChain/Neo4j tutorials), and post-failure repair-by-lookup (Multi-Agent GraphRAG, ReToolSQL). The post-failure placement costs no extra call when the first query works, but only fires when execution errors or returns empty.
- (Inference) Because the text-to-SQL result shows large drops under non-exact values and shows benchmarks overstate value-linking ability, any Cypher evaluation set should include misspelled, unaccented and alias-form entity mentions.

### Gaps
- No Neo4j or LangChain source found that reports an accuracy gain specifically for entity resolution in text2cypher. No Neo4j blog titled "entity resolution in text2cypher" turned up.
- The VLD-Bench per-method numbers (exact vs fuzzy vs embedding vs LLM) could not be read.
- No Cypher-specific evidence on embedding-based or alias-table linking.

## (a2) Ambiguous matches (several nodes with the same name)

### Takeaway
I found no Cypher-specific source on ambiguous entity handling. The relevant published work is text-to-SQL interactive disambiguation, where asking a clarification question (often multiple choice) is more accurate than guessing but adds turns.

### Cited Findings
- AmbiSQL (arXiv 2508.15276, Aug 2025) detects ambiguous phrases, classifies them by taxonomy, generates multiple-choice clarification questions, and rewrites the query from the user's choice. — [arXiv 2508.15276](https://arxiv.org/html/2508.15276v1)
- An expected-information-gain method (arXiv 2507.06467, Jul 2025) picks the clarification question that most reduces uncertainty over candidate SQL, and reports better accuracy with fewer turns than baselines. — [arXiv 2507.06467](https://arxiv.org/html/2507.06467)
- A 2025 background paper compares asking a clarifying question with showing multiple interpretations: asking is more accurate but adds turns (search-snippet level). — [arXiv 2502.18448](https://arxiv.org/pdf/2502.18448v2)
- CLARITY benchmark (arXiv 2604.22313, 2026) tests simulated multi-turn clarification for ambiguous/unanswerable NL2SQL. — [arXiv 2604.22313](https://arxiv.org/html/2604.22313)
- Diacritic-stripping creates ambiguity: in one Vietnamese benchmark, 17.5% of pre-reform wards share a name with a differently spelled ward once diacritics are removed. — [arXiv 2611.03171 (ViAdminShift)](https://arxiv.org/pdf/2611.03171)

### Inferences
- (Inference) For a graph with duplicate names, the full-text query returns several candidates with scores. Reasonable policies are: auto-pick if the top score is much higher than the second, otherwise present candidates with distinguishing properties (the multiple-choice pattern from AmbiSQL). This is my design suggestion, not a cited recommendation.

### Gaps
- No Neo4j/LangChain documentation on disambiguation in Text2Cypher. The text-to-SQL papers were read only at abstract/snippet level.

## (b) Vietnamese and diacritics

### Takeaway
Neo4j's full-text indexes can do accent-insensitive matching via a folding analyzer (`standard-folding`, reported by a community thread as using Lucene's ASCIIFoldingFilter), but the official pages I could open do not document it. Vietnamese needs extra care: NFC normalization, explicit handling of the letter d-stroke, and tone-mark placement variants. I found no published Vietnamese text-to-Cypher/entity-linking evaluation of diacritic-insensitive matching.

### Cited Findings
- A Neo4j Community thread quotes the docs as: standard-folding is "An analyzer that uses ASCIIFoldingFilter to remove accents (diacritics). Otherwise behaves as the standard English analyzer", with a warning about unexpected tokenization of non-ASCII numbers/symbols. A commenter reported that "José García" gave [jose, garcia] with standard-folding versus [josé, garcía] with english (anecdotal). Whether it stems was not answered in what I could read. I could not open the thread text itself, so this comes from a search summary. — [Neo4j Community thread](https://community.neo4j.com/t/does-standard-folding-analyzer-in-neo4j-perform-stemming-like-the-english-analyzer/74291)
- The current Neo4j manual page and the Java-reference analyzer page do not mention `standard-folding`. They state the default is `standard-no-stop-words`, that `db.index.fulltext.listAvailableAnalyzers()` lists built-ins, and that custom analyzers can be added via `AnalyzerProvider`. — [Cypher manual](https://neo4j.com/docs/cypher-manual/current/indexes/semantic-indexes/full-text-indexes/); [Java reference](https://neo4j.com/docs/java-reference/current/extending-neo4j/full-text-analyzer-provider/)
- The default analyzer can be changed with `dbms.index.fulltext.default_analyzer`, which only affects indexes created afterward (search-snippet level). — [Neo4j Java reference](https://neo4j.com/docs/java-reference/current/extending-neo4j/full-text-analyzer-provider/)
- Elasticsearch docs (general Lucene guidance): folding lets accented and unaccented forms match each other, but you cannot ask for an exact match on the original word. A common workaround is to index original and folded forms in separate fields. — [Elastic asciifolding guide](https://www.elastic.co/guide/en/elasticsearch/guide/current/asciifolding-token-filter.html)
- Vietnamese normalization facts (search-summary level): the ctnx Python helper maps d-stroke (đ/Đ) to d/D before NFKD stripping, because NFKD does not decompose it. Underthesea's `text_normalize` converts to NFC and fixes old-style tone placement (hoá to hóa). One 2026 benchmark notes NFC does not unify the two tone-mark placement conventions (oa/oe/uy), so they need separate handling. A ViT5 model for diacritic restoration reports 99.52 word accuracy on its own eval set. — [ctnx source](https://chiecthuyenngoaixa.readthedocs.io/en/latest/_modules/ctnx/misc.html); [Underthesea text-normalize](https://undertheseanlp.github.io/underthesea/docs/technical-reports/text-normalize); [ViAdminShift arXiv 2611.03171](https://arxiv.org/pdf/2611.03171); [vn-diacritic-vit5-base](https://huggingface.co/nrl-ai/vn-diacritic-vit5-base)
- ViText2SQL (Findings of EMNLP 2020, older than the preferred window): Vietnamese Spider translation. Word segmentation (VnCoreNLP RDRSegmenter) improved EditSQL and IRNet. About 85% of Vietnamese word types have 2+ syllables. Nothing on diacritics was found in the results. — [arXiv 2010.01891](https://arxiv.org/abs/2010.01891v1)

### Inferences
- (Inference) Whether Lucene ASCII folding turns d-stroke into plain "d" is something I did not verify. Lucene's ASCIIFoldingFilter folds Latin-1/extended Latin characters, but test it on the target Neo4j version before relying on it. Neo4j's own docs do not say.
- (Inference) A robust design is: store an NFC-normalized display name plus a separate folded search property (pre-computed in application code, with d-stroke mapped explicitly), and run the full-text index on the folded field using the same folding on the query. This mirrors the Elastic two-field workaround and avoids dependence on analyzer behavior.
- (Inference) Word-segmentation findings from ViText2SQL suggest multi-syllable names could be tokenized per syllable by a standard analyzer. Fuzzy phrase matching on short syllable tokens may over-match, so score thresholds matter.

### Gaps
- No published paper found on Vietnamese (or multilingual) text-to-Cypher or entity linking with diacritic-insensitive matching. Only text-to-SQL (2020) and general normalization tooling.
- Official Neo4j documentation on `standard-folding` was not found; evidence is a community thread.
- Behavior of the analyzer on d-stroke and tone marks is unverified.

## (c) Query validation before and after execution

### Takeaway
Layered validation is documented: a cheap rule-based direction check, a syntax/schema/property validator (CyVer), EXPLAIN-style or mirror-graph dry runs, and allow-lists of labels/types. LangChain's built-in corrector only fixes relationship direction, and the LangChain chain itself has no retry loop.

### Cited Findings
- LangChain `CypherQueryCorrector`: "Used to correct relationship direction in generated Cypher statements"; its code was "copied from the winner's submission to the Cypher competition". It takes a list of `Schema` (start, type, end). `GraphCypherQAChain` builds it when `validate_cypher=True` (default `False`). The langchain-community version is deprecated since 0.3.8, with a langchain-neo4j version. — [langchain-neo4j reference](https://reference.langchain.com/python/langchain-neo4j/chains/graph_qa/cypher_utils/CypherQueryCorrector); [langchain-community reference](https://python.langchain.com/v0.2/api_reference/community/chains/langchain_community.chains.graph_qa.cypher_utils.CypherQueryCorrector.html)
- In langchain-neo4j `cypher.py` (read from main): the corrector is applied once after extracting Cypher. If it flags invalid schema the Cypher is null, the query is skipped and `context` becomes `[]`. There is no retry or correction loop, and `graph.query` is called once, so DB exceptions propagate. With empty context the QA chain still runs, so the LLM answers with no retrieved data. `top_k` (default 10) slices results in Python after the query runs. `include_types`/`exclude_types` filter only the schema shown to the LLM, not what the Cypher can touch. `allow_dangerous_requests` must be set True. — [langchain-neo4j cypher.py](https://raw.githubusercontent.com/langchain-ai/langchain-neo4j/main/libs/neo4j/langchain_neo4j/chains/graph_qa/cypher.py)
- CyVer (Neo4j blog, 2025-10-02): three validators. Syntax (`is_valid` plus error codes), Schema (labels, relationship types, paths; returns `schema_score`; infers missing labels/types from schema path patterns), Properties (`props_score` 0-1). Run syntax first because syntax errors make downstream results misleading. It validates against a live Neo4j connection, and label inference can yield ambiguous candidates. A "KG Valid" metric needs syntax valid, schema score 1 and properties score 1 or None. — [Neo4j blog on CyVer](https://neo4j.com/blog/developer/verify-neo4j-cypher-queries-with-cyver/)
- Neo4j iterative-refinement blog (byline 2025-10-03): four verifiers (rule-based direction, CyVer, execution-based, LLM-based) and two correctors (rule-based direction, LLM-based). Rule-based verification takes about 1.5 ms (about 600x faster than the others). The LLM-based verifier flags 15-20x more queries as invalid (possible false positives). The rule-based corrector only fixes direction. No accuracy numbers are given; the author says experiments will follow. — [Neo4j blog](https://neo4j.com/blog/developer/iterative-refinement-for-text2cypher/)
- CYGNET (arXiv 2606.04645, 3 Jun 2026): a pre-execution gate running against a mirror graph at 5.6 ms median latency. On a template corpus (nine schemas) it caught 100% of parse errors, constraint violations and schema-reference errors in path queries with labelled endpoints, with 0 false positives over 1,135 queries. It evaluated on CypherBench (7 schemas, 2,348 questions). Property "sibling-swaps" were detected 0% of the time. A planner-based cost gate flags catastrophic plans (no metrics given). The paper describes CyVer as lacking a cost gate and refinement loop. — [arXiv 2606.04645](https://arxiv.org/abs/2606.04645)
- CypherGuard (arXiv 2610.41755, 30 Oct 2026): training-free. A graph-native error taxonomy and a mined rule library guide repair. At inference it first rewrites schema-detectable faults, then re-executes and repairs only if the query errors or returns no rows. On Cypher-Bench (7 graphs) it reports 88.50% execution accuracy, 25.08 points above the same-backbone zero-shot baseline. The paper states a typical failure is a query that parses and matches the schema but returns zero rows because it traverses a relationship against its stored direction. Abstract-level only. — [arXiv 2610.41755](https://arxiv.org/abs/2610.41755)
- neo4j-graphrag-python `Text2CypherRetriever`: `neo4j_schema` is optional (fetched automatically if omitted) and can be overridden at search time. Schema is injected only when the default prompt is used or a custom prompt has a `{schema}` placeholder. Argument failures raise `SearchValidationError`. — [Neo4j docs: text2cypher source](https://neo4j.com/docs/neo4j-graphrag-python/current/_modules/neo4j_graphrag/retrievers/text2cypher.html)
- One community skill document claims the retriever rejects write/destructive queries with `Text2CypherRetrievalError`. I could not confirm this in official docs. — [neo4j-skills SKILL.md](https://raw.githubusercontent.com/neo4j-contrib/neo4j-skills/main/neo4j-graphrag-skill/SKILL.md)

### Inferences
- (Inference) EXPLAIN as a syntax/semantic pre-check was not described in any source I opened (CYGNET's abstract does not mention it). It is a plausible design (it plans without executing) but not source-backed here.
- (Inference) Allow-list enforcement should be done on the parsed query. LangChain's include/exclude types only shape the prompt, so they do not provide enforcement.
- (Inference) Property sibling-swap errors (0% detection by CYGNET) are the kind of error a syntax/schema gate cannot catch. They need value-level or result-level checks.

### Gaps
- No Neo4j-documented read-only/allow-list enforcement for Text2Cypher beyond the unconfirmed community skill note.
- CypherGuard and LAST-CQ full texts were unreadable (binary PDFs); only abstracts were used.

## (d) Self-correction loops: mechanics, retries, gains, risks

### Takeaway
Typical loops feed the DB error (or an LLM-synthesized explanation) back to the LLM for 3-5 attempts. Most gains come from the first correction, and detecting a failure and routing it to a retry matters more than how rich the feedback is. Risks are cost, latency, loops that do nothing, and repairs that make a wrong query run.

### Cited Findings
- Iteration caps: Neo4j blog loop maximum of three, stops early when no invalid queries remain, and "most correction happens in the first iteration". — [Neo4j blog](https://neo4j.com/blog/developer/iterative-refinement-for-text2cypher/). Multi-Agent GraphRAG: maximum of four iterations. — [arXiv 2511.08274](https://arxiv.org/html/2511.08274v1). Reflection-Augmented Scaling is evaluated at n=5 attempts. — [arXiv 2605.22937](https://arxiv.org/abs/2605.22937)
- Reflection-Augmented Scaling (arXiv 2605.22937, 21 May 2026): conditioning each new attempt on prior execution error messages reduced Query Execution Error Rate by 41-50% at n=5, versus 32-38% for memoryless resampling (three Neo4j datasets, five code models). The authors note DB error messages are usually discarded at inference. — [arXiv 2605.22937](https://arxiv.org/abs/2605.22937)
- LAST-CQ (arXiv 2609.12746, 11 Sep 2026; 2,471 queries, live DB, six LLM backbones): removing correction costs 3.1% execution-BLEU relative to single-pass and 12.3% relative to a no-refinement baseline (up to 80.7% for the weakest backbone). Replacing schema-grounded LLM-synthesized feedback with raw DB error strings had little effect (naive exact match 19.9% to 20.9%; end-to-end accuracy change under 0.2%). Spending the same call budget on parallel sampling reduced quality by 10-11%. It recovers 91.7% of queries that fail single-pass, and first-attempt successes still cost one LLM call. N-gram overlap on serialized results over-scores against set equivalence on 65.9% of results, and the LLM judge was optimistic by 9 points versus blind human labels. — [arXiv 2609.12746](https://arxiv.org/abs/2609.12746)
- CypherGuard: re-execute and repair only on error or zero rows; +25.08 points over zero-shot on Cypher-Bench (see above). — [arXiv 2610.41755](https://arxiv.org/abs/2610.41755)
- CYGNET: corrector iterating on structured error feedback succeeded in 81%-95% (mean 89%) across five models. — [arXiv 2606.04645](https://arxiv.org/abs/2606.04645)
- Risks documented by the Neo4j blog: DB and LLM calls are slow and costly; the rule-based corrector has low coverage; the LLM verifier may produce false positives; one example loop made no change; observations were from small samples, not statistical tests. — [Neo4j blog](https://neo4j.com/blog/developer/iterative-refinement-for-text2cypher/)
- Empty-result repair risks (text-to-SQL, search-summary level): SDE-SQL notes some errors yield empty results with no error message, so the LLM has no usable signal. Post-SQLFix argues execution feedback cannot see queries that run cleanly but are wrong, and that a repair can make a query run while breaking structure that was already correct. SIRIUS-SQL accepts a repair only if re-execution is non-empty and uses deterministic rewrite operators before any LLM call. Execution-guided decoding (2018) filters empty outputs but assumes every query should return rows. — [SDE-SQL](https://arxiv.org/pdf/2506.07245); [Post-SQLFix](https://arxiv.org/pdf/2610.41472); [SIRIUS-SQL](https://arxiv.org/pdf/2606.01246); [Execution-guided decoding](https://arxiv.org/pdf/1807.03100)

### Inferences
- (Inference) A sensible default is 2-3 retries: the Neo4j blog says most fixes land in iteration one, and caps used elsewhere are 3-5. No source gives an optimal number.
- (Inference) Forcing "non-empty" as success can replace a correct empty answer ("no such person") with a plausible wrong one. The mitigation implied by the sources is to probe stored values first, then repair, and to log the original and repaired query.
- (Inference) Since raw DB errors performed about as well as richer feedback in LAST-CQ, a cheap loop (error string back to the LLM) captures most of the benefit, but this is one 2026 study on one benchmark.
- (Inference) The gains are measured on benchmarks (CypherBench, Cypher-Bench); none is a Vietnamese or domain-specific graph.

### Gaps
- Neo4j's blog gives no accuracy numbers for its loop.
- LAST-CQ and CypherGuard full texts were not readable, so per-model tables and retry counts for those are unverified.

## (e) Result-correctness checks beyond executability

### Takeaway
Executable and non-empty does not mean correct. Published options are empty/zero-row triggers, LLM judges (which are over-optimistic), back-translation or result-equivalence checks, and execution-based metrics. None of the sources I read gives a production-validated method for Cypher.

### Cited Findings
- LangChain's chain does no result checking: with empty context it still calls the QA LLM, which answers with no retrieved data. — [langchain-neo4j cypher.py](https://raw.githubusercontent.com/langchain-ai/langchain-neo4j/main/libs/neo4j/langchain_neo4j/chains/graph_qa/cypher.py)
- Multi-Agent GraphRAG grades each result "Error or Empty" (triggers entity verification) versus "Illogic or Incomplete" (regenerated from evaluator feedback alone), using an LLM evaluator. Final accuracy was LLM-judged. — [arXiv 2511.08274](https://arxiv.org/html/2511.08274v1)
- LAST-CQ finds LLM judges optimistic by 9 points versus blind human labels, and n-gram overlap on serialized results unreliable in both directions. — [arXiv 2609.12746](https://arxiv.org/abs/2609.12746)
- Neo4j's LLM-based verifier flags 15-20x more queries than other verifiers, so it may have many false positives. — [Neo4j blog](https://neo4j.com/blog/developer/iterative-refinement-for-text2cypher/)
- Text-to-SQL checks (search-summary level): GBV-SQL uses SQL2Text back-translation validation; SAG clusters candidates by result equivalence, preferring non-empty executions (which can still choose a wrong answer if candidates agree on it). — [GBV-SQL](https://arxiv.org/pdf/2509.12612); [Text-to-NoSQL (SAG)](https://arxiv.org/pdf/2502.11201)
- Mind the Query's data pipeline combines schema, runtime and value checks, plus manual review. — [ACL Anthology](https://aclanthology.org/2025.emnlp-industry.133/)

### Inferences
- (Inference) Cheap sanity checks the sources support in spirit: row count versus expected cardinality, whether every resolved entity from step (a) actually appears in the query, and returning the executed Cypher plus resolved entities to the user for audit.
- (Inference) For empty results, distinguish "entity not found" (re-run entity lookup) from "entity found but no relationship" (a legitimate empty answer), and tell the user which one occurred rather than silently retrying.

### Gaps
- No Cypher-specific production guidance on result sanity checks. No source on LLM-judge accuracy for Cypher answers specifically beyond the LAST-CQ calibration note.
