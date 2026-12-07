"""Lưu graph vào database.

Hai bản cài đặt cùng giao diện:
  Neo4jStore  : database thật (Cypher). Kết nối đọc từ biến môi trường NEO4J_URI, NEO4J_USER,
                NEO4J_PASSWORD, NEO4J_DATABASE.
  MemoryStore : giữ trong bộ nhớ (tùy chọn ghi ra file JSON), dùng để test khi chưa có Docker.

Database giữ:
  - sổ cái (:_Ledger): toàn bộ đầu vào đã nạp (state của build.py). Nhờ đó nạp thêm lô luôn
    cho kết quả bằng dựng một lần từ hợp mọi lô.
  - graph: node (:Entity:<node_type>) và quan hệ (loại quan hệ lấy từ ontology), dựng từ sổ cái.
  - chỉ mục tên: (:NameKey {key})-[:NAMES]->(:Entity), khóa theo resolve.node_keys, có ràng buộc unique
    (tức có index); thêm full-text index trên n.name_folded để tìm theo từng từ.
  - (:_Meta {id: "graph"}): bộ dữ liệu và thư mục ontology của lần nạp gần nhất.

Tìm tên và truy vấn chạy trên database; chỉ export và bản đối chiếu Python mới đọc cả graph về.
"""
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from src.graph import edgefilter, profile, resolve
from src.graph.build import KINDS, canonical, empty_state, relation_id

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
BATCH = 5000


def content_hash(*parts):
    """Mã băm nội dung của một node hoặc quan hệ, để lần nạp sau biết phần nào đã có trong database và không đổi."""
    return hashlib.sha1(canonical(parts).encode("utf-8")).hexdigest()


def identifier(name):
    """Tên nhãn hoặc loại quan hệ đưa vào câu Cypher phải là định danh an toàn."""
    if not IDENTIFIER.match(name):
        raise ValueError(f"tên không dùng được làm nhãn/loại quan hệ trong Cypher: {name!r}")
    return f"`{name}`"


def rel_props(rel, symmetric=False):
    """Thuộc tính lưu trên quan hệ trong database."""
    attributes = rel["attributes"]
    props = {
        "rel_key": relation_id(rel["relation_type"], rel["source_id"], rel["target_id"],
                               attributes.get("start_date"), symmetric),
        "attributes_json": canonical(attributes),
        "provenance_json": canonical(rel["provenance"]),
        "n_evidence": len(rel["provenance"]),
        "max_confidence": max((p["confidence"] for p in rel["provenance"]), default=None),
    }
    for name, value in attributes.items():
        if name != "conflicts" and value is not None and isinstance(value, (str, int, float, bool)):
            props[f"attr_{name}"] = value
    for name in edgefilter.FILTER_ATTRIBUTES:  # khóa chuẩn hóa (bỏ dấu) để lọc theo chức vụ, vị trí không phụ thuộc dấu
        if f"attr_{name}" in props:  # có cả khi khóa rỗng ("-"): missing_filter_keys phân biệt "chưa nạp lại" với "không có chữ"
            props[edgefilter.prop(name)] = edgefilter.key(attributes[name])
    return {k: v for k, v in props.items() if v is not None}


def node_props(node):
    props = {
        "node_id": node["node_id"], "node_type": node["node_type"], "name": node["name"],
        "aliases": node["aliases"], "source_ids": node["source_ids"], "external": node["external"],
        "attributes_json": canonical(node["attributes"]),
        "name_folded": resolve.folded_name_text(node["name"], node["aliases"]),
    }
    shown = profile.view(node["attributes"])
    if profile.is_contract(node["attributes"]):  # node người theo contract: bản phẳng, không kèm members, để truy vấn không kéo vài chục KB
        props["profile_json"] = canonical(shown)
    gender = shown.get("gender")
    if gender:   # khóa phẳng để lọc "mẹ của X" ngay trong Cypher (query.node_filter_conditions)
        props["gender"] = gender
    return props


def lucene_term(word):
    """Một từ đưa vào câu truy vấn full-text: thoát mọi ký tự đặc biệt của Lucene."""
    return re.sub(r'([+\-&|!(){}\[\]^"~*?:\\/])', r"\\\1", word)


