# Small trainable models for picking out the topic entity and relation path in Vietnamese KGQA

Scope: lightweight components (encoders, cross-/bi-encoders, small seq2seq, SetFit) that could replace hand-written regex rules for (a) finding the entity mention span and (b) classifying the relation path, including direction and 2–3 hop chains, with Vietnamese evidence first. Each item says whether its result comes from Vietnamese or English work. LLM prompting and Text-to-Cypher security are out of scope.

Research budget note: about 15 tool calls. Several items (ViT5/BARTpho sizes, ViDeBERTa, per-relation data needs) could not be checked and are listed under Gaps.

## Q1. Which architectures fit this task, and what accuracy and data needs are reported?

### Takeaway
The best-evidenced lightweight pattern has two parts. The first is a joint intent and slot tagger, or a span tagger plus a relation classifier, on a pretrained encoder; on Vietnamese this reaches about 97.6% intent accuracy and about 95 slot F1 (PhoATIS). The second, for multi-hop, scores relations hop by hop with a dual encoder (the SR retriever). The best Vietnamese seq2seq or structured-parser results (Text-to-SQL) are much lower, around 53% exact match, so a small generative parser that writes a whole plan is the riskiest choice.

### Cited Findings
- **Joint intent and slot filling (Vietnamese).** PhoATIS is ATIS translated by hand into Vietnamese: 5,871 utterances, split 4,478 train / 500 dev / 893 test. JointIDSF (JointBERT+CRF plus an intent-slot attention layer) with a PhoBERT encoder scores 97.62 intent accuracy, 94.98 slot F1 and 86.25 sentence accuracy. With XLM-R it scores 97.56 / 94.95 / 86.17. Plain JointBERT+CRF with PhoBERT scores 97.40 / 94.75 / 85.55 — [Dao, Truong & Nguyen 2021, arXiv:2104.02021](https://arxiv.org/abs/2104.02021)
  - For this project: the segmentation-free XLM-R encoder is within 0.1 points of PhoBERT on every metric (same source). That suggests Vietnamese word segmentation is not essential for intent and slot tasks.
  - Sentence-level accuracy (all slots and the intent correct) is about 86%, well below per-slot F1 (same source). An end-to-end "full plan correct" rate will be noticeably lower than the per-component scores.
  - Code and data are on GitHub (VinAIResearch/JointIDSF) under a research/education-only license — [arXiv:2104.02021](https://arxiv.org/abs/2104.02021)
- **Pipeline for simple (one-relation) KGQA (English, SimpleQuestions).** BuboQA splits the task into entity detection, entity linking, relation prediction and evidence integration. Relation prediction is classification over the whole question. Basic LSTM/GRU models plus heuristics come close to the state of the art, and non-neural methods also do reasonably well, so the authors conclude that sophisticated deep models give only modest gains — [Mohammed, Shi & Lin, NAACL 2018, arXiv:1712.01969](https://arxiv.org/abs/1712.01969); code at [castorini/BuboQA](https://github.com/castorini/BuboQA)
- **BERT for the same pipeline (English).** A BERT relation classifier is almost 1% more accurate than the BiLSTM/CNN baselines. Predicting the entity span with start/end pointers gives much higher dataset-wide F1 than BuboQA's I/O tagging — [Lukovnikov, Fischer & Lehmann 2020, arXiv:2001.11985](https://arxiv.org/abs/2001.11985). For this project: tag the mention with span boundaries rather than token-level I/O.
- **Hop-by-hop relation retrieval with a dual encoder (English, WebQSP/CWQ).** SR is a trainable subgraph retriever, separate from the reasoner. Its dual encoder grows relation paths hop by hop and learns when to stop. With little QA data, pseudo (question, answer, path) labels support weakly supervised pretraining that performs comparably to full supervision. With the NSM reasoner it reports +11.3–19.3% Hits@1 over other retrieval methods and state-of-the-art results among embedding-based KBQA methods — [Zhang et al., ACL 2022](https://aclanthology.org/2022.acl-long.396); code at RUCKBReasoning/SubgraphRetrievalKBQA (linked from the paper)
- **Few-shot classifier (SetFit, English).** SetFit fine-tunes a sentence-transformer contrastively and then trains a classification head. It needs no prompts. With 8 labelled examples per class on Customer Reviews it is competitive with RoBERTa-large fine-tuned on the full 3k-example training set — [HF SetFit blog](https://huggingface.co/blog/setfit). On RAFT, SetFit-RoBERTa-large (355M) scores 71.3, against 69.6 for PET, 62.7 for GPT-3 and 75.8 for T-Few 11B. The paper says it trails T-Few by 4.5 points while being more than 30x smaller — [Tunstall et al. 2022, arXiv:2209.11055](https://arxiv.org/abs/2209.11055)
- **Structured semantic parsing in Vietnamese (Text-to-SQL, ViText2SQL).** About 10K question–SQL pairs, made by translating Spider by hand (6,831 train / 954 dev / 1,906 test). The best exact-match scores are IRNet+PhoBERT 53.2% and EditSQL+PhoBERT 52.6%; XLM-R scores 52.8% and 51.3% — [Nguyen, Dao & Nguyen, Findings EMNLP 2020](https://aclanthology.org/2020.findings-emnlp.364); [NLP-progress Vietnamese](https://nlpprogress.com/vietnamese/vietnamese.html). In this setting, word-segmented input beat syllable-level input by about 5 points (same paper, per the search snippet; exact configurations not confirmed).
- **Synthetic-data semantic parsing (English).** AutoQA was trained only on questions synthesized from generic templates plus automatic paraphrases, with a BERT-LSTM parser. On Overnight it reaches 55.6% logical-form accuracy and 69.8% answer accuracy. That is 16.4 points above prior zero-shot methods and 5.2 points below the same model trained on human data — [Xu et al., EMNLP 2020](https://aclanthology.org/2020.emnlp-main.31); [arXiv:2010.04806](https://arxiv.org/abs/2010.04806)

### Inferences
- With 23 relation types, a fixed set of node types and paths of at most 3 hops, the label space is small. A suitable design is: a span or BIO mention tagger, plus a relation-path classifier, or a bi-encoder that scores the question against relation or path descriptions, plus a direction label. The domain looks closer to PhoATIS (closed intents and slots, ~97% intent accuracy) than to open Text-to-SQL (~53%).
- A bi-encoder or cross-encoder over relation descriptions (SR-style) can rank relation types it saw rarely or never in training, as long as they have a description. A softmax classifier over a fixed label set cannot. This matters if the 23 types grow, for example with the multi-type ontology update.
- A small seq2seq model (ViT5/BARTpho) that writes the whole plan is the most flexible option, but it has the weakest reported Vietnamese accuracy for structured output and is hard to calibrate (see Q4). It fits better as a second stage than as the main router.

### Gaps
- No Vietnamese KGQA benchmark that reports relation-detection accuracy was found. The Vietnamese QA datasets found are text-based (VIMQA, more than 10K multi-hop Wikipedia QA pairs — [LREC 2022](https://aclanthology.org/2022.lrec-1.700); UIT-ViQuAD, 23,074 QA pairs — [COLING 2020](https://aclanthology.org/2020.coling-main.233)) or a rule-based system over DBpedia with Cypher ([Bui 2018, arXiv:1803.00712](https://arxiv.org/abs/1803.00712)).
- Exact relation-prediction accuracy figures for BuboQA and SR on SimpleQuestions and WebQSP were not retrieved.
- No published Vietnamese SetFit result was found.
- The follow-up PhoATIS paper (PACLIC 2022) was not read, so its figures are unknown.

## Q2. Vietnamese models and resources: encoders, embeddings, datasets, and text typed without diacritics

### Takeaway
PhoBERT (135M) needs word-segmented input, and the recommended segmenter comes from VnCoreNLP. Syllable-level multilingual encoders (XLM-R, multilingual-e5, bge-m3) avoid that dependency and score within about 0.1–1.5 points of PhoBERT on Vietnamese NLU benchmarks. For text typed without diacritics, there are ready-made restoration models (ViT5-base, 220M, about 94% word accuracy on conversational text, 100–270 ms per sentence; XLM-R token tagger, 97%). An alternative is to train the NLU model on both accented and unaccented copies of each question.

### Cited Findings
- **PhoBERT** sizes: phobert-base 135M, phobert-large 370M, phobert-base-v2 135M. All have max length 256. The originals were pretrained on about 20 GB of Wikipedia and news; base-v2 adds about 120 GB of OSCAR-2301. The model card says "INPUT TEXT MUST BE ALREADY WORD-SEGMENTED!" and recommends RDRSegmenter from VnCoreNLP through `py_vncorenlp` — [vinai/phobert-base-v2 card](https://huggingface.co/vinai/phobert-base-v2)
- **PhoBERT vs XLM-R** in Vietnamese downstream work: on PhoATIS the gap is ≤0.1 points ([arXiv:2104.02021](https://arxiv.org/abs/2104.02021)); on ViText2SQL it is 0.4–1.3 points of exact match ([Findings EMNLP 2020](https://aclanthology.org/2020.findings-emnlp.364)).
- **Embeddings for bi-encoder relation matching (VN-MTEB).** VN-MTEB has 41 Vietnamese datasets across 6 tasks, now in EACL 2026 Findings — [arXiv:2507.21500](https://arxiv.org/abs/2507.21500); [ACL Anthology](https://aclanthology.org/2026.findings-eacl.86). One appendix table (partial, not the headline leaderboard) gives these retrieval scores:
  - TRECCOVID-VN: me5-large-instruct 80.56, bge-m3 66.22, me5-large 54.71
  - SciFact-VN: me5-large 68.5, me5-large-instruct 65.52, bge-m3 62.31
  - ArguAna-VN: bge-m3 50.68, me5-large-instruct 48.15, me5-large 47.88

  The paper also reports that larger models with rotary positional embeddings beat those with absolute positional embeddings ([arXiv:2507.21500](https://arxiv.org/abs/2507.21500)).
- **Datasets:**
  - PhoATIS (intent/slot): [arXiv:2104.02021](https://arxiv.org/abs/2104.02021)
  - ViText2SQL (structured parsing): [Findings EMNLP 2020](https://aclanthology.org/2020.findings-emnlp.364); mirrored at [SEACrowd/vitext2sql](https://huggingface.co/datasets/SEACrowd/vitext2sql)
  - VIMQA (multi-hop text QA): [LREC 2022](https://aclanthology.org/2022.lrec-1.700)
  - UIT-ViQuAD: [COLING 2020](https://aclanthology.org/2020.coling-main.233)
- **Diacritic restoration models:**
  - `nrl-ai/vn-diacritic-vit5-base` (220M, seq2seq, Apache-2.0). Word accuracy by register: formal 99.52%, business/news 96.14%, conversational (Tatoeba, 300 sentences) 94.16%, literary 89.97%. Mean latency is 102–273 ms per sentence (hardware not stated). On the business register, gpt-4o-mini scores 95.37% and a rule-based fixer 41.06%. A smaller `nrl-ai/vn-diacritic-small` (115M) scores 90.68% on conversational text. All figures are self-reported on small test sets (55–800 sentences) — [model card](https://huggingface.co/nrl-ai/vn-diacritic-vit5-base)
  - `peterhung/vietnamese-accent-marker-xlm-roberta` is an XLM-R-large token classifier with 528 accent tags. It reports 97% accuracy against 91% for an HMM version and a 512-token limit; the card says it is likely slower than the HMM — [model card](https://huggingface.co/peterhung/vietnamese-accent-marker-xlm-roberta/raw/main/README.md)
  - Earlier work: a character-level RNN plus language model reports 97.73% on Vietnamese (cited in [PACLIC 2020](https://aclweb.org/anthology/2020.paclic-1.9.pdf)); BERT-based restoration showed its largest gains on Vietnamese and Latvian ([arXiv:2105.11408](https://arxiv.org/pdf/2105.11408)).

### Inferences
- **Avoiding the JVM.** XLM-R-family or me5/bge-m3 encoders take raw syllables, so they need no segmenter. Given the ≤1.3-point PhoBERT advantage above, they are the low-risk choice. PhoBERT without VnCoreNLP would need a Python segmenter (e.g. pyvi or underthesea, not evaluated here), which may differ from the segmentation PhoBERT was pretrained with.
- **Diacritics.**
  - A separate restoration step adds roughly 100–270 ms and a 4–6% word error rate on conversational text. Errors in entity names would then spread into entity linking.
  - A cheaper alternative is to strip diacritics from a copy of every training question, so the model sees both forms, and to match entity names against an unaccented index. This is an inference; no paper comparing the two strategies was found.
  - Restoration can still be kept as a fallback just before LLM routing.

### Gaps
- ViDeBERTa, ViSoBERT, ViT5 and BARTpho sizes and NLU scores were not verified in this pass. (From memory: ViT5-base is about 310M and BARTpho-syllable-base about 132M. Not confirmed — treat as unverified.)
- No benchmark was found that compares NLU accuracy on unaccented Vietnamese input with and without a restoration step.
- The model card does not say whether `py_vncorenlp` needs Java. As far as I know it wraps the Java VnCoreNLP toolkit, but this was not confirmed here.

## Q3. Generating training data: templates plus paraphrasing (distillation), examples per relation, overfitting risks

### Takeaway
Template synthesis plus automatic paraphrasing, then training a small model, is a proven recipe. AutoQA (English) gets within 5.2 points of answer accuracy of a model trained on human data, using no human-written training questions. SetFit and SR show that few labelled examples (≈8 per class) or pseudo-labelled paths can be enough to start. The main risk is that the model overfits to template wording; the evidence-backed fix is a held-out test set of real or human-paraphrased questions.

### Cited Findings
- AutoQA builds questions from generic templates over the database schema, adds an automatic paraphraser, and trains a BERT-LSTM parser. On Overnight it reaches 69.8% answer accuracy without human paraphrases, 5.2 points below human-data training and 16.4 points above earlier zero-shot methods — [arXiv:2010.04806](https://arxiv.org/abs/2010.04806); [EMNLP 2020](https://aclanthology.org/2020.emnlp-main.31)
- SR's pseudo (question, answer, path) labels, built automatically from QA pairs by finding the paths that link entity and answer, give weakly supervised pretraining comparable to full supervision — [ACL 2022](https://aclanthology.org/2022.acl-long.396). The same idea works on this project's graph: sample real paths in Neo4j and attach template or paraphrased questions to them.
- SetFit: 8 examples per class is competitive with 3k examples in its headline English experiment ([HF blog](https://huggingface.co/blog/setfit)). Training is one epoch with a cosine-similarity loss, batch size 16 and max length 256 ([arXiv:2209.11055](https://arxiv.org/abs/2209.11055)).
- PhoATIS shows what a small Vietnamese training set can do for intent and slot tagging: 4,478 training utterances give 97.6% intent accuracy and 95 slot F1 — [arXiv:2104.02021](https://arxiv.org/abs/2104.02021)

### Inferences
- **Rough data budget** (inference from PhoATIS and SetFit, not a measured rule):
  - Several hundred distinct questions per relation path, half of them LLM-paraphrased, is in the range of these results. That is a few thousand to tens of thousands in total over 23 relations × directions × common 2–3 hop paths.
  - Generating them through gpt-4o-mini is a one-off offline cost.
- **Mitigations for template overfitting:**
  1. Keep a test set the generator never touches. For example, the project's existing held-out free-form questions where regex scores 48%.
  2. Paraphrase with several prompts and temperatures, and drop paraphrases that change the slots. One way to check is to reparse each paraphrase with the LLM.
  3. Vary entity names, accented vs unaccented spelling, and word order.
  4. Include negatives and unanswerable or out-of-scope questions, so the confidence head learns to abstain.
  5. Split train and test by template, so that held-out templates measure generalization.
- AutoQA's 5-point gap to human data suggests synthetic-only training leaves a measurable shortfall. Adding the real logged questions that the LLM fallback answers (distillation from production traffic) is the natural way to close it.

### Gaps
- No Vietnamese study was found that measures template-plus-paraphrase synthetic training for KGQA or intent tasks.
- No source gives an evidence-based "examples per relation" curve for KGQA relation classification.

## Q4. CPU latency, model size, quantization, and confidence calibration for routing to the LLM

### Takeaway
Base-size encoders (about 110–135M parameters) run on CPU with ONNX Runtime. INT8 quantization reports 2–3x higher throughput (up to 6x on VNNI Xeons) with less than 1% accuracy loss on BERT-base. Gains depend on the hardware and can disappear on some CPUs. Pretrained transformers are fairly well calibrated in-domain, and temperature scaling fixes most of the remaining in-domain miscalibration. Out-of-domain calibration is the weak point, so the routing threshold must be tuned on held-out free-form questions.

### Cited Findings
- ONNX Runtime INT8 quantization reached up to about 6x over ONNX Runtime FP32 for BERT-base and two other models on a VNNI-capable Xeon, with smaller gains on AVX2. Accuracy matched PyTorch quantization, with slightly higher F1 — [Microsoft/HF write-up](https://medium.com/microsoftazure/faster-and-smaller-quantized-nlp-with-hugging-face-and-onnx-runtime-ec5525473bb7)
- Intel Neural Compressor's validated list for ONNX Runtime: BERT-base on MRPC with static INT8 loses about 0.87% accuracy and gains about 2.35x throughput; BERT-large on SQuAD loses about 0.56% and gains about 2.82x — [validated model list](https://intel.github.io/neural-compressor/2.5/docs/source/validated_model_list.html)
- Caveat: a 2026 measurement study found that on the default ONNX Runtime CPU path, INT8 sometimes failed to speed up, or even slowed, inference relative to FP32. That study used a vision model on x86-64, so its relevance to BERT is indirect — [arXiv:2609.16085](https://arxiv.org/pdf/2609.16085)
- Seq2seq cost example: ViT5-base (220M) diacritic restoration takes 102–273 ms per sentence ([nrl-ai card](https://huggingface.co/nrl-ai/vn-diacritic-vit5-base)). Autoregressive decoding is far slower than one encoder forward pass.
- Calibration (English: NLI, paraphrase, commonsense tasks). Pretrained BERT and RoBERTa are calibrated in-domain out of the box. Out-of-domain, their calibration error can be up to 3.5x lower than a non-pretrained baseline. Temperature scaling works well in-domain, and label smoothing helps out-of-domain — [Desai & Durrett, EMNLP 2020](https://aclanthology.org/2020.emnlp-main.21). A follow-up summarizes that RoBERTa is better calibrated than BERT — [arXiv:2302.06690](https://arxiv.org/pdf/2302.06690)

### Inferences
- **Speed.** One forward pass of a 135M encoder over a short question (under 64 tokens) on CPU is likely in the tens of milliseconds with FP32 ONNX, and lower with INT8. That fits between the regex parser (~15 ms) and the LLM (~1.5 s). This needs to be benchmarked on the project's own Docker host; no source gave a clean CPU millisecond figure for BERT-base.
- **Routing confidence** could combine several signals:
  - the temperature-scaled maximum softmax probability for the path or relation;
  - the margin between the top two paths;
  - span-tagger confidence;
  - whether the extracted mention links to exactly one graph node (this fits the existing rule to ask the user when names collide).

  The threshold should be set on a dev set to hit a target precision. This is consistent with the project's current provisional 0.5 threshold, which is to be tuned on dev only.
- **Bi-encoder alternative.** Relation descriptions can be embedded ahead of time, so each query costs one encoder pass plus dot products. A cross-encoder costs one pass per candidate (23 relations × hops), which is more expensive but usually more accurate. A common split is a bi-encoder to shortlist and a cross-encoder to rerank the top-k.

### Gaps
- No measured CPU latency for PhoBERT-base, XLM-R-base or me5-base in ONNX or INT8 was found.
- Calibration has not been studied for Vietnamese models or for KGQA relation classifiers specifically.

## Q5. Multi-hop chains: classify the whole path or predict hop by hop?

### Takeaway
Evidence favours hop-by-hop scoring over a growing path, as in SR's dual encoder, which also decides when to stop. It generalizes to path combinations never seen in training and suits graphs with many relation types. When the set of valid 2–3 hop paths is small and fixed, classifying the whole path as one label is simpler and works well (as with intent classification on PhoATIS). However, it needs training examples for every path label.

### Cited Findings
- SR (English, WebQSP/CWQ) expands relation paths hop by hop with a dual encoder. At each step it scores the question plus the path so far against candidate next relations, and it stops automatically. It beats other retrieval methods by +11.3–19.3% Hits@1 and can be pretrained with weak supervision from pseudo paths — [Zhang et al., ACL 2022](https://aclanthology.org/2022.acl-long.396)
- BuboQA (English, single-hop) treats the relation as one classification over the whole question — [arXiv:1712.01969](https://arxiv.org/abs/1712.01969). This is the "whole label" approach; for chains, the label would become the full path.
- Joint intent and slot models on PhoATIS (Vietnamese) show whole-label classification reaching about 97.6% when the label set is closed and well covered — [arXiv:2104.02021](https://arxiv.org/abs/2104.02021)

### Inferences
- **A hybrid suits a 23-relation schema:**
  1. Classify the hop count (1, 2 or 3) and the answer node type.
  2. Score hops with a bi-encoder over the relation text plus a direction marker, e.g. "Person –[WORKS_AT]→ Organization" against its reverse. Restrict candidates to edges that exist in the schema from the current node type, which cuts the search space a lot.
  3. Optionally rerank the few complete paths with a cross-encoder.
- **Direction** can be handled by giving each relation two description strings, forward and reverse, so direction becomes part of the label.
- Whole-path classification is a reasonable first step if logs show that fewer than about 100 distinct paths cover most traffic. Rare paths then go to the LLM through the confidence threshold.

### Gaps
- No Vietnamese multi-hop KGQA result (hop by hop or whole path) was found.
- No direct comparison of the two strategies on a small, closed schema was found.
- SR's per-hop stopping accuracy was not retrieved.
