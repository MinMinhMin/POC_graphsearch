# Joint entity–relation linking for KGQA with messy, non-deduplicated and Vietnamese names

Scope: how to choose the start node when names are ambiguous, partial, typed without diacritics, preceded by honorifics, or duplicated across many nodes, and how the relation in the question plus graph structure can rank candidates so the system asks less and guesses wrong less. System context: Vietnamese questions over Neo4j with about 133k nodes. Organizations are not deduplicated ("Vingroup" 61 nodes, "Tập đoàn Vingroup" 63). 77% of organization nodes and 81% of person nodes have no edges.

## 1. Joint entity–relation linking in KGQA: candidate generation, ranking and reported gains

### Takeaway
Every strong system uses the same two stages: (a) high-recall lexical or alias candidate generation, keeping the top-k per mention, then (b) re-ranking that uses the KG. Re-ranking signals are whether the candidate actually has the question's relation (Falcon 2.0, RnG-KBQA) and how densely candidates connect to the other candidates (EARL). The relation-aware step adds about +7 F1 to entity linking and +7 F1 to end-to-end QA (RnG-KBQA). Rule or graph-check methods (Falcon 2.0, EARL's density features) need little or no training data. Bi-encoders (ELQ, BLINK) and ReFinED need large labeled corpora.

