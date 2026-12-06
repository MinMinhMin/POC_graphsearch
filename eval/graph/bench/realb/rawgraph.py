"""Đọc graph của realb thẳng từ các file jsonl để tính đáp án bench, độc lập với build.py, query.py, nl.py, Cypher và Neo4j.

Chỉ dùng cách đọc contract: đầu cạnh {"mention_id", "name"} -> mention_map.target_id -> node (hoặc chính mention nếu là node ngoài).
Cạnh cùng (quan hệ, hai đầu) gộp thành một, độ tin cậy là lớn nhất trong các cạnh gộp; quan hệ đối xứng không phân biệt chiều.
Ngữ nghĩa duyệt giống mô tả ở src/graph/query.py: kết quả là node cuối chuỗi, không lặp, không gồm node xuất phát, một đường không
đi hai lần qua cùng một bộ (quan hệ, hai đầu); bộ lọc giới tính áp lên node sau từng bước; ngưỡng áp lên MỌI cạnh của đường.

Hai cách đọc:
  RawGraph(thư_mục)                  định dạng realb (đầu cạnh mention_id + mention_map), thuộc tính ghi thẳng trên node;
  RawGraph.from_contract(data, ont)  dữ liệu contract (data/: đầu cạnh {"node_id"}, người gom theo persons.jsonl, node Other),
                                     thuộc tính người lấy từ derived (cùng luật derive.py, bộ realb cũ dùng đúng luật này).
Nghĩa câu hỏi: quan hệ trong ASK_BOTH_DIRECTIONS được hỏi không phân biệt chiều dù ontology khai có hướng ("họ hàng của X",
"đối thủ của X"). Bộ chấm giữ bản riêng của quyết định này để không phụ thuộc src/graph; test so nó với semantic layer.
"""
import json
from collections import defaultdict
from pathlib import Path


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


ASK_BOTH_DIRECTIONS = frozenset({"relative_of", "confronts"})


class RawGraph:
    @classmethod
    def from_contract(cls, data_dir, ontology_dir, derived=None):
        """data_dir: nodes, membership, persons, edges theo contract; derived: person_id -> thuộc tính suy ra (derive.derive_all)."""
        import yaml
        data_dir = Path(data_dir)
        self = cls.__new__(cls)
        directed = {r["name"]: bool(r.get("symmetric")) for r in yaml.safe_load(
            (Path(ontology_dir) / "relation_types.yaml").read_text(encoding="utf-8"))}
        self.symmetric = {name: sym or name in ASK_BOTH_DIRECTIONS for name, sym in directed.items()}
        person_of = {m["node_id"]: m["person_id"] for m in read_jsonl(data_dir / "membership.jsonl")}
        self.nodes = {}
        for n in read_jsonl(data_dir / "nodes.jsonl"):
            if n["node_id"] not in person_of:
                self.nodes[n["node_id"]] = {"name": n["name"], "aliases": n.get("aliases") or [], "attributes": {},
                                            "node_type": n["node_type"]}
        for p in read_jsonl(data_dir / "persons.jsonl"):
            self.nodes[p["person_id"]] = {"name": p["name"], "aliases": p.get("aliases") or [],
                                          "attributes": (derived or {}).get(p["person_id"], {}), "node_type": "Person"}
        best = {}
        for e in read_jsonl(data_dir / "edges.jsonl"):
            a, b = (person_of.get(e[s]["node_id"], e[s]["node_id"]) for s in ("source", "target"))
            relation = e["relation_type"]
            if a == b:
                continue
            if directed[relation] and a > b:  # đối xứng THẬT (theo ontology): một cạnh cho hai chiều
                a, b = b, a
            key = (relation, a, b)
            best[key] = max(best.get(key, 0.0), e["provenance"]["confidence"])
        self._index(best)
        return self

    def __init__(self, directory):
        directory = Path(directory)
        nodes = {n["node_id"]: n for n in read_jsonl(directory / "nodes.jsonl")}
        target = {m["mention_id"]: m["target_id"] for m in read_jsonl(directory / "mention_map.jsonl")}
        relations = {r["name"]: bool(r.get("symmetric")) for r in __import__("yaml").safe_load(
            (directory / "relation_types.yaml").read_text(encoding="utf-8"))}
        self.symmetric = relations
        self.nodes = {i: {"name": n["name"], "aliases": n.get("aliases") or [], "attributes": n.get("attributes") or {}}
                      for i, n in nodes.items()}
        best = {}
        for e in read_jsonl(directory / "edges.jsonl"):
            ends = []
            for side in ("source", "target"):
                end = e[side]
                node_id = end.get("node_id") or target.get(end["mention_id"], end["mention_id"])
                if node_id not in self.nodes:
                    self.nodes[node_id] = {"name": end["name"], "aliases": [], "attributes": {}}  # node ngoài (chỉ được nhắc)
                ends.append(node_id)
            a, b = ends
            relation = e["relation_type"]
            if a == b:
                continue
            if relations[relation] and a > b:
                a, b = b, a
            key = (relation, a, b)
            best[key] = max(best.get(key, 0.0), e["provenance"]["confidence"])
        self._index(best)

    def _index(self, best):
        self.edges = best
        self.out, self.inn = defaultdict(list), defaultdict(list)
        for (relation, a, b), confidence in best.items():
            self.out[relation, a].append((b, confidence))
            self.inn[relation, b].append((a, confidence))
            if self.symmetric[relation]:
                self.out[relation, b].append((a, confidence))
                self.inn[relation, a].append((b, confidence))

    def gender(self, node_id):
        return self.nodes[node_id]["attributes"].get("gender")

    def answer(self, start, chain, node_filters=(), min_confidence=0.0, hidden=None):
        """Tập node_id cuối chuỗi. chain: ["parent_of", "^parent_of", ...]; node_filters: [(bước, giới tính)]."""
        wanted = dict(node_filters)
        found = set()

        def walk(node_id, depth, used):
            if depth == len(chain):
                found.add(node_id)
                return
            step = chain[depth]
            reverse, name = step.startswith("^"), step.lstrip("^")
            symmetric = self.symmetric[name]
            for end, confidence in (self.inn if reverse and not symmetric else self.out)[name, node_id]:
                if confidence < min_confidence:
                    continue
                if depth in wanted and self.gender(end) != wanted[depth]:
                    continue
                ident = (name, *sorted((node_id, end))) if symmetric else ((name, end, node_id) if reverse else (name, node_id, end))
                if ident not in used:
                    walk(end, depth + 1, used | {ident})

        walk(start, 0, frozenset())
        found.discard(start)
        return found