class MemoryStore:
    """Cùng giao diện với Neo4jStore nhưng không cần server."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.ledger = empty_state()
        self.graph = None
        if self.path and self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.ledger, self.graph = data["ledger"], data["graph"]

    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"ledger": self.ledger, "graph": self.graph},
                                            ensure_ascii=False), encoding="utf-8")

    def reset(self):
        self.ledger, self.graph = empty_state(), None
        self._save()

    def read_state(self):
        return {kind: dict(rows) for kind, rows in self.ledger.items()}

    def write_state(self, state):
        self.ledger = {kind: dict(rows) for kind, rows in state.items()}
        self._save()

    def sync_graph(self, graph, ontology):
        self.graph = json.loads(json.dumps(graph))
        self._save()

    def read_graph(self):
        return json.loads(json.dumps(self.graph)) if self.graph else None

    def query(self, cypher, params=None):
        raise NotImplementedError("MemoryStore không chạy Cypher")

    def name_index(self):
        return resolve.NameIndex(self.graph or {"nodes": [], "relationships": []})

    def filter_values(self):
        return edgefilter.values_of(self.graph or {"relationships": []})

    def has_gender(self):
        return any(profile.view(n.get("attributes")).get("gender") for n in (self.graph or {"nodes": []})["nodes"])

    def schema_counts(self, ontology):
        """(số cạnh theo quan hệ, số node theo loại) của graph đang nạp; xem semantic.grounded."""
        graph = self.graph or {"nodes": [], "relationships": []}
        relations = {name: 0 for name in ontology.relations}
        for rel in graph["relationships"]:
            relations[rel["relation_type"]] = relations.get(rel["relation_type"], 0) + 1
        types = {name: 0 for name in ontology.node_types}
        for n in graph["nodes"]:
            types[n["node_type"]] = types.get(n["node_type"], 0) + 1
        return relations, types

    def set_meta(self, meta):
        self.meta = dict(meta)

    def get_meta(self):
        return getattr(self, "meta", {})

    def missing_filter_keys(self):
        return 0

    def close(self):
        pass


class Neo4jStore:
    def __init__(self, uri=None, user=None, password=None, database=None):
        try:
            from neo4j import GraphDatabase
        except ImportError as error:
            raise SystemExit("Thiếu thư viện neo4j: pip install -r src/graph/requirements.txt") from error
        self.database = database or os.environ.get("NEO4J_DATABASE", "neo4j")
        self.uri = uri or os.environ.get("NEO4J_URI", "bolt://localhost:7687")
        # Cảnh báo kiểu "property key chưa có" khi database còn rỗng chỉ gây nhiễu.
        self.driver = GraphDatabase.driver(
            self.uri,
            auth=(user or os.environ.get("NEO4J_USER", "neo4j"),
                  password or os.environ.get("NEO4J_PASSWORD", "pocgraph123")),
            notifications_min_severity="OFF")
        self.driver.verify_connectivity()
        self._schema()

    # Thời gian Neo4j server tự báo cho câu gần nhất (ms): chờ có kết quả đầu tiên + đọc hết kết quả.
    # Không gồm mạng và phần driver; đo latency dùng để tách thời gian database khỏi thời gian của app.
    last_server_ms = None

    @staticmethod
    def _server_ms(summary):
        parts = [summary.result_available_after, summary.result_consumed_after]
        return float(sum(p for p in parts if p is not None)) if any(p is not None for p in parts) else None

    def _run(self, query, **params):
        records, summary, _ = self.driver.execute_query(query, params, database_=self.database)
        self.last_server_ms = self._server_ms(summary)
        return [record.data() for record in records]

    def _schema(self):
        self._run("CREATE CONSTRAINT entity_node_id IF NOT EXISTS "
                  "FOR (n:Entity) REQUIRE n.node_id IS UNIQUE")
        self._run("CREATE CONSTRAINT ledger_lid IF NOT EXISTS "
                  "FOR (l:_Ledger) REQUIRE l.lid IS UNIQUE")
        self._run("CREATE CONSTRAINT name_key IF NOT EXISTS "
                  "FOR (k:NameKey) REQUIRE k.key IS UNIQUE")
        self._run("CREATE FULLTEXT INDEX entity_name_folded IF NOT EXISTS "
                  "FOR (n:Entity) ON EACH [n.name_folded]")

    _seen = None  # sổ cái vừa đọc (read_state), để write_state không đọc lại cả sổ cái chỉ để so

    def reset(self):
        self._forget_filters()
        self._seen = None
        # IN TRANSACTIONS chỉ chạy được ở giao dịch tự động, không qua execute_query.
        with self.driver.session(database=self.database) as session:
            session.run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS").consume()

    def read_state(self):
        state, seen = empty_state(), {}
        for row in self._run("MATCH (l:_Ledger) RETURN l.kind AS kind, l.key AS key, l.data AS data"):
            state[row["kind"]][row["key"]] = json.loads(row["data"])
            seen[(row["kind"], row["key"])] = row["data"]
        self._seen = seen
        return state

    def write_state(self, state):
        current, self._seen = self._seen, None
        if current is None:
            current = {(r["kind"], r["key"]): r["data"] for r in self._run(
                "MATCH (l:_Ledger) RETURN l.kind AS kind, l.key AS key, l.data AS data")}
        wanted = {(kind, key): canonical(value) for kind in KINDS for key, value in state[kind].items()}
        upserts = [{"lid": f"{k[0]}:{k[1]}", "kind": k[0], "key": k[1], "data": v}
                   for k, v in wanted.items() if current.get(k) != v]
        deletes = [f"{k[0]}:{k[1]}" for k in current if k not in wanted]
        for i in range(0, len(upserts), BATCH):
            self._run("UNWIND $rows AS row MERGE (l:_Ledger {lid: row.lid}) "
                      "SET l.kind = row.kind, l.key = row.key, l.data = row.data", rows=upserts[i:i + BATCH])
        for i in range(0, len(deletes), BATCH):
            self._run("MATCH (l:_Ledger) WHERE l.lid IN $lids DELETE l", lids=deletes[i:i + BATCH])

    def sync_graph(self, graph, ontology):
        """Đưa database về đúng graph: thêm, cập nhật và xóa phần không còn.

        Chỉ ghi node và quan hệ MỚI hoặc ĐỔI so với database: mỗi cái mang thuộc tính sync_hash (mã băm nội dung), so với mã
        trong database. Nạp tiếp dữ liệu mới nên chỉ tốn công cho phần mới; database nạp bằng bản cũ (chưa có sync_hash) được
        ghi lại một lần. Mã băm tính trên thuộc tính SẼ GHI nên code đổi cách tính thuộc tính thì phần đó tự được ghi lại; sửa tay
        thuộc tính trong database mà giữ nguyên sync_hash thì không được phát hiện (muốn sửa: load --reset).
        Số liệu của lần ghi để ở self.last_sync.
        """
        self._forget_filters()
        all_types = sorted(ontology.node_types)
        for node in graph["nodes"]:
            identifier(node["node_type"])

        wanted = {}
        for node in graph["nodes"]:
            props = node_props(node)
            keys = [{"key": k, "matched": m} for k, m in resolve.node_keys(node["name"], node["aliases"])]
            props["sync_hash"] = content_hash(props, node["node_type"], node["external"], keys)  # khóa tên cũng đổi được theo code
            wanted[node["node_id"]] = {"node": node, "keys": keys,
                                       "row": {"node_id": node["node_id"], "external": node["external"], "props": props}}
        have = {r["id"]: r["h"] for r in self._run("MATCH (n:Entity) RETURN n.node_id AS id, n.sync_hash AS h")}
        gone = [i for i in have if i not in wanted]
        for i in range(0, len(gone), BATCH):
            self._run("MATCH (n:Entity) WHERE n.node_id IN $ids DETACH DELETE n", ids=gone[i:i + BATCH])
        changed = [w for node_id, w in wanted.items() if have.get(node_id) != w["row"]["props"]["sync_hash"]]

        by_type = {}
        for w in changed:
            by_type.setdefault(w["node"]["node_type"], []).append(w)
        for node_type, items in by_type.items():
            others = "".join(f":{identifier(t)}" for t in all_types if t != node_type)
            rows = [w["row"] for w in items]
            for i in range(0, len(rows), BATCH):
                self._run(
                    f"UNWIND $rows AS row MERGE (n:Entity {{node_id: row.node_id}}) "
                    f"SET n = row.props SET n:{identifier(node_type)} "
                    + (f"REMOVE n{others} " if others else "")
                    + "FOREACH (_ IN CASE WHEN row.external THEN [1] ELSE [] END | SET n:External) "
                      "FOREACH (_ IN CASE WHEN row.external THEN [] ELSE [1] END | REMOVE n:External)",
                    rows=rows[i:i + BATCH])

        name_rows = [{"node_id": w["node"]["node_id"], "keys": w["keys"]} for w in changed]
        for i in range(0, len(name_rows), BATCH):
            self._run(
                "UNWIND $rows AS row MATCH (n:Entity {node_id: row.node_id}) "
                "OPTIONAL MATCH (n)<-[old:NAMES]-(:NameKey) DELETE old "
                "WITH DISTINCT n, row UNWIND row.keys AS k "
                "MERGE (key:NameKey {key: k.key}) MERGE (key)-[r:NAMES]->(n) SET r.matched = k.matched",
                rows=name_rows[i:i + BATCH])
        if changed or gone:
            self._run("MATCH (k:NameKey) WHERE NOT (k)-[:NAMES]->() DELETE k")

        rels = {}
        for rel in graph["relationships"]:
            symmetric = bool(ontology.relations[rel["relation_type"]].get("symmetric"))
            props = rel_props(rel, symmetric)
            props["sync_hash"] = content_hash(props)
            rels[props["rel_key"]] = {"type": rel["relation_type"],
                                      "row": {"source_id": rel["source_id"], "target_id": rel["target_id"], "props": props}}
        have_rels = {r["k"]: r["h"] for r in self._run(
            "MATCH (:Entity)-[r]->(:Entity) RETURN r.rel_key AS k, r.sync_hash AS h")}
        gone_rels = [k for k in have_rels if k not in rels]
        for i in range(0, len(gone_rels), BATCH):
            self._run("MATCH (:Entity)-[r]->(:Entity) WHERE r.rel_key IN $keys DELETE r", keys=gone_rels[i:i + BATCH])
        by_relation = {}
        for key, item in rels.items():
            if have_rels.get(key) != item["row"]["props"]["sync_hash"]:
                by_relation.setdefault(item["type"], []).append(item["row"])
        for relation_type, rows in by_relation.items():
            label = identifier(relation_type)
            for i in range(0, len(rows), BATCH):
                self._run(
                    "UNWIND $rows AS row "
                    "MATCH (a:Entity {node_id: row.source_id}) MATCH (b:Entity {node_id: row.target_id}) "
                    f"MERGE (a)-[r:{label} {{rel_key: row.props.rel_key}}]->(b) SET r = row.props",
                    rows=rows[i:i + BATCH])
        self.last_sync = {"nodes": len(wanted), "nodes_written": len(changed), "nodes_removed": len(gone),
                          "relationships": len(rels), "relationships_written": sum(len(r) for r in by_relation.values()),
                          "relationships_removed": len(gone_rels)}

    def read_graph(self):
        nodes = [{"node_id": r["node_id"], "node_type": r["node_type"], "name": r["name"],
                  "aliases": list(r["aliases"]), "attributes": json.loads(r["attributes_json"]),
                  "source_ids": list(r["source_ids"]), "external": r["external"]}
                 for r in self._run("MATCH (n:Entity) RETURN n.node_id AS node_id, n.node_type AS node_type, "
                                    "n.name AS name, n.aliases AS aliases, n.attributes_json AS attributes_json, "
                                    "n.source_ids AS source_ids, n.external AS external")]
        rels = [{"relation_type": r["relation_type"], "source_id": r["source_id"], "target_id": r["target_id"],
                 "attributes": json.loads(r["attributes_json"]), "provenance": json.loads(r["provenance_json"])}
                for r in self._run("MATCH (a:Entity)-[r]->(b:Entity) RETURN type(r) AS relation_type, "
                                   "a.node_id AS source_id, b.node_id AS target_id, "
                                   "r.attributes_json AS attributes_json, r.provenance_json AS provenance_json")]
        return {"nodes": nodes, "relationships": rels}

    def query(self, cypher, params=None):
        self._forget_filters()  # câu này có thể ghi: bảng giá trị lọc và kết quả kiểm khóa dựng lại ở lần hỏi sau
        return self._run(cypher, **(params or {}))

    def read(self, cypher, params=None):
        """Chạy câu Cypher trong giao dịch chỉ đọc; trả bản ghi gốc của driver (giữ được Path, Node).

        Câu có ghi (CREATE, MERGE, DELETE, SET...) bị Neo4j từ chối thay vì chạy.
        """
        from neo4j import READ_ACCESS
        def work(tx):
            result = tx.run(cypher, params or {})
            records = list(result)
            return records, self._server_ms(result.consume())

        with self.driver.session(database=self.database, default_access_mode=READ_ACCESS) as session:
            records, self.last_server_ms = session.execute_read(work)
        return records

    # Tìm tên ---------------------------------------------------------------------------------------

    def name_index(self):
        return resolve.StoreIndex(self)

    # Bảng giá trị lọc được dựng lại mỗi câu hỏi nếu không nhớ: quét mọi cạnh, mà graph đổi rất ít. Nhớ tối đa FILTER_TTL
    # giây (một tiến trình khác, ví dụ lệnh load, có thể đổi database mà tiến trình này không biết) và bỏ khi chính nó ghi.
    FILTER_TTL = 30.0
    _filter_cache = None
    _keys_ok_until = 0.0

    def _forget_filters(self):
        self._filter_cache, self._keys_ok_until, self._gender_cache, self._schema_cache = None, 0.0, None, None

    _schema_cache = None

    def schema_counts(self, ontology):
        """(số cạnh theo quan hệ, số node theo loại) của graph đang nạp, đọc từ bộ đếm của Neo4j (không quét cạnh);
        nhớ FILTER_TTL giây. Xem semantic.grounded."""
        key = (frozenset(ontology.relations), ontology.node_types)
        cached = self._schema_cache
        if cached and cached[1] == key and time.monotonic() - cached[0] < self.FILTER_TTL:
            return cached[2]
        relations = {name: self._run(f"MATCH ()-[r:{identifier(name)}]->() RETURN count(r) AS n")[0]["n"]
                     for name in ontology.relations}
        types = {name: self._run(f"MATCH (n:{identifier(name)}) RETURN count(n) AS n")[0]["n"] for name in ontology.node_types}
        self._schema_cache = (time.monotonic(), key, (relations, types))
        return relations, types

    _gender_cache = None

    def has_gender(self):
        """Database có node nào mang thuộc tính gender không (nhớ FILTER_TTL giây, như bảng giá trị lọc)."""
        cached = self._gender_cache
        if cached and time.monotonic() - cached[0] < self.FILTER_TTL:
            return cached[1]
        found = bool(self._run("MATCH (n) WHERE n.gender IS NOT NULL RETURN true AS found LIMIT 1"))
        self._gender_cache = (time.monotonic(), found)
        return found

    def filter_values(self):
        """[{"relation", "attribute", "key", "value", "count"}]: giá trị lọc có trên cạnh (mỗi khóa kèm một cách viết gốc)."""
        cached = self._filter_cache
        if cached and time.monotonic() - cached[0] < self.FILTER_TTL:
            return [dict(v) for v in cached[1]]
        out = self._read_filter_values()
        self._filter_cache = (time.monotonic(), out)
        return [dict(v) for v in out]

    def _read_filter_values(self):
        out = []
        for attribute in edgefilter.FILTER_ATTRIBUTES:
            prop = edgefilter.prop(attribute)
            rows = self._run(
                f"MATCH ()-[r]->() WHERE r.{prop} IS NOT NULL "
                f"RETURN type(r) AS relation, r.{prop} AS key, count(*) AS count, "
                f"head(collect(r.attr_{attribute})) AS value")
            out += [{"relation": r["relation"], "attribute": attribute, "key": r["key"], "value": r["value"],
                     "count": r["count"]} for r in rows]
        return sorted(out, key=lambda r: (r["relation"], r["attribute"], r["key"]))

    def missing_filter_keys(self):
        """Số cạnh có thuộc tính lọc mà chưa có khóa chuẩn hóa: database nạp bằng bản cũ, cần nạp lại.

        Kết quả 0 được nhớ FILTER_TTL giây (mỗi câu hỏi có lọc đều kiểm, mà quét mọi cạnh); kết quả khác 0 không nhớ để
        nạp lại xong là dùng được ngay.
        """
        if time.monotonic() < self._keys_ok_until:
            return 0
        total = 0
        for attribute in edgefilter.FILTER_ATTRIBUTES:
            rows = self._run(f"MATCH ()-[r]->() WHERE r.attr_{attribute} IS NOT NULL AND r.{edgefilter.prop(attribute)} IS NULL "
                             "RETURN count(r) AS n")
            total += rows[0]["n"]
        if total == 0:
            self._keys_ok_until = time.monotonic() + self.FILTER_TTL
        return total

    _CANDIDATE = ("n.node_id AS node_id, n.name AS name, n.node_type AS node_type, "
                  "COUNT { (n)--(:Entity) } AS n_relations, coalesce(n.profile_json, n.attributes_json) AS attributes_json, "
                  "[(n)-[r]-(o:Entity) | {relation: type(r), "
                  " direction: CASE WHEN startNode(r) = n THEN 'out' ELSE 'in' END, name: o.name}]"
                  "[..%d] AS neighbours" % resolve.NEIGHBOURS)

    def lookup_names(self, keys, types):
        """Ứng viên cho từng khóa tên (có tiền tố mức), qua index trên :NameKey(key)."""
        rows = self._run(
            "UNWIND $keys AS k MATCH (:NameKey {key: k})-[m:NAMES]->(n:Entity) "
            "WHERE size($types) = 0 OR n.node_type IN $types "
            f"RETURN k AS key, split(k, ':')[0] AS match, m.matched AS matched, {self._CANDIDATE}",
            keys=keys, types=types)
        return rows

    def search_names(self, words, types, limit):
        """Tìm theo từng từ (đã bỏ dấu) trên full-text index: mọi từ phải có mặt."""
        text = " AND ".join(lucene_term(w) for w in words)
        return self._run(
            "CALL db.index.fulltext.queryNodes('entity_name_folded', $text) YIELD node AS n, score "
            "WHERE size($types) = 0 OR n.node_type IN $types "
            f"RETURN 'partial' AS match, n.name AS matched, {self._CANDIDATE} "
            "ORDER BY score DESC LIMIT $limit",
            text=text, types=types, limit=limit)

    # Thông tin chung -------------------------------------------------------------------------------

    def stats(self):
        nodes = self._run("MATCH (n:Entity) RETURN n.node_type AS type, n.external AS external, count(*) AS count "
                          "ORDER BY type")
        rels = self._run("MATCH (:Entity)-[r]->(:Entity) RETURN type(r) AS type, count(*) AS count ORDER BY type")
        return {"nodes": nodes, "relationships": rels}

    def set_meta(self, meta):
        self._run("MERGE (m:_Meta {id: 'graph'}) SET m += $meta",
                  meta={**meta, "loaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})

    def get_meta(self):
        rows = self._run("MATCH (m:_Meta {id: 'graph'}) RETURN properties(m) AS meta")
        return rows[0]["meta"] if rows else {}

    def close(self):
        self.driver.close()


def open_store(backend, state_path=None):
    if backend == "memory":
        return MemoryStore(state_path)
    if backend == "neo4j":
        return Neo4jStore()
    raise SystemExit(f"backend không hỗ trợ: {backend}")
