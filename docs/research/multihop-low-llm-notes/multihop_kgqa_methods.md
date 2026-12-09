# Multi-hop KGQA methods (2022–2026): finding the topic entity and the 1–3 hop relation path

Scope note: 17 tool calls. Numbers come from the papers' own tables unless marked otherwise. Nearly all reported numbers are on Freebase benchmarks (WebQSP, CWQ, GrailQA), which have thousands of relation types. **None of the methods below was evaluated on a small, typed, hand-written ontology like ours (23 relation types, Neo4j, Vietnamese).** Any claim about how well a method would work for us is my own inference, not a reported result.

Metric caveat: "Hit" (at least one gold answer among the outputs), "Hits@1" (top answer correct) and F1 are used inconsistently across papers. For example, the RoG paper reports WebQSP Hits@1 = 85.7, while the GNN-RAG table lists RoG at 80.0 Hits@1 and 85.7 as "Hit". Numbers are only comparable within one table.

## Q1. Which families exist, and which suit 1–3 hop questions on a small schema?

### Takeaway
There are four main families. (1) Logical-form / query generation then grounding: KB-BINDER, ChatKBQA, Pangu, FlexKBQA. (2) Relation-path generation then constrained retrieval: RoG, and GCR, which adds constrained decoding. (3) Embedding/GNN retrieval with little or no LLM use: SR+NSM, UniKGQA, ReaRev, GNN-RAG. (4) Iterative exploration agents, where the LLM picks among relations actually read from the graph at each hop: ToG/ToG-R, StructGPT, KG-Agent, KBQA-o1 with MCTS, mKGQAgent. For 1–3 hops over a small schema, the best cost/accuracy fit is either a relation-path plan grounded hop by hop in the graph (RoG/GCR/KG-Agent style), or a small trained model. KB-BINDER and NSM-class models score about 93–99.9% Hits@1 on MetaQA, which has a small schema and 1–3 hops.

