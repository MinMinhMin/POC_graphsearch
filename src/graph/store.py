"""Lưu graph vào database.

Hai bản cài đặt cùng giao diện:
  Neo4jStore  : database thật (Cypher). Kết nối đọc từ biến môi trường NEO4J_URI, NEO4J_USER,
                NEO4J_PASSWORD, NEO4J_DATABASE.
  MemoryStore : giữ trong bộ nhớ (tùy chọn ghi ra file JSON), dùng để test khi chưa có Docker.

Database giữ hai thứ:
  - sổ cái (:_Ledger): toàn bộ đầu vào đã nạp (state của build.py). Nhờ đó nạp thêm lô luôn
    cho kết quả bằng dựng một lần từ hợp mọi lô.
  - graph: node (:Entity:<node_type>) và quan hệ (loại quan hệ lấy từ ontology), dựng từ sổ cái.
"""
import json
import os
import re
from pathlib import Path

from src.graph.build import KINDS, canonical, empty_state, relation_id

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
BATCH = 5000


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
    return {k: v for k, v in props.items() if v is not None}


def node_props(node):
    props = {
        "node_id": node["node_id"], "node_type": node["node_type"], "name": node["name"],
        "aliases": node["aliases"], "source_ids": node["source_ids"], "external": node["external"],
        "attributes_json": canonical(node["attributes"]),
    }
    return props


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

    def close(self):
        pass


class Neo4jStore:
    def __init__(self, uri=None, user=None, password=None, database=None):
        try:
            from neo4j import GraphDatabase
        except ImportError as error:
            raise SystemExit("Thiếu thư viện neo4j: pip install -r src/graph/requirements.txt") from error
        self.database = database or os.environ.get("NEO4J_DATABASE", "neo4j")
        self.driver = GraphDatabase.driver(
            uri or os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
            auth=(user or os.environ.get("NEO4J_USER", "neo4j"),
                  password or os.environ.get("NEO4J_PASSWORD", "pocgraph123")))
        self.driver.verify_connectivity()
        self._schema()

    def _run(self, query, **params):
        records, _, _ = self.driver.execute_query(query, params, database_=self.database)
        return [record.data() for record in records]

    def _schema(self):
        self._run("CREATE CONSTRAINT entity_node_id IF NOT EXISTS "
                  "FOR (n:Entity) REQUIRE n.node_id IS UNIQUE")
        self._run("CREATE CONSTRAINT ledger_lid IF NOT EXISTS "
                  "FOR (l:_Ledger) REQUIRE l.lid IS UNIQUE")

    def reset(self):
        # IN TRANSACTIONS chỉ chạy được ở giao dịch tự động, không qua execute_query.
        with self.driver.session(database=self.database) as session:
            session.run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS").consume()

    def read_state(self):
        state = empty_state()
        for row in self._run("MATCH (l:_Ledger) RETURN l.kind AS kind, l.key AS key, l.data AS data"):
            state[row["kind"]][row["key"]] = json.loads(row["data"])
        return state

    def write_state(self, state):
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
        """Đưa database về đúng graph: thêm, cập nhật và xóa phần không còn."""
        all_types = sorted(ontology.node_types)
        by_type = {}
        for node in graph["nodes"]:
            by_type.setdefault(node["node_type"], []).append(node)
        for node_type in by_type:
            identifier(node_type)
        node_ids = [n["node_id"] for n in graph["nodes"]]

        self._run("MATCH (n:Entity) WHERE NOT n.node_id IN $ids DETACH DELETE n", ids=node_ids)
        for node_type, nodes in by_type.items():
            others = "".join(f":{identifier(t)}" for t in all_types if t != node_type)
            rows = [{"node_id": n["node_id"], "external": n["external"], "props": node_props(n)} for n in nodes]
            for i in range(0, len(rows), BATCH):
                self._run(
                    f"UNWIND $rows AS row MERGE (n:Entity {{node_id: row.node_id}}) "
                    f"SET n = row.props SET n:{identifier(node_type)} "
                    + (f"REMOVE n{others} " if others else "")
                    + "FOREACH (_ IN CASE WHEN row.external THEN [1] ELSE [] END | SET n:External) "
                      "FOREACH (_ IN CASE WHEN row.external THEN [] ELSE [1] END | REMOVE n:External)",
                    rows=rows[i:i + BATCH])

        keys, by_relation = [], {}
        for rel in graph["relationships"]:
            symmetric = bool(ontology.relations[rel["relation_type"]].get("symmetric"))
            props = rel_props(rel, symmetric)
            keys.append(props["rel_key"])
            by_relation.setdefault(rel["relation_type"], []).append(
                {"source_id": rel["source_id"], "target_id": rel["target_id"], "props": props})
        self._run("MATCH (:Entity)-[r]->(:Entity) WHERE NOT r.rel_key IN $keys DELETE r", keys=keys)
        for relation_type, rows in by_relation.items():
            label = identifier(relation_type)
            for i in range(0, len(rows), BATCH):
                self._run(
                    "UNWIND $rows AS row "
                    "MATCH (a:Entity {node_id: row.source_id}) MATCH (b:Entity {node_id: row.target_id}) "
                    f"MERGE (a)-[r:{label} {{rel_key: row.props.rel_key}}]->(b) SET r = row.props",
                    rows=rows[i:i + BATCH])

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
        return self._run(cypher, **(params or {}))

    def close(self):
        self.driver.close()


def open_store(backend, state_path=None):
    if backend == "memory":
        return MemoryStore(state_path)
    if backend == "neo4j":
        return Neo4jStore()
    raise SystemExit(f"backend không hỗ trợ: {backend}")
