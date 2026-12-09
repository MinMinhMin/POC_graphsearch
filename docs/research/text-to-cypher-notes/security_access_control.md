# Security and access control for LLM-generated Cypher (Neo4j), multi-user deployment

Research date: December 2026. Neo4j docs cited below are the "current" Operations/Cypher Manual pages as fetched in Dec 2026 (Neo4j now uses calendar versioning; one page mentions features "introduced in 2026.06"). The docs pages themselves do not show an exact publication date; where a source gives no date I say so. Python driver manual page fetched is for driver v6.

## 1. Documented risks and the LangChain / OWASP / CVE record

### Takeaway
Text-to-Cypher is a textbook "LLM output executed by a downstream interpreter" problem. A prompt-injected or merely wrong question can produce `DELETE`, data-exfiltrating reads, or (with APOC/procedures enabled) OS-level access. LangChain's own fix for CVE-2024-8309 only added an opt-in flag (`allow_dangerous_requests`) and its docs tell you to rely on narrowly scoped DB credentials. OWASP 2025 maps the risk onto LLM01, LLM02, LLM05, LLM06 and LLM10, and says there is no known fool-proof prevention for prompt injection.

### Cited Findings
- CVE-2024-8309: prompt injection in LangChain `GraphCypherQAChain` (Neo4j integration) leads to Cypher injection. User input is embedded in LLM prompts and the generated query is executed without validation. Keysight describes a proof of concept where a crafted prompt made the query delete all nodes and relationships. Affected: langchain 0.2.5 (per Keysight; publicly disclosed June 2024). Fix: 0.2.19, which adds the `allow_dangerous_requests` parameter (must be True or the chain raises ValueError), a runtime safety check, and support for custom query validation. Keysight calls it "critical" but gives no CVSS score. Note: Keysight's page calls it "SQL injection" although the target is Cypher/Neo4j. — [Keysight, "CVE-2024-8309" (Aug 29 2025)](https://www.keysight.com/blogs/en/tech/nwvs/2025/08/29/cve-2024-8309); NVD record exists at https://nvd.nist.gov/vuln/detail/CVE-2024-8309 (page content could not be retrieved by my fetch tool, so CVSS not verified)
- `allow_dangerous_requests` is a forced opt-in acknowledging the chain can make dangerous requests; default False; constructor raises ValueError if not True. The flag is also on KuzuQAChain and the Neptune openCypher chain. — [LangChain reference for GraphCypherQAChain](https://reference.langchain.com/python/langchain-neo4j/chains/graph_qa/cypher/GraphCypherQAChain) (as summarized by search result; I could not fetch the full source page)
- LangChain's current Neo4j integration page passes `allow_dangerous_requests=True` in every example, never explains the flag, and has no section on database permissions. — [LangChain docs: Neo4j Cypher integration](https://docs.langchain.com/oss/python/integrations/graphs/neo4j_cypher)
- `validate_cypher` only "validate[s] and correct[s] relationship directions in generated Cypher statements" (it is not a write/safety filter). `include_types`/`exclude_types` only "ignore parts of the graph schema when generating Cypher statements" (a prompt-visibility control, not an enforcement boundary). — [LangChain docs: Neo4j Cypher integration](https://docs.langchain.com/oss/python/integrations/graphs/neo4j_cypher). A Neo4j GraphAcademy lesson notes a prompt instruction does not guarantee the LLM won't generate Cypher that touches hidden nodes (per search-result summary) — [GraphAcademy: LLM-generated Cypher](https://graphacademy.neo4j.com/courses/llm-knowledge-graph-construction/4-querying/2-llm-generated-cypher)
- LangChain security policy recommends least privilege ("scope the credentials to only the tables that the agent needs to access and consider issuing READ-ONLY credentials"), defense in depth ("No security technique is perfect"; combine read-only permissions with sandboxing), and "Always assume that any system access or credentials may be used in any way allowed by the permissions they are assigned." — [LangChain security policy](https://docs.langchain.com/oss/python/security-policy)
- CVE-2026-55615 (Langroid `Neo4jChatAgent`, published 2026-07-06, CVSS 3.1 9.8 Critical, CWE-74, fixed in 0.65.5): the agent sends LLM-generated Cypher straight to the driver with no validation, no statement-type allow-list and no opt-out gate. Attackers can read or delete graph data; if APOC or `dbms.security` procedures are enabled they may gain OS command and filesystem access. Two routes: direct prompt injection and indirect injection via content retrieved through RAG. Same defect class as SQLChatAgent CVE-2026-25879 (fixed 0.63.0). — [GitLab Advisory Database](https://advisories.gitlab.com/pypi/langroid/CVE-2026-55615/); fix version also in [INCIBE-CERT](https://www.incibe.es/index.php/en/incibe-cert/early-warning/vulnerabilities/cve-2026-55615)
- CVE-2026-32247 (Graphiti framework): label-injection in Neo4j/FalkorDB/Neptune backends, triggerable through prompt injection against an LLM client calling `search_nodes` with attacker-controlled entity types; fixed in 0.28.2 (per search summary; page not fetched in full). Shows that even label/relationship names interpolated into Cypher (which cannot be parameterized) are an injection point. — [Tenable CVE-2026-32247](https://www.tenable.com/cve/CVE-2026-32247)
- Academic: Pedro, Castro, Carreira, Santos, "From Prompt Injections to SQL Injection Attacks" (arXiv 2308.01990, revised Jan 27 2025; ICSE 2025 as "Prompt-to-SQL Injections in LLM-Integrated Web Applications: Risks and Defenses"). Studies LangChain-based apps, 7 LLMs, finds attacks widespread, proposes four defenses as LangChain extensions (the abstract does not name them). SQL, not Cypher, but the same architecture. — [arXiv abstract](https://arxiv.org/abs/2308.01990)
- I found no peer-reviewed paper specifically on adversarial prompt injection against text-to-Cypher; a search for a Cypher jailbreak paper returned nothing relevant. A June 2026 preprint, CYGNET (arXiv 2606.04645, single author, not peer-reviewed), is about accidental failures and cost containment, not adversarial input; it describes a pre-execution gate chain (regex filter, ANTLR AST parser, Neo4j `EXPLAIN`, dry-run on a synthetic mirror graph in rolled-back transactions) and an `EXPLAIN`-based cost gate rejecting unbounded variable-length paths. It reports structural validation cannot catch semantically valid but wrong property swaps (0% detection). — [CYGNET preprint](https://arxiv.org/html/2606.04645)
- OWASP Top 10 for LLM Applications 2025 (previous edition v1.1, April 2024; the site also links a 2026 edition whose content I did not read): LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM03 Supply Chain, LLM04 Data and Model Poisoning, LLM05 Improper Output Handling, LLM06 Excessive Agency, LLM07 System Prompt Leakage, LLM08 Vector and Embedding Weaknesses, LLM09 Misinformation, LLM10 Unbounded Consumption. — [OWASP GenAI LLM Top 10](https://genai.owasp.org/llm-top-10/)
- OWASP LLM01: direct injection = user prompt alters model behavior; indirect = LLM accepts external content (websites, files) containing hidden instructions. Mitigations: constrain role/limits, specify output formats and validate with deterministic code, filter input/output, least-privilege access with privileged functions in application code, human approval for high-risk actions, label untrusted external content, adversarial testing treating the model as an untrusted user. It states "it is unclear if there are fool-proof methods of prevention for prompt injection." — [OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)
- OWASP LLM06 Excessive Agency: root causes are excessive functionality, permissions, autonomy. Its database example: an extension meant only to read data connects with an identity that has more than SELECT; the fix is to enforce read-only at the database via the identity's permissions. Also: "Implement authorization in downstream systems rather than relying on an LLM to decide if an action is allowed or not"; execute in the user's context; human-in-the-loop for high-impact actions. — [OWASP LLM06](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/)
- OWASP LLM10 Unbounded Consumption: DoS, cost, degraded service. Mitigations: input size validation, per-user rate limits/quotas, timeouts and throttling for resource-intensive operations, resource allocation management, logging/anomaly detection. — [OWASP LLM10](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/)
- OWASP LLM02 (Sensitive Information Disclosure) and LLM05 (Improper Output Handling) detail pages: I could not retrieve LLM02's page (404), and did not fetch LLM05; only their one-line definitions from the index are cited above.

### Inferences
- (Inference) Data stored in the graph (e.g. free-text properties, descriptions, names) that is fed back into the LLM for answer synthesis is an indirect-injection channel, analogous to the RAG route in CVE-2026-55615. The answer-generation step, not just the Cypher-generation step, should treat result rows as untrusted.
- (Inference) Because labels, relationship types and property keys cannot be passed as Cypher parameters, any design that interpolates LLM-chosen names into a template needs an allow-list lookup, as the Graphiti CVE illustrates.
- (Inference) "Hidden" schema (exclude_types) plus prompt instructions are not a security boundary; enforcement must be in DB privileges or code.

### Gaps
- NVD CVSS/vector for CVE-2024-8309 not retrieved (NVD page not readable by the tool).
- Original LangChain GHSA advisory text for the 0.2.19 fix not read; relied on Keysight and search summaries.
- Names of the four defenses in the P2SQL paper not retrieved.
- OWASP 2026 edition not examined.

---

## 2. How Neo4j enforces read-only access (by edition)

### Takeaway
Real read-only enforcement in Neo4j comes from (a) RBAC roles such as `reader` (Enterprise Edition and some Aura tiers only), or (b) making the whole database read-only via config or `ALTER DATABASE` (config is available in all editions; the `ALTER DATABASE ... SET ACCESS READ ONLY` command is Enterprise-only and not on Aura). Driver "read access mode" is a routing hint and explicitly not a security guarantee. Community Edition has no roles: every authenticated user is effectively an admin, so a Community read-only user is not possible; the workaround is a separate read-only database/instance plus application-layer guards.

### Cited Findings
- Neo4j authorization is RBAC; sub-graph (label/relationship-type/property) access control is available; RBAC features are Enterprise Edition functionality; Community gets only a limited set of user-management functions. — [Neo4j Ops Manual: Authentication and authorization](https://neo4j.com/docs/operations-manual/current/authentication-authorization/)
- Community: "In Neo4j Community Edition there are no roles, but all users have implied administrator privileges." Native auth works in Community; roles, suspended status, home database show as null. Enterprise-only: user status (suspend), home database, external auth providers, tags (tags introduced in 2026.06), `REMOVE AUTH`. — [Neo4j Ops Manual: Manage users](https://neo4j.com/docs/operations-manual/current/authentication-authorization/manage-users/)
- Built-in `reader` role: "can perform read-only queries on all graphs except for the `system` database" (traverse and read all nodes, relationships, properties; show indexes/constraints). — [Neo4j Ops Manual: Built-in roles](https://neo4j.com/docs/operations-manual/current/authentication-authorization/built-in-roles/). Community vs Enterprise availability column was blank in the fetched text.
- Fine-grained read privileges: `TRAVERSE` (find entities), `READ` (read properties), `MATCH` (both); labelled AuraDB Business Critical, AuraDB Virtual Dedicated Cloud, Enterprise Edition. — [Neo4j Ops Manual: read privileges](https://neo4j.com/docs/operations-manual/current/authentication-authorization/privileges-reads/)
- Sub-graph tutorial (Enterprise Edition): label-level `GRANT TRAVERSE ON GRAPH g NODES A, B TO role`, relationship-level grants, property-level `DENY READ {name, address, ssn}`; "DENY privileges always overrule GRANT"; restricted reads don't raise errors, data just appears absent; Neo4j recommends enforcing fine-grained restrictions in the Neo4j security model rather than the application layer. — [Neo4j Ops Manual: Access control tutorial](https://neo4j.com/docs/operations-manual/current/authentication-authorization/access-control/)
- Write privileges (CREATE, DELETE, SET PROPERTY, MERGE, etc.) can be granted/denied per element type; labelled Business Critical / VDC / Enterprise. Users need extra NAME MANAGEMENT-type privileges to create new labels/types/property names. — [Neo4j Cypher Manual: write privileges](https://neo4j.com/docs/cypher-manual/current/administration/access-control/privileges-writes/)
- IMPERSONATE is a DBMS privilege: lets a role (grantable for all users or named users) assume another user's roles/privileges; cannot run updating admin commands as that user; drivers expose it as a session option (e.g. .NET `WithImpersonatedUser`, Java `withImpersonatedUser`). — [Neo4j Ops Manual: DBMS IMPERSONATE privileges](https://www.neo4j.com/docs/operations-manual/current/authentication-authorization/dbms-administration/dbms-impersonate-privileges/) (via search summary; page not fetched in full; edition label not confirmed, but it depends on RBAC so Enterprise-level). Neo4j GraphQL docs: impersonation authenticates as the configured user but runs in the impersonated user's context — [Neo4j GraphQL docs](https://neo4j.com/docs/graphql/current/security/impersonation-and-user-switching/). I did not confirm the exact Python driver parameter name (`impersonated_user` is documented for Memgraph's page, not verified for Neo4j Python).
- Read-only databases: `ALTER DATABASE actors SET ACCESS READ ONLY` — labelled Enterprise Edition and "Not available on Aura"; only standard (not composite) databases; allowed whether online or offline. — [Neo4j Ops Manual: Alter databases](https://neo4j.com/docs/operations-manual/current/database-administration/standard-databases/alter-databases/)
- Config alternatives, not marked Enterprise-only: `server.databases.read_only` (list of DBs blocking writes; cannot include `system`), `server.databases.default_to_read_only` (default false), `server.databases.writable` (ignored unless default_to_read_only is true; read-only wins if a name is in both). `system` is always writable. Config applies per instance (so each cluster server can differ). — [Neo4j Ops Manual: configuration settings](https://neo4j.com/docs/operations-manual/current/configuration/configuration-settings/) and [standard database parameters](https://neo4j.com/docs/operations-manual/current/database-administration/standard-databases/configuration-parameters/)
- Driver access mode: `default_access_mode=neo4j.READ_ACCESS` / `execute_read()` routes to read replicas in clusters, but the manual warns there is no security guarantee a write query sent in read mode will be rejected; in a cluster, sessions default to write mode. — [Neo4j Python Driver manual v6: Transactions](https://neo4j.com/docs/python-manual/current/transactions/)
- AuraDB: a changelog says predefined roles (Administrator, Member, Viewer) enable read-only DB users on AuraDB Professional (undated); custom roles via Cypher admin commands are documented for AuraDB Business Critical and Virtual Dedicated Cloud; older community posts say RBAC unavailable on Free/Pro (likely outdated). — [Aura changelog](https://aura.feedback.neo4j.com/changelog/new-database-roles-and-seamless-access-to-aura-instances), [Aura user management (preview doc)](https://neo4j.com/docs/aura/preview/user-management). Treat Aura tier details as unverified; check the current Aura plan page.
- Procedure/extension surface: `dbms.security.procedures.allowlist` (comma list, wildcard; default `*` loads everything in plugins dir; setting it to empty loads no extensions) and `dbms.security.procedures.unrestricted` (procedures using internal APIs are disabled by default "for security reasons"; unrestrict only what you need). — [Neo4j Ops Manual: Securing extensions](https://neo4j.com/docs/operations-manual/current/security/securing-extensions/)

### Inferences
- (Inference) On Community Edition the only engine-level options are: run the query-serving app against a dedicated instance/database flagged read-only via `server.databases.read_only` (data loaded by a separate writer instance or loaded before switching, then restarted/reloaded), or a read-only copy; plus network isolation. The app would then never need a writable credential. The `ALTER DATABASE` route needs Enterprise.
- (Inference) Because every Community user is effectively admin, the admin "reload database" action and the query path must not share a Neo4j credential; separate processes/instances is the only way to separate them in Community.
- (Inference) The driver READ_ACCESS mode should be set (cheap defense in depth, correct routing) but not relied on, per the manual's own warning.
- (Inference) With Enterprise/Aura BC, a dedicated custom role granting only `TRAVERSE`/`READ` on allow-listed labels/relationships/properties (with `DENY READ` on sensitive properties) is the strongest control; IMPERSONATE could let a service account run each query as a per-end-user low-privilege Neo4j user.

### Gaps
- Exact Community-vs-Enterprise cell values of the built-in-roles table not visible in fetched text.
- No source found confirming how Neo4j treats `CALL` subqueries/procedures under `server.databases.read_only` (e.g. whether `apoc` write procedures are blocked); read-only DB blocks write queries per docs, but procedure edge cases not verified.
- IMPERSONATE page edition label and Python driver parameter not verified.

---

## 3. Query resource limits

### Takeaway
Neo4j has server-wide transaction timeout, per-transaction and global memory caps, and a concurrent-transaction cap, all in non-Enterprise-marked config (defaults are generally unlimited, so you must set them). Drivers can set a per-transaction timeout. No evidence of per-user quotas inside Neo4j; rate limiting must be in the application.

### Cited Findings
- Settings (the config reference did not mark these Enterprise-only; defaults per the fetched table): `db.transaction.timeout` (max time a transaction may run; default `0s` = no limit), `db.memory.transaction.max` (per-transaction memory; default 0 = effectively unlimited), `dbms.memory.transaction.total.max` (all transactions combined; 0 = unlimited; description says default is 70% of heap limit), `db.transaction.concurrent.maximum` (default 1000; 0 disables), `db.lock.acquisition.timeout` (default 0s = no timeout), `server.bolt.thread_pool_max_size` (default 400). — [Neo4j Ops Manual: configuration settings](https://neo4j.com/docs/operations-manual/current/configuration/configuration-settings/). Note: the table was summarized by my fetch tool in two passes; the "edition" column reflects absence of an Enterprise label in the summarized text. I did not verify per-setting edition independently.
- Per-transaction timeout from the Python driver: `@unit_of_work(timeout=5)` (seconds, minimum 0.001) used with `execute_read()`; "Transactions that run longer will be terminated by the server." If not set, server default applies. — [Neo4j Python Driver manual v6](https://neo4j.com/docs/python-manual/current/transactions/)
- Query logging: `db.logs.query.enabled` (default VERBOSE per fetched page; INFO logs on completion above `db.logs.query.threshold`), but query.log and security.log are tagged Enterprise in the logging page. — [Neo4j Ops Manual: Logging](https://neo4j.com/docs/operations-manual/current/monitoring/logging/). Security log records logins, admin commands on `system`, and RBAC authorization failures.
- Cost gate idea: use `EXPLAIN` to reject plans with unbounded variable-length paths before running. — [CYGNET preprint, June 2026 (not peer-reviewed)](https://arxiv.org/html/2606.04645)
- OWASP recommends timeouts, throttling and per-user quotas for resource-intensive operations. — [OWASP LLM10](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/)

### Inferences
- (Inference) Practical stack: server `db.transaction.timeout` set to a low value (e.g. seconds) as the backstop, `db.memory.transaction.max` set to bound heap use, per-call driver timeout stricter than server, plus an app-side forced `LIMIT`/row cap and result-size truncation before sending rows to the LLM. Values are for the project to choose; I found no authoritative recommended numbers.
- (Inference) Query-plan guard: run `EXPLAIN` first and reject unbounded `[*]` variable-length patterns, cartesian products, or high estimated rows; EXPLAIN does not execute the query.
- (Inference) Neo4j-side concurrency limits are global, not per-user, so one user can still consume the pool; per-user concurrency (semaphore) and rate limits belong in the app.

### Gaps
- Did not verify whether `db.transaction.timeout` can be overridden upward by clients (docs say driver timeouts set per-transaction; interaction with server setting not confirmed).
- No source on Neo4j-native per-user resource governance (none found).
- Neo4j-specific guidance on `dbms.cypher.forbid_exhaustive_shortestpath` / runtime settings not retrieved.

---

## 4. Design patterns that reduce risk

### Takeaway
Safest pattern per OWASP and LangChain: LLM produces constrained structured output (intent plus validated parameters) and application code owns the Cypher; where free-form Cypher is needed, layer a parser/EXPLAIN-based gate, an allow-list of schema elements, read-only DB identity, and timeouts. Prompt instructions are not a control.

### Cited Findings
- OWASP LLM01 recommends specifying expected output formats and validating them with deterministic code, filtering outputs, and running privileged functions in application code rather than via the model. — [OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)
- OWASP LLM06: prefer granular tools over open-ended ones; complete mediation: enforce authorization downstream rather than letting the LLM decide. — [OWASP LLM06](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/)
- Langroid fix history shows the failure mode of "no statement-type allow-list" (advisory language). — [GitLab advisory](https://advisories.gitlab.com/pypi/langroid/CVE-2026-55615/)
- LangChain 0.2.19 fix included "support for custom query validation" in addition to the opt-in flag. — [Keysight](https://www.keysight.com/blogs/en/tech/nwvs/2025/08/29/cve-2024-8309)
- Disabling dangerous procedures at the server: allow-list only needed extensions; empty allow-list loads none. — [Neo4j Ops Manual: Securing extensions](https://neo4j.com/docs/operations-manual/current/security/securing-extensions/)
- CYGNET's validator chain (regex, ANTLR AST, EXPLAIN, dry-run in rolled-back transaction on a mirror graph) and its limit (valid-but-wrong property swaps undetected) illustrate that structure checks cannot validate semantics. — [CYGNET](https://arxiv.org/html/2606.04645)

### Inferences
- (Inference) Option A (recommended for many users): template/intent approach. LLM picks one of N pre-written parameterized Cypher templates and fills typed parameters (values as driver parameters, never string-concatenated; label/rel-type names chosen from an enum and mapped through a dict). Eliminates arbitrary Cypher; cost: coverage limited to supported question types.
- (Inference) Option B: free-form Cypher with layered gate: (1) parse and reject any clause outside an allow-list (`MATCH`, `OPTIONAL MATCH`, `WITH`, `WHERE`, `RETURN`, `ORDER BY`, `LIMIT`, `UNWIND`); reject `CREATE/MERGE/DELETE/DETACH/SET/REMOVE/DROP/LOAD CSV/FOREIGN/CALL` (including `CALL {}` subqueries with writes, `apoc.*`, `dbms.*`, `db.*`), `USING PERIODIC COMMIT`, multiple statements; (2) check labels/rel-types/properties against the allow-list schema; (3) enforce/append `LIMIT`; (4) `EXPLAIN` and check plan cost and operators; (5) execute with READ access mode, timeout, and a read-only DB identity. Regex-only filters are bypassable (inference; CYGNET also uses a real AST parser in addition to regex), so prefer a real Cypher parser. I did not find a vetted open-source Cypher read-only validator to cite.
- (Inference) Schema given to the LLM should be the allow-listed subset only, and the allow-list re-checked in code, since prompt hiding is not enforcement.
- (Inference) Optionally inspect the driver's result summary query type (read-only vs write) after `EXPLAIN`; I did not find a source on this and did not verify it, treat as a to-verify idea.

### Gaps
- No authoritative Neo4j guide for text-to-Cypher read-only validation found.
- No benchmark of template-vs-free-form accuracy/security trade-off retrieved in this pass.

---

## 5. Application-level controls for a multi-user web UI (Streamlit or similar)

### Takeaway
Streamlit has built-in OIDC login but it provides authentication only; authorization, rate limiting, audit logging and admin-action hiding must be built. Enforce roles server-side, not just by hiding widgets.

### Cited Findings
- Streamlit built-in auth: `st.login()`, `st.user` (`.is_logged_in`), `st.logout()`, configured through `[auth]` in `.streamlit/secrets.toml` (requires `redirect_uri`, `cookie_secret`). "OIDC supports authentication, but not authorization." Identity cookie expires after 30 days (not configurable, not tied to token expiry; check expiry manually and call `st.logout()`); logging out in one session does not affect other open sessions. The page did not mention rate limiting. — [Streamlit docs: authentication](https://docs.streamlit.io/develop/concepts/connections/authentication) (introduction version not stated)
- OWASP LLM10 asks for per-user quotas/rate limits and logging with anomaly detection; OWASP LLM06 asks for execution in the user's context and human approval for high-impact actions. — [OWASP LLM10](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/), [OWASP LLM06](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/)
- Neo4j-side audit: query.log and security.log exist but are Enterprise-tagged. — [Neo4j Ops Manual: Logging](https://neo4j.com/docs/operations-manual/current/monitoring/logging/)

### Inferences
- (Inference) Admin actions (DB reload/import, config) should not be reachable from the same process/credential as the query path: separate admin CLI/service or a different authenticated role checked server-side on every call (`st.user` claims/groups), not merely hidden in the UI. Streamlit reruns the script per interaction, so a hidden button is not an access control.
- (Inference) Audit log (app-level, since Neo4j query.log is Enterprise): per request record user id (from `st.user`), timestamp, raw question, generated Cypher, validator verdict, row count, latency, and error; store append-only; redact or hash question text if it may contain personal data. Alert on repeated validator rejections (probing).
- (Inference) Rate limiting: per-user token bucket plus global concurrency semaphore, kept in a shared store if multiple Streamlit workers; cap question length and result rows.
- (Inference) Secrets (Neo4j and LLM API keys) in server-side secrets, never in session state or prompts; Streamlit's `secrets.toml` should be excluded from version control.
- (Inference) For per-user data scoping on Enterprise/Aura BC, use per-user roles via IMPERSONATE rather than app-layer filtering (Neo4j itself recommends in-DB enforcement).

### Gaps
- No source retrieved for Streamlit-specific rate limiting or audit patterns, nor for the Streamlit version that introduced `st.login`.
- Behavior of `st.user` under multi-process deployment not researched.

---

## 6. Privacy: what leaves the system with a hosted LLM API

### Takeaway
With a hosted LLM, whatever is in the prompt leaves your system: the question, the schema, any few-shot examples, and (in the answer-synthesis step) the query result rows. Sending only schema plus question for Cypher generation, and keeping result rows local, minimizes exposure. Provider retention terms vary; for OpenAI API, default no training but abuse-monitoring logs up to 30 days.

### Cited Findings
- OpenAI API: data not used to train models since March 1, 2023 unless opted in; abuse-monitoring logs retained up to 30 days by default (longer if required by law); Zero Data Retention / Modified Abuse Monitoring only for approved customers; some endpoints store data longer (e.g. Responses API with `store` true keeps data at least 30 days; vector stores until deleted). — [OpenAI: Your data](https://developers.openai.com/api/docs/guides/your-data) (as summarized from search results; I did not fetch the page directly; check live terms)
- Azure OpenAI separately states prompts are not used to improve OpenAI models and abuse-detection storage lasts up to 30 days. — [Microsoft: Data, privacy, and security for Azure OpenAI](https://learn.microsoft.com/ar-sa/legal/cognitive-services/openai/data-privacy) (search-snippet level)
- OWASP LLM02 names Sensitive Information Disclosure as a risk of the model and surrounding application. — [OWASP LLM Top 10](https://genai.owasp.org/llm-top-10/) (detailed LLM02 page not retrieved)
- Neo4j Enterprise can hide property values from queries via `DENY READ`; restricted reads simply look like the data is absent, so excluded properties never reach result rows or an LLM. — [Neo4j Ops Manual: access control tutorial](https://neo4j.com/docs/operations-manual/current/authentication-authorization/access-control/)

### Inferences
- (Inference) Mitigation ladder: (1) Cypher generation prompt contains only schema (labels, relationship types, property names/types, possibly a few non-sensitive example values) and the user question; (2) do not return result rows to the LLM, instead render rows directly in the UI, or if natural-language answers are needed, send only aggregated/truncated/redacted rows; (3) strip/redact PII in questions (regex/NER) before sending; (4) use a provider tier with zero-retention terms or a regional/enterprise agreement; (5) self-hosted open-weight model (Ollama/vLLM etc.) if rows or schema are sensitive, accepting lower text-to-Cypher accuracy; (6) log prompts locally with access control since logs themselves become a data store.
- (Inference) The graph's property names and sample values in schema introspection can themselves be sensitive (for example in people/lifestyle data); review what `get_schema` style helpers include (some include example values).

### Gaps
- No source found quantifying text-to-Cypher accuracy loss on self-hosted models in this pass.
- Provider terms (OpenAI, Anthropic, Google) change frequently; only OpenAI/Azure summaries retrieved, via search results rather than direct page reads.
- GDPR/legal considerations for sending personal data to a US-hosted API not researched.