### Cited Findings
**EARL (ISWC 2018), joint linking via connection density**
- Candidate generation: SENNA shallow parsing extracts keywords, and an LSTM labels each one as entity or relation. Elasticsearch over URI–label pairs then returns the top-k per keyword (k = 10/30/50/100 tested). Labels are expanded with Wikidata same-as labels, dictionary synonyms and fastText inflections. — [EARL, ar5iv](https://ar5iv.labs.arxiv.org/html/1801.03825)
- Re-ranking features. Initial text-search rank R_i. Connection count C: links to candidates in the other keyword lists within ≤2 hops, divided by the number of keywords. Hop count H: summed hop distance. An XGBoost classifier combines them, and nodes more than 2 hops apart count as unconnected. — [EARL, ar5iv](https://ar5iv.labs.arxiv.org/html/1801.03825)
- Re-ranker MRR at k = 10 rises from 0.543 with text rank alone to 0.689 with connection count and 0.708 with all features. At k = 30 it is 0.544 → 0.735. When the correct candidate is guaranteed to be in the list, MRR goes from 0.568 to 0.905. The gap between these two settings shows that candidate recall is the bottleneck. — [EARL, ar5iv](https://ar5iv.labs.arxiv.org/html/1801.03825)
- Entity linking accuracy on LC-QuAD: EARL 0.65 vs Babelfy 0.56, TextRazor 0.52 and DBpedia Spotlight 0.40. On QALD-7: 0.57 vs 0.56 / 0.53 / 0.42. Relation linking on LC-QuAD: 0.36 vs 0.12–0.15 for ReMatch/RelMatch. — [EARL, ar5iv](https://ar5iv.labs.arxiv.org/html/1801.03825)
- Caveat: the paper reports no direct joint-vs-separate ablation. The only ablation is "adaptive learning", worth +0.02 to +0.04. — [EARL, ar5iv](https://ar5iv.labs.arxiv.org/html/1801.03825)

**Falcon 2.0 (CIKM 2020), rule-based joint linking with a triple-existence check and no training**
- Candidate generation: a text search engine over an alias catalog ("background knowledge"). Entity and relation labels are expanded with Wikidata "also known as" labels and synonyms, for example P26 spouse → husband, wife, married to, partner. — [Falcon 2.0 paper, arXiv 1912.11270](https://arxiv.org/abs/1912.11270v7)
- Ranking: the system builds every (entity candidate, relation candidate) pair and runs an ASK query to see whether the triple exists in the KG. Each existing triple increases the rank of both the entity and the relation involved. If no triple exists, the system splits the n-gram and searches again. Rules then adjust ranks, for example "when → date" and "where → place". — [Falcon 2.0 paper](https://arxiv.org/abs/1912.11270v7)
- Entity linking F-score: 0.53 on LC-QuAD 2.0 (OpenTapioca 0.35) and 0.82 on WebQSP-WD (VCG 0.73, S-MART 0.72, OpenTapioca 0.02). On SimpleQuestions it scores 0.60, and 0.70 on the uppercase-entity subset where OpenTapioca scores 0.20. OpenTapioca fails almost entirely on lowercase surface forms, which bears on users who type names in lowercase or without diacritics. — [Falcon 2.0 paper](https://arxiv.org/abs/1912.11270v7)
- Relation linking F-score: 0.40 on LC-QuAD 2.0 and 0.39 on SimpleQuestions. Short, ambiguous questions remain a key error source; their example is "when did annie open?", where several "Annie" entities exist. — [Falcon 2.0 paper](https://arxiv.org/abs/1912.11270v7)

**RnG-KBQA (ACL 2022), relation-aware entity disambiguation, the clearest measured gain**
- Candidates: mentions are matched to FACC1 surface forms, ranked by popularity, and the top 5 are kept. Disambiguation: a BERT-base ranker scores the question concatenated with the candidate's one-hop relations, and one entity is chosen per mention. In their example, "the music video stronger was directed by whom?", popularity prefers the song, but only the music-video entity has `mv.directed_by`. — [RnG-KBQA, ar5iv](https://ar5iv.labs.arxiv.org/html/2109.08678)
- Entity linking F1 on GrailQA dev: 72.2 (popularity baseline) → 79.6 with relation-aware disambiguation (+7.4). KBQA F1: 67.4 without disambiguation → 74.4 with it (+7.0). EM: 61.4 → 68.8. This step needs supervised training on GrailQA. — [RnG-KBQA, ar5iv](https://ar5iv.labs.arxiv.org/html/2109.08678)
- Related approaches: RE-KBQA uses relation-guided re-ranking and a graph auto-encoder to separate similar entities. CLOCQ prunes candidates by combining lexical match, question relevance, coherence among candidates and KB connectivity. — [RE-KBQA](https://arxiv.org/abs/2305.02118v2); [CLOCQ](https://ar5iv.labs.arxiv.org/html/2108.08597)

**ELQ / BLINK (bi-encoders) and ReFinED, learned dense linkers that need training data**
- ELQ does mention detection and linking in one BERT pass, scoring the inner product of the question-token embedding and a precomputed entity embedding. WebQSP-EL F1: ELQ 89.0 (Wikipedia + WebQSP training), 83.9 (Wikipedia only), BLINK 80.8, VCG 74.7, TAGME 36.1. GraphQuestions zero-shot F1: ELQ 70.3 vs BLINK 63.2 vs TAGME 42.0. Speed is about 1.57 questions/s on 1 CPU vs 0.80 for BLINK and 2.39 for TAGME. — [ELQ, Li et al. 2020](https://arxiv.org/abs/2010.02413)
- Training ablation for ELQ: 87.7 F1 with adversarial hard negatives plus a pre-trained candidate encoder, 46.1 without hard negatives, after 20 epochs. The approach depends heavily on large training data and hard negatives. — [ELQ paper](https://arxiv.org/abs/2010.02413)
- ReFinED (Amazon, NAACL 2022 Industry) does mention detection, fine-grained typing and disambiguation in one forward pass. It reports +3.7 F1 on average over prior state of the art and more than 60× speed over competitive approaches, and it handles entities unseen in training. It was trained on more than 150M Wikipedia hyperlink mentions and is deployed in production. — [ReFinED, ACL Anthology](https://aclanthology.org/2022.naacl-industry.24); [GitHub](https://www.Github.com/amazon-science/ReFinED)

### Inferences
- The Falcon 2.0 step "check that the triple (candidate, relation, ?) exists" is a direct, training-free fit for this system. For "đồng nghiệp của Phạm Nhật Vượng", keep only the candidate nodes that have a `works_for` edge, since 77–81% of nodes have no edges at all. In this graph that filter should remove most same-name duplicates without asking the user. This is an inference: the actual collapse ratio has to be measured on realb/dev.
- EARL's connection density generalizes this to multi-entity questions such as "X và Y cùng làm ở đâu". Prefer the candidate pair connected within ≤2 hops. Its MRR gain (0.54 → 0.71) comes from graph features with only a small XGBoost model, and could be hand-weighted if no labels exist.
- RnG-KBQA's +7 F1 needs a trained cross-encoder. A training-free proxy is to score "question relation ∈ relations of the candidate" from the lexicon/semantic layer, which is the Falcon approach.
- ELQ/BLINK/ReFinED are not directly applicable: they are English, trained on Wikipedia, and target Wikipedia/Wikidata entities. The KB here is a private graph of document-extracted nodes with no entity descriptions.

### Gaps
- No clean joint-vs-pipeline ablation was found for EARL or Falcon 2.0. Neither reports how much the triple check alone contributes.
- No Vietnamese KGQA entity-linking benchmark with numbers was found.

## 2. Candidate priors and when to answer without asking vs ask a clarification question

### Takeaway
The useful priors are popularity/degree (the baseline that relation-aware ranking beats by about 7 F1), presence of the requested relation, and type compatibility. Popularity alone picks the wrong entity when the question's relation points elsewhere. KBQA clarification research (CLAQUA) treats "should I ask?" as a separate classification step and warns that asking too often hurts. No source gives a calibrated threshold for this setting, so the threshold must be tuned on dev data.

### Cited Findings
- Popularity prior: RnG-KBQA's FACC1 popularity ranking gets 72.2 linking F1, and adding the candidate's relations raises it to 79.6. Popularity is a decent prior but not sufficient. — [RnG-KBQA](https://ar5iv.labs.arxiv.org/html/2109.08678)
- Type prior: ReFinED predicts fine-grained entity types as part of disambiguation. Type-constrained matching in the Neo4j entity resolution guide removes false positives such as Apple the organization vs the fruit. — [ReFinED](https://aclanthology.org/2022.naacl-industry.24); [Neo4j Labs ER guide](https://neo4j.com/labs/agent-memory/explanation/resolution-deduplication/)
- Rule-based priors from the question form ("when → date", "where → place") raise the rank of compatible candidates in Falcon 2.0. — [Falcon 2.0](https://arxiv.org/abs/1912.11270v7)
- CLAQUA (EMNLP 2019) is about 40K open-domain KBQA examples. It defines three serial tasks: (1) identify whether clarification is needed, (2) generate a clarification question, (3) answer from the user's feedback. Ambiguity arises when the utterance points to several KB entities and lacks distinguishing information. The authors note that asking too many clarification questions is itself a problem. — [Xu et al. 2019, ACL Anthology](https://aclanthology.org/D19-1172/)
- A NAACL 2024 SRW paper studies clarification identification on CLAQUA, where the single-turn case is two KB entities sharing a surface string. It cites Wu et al. (2020), which predicts whether system confidence is high enough to answer directly. — [NAACL 2024 SRW](https://aclanthology.org/2024.naacl-srw.12.pdf)
- CLEAR-KGQA (2025) scores entity ambiguity and intent ambiguity during SPARQL generation and asks only when ambiguity is high. Lee et al. (Findings of EMNLP 2023) run an ambiguity detector first and generate a clarification question only if it fires. — [CLEAR-KGQA](https://export.arxiv.org/pdf/2504.09665); [Lee et al. 2023](https://preview.aclanthology.org/fix_video/2023.findings-emnlp.772.pdf)
- Short questions with little context, such as "when did annie open?", are the error class where several same-name entities stay plausible even after KG checks. — [Falcon 2.0](https://arxiv.org/abs/1912.11270v7)

### Inferences
- Proposed decision policy, not from a source: after the relation-presence and type filters, if exactly one candidate (or one canonical cluster) survives, answer without asking. If several survive but one has a large margin on degree or connection density, answer and show "ý bạn là X (…)?" as a non-blocking note. Ask only when several surviving candidates have similar scores and lead to different answers.
- A cheap "does asking change the answer?" check: run the query for every surviving candidate. If the answer sets are identical, or one candidate returns results and the others return empty, there is no need to ask. With 77–81% of nodes having no edges, the "only one candidate returns results" case should be common.
- Tune the threshold on dev, never on test, consistent with the project's measurement discipline. Measure two rates: the ask rate and the rate of confident wrong answers.

### Gaps
- No paper found reports precision of answering versus clarification rate for KBQA entity ambiguity specifically. The CLAQUA classifier accuracy was not retrieved because the full PDF was unavailable.
- No numbers found on how strong a prior node degree is alone compared with popularity from usage logs.

## 3. Query-time handling of non-deduplicated entities: normalization, canonical keys, union vs offline ER, over-merging risk

### Takeaway
Production practice is asymmetric. False merges corrupt facts, while missed merges only fragment them, so offline entity resolution should be conservative: strict thresholds, type constraints, and a review band of pending same-as links. A query-time union of nodes that share a normalized canonical key, scoped to one question, gives most of the recall benefit, and a wrong union does not persist in the graph. Transitive clustering (connected components) is the main over-merge risk.

### Cited Findings
- Neo4j's ER guide: a binary merge-or-create decision forces a bad trade, either corrupting entities or fragmenting them. It recommends a middle band where a mention gets its own node plus a pending same-as edge for review, and type-constrained matching. — [Neo4j Labs, Entity resolution and deduplication](https://neo4j.com/labs/agent-memory/explanation/resolution-deduplication/)
- The Neo4j GraphRAG resolver docs advise similarity thresholds above 0.95 for high precision and warn that thresholds below 0.70 risk many false merges. These are vendor guidance, not benchmarked numbers. — [neo4j-graphrag-python entity resolution, DeepWiki summary](https://deepwiki.com/neo4j/neo4j-graphrag-python/4.5-entity-resolution)
- Connected-components clustering works when the matcher is well calibrated. Otherwise a single borderline false-positive edge propagates through Union-Find and chains unrelated clusters into mega-clusters. Center-based clustering avoids that but under-merges. The paper recommends verifying cross-cluster pairs before merging. — [Entity Resolution in Practice, arXiv 2607.26298](https://arxiv.org/pdf/2607.26298)
- Diffbot defines overmerging as a node accumulating so many records that its facts become incorrect, while undermerging does not make facts false. — [Diffbot KG glossary](https://blog.diffbot.com/knowledge-graph-glossary/overmerging)
- For LLM-extracted KGs, removing about 40% of entities and relations through resolution and denoising consistently improved four Graph-RAG methods. Duplicates and noise actively hurt retrieval. — [Less is More, arXiv 2510.14271](https://arxiv.org/html/2510.14271v1)
- Ontology-grounded resolution reduces false merges compared with string similarity alone. False merges introduce wrong edges that spread into downstream queries. — [Biomedical Knowledge Composition, arXiv 2608.08927](https://arxiv.org/pdf/2608.08927)
- Falcon 2.0 and EARL both widen recall with alias catalogs (Wikidata "also known as", synonyms, inflections) instead of merging entities. — [Falcon 2.0](https://arxiv.org/abs/1912.11270v7); [EARL](https://ar5iv.labs.arxiv.org/html/1801.03825)

### Inferences
- For the Vingroup case, a canonical key could be computed as lowercase → NFC → strip legal or organizational prefixes ("tập đoàn", "công ty cổ phần", "công ty TNHH", "CTCP", "tổng công ty", …) → strip the truncated prefix artifact ("đoàn ") → fold diacritics. Stored as a property with an index, it lets a query union all nodes sharing the key. This is query-time grouping, which avoids the false-merge persistence risks above. Its benefit matches the earlier finding that 64% vs 6% of colleague questions become answerable. The key must be type-scoped (Organization only), and some keys must stay apart: generic names such as "Công ty Cổ phần" left empty after stripping, or "Ngân hàng Nhà nước". Keep a stoplist of keys that are too generic to group.
- Do not union Person nodes by name. Shared names are common (Nguyễn is 31.5% of surnames; see section 4). For people, use the relation and neighborhood filters from sections 1–2, plus co-occurrence in the same document or organization, rather than name-key union.
- Union is safest when its result is visible: show "gộp 124 nút 'Vingroup'" in the answer trace so wrong groupings can be spotted and added to a do-not-merge list. This mirrors the "pending same-as plus review band" practice.
- Avoid transitive closure over fuzzy similarity, which risks mega-clusters. Group only on exact canonical-key equality and keep the fuzzy layer for candidate generation.

### Gaps
- No public numbers found on over-merge rates for Vietnamese organization names or for prefix-stripping rules.
- How real KGs such as Wikidata or Google KG handle same-name organizations at query time (as opposed to offline) was not documented in the sources found.

## 4. Vietnamese-specific: diacritic restoration, honorific stripping, name order, partial names, aliases

### Takeaway
Vietnamese address convention uses the given name (the last syllable or syllables) after a title ("ông Vượng", "anh An"), never the surname. Partial-name lookup must therefore match the final token(s) of the stored full name after stripping the title, and then rely on the relation/graph filters because given names repeat a lot. For entity names, folding diacritics on both sides (index and query) is safer than restoring diacritics. Restoration models reach about 94–99.5% word accuracy, but they cannot know which "Hung" (Hùng/Hưng/Hứng) a specific person is.

### Cited Findings
- The given name is the last part of the full name and the one used to address someone, combined with a title or kinship term: "anh An" or "ông An" for Nguyễn Văn An, never "Mr Nguyen". Some given names have two words (Phạm Thu Hà → "Thu Hà"/"chị Hà"), so a matcher must allow 1–2 final tokens. Many given names are unisex. Abroad the order may be reversed ("An Nguyễn Văn") and diacritics are often dropped. — [Cultural Atlas, Vietnamese naming](https://culturalatlas.sbs.com.au/vietnamese-culture/vietnamese-culture-naming); [Wikipedia: Vietnamese name](https://en.wikipedia.org/wiki/Vietnamese_name)
- Surname concentration (2022): Nguyễn 31.5%, Trần 10.9%, Lê 8.9%, Phạm 5.9%, Hoàng/Huỳnh 5.1%, Vũ/Võ 4.9%. A surname alone is almost useless for disambiguation. — [Wikipedia: Vietnamese name](https://en.wikipedia.org/wiki/Vietnamese_name)
- Formal style for politicians is the full name with title ("Thủ tướng Lê Minh Hưng"), and "Thủ tướng Hưng" is called incorrect. In practice user and news text still uses the "ông + given name" short form, so both patterns must be handled. — [Wikipedia: Vietnamese name](https://en.wikipedia.org/wiki/Vietnamese_name)
- Diacritic restoration accuracy: phrase-based MT 97.32% vs neural MT 96.15%, with neural about 2× faster. A character-level RNN plus language model is cited at 97.73%. AdaBoost+C4.5 reaches 94.7% and syllable-level CRF 93.8%. Dictionary methods reach about 60–85%. — [Pham et al., arXiv 1709.07104](https://arxiv.org/pdf/1709.07104)
- ViT5-base restoration model (220M, Apache-2.0) word accuracy: 99.52% on formal/legal text, 96.14% on business/news, 94.16% on conversational, at 100–270 ms per sentence. On business text gpt-4o-mini scores 95.37% and a rule-based fixer 41.06%. The card warns that one ASCII form maps to several names ("Hung" → Hùng/Hưng/Hứng) and the model may not pick a specific person's name. — [nrl-ai/vn-diacritic-vit5-base model card](https://huggingface.co/nrl-ai/vn-diacritic-vit5-base) (self-reported)
- Vietnamese entity linking literature is thin. Truong et al. (2014) disambiguate entities against Vietnamese Wikipedia. Van et al. (2015) link entities in 524 Vietnamese tweets with 1,061 mentions. DaMuEL (2023) is a multilingual EL dataset covering 53 languages including Vietnamese, keyed by Wikidata QIDs. — [Truong et al. 2014](https://doi.org/10.1007/978-3-319-02821-7_26); [Van et al. 2015](https://unpaywall.org/10.1007%2F978-3-319-11680-8_48); [DaMuEL](https://arxiv.org/abs/2306.09288v1)

### Inferences
- For lookup, fold diacritics on both sides (including đ→d) rather than restoring them: folding is deterministic and does not invent a wrong name. Use restoration only to display or confirm a candidate, or to pick among folded-equal candidates when the graph signals are tied.
- Partial-name matching: strip a title lexicon from the start of the mention (ông, bà, anh, chị, cô, chú, bác, em, plus office titles such as chủ tịch, giám đốc, tổng giám đốc, thủ tướng, bộ trưởng). Then match the remaining 1–3 tokens as a suffix of the folded full name. "ông Vượng" → suffix "vuong" → every "… Vượng" person node. The relation filter from section 1 and the gender suggested by the title (ông/anh → male) then narrow the set. Inferring gender from the title only adds a soft prior, consistent with the existing rule not to guess gender.
- An alias table, like Falcon's "also known as" catalog, is the right place for nicknames and known short forms (for example "bầu Đức"). It can be populated from co-reference in the source documents and needs no ML.

### Gaps
- No benchmarked Vietnamese person-name matching or partial-name linking method was found. Sources on naming are cultural guides, not NLP evaluations.
- No VLSP shared task on entity linking was found within the search budget.

## 5. Neo4j Community indexing for fuzzy/alias lookup: full-text and vector indexes, latency

### Takeaway
Neo4j full-text indexes are Lucene-based. The built-in `standard-folding` analyzer applies ASCIIFoldingFilter, which removes accents, so a diacritic-insensitive token index is possible without custom code. Fuzzy `~` and other Lucene query syntax are available through the full-text procedure or `SEARCH`. Vector indexes (Lucene HNSW) are available in Community Edition and fit embedding-based alias lookup. Neither doc page gives latency figures.

### Cited Findings
- Full-text indexes cover STRING and LIST<STRING> properties. The default analyzer is `standard-no-stop-words`, and the full list comes from `db.index.fulltext.listAvailableAnalyzers()`. Options are `fulltext.analyzer` and `fulltext.eventually_consistent`. Matching is on analyzed tokens, case-insensitive by default. Scores are comparable only within one result set and should not be compared directly with vector scores. Queries use `db.index.fulltext.queryNodes(...) YIELD node, score`, which is deprecated in Cypher 25 as of 2026.10 in favor of the `SEARCH` clause (2026.09+). Boolean, phrase and per-property syntax follow Lucene. — [Neo4j Cypher Manual: full-text indexes](https://neo4j.com/docs/cypher-manual/current/indexes/semantic-indexes/full-text-indexes/)
- The `standard-folding` analyzer is described as using ASCIIFoldingFilter to remove accents. In a user's test, "José García" was indexed as "jose garcia". Whether it also stems was not answered. — [Neo4j Community forum](https://community.neo4j.com/t/does-standard-folding-analyzer-in-neo4j-perform-stemming-like-the-english-analyzer/74291); [Lucene ASCII folding behavior, Solr guide](https://solr.apache.org/guide/about-filters.html)
- Custom analyzers (for example a Vietnamese stoplist of legal prefixes) can be plugged in through the Java `AnalyzerProvider` extension. — [Neo4j Java reference: full-text analyzer providers](https://neo4j.com/docs/java-reference/current/extending-neo4j/full-text-analyzer-provider/)
- Vector indexes use Lucene HNSW for approximate kNN and are available in Community Edition. Before 2026.11 Community can index only LIST<FLOAT/INTEGER> properties, and native VECTOR storage arrives in Community with 2026.11. Configuration: dimensions 1–4096, cosine or euclidean similarity, quantization none/scalar/binary (binary is the default from 2026.08), hnsw.m (default 16), ef_construction (default 100), search expansion factor. The `SEARCH … WHERE` clause can filter on additional non-vector properties such as a label or type property. Only one vector index is allowed per label-property pair. No latency or memory numbers are given. — [Neo4j Cypher Manual: vector indexes](https://neo4j.com/docs/cypher-manual/current/indexes/semantic-indexes/vector-indexes/)

### Inferences
- A practical layered lookup: (1) an exact match on a stored `name_key` (folded, prefix-stripped) using a normal range or text index. (2) Fallback to a `standard-folding` full-text index with fuzzy `term~1` for typos and token-level partial names. (3) Optionally, a vector index over name or alias embeddings for transliteration and English variants such as "Vin Group" vs "Vingroup". Use the vector index only for candidate generation, never to decide a match alone.
- Lucene fuzzy matching on very short Vietnamese syllables (2–4 letters after folding) will over-match, since edit distance 1 covers many syllables. Restrict fuzzy matching to tokens of 5 or more characters, or to whole-name queries.
- Because folding loses tone information, "Hùng" and "Hưng" both fold to "hung". If a query is typed with diacritics, rank exact-diacritic matches above folded matches.
- At about 133k nodes, both index types are small for Lucene, and lookup latency is likely in the low milliseconds. This is unverified and should be measured locally with `PROFILE` and timed runs.

### Gaps
- No official Neo4j latency or throughput numbers for full-text or vector queries were found, so this needs local benchmarking.
- It was not verified whether Neo4j's `standard-folding` maps Vietnamese "đ/Đ" to "d". Lucene ASCIIFoldingFilter generally does, but this should be tested with `db.index.fulltext.listAvailableAnalyzers()` and a sample query.