### Cited Findings
**Family 1: Logical form / query generation, then binding to the KB**
- **KB-BINDER (ACL 2023):** training-free few-shot ICL. Codex drafts a logical form, then the draft's relations are bound to real KB relations by BM25 (the paper also mentions a BM25+Contriever hybrid). Only the top-m relations among the two-hop relations of the current entities are kept (m=10 for GrailQA/WebQSP, m=1 for MetaQA). — [KB-BINDER (ar5iv)](https://ar5iv.labs.arxiv.org/html/2305.01750)
- KB-BINDER results: MetaQA, 5-shot, Hits@1: 1-hop 93.5 / 2-hop 99.6 / 3-hop 96.4 for KB-BINDER(1), and 92.9 / 99.9 / 99.5 with retrieved exemplars (-R). Fully trained NSM gets 97.1 / 99.9 / 98.9. WebQSP F1 (100-shot) ranges from 52.5 with one draft to 74.4 for KB-BINDER(6)-R with 6 drafts, majority vote and BM25-retrieved exemplars; the best fully trained baseline, DecAF, gets 78.8. GrailQA F1 (40-shot) is 51.6 to 58.5. — [KB-BINDER (ar5iv)](https://ar5iv.labs.arxiv.org/html/2305.01750)
- **ChatKBQA (Findings of ACL 2024):** "generate-then-retrieve". A LoRA-fine-tuned LLM (LLaMA2-7B for WebQSP, LLaMA2-13B for CWQ; beam 15 and 8) generates a logical form, and entities and relations are then replaced using unsupervised retrieval. It claims SOTA on WebQSP and CWQ, but I did not get exact numbers from the abstract or the repo. — [arXiv 2310.08975](https://arxiv.org/abs/2310.08975); [GitHub LHRLAB/ChatKBQA](https://github.com/LHRLAB/ChatKBQA)
- **Pangu (ACL 2023):** a symbolic agent builds only *valid* plans step by step over the KB, and the LM only *discriminates* (scores) candidate plans rather than generating them. A BERT-base scorer set a new record on standard KBQA datasets, and Pangu also enabled few-shot ICL with Codex. — [arXiv 2212.09736](https://arxiv.org/abs/2212.09736)
- **FlexKBQA (AAAI 2024):** samples programs (SPARQL) from the KB, has an LLM turn them into NL questions, and trains a lightweight model on this synthetic data. It then self-trains on unlabeled real questions with execution guidance. Reported at about 93% of fully supervised performance with only a few annotations (GrailQA, WebQSP, KQA Pro). — [arXiv 2308.12060](https://arxiv.org/abs/2308.12060)

**Family 2: Relation-path planning, then retrieval constrained to the graph**
- **RoG, Reasoning on Graphs (ICLR 2024):** a fine-tuned LLaMA2-Chat-7B generates relation paths (`<PATH> r1 <SEP> r2 </PATH>`), with the top K=3 chosen by beam search. Code then runs a constrained BFS from the question entities along those relation sequences, and the LLM reasons over the retrieved paths. Supervision is the shortest KG paths between question and answer entities (216k planning instances). Training took 2×A100-80G for 38 h. Reported Hits@1/F1: WebQSP 85.7/70.8, CWQ 62.6/56.2. — [RoG (ar5iv)](https://ar5iv.labs.arxiv.org/html/2310.01061)
- **GCR, Graph-Constrained Reasoning (arXiv 2410.13080, tagged ICML; venue not confirmed on the page):** builds a KG-Trie of the tokenized 2-hop paths around the question entities and constrains decoding so that every generated path exists in the KG. A fine-tuned Llama-3.1-8B generates the paths, then a general LLM (ChatGPT / GPT-4o-mini) reasons over the top-10 paths. Hit/F1: WebQSP 92.6/73.2, CWQ 72.7/60.9 with ChatGPT; with GPT-4o-mini, 92.2/74.1 and 75.8/61.7. — [GCR (arXiv HTML)](https://arxiv.org/html/2410.13080)

**Family 3: Embedding/GNN subgraph retrieval and reasoning (little or no LLM)**
- Hits@1 (WebQSP / CWQ) from GNN-RAG's comparison table: NSM 68.7/47.6; SR+NSM(+E2E) 69.5/50.2; UniKGQA 77.2/51.2; ReaRev 76.4/52.9; TransferNet 71.4/48.6; EmbedKGQA 66.6 on WebQSP. — [GNN-RAG (arXiv HTML)](https://arxiv.org/html/2405.20139)
- **GNN-RAG (arXiv 2405.20139, May 2024):** a GNN (ReaRev) reasons over a dense subgraph, and the shortest paths to the top candidate answers are verbalized and given to a fine-tuned LLaMA2-Chat-7B. Hits@1/F1: WebQSP 80.6/71.3, CWQ 61.7/59.4. GNN-RAG+RA, which adds RoG's LLM retriever, gets 82.8/73.5 and 62.8/60.4. On multi-hop (≥2 hops) questions it reports F1 gains over RoG of +6.5 on WebQSP (69.8 vs 63.3) and +8.9 on CWQ (68.2 vs 59.3). — [GNN-RAG](https://arxiv.org/html/2405.20139)

**Family 4: Iterative exploration agents (the LLM reads candidate relations at each hop)**
- **Think-on-Graph, ToG (ICLR 2024):** training-free. It extracts topic entities, then alternates relation exploration and entity exploration as beam search, with the LLM pruning candidates (N=D=3). Hits@1 with ChatGPT / GPT-4, against prior fine-tuned SOTA: CWQ 57.1 / 67.6 / 70.4; WebQSP 76.2 / 82.6 / 82.1; GrailQA 68.7 / 81.4 / 75.4. **ToG-R** (relation-only, random entity sampling) is cheaper but generally slightly worse. The paper's tables are internally inconsistent: ToG/ToG-R labels are swapped between tables and the GPT-4 CWQ values differ. — [ToG (ar5iv)](https://ar5iv.labs.arxiv.org/html/2307.07697)
- **StructGPT (EMNLP 2023):** 72.6 Hit on WebQSP, as listed in GNN-RAG's table. — [GNN-RAG table](https://arxiv.org/html/2405.20139)
- **KG-Agent (arXiv 2402.11163, Feb 2024, "work in progress"):** a fine-tuned LLaMA2-7B agent with a toolbox. `get_relation` returns the incoming and outgoing one-hop relations of the *current entity set*, `retrieve_relation` filters them by semantic relevance, and there are `get_head_entity`/`get_tail_entity`, `count`, `intersect` and similar tools. A KG executor runs each step, and a memory holds the state. Hits@1/F1: WebQSP 83.3/81.0, CWQ 72.2/69.8, GrailQA F1 86.1. The HTML table headers are ambiguous, so verify against the PDF. — [KG-Agent (arXiv HTML)](https://arxiv.org/html/2402.11163)
- **KBQA-o1 (ICML 2025):** a ReAct-style agent that builds logical forms step by step while exploring the KB, guided by MCTS with policy and reward models. Llama-3.1-8B reaches 78.5 F1 on GrailQA, against 48.5 for the previous best low-resource GPT-3.5 method. — [arXiv 2501.18922](https://arxiv.org/abs/2501.18922)

### Inferences
- For our graph, the useful split is between methods that **generate a relation sequence and then validate or ground it against the graph** (KB-BINDER binding, RoG retrieval, GCR trie, Pangu's valid-plan enumeration) and methods that **free-generate** (raw Text-to-Cypher). Our current "LLM outputs {entity, relation chain + direction, filters} → code builds Cypher" design is already the RoG/KB-BINDER pattern. The missing pieces are (a) constraining or validating each hop against the relations that actually exist at that node, and (b) a cheap non-LLM path for common question shapes.
- MetaQA is the closest public analogue to our setting: a small movie schema with 1–3 hops. Both few-shot LLM binding (KB-BINDER) and trained small models (NSM) reach about 97–99.9% there. With a small schema, the relation-selection problem largely becomes a classification problem over a small label set. This is an inference from the MetaQA results, not something tested on our data.
- With 23 relation types, a GCR-style trie is tiny. All valid typed paths of length ≤3 can be enumerated from the schema (Person→Organization→Person and so on), so a "path classifier" over that closed set is feasible.

### Gaps
- I did not retrieve exact ChatKBQA numbers, or primary-source numbers for UniKGQA, SR, StructGPT, ToG-2, Interactive-KBQA, PoG, or Readi. The SR, UniKGQA and StructGPT numbers above come from GNN-RAG's comparison table, not from their own papers.
- No paper found that benchmarks these families on a small, typed, property-graph (Neo4j/Cypher) ontology.

## Q2. Which methods restrict the model to relations that exist at the current node, and how much does that reduce relation errors?

### Takeaway
GCR (KG-Trie constrained decoding) gives the only hard number I found: 100% of generated reasoning paths are faithful (exist in the KG), against 48.1% on CWQ without the constraint. RoG is cited as having about 33% hallucination errors. ToG, KG-Agent, KB-BINDER and Pangu also restrict choices to relations read from the graph, but report no wrong-relation or wrong-direction rates.

### Cited Findings
- GCR: with KG-Trie constraints, faithful reasoning is 100% on WebQSP and CWQ. Without constraints it drops to 48.1% on CWQ. GCR also cites prior work reporting about 33% hallucination errors for RoG. — [GCR](https://arxiv.org/html/2410.13080)
- RoG constrains *retrieval* (a BFS that follows the generated relation sequence), not *generation*. The paper does not report the fraction of invalid generated paths and only measures faithfulness indirectly through answer coverage. — [RoG](https://ar5iv.labs.arxiv.org/html/2310.01061)
- KG-Agent's `get_relation` exposes only the in/out one-hop relations of the current entity set to the planner, so each hop is grounded in the graph. — [KG-Agent](https://arxiv.org/html/2402.11163)
- KB-BINDER keeps only the top-m candidates among the two-hop relations of the current entities (m=1 on MetaQA), so an invalid draft relation is snapped to a nearby valid one. — [KB-BINDER](https://ar5iv.labs.arxiv.org/html/2305.01750)
- Pangu: the symbolic agent only proposes valid plans and the LM only scores them, so invalid plans cannot be produced. — [Pangu](https://arxiv.org/abs/2212.09736)
- ToG's error analysis covers hallucination, refusal and format errors (format errors <3%; hallucination/refusal on GrailQA reduced by about 50% and 60% compared with IO/CoT prompting), but not wrong relation selection specifically. — [ToG](https://ar5iv.labs.arxiv.org/html/2307.07697)

### Inferences
- Direction errors: on Freebase, relation names encode direction (for example `people.person.spouse_s`), so the papers do not treat direction separately. On our graph, a cheap equivalent of GCR's trie is to expand each relation into two typed, directed tokens (`works_for>` and `<works_for`) with domain and range types. The chosen token at hop *k* must then be legal from the node type reached at hop *k-1*. With the entity type known (Person), many reversed directions become type-invalid. For example, `<born_in` from a Person is illegal, because only Locations have incoming born_in edges.
- Per-node validation (checking whether this entity actually has an outgoing `spouse_of` edge in Neo4j) is cheap, one Cypher query per hop. It also turns a "wrong relation" into a detectable "empty result", which can trigger a re-plan or a clarifying question.

### Gaps
- No paper found that measures wrong-direction errors separately from wrong-relation errors.
- The GCR WebQSP unconstrained faithfulness figure is only shown in a chart.

## Q3. Small fine-tuned models instead of a large LLM: how much training data, and does synthetic data work?

### Takeaway
7–8B fine-tuned models (RoG, GCR, KG-Agent, KBQA-o1, ChatKBQA) match or beat GPT-4 prompting on Freebase benchmarks. Training data ranges from about 10K synthesized steps (KG-Agent) to about 200K path instances (RoG, GCR). For small schemas, BERT-scale scorers (Pangu) and GNNs (NSM) also work. Synthetic data generated from the KB reaches about 93% of fully supervised performance (FlexKBQA), and MCTS self-annotation helps in low-resource settings (KBQA-o1).

### Cited Findings
- RoG: LLaMA2-Chat-7B, 216,006 planning instances plus 30,465 retrieval-reasoning instances, supervised by the shortest question-to-answer paths, so labels are derived automatically from QA pairs plus the KG. — [RoG](https://ar5iv.labs.arxiv.org/html/2310.01061)
- GCR: Llama-3.1-8B (the text also says Llama-3-8B), 209,909 path instances (28,307 WebQSP + 181,602 CWQ). Also tested with Qwen2-0.5B, 1.5B, 7B and Llama-2-7B as the path generator. Zero-shot transfer to ConceptNet and a medical KG beat ChatGPT and GPT-4o-mini, though the paper's text and tables disagree on the size of the gains. — [GCR](https://arxiv.org/html/2410.13080)
- KG-Agent: LLaMA2-7B on about 10K instruction samples, synthesized by grounding existing datasets' SQL on the KG, extracting reasoning chains by BFS from the mentioned entity, and converting each step into a function-call input/output pair. It is not distilled from closed LLMs. It beats larger-LLM methods in-domain but is weak out-of-domain (for example 33.0 on NQ-Wiki vs 57.5 for ChatGPT). — [KG-Agent](https://arxiv.org/html/2402.11163)
- FlexKBQA (AAAI 2024): program sampling from the KB, LLM verbalization into NL questions, a lightweight model, then execution-guided self-training on unlabeled real questions. About 93% of fully supervised performance with few annotations. — [FlexKBQA](https://arxiv.org/abs/2308.12060)
- KBQA-o1 (ICML 2025): Llama-3.1-8B, low-resource setting, with MCTS-generated annotations used for incremental fine-tuning. 78.5 F1 on GrailQA. — [KBQA-o1](https://arxiv.org/abs/2501.18922)
- Pangu: a BERT-base discriminator over symbolically enumerated plans set SOTA on standard KBQA datasets. — [Pangu](https://arxiv.org/abs/2212.09736)
- NSM, a trained GNN without an LLM, gets 97.1 / 99.9 / 98.9 Hits@1 on MetaQA 1/2/3-hop. — [KB-BINDER table](https://ar5iv.labs.arxiv.org/html/2305.01750)

### Inferences
- For us, the FlexKBQA recipe maps directly: enumerate typed relation paths of length 1–3 from our 23-relation schema, sample real anchor entities from Neo4j, have an LLM (once, offline) write Vietnamese paraphrases, and train a small classifier/ranker. That could be a multilingual encoder (for example a PhoBERT/XLM-R-class model) scoring the question against each candidate path, Pangu-style. This is an inference; no paper tests it on Vietnamese.
- With only about 23 relations × 2 directions, the number of valid ≤3-hop typed paths is in the hundreds to low thousands. That makes "rank all valid paths" tractable, unlike on Freebase.

### Gaps
- No paper found that reports the minimum training-set size for a small schema. The 10K and 200K figures are for Freebase.
- Synthetic-data results are from the authors' own benchmarks (GrailQA, WebQSP, KQA Pro), all in English.

## Q4. Cost and latency: LLM calls per question; which families can run with zero LLM calls on most questions?

### Takeaway
On WebQSP, ToG averages about 11.6 LLM calls (16 s, about 7K input tokens). RoG and GCR use 2 calls, GNN-RAG 1 call, and EffiQA 7.3. GNN/embedding methods (NSM, SR, UniKGQA, ReaRev) and a self-hosted fine-tuned path model use zero calls to a paid LLM. KB-BINDER needs up to 6 drafts for its best result.

### Cited Findings
- WebQSP efficiency table, from the GCR paper's own measurements (Hit / average runtime / average LLM calls / average input tokens): GCR 92.6 / 3.60 s / 2 / 231; RoG 85.7 / 2.60 s / 2 / 521; GNN-RAG 85.7 / 1.52 s / 1 / 414; ToG 75.1 / 16.14 s / 11.6 / 7,069; EffiQA 82.9 / – / 7.3 / –. — [GCR Table 2](https://arxiv.org/html/2410.13080)
- ToG worst case: 2ND + D + 1 calls, which is 22 for N=D=3, and about 10–15 observed on multi-hop sets. ToG-R: ND + D + 1, which is 10. — [ToG](https://ar5iv.labs.arxiv.org/html/2307.07697)
- GNN-RAG retrieval uses 0 LLM calls, and +RA adds 3. — [GNN-RAG](https://arxiv.org/html/2405.20139)
- KB-BINDER(6) samples the top 6 drafts for majority vote. The exact API-call count is not stated. — [KB-BINDER](https://ar5iv.labs.arxiv.org/html/2305.01750)
- mKGQAgent (multilingual, ESWC 2025 Text2SPARQL challenge) averages 13.03 LLM calls per question. — [mKGQAgent](https://arxiv.org/html/2507.16971v1)

### Inferences
- Note that the "2 calls" for RoG and GCR count a self-hosted 7–8B model. Only the final reasoning call goes to a paid API, and for our list-style answers that call is unnecessary because code executes the path. So a path generator or ranker plus deterministic execution can mean zero paid LLM calls.
- A tiered design matches the literature. Tier 0 is rules or a trained ranker over the closed set of valid typed paths, with zero LLM calls. Tier 1 is a single LLM plan call constrained to a listed menu of valid paths or relations, used when the ranker's confidence is low. Agent-style exploration (ToG and similar, at about 10+ calls) is overkill for 1–3 hops on 23 relations.

### Gaps
- No latency figures found for KG-Agent, ChatKBQA, or KBQA-o1 (MCTS is likely costly, but no number was found).

## Q5. Work on non-English, especially Vietnamese, multi-hop KGQA

### Takeaway
I found no Vietnamese KG-grounded multi-hop QA dataset or method. Vietnamese multi-hop QA work is text-based: VIMQA (LREC 2022) and ViHERMES (2026, over a graph built from legal documents). Multilingual KGQA (QALD-9-plus, mKGQAgent) shows large accuracy drops for lower-resource languages. Translating questions into English often helps.

### Cited Findings
- VIMQA (LREC 2022): 10,047 Vietnamese multi-hop QA pairs over Wikipedia text in HotpotQA format, not grounded in a KG. — [ACL Anthology 2022.lrec-1.700](https://aclanthology.org/2022.lrec-1.700); [GitHub vimqa](https://github.com/vimqa/vimqa)
- ViHERMES (arXiv 2602.07361): multi-hop QA over Vietnamese healthcare regulations with graph-aware retrieval. The graph comes from document structure, not an entity KG. — [arXiv 2602.07361](https://arxiv.org/html/2602.07361)
- QALD-9-plus (2022): KGQA over DBpedia/Wikidata with native-speaker translations into 8+ languages, including low-resource ones. Vietnamese is not among the languages listed in the search results. — [arXiv 2202.00120](https://arxiv.org/pdf/2202.00120)
- mKGQAgent (2025): plan, entity linking (Wikidata lookup + Falcon 2.0), and feedback, with an experience pool of past successful plans retrieved by multilingual-e5 as in-context examples. F1 with GPT-4o: English 54.83, German 43.08, Spanish 38.28, Russian 31.67, Armenian 9.09. Machine-translating questions into English generally improved results (the exception was GPT-4o on German). — [mKGQAgent](https://arxiv.org/html/2507.16971v1)
- An Udmurt extension of QALD-9-plus and DynBench exists for low-resource KGQA evaluation. — [CEUR-WS Vol-4312 paper40](https://ceur-ws.org/Vol-4312/paper40.pdf)

### Inferences
- For Vietnamese, the weakest link in the literature is entity linking and relation lexicalization, not graph traversal. Our existing lexicon.yaml (Vietnamese surface forms mapped to relations) plays the role that BM25/Contriever binding plays in KB-BINDER. A synthetic Vietnamese paraphrase set generated from the graph, FlexKBQA-style, is the most direct way to train a zero-LLM-call path ranker.
- mKGQAgent's experience pool, which retrieves similar solved questions as few-shot examples, is a cheap way to improve the LLM fallback tier for non-English input.

### Gaps
- No Vietnamese KGQA benchmark, and no published results of any listed method on Vietnamese questions, were found.
- I did not check whether QALD-9-plus or later versions added Vietnamese.
