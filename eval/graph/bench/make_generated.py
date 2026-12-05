"""Sinh bộ câu hỏi tiếng Việt cho graph mockb từ đường đi thật trong graph (không ai viết tay câu hỏi hay đáp án).

  python eval/graph/bench/make_generated.py                 # gọi LLM (cần CLOUD_* trong .env), ghi questions.yaml
  python eval/graph/bench/make_generated.py --check         # dựng lại từ bộ nhớ đệm, so với file đã ghi (không gọi mạng)
  python eval/graph/bench/make_generated.py --scale 0.15    # chạy thử với số nhóm nhỏ, ghi ra thư mục tạm

Quy trình:
  1. Lấy mẫu đường đi 1 đến 3 bước (đi xuôi và ngược) bằng bước đi ngẫu nhiên trên cạnh của graph, hạt giống cố định.
     Node xuất phát phải có tên không trùng với node nào khác (kể cả khi bỏ dấu) và không quá dài, để câu hỏi không mơ hồ.
  2. Đáp án = expected_nodes (make_bench.py): duyệt thẳng danh sách cạnh, không dùng nl.py, query.py, Cypher, Neo4j.
  3. Câu hỏi được GHÉP MÁY từ cụm danh từ lồng nhau, X luôn đứng cuối cụm để lồng nhau không chồng động từ. Mỗi quan hệ có
     hai loại cách nói do LLM viết một lần: động từ cho bước đi ngược ("những người làm việc tại X": X là đối tượng) và danh từ
     quan hệ cho bước đi xuôi ("nơi làm việc của X": X là chủ thể). Chiều nằm ở NGỮ PHÁP (loại cách nói dùng cho bước ấy), không
     do LLM phán đoán. Bước sau lồng vào chỗ của X trong bước trước, bắt đầu từ tên node xuất phát, nên câu ba bước đủ ba bước
     theo cấu trúc, không thể bị thu về một bước (LLM tự viết câu cho chuỗi nhiều bước đã làm vậy khi thử).
  4. Cách nói do LLM viết được kiểm: đúng khuôn, và CÙNG NGHĨA, CÙNG CHIỀU với nhãn quan hệ (so hai câu trên tên thật hoặc tên
     giả, kèm đối chứng đảo chủ thể và đối tượng phải bị coi là khác nghĩa). Cách nói trái nghĩa, trôi nghĩa hoặc sai chiều bị
     loại. LLM không được dùng để phán đoán "cụm này chỉ tới tập nào": thử cho kết quả sai gần như mọi lúc.
  5. LLM thẩm định câu ghép có nghĩa rõ ràng và có thể là câu người dùng hỏi không; đường đi vô nghĩa bị bỏ.

Phản hồi của LLM lưu trong generated/llm_cache.json; có file này thì chạy lại ra đúng bộ cũ và không gọi mạng.
Không có người nào đã đọc từng câu: mọi câu mang review: llm-generated. Hạn chế: câu ghép cứng hơn câu người dùng thật
(ít cách nói, khung câu cố định, thiếu câu hỏi trực tiếp "ai", "ở đâu"), nên bộ này đo độ đúng của chuỗi và chiều trên câu
chưa ai tuyển theo luật, không đo độ đa dạng ngôn ngữ; độ đa dạng vẫn nằm ở hai bộ viết tay.
"""
import argparse
import hashlib
import json
import random
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import make_bench  # noqa: E402
from contract.validate import load_ontology  # noqa: E402
from src.graph import llm, query, resolve  # noqa: E402
from src.graph.nl import RELATION_LABELS  # noqa: E402

GRAPH_DIR = ROOT / "eval/graph/mockb"
OUT_DIR = HERE / "mockb" / "generated"
SEED = 20261205
TODAY = "2026-12-05"
MAX_NAME = 45          # node xuất phát có tên dài hơn là chú thích ảnh hoặc tiêu đề, không phải cách người dùng gõ
MAX_ANSWERS = 40       # dưới giới hạn 50 của engine: bộ này đo hiểu câu hỏi, cắt kết quả đã có câu riêng ở mockb
QUOTA = {1: 26, 2: 40, 3: 30}            # nhóm có đáp án theo số bước
QUOTA_EMPTY = {1: 5, 2: 7}               # nhóm đáp án rỗng theo số bước
PER_SIGNATURE = {1: 4, 2: 3, 3: 2}       # tối đa số nhóm cùng một chuỗi quan hệ, để không toàn một dạng câu
PERSON_START = 0.45
SLACK = 4.0                              # lấy ứng viên gấp bấy nhiêu lần chỉ tiêu, phòng LLM từ chối

TYPE_VN = {"Person": "người", "Company": "công ty", "Organization": "tổ chức/đội/câu lạc bộ", "School": "trường",
           "Event": "sự kiện/giải đấu", "Project": "dự án"}
N_FORMS = 8                # LLM viết bấy nhiêu cách nói cho mỗi loại (động từ, danh từ quan hệ) của mỗi quan hệ
MIN_FORMS = 3              # phải còn ít nhất bấy nhiêu cách nói mỗi loại sau khi kiểm, nếu không quan hệ bị loại khỏi bộ
EDGE_CHECKS = 3            # số cặp tên dùng để kiểm mỗi cách nói
EDGE_PASS = 2              # cách nói phải đạt ở ít nhất bấy nhiêu cặp
FRAMES = {"dau": "Cho biết {np}.", "dien_dat": "Hãy liệt kê {np}.", "khong_dau": "{np}"}
TYPE_WORDS = re.compile(r"\b(?:người|công ty|doanh nghiệp|trường|đội|tổ chức|câu lạc bộ|clb|dự án|giải|sự kiện|cuộc thi|chương trình)\b", re.I)

# Danh từ chỉ loại node kết quả của một bước đi ngược (chọn theo tập loại node ở cuối bước). Viết tay, một dòng mỗi loại.
NOUNS = {"Person": ["những người"], "Company": ["công ty", "doanh nghiệp"],
         "Organization": ["đội hoặc tổ chức", "câu lạc bộ hoặc tổ chức"], "School": ["trường", "cơ sở giáo dục"],
         "Event": ["sự kiện", "giải đấu hoặc sự kiện"], "Project": ["dự án"]}
NOUN_SETS = {frozenset({"Company", "Organization"}): ["công ty hoặc tổ chức", "đơn vị"],
             frozenset({"Company", "Organization", "School"}): ["nơi", "đơn vị"]}

FORMER = """Bạn viết lại cách nói của một quan hệ trong tiếng Việt.
Bạn nhận một sự thật "A <cách nói> B" trong đó A là CHỦ THỂ và B là ĐỐI TƯỢNG. Hãy viết hai danh sách, mỗi danh sách {n} cách nói
khác nhau thật sự về từ ngữ, đều CÙNG NGHĨA và CÙNG CHIỀU với sự thật (A vẫn là chủ thể, B vẫn là đối tượng):
- "afters": cụm động từ (kèm giới từ nếu cần) đứng giữa A và B, dùng trong "A <after> B", ví dụ "làm việc tại", "thi đấu cho".
  CHỈ gồm động từ và giới từ, KHÔNG kèm danh từ chỉ loại (không "tham dự sự kiện", "làm cho công ty": chỉ "tham dự", "làm cho").
- "nouns": danh từ gọi tên B (ĐỐI TƯỢNG, không phải A) theo VAI TRÒ của nó trong quan hệ, dùng trong "B là <noun> của A", ví dụ
  "nơi làm việc", "đội thi đấu", "công ty mẹ". Danh từ phải tự nói lên quan hệ: một danh từ chỉ loại chung chung ("công ty", "tổ chức",
  "đơn vị", "trường") là SAI vì không cho biết A làm gì với B. Câu mẫu trong yêu cầu cho biết chỗ trống nằm ở đâu.
Quy tắc: không nhắc A hay B, không dấu hỏi hay dấu ngoặc, tối đa 5 từ mỗi cụm, không dùng chữ "của" hay "mà" trong cụm.
Trả JSON: {"afters": ["...", ...], "nouns": ["...", ...]}""".replace("{n}", str(N_FORMS))

PARAPHRASE = """Bạn so sánh hai câu tiếng Việt, mỗi câu nêu quan hệ giữa hai bên. Hai câu CÙNG NGHĨA khi diễn đạt cùng một sự việc và
cùng chiều: bên nào là chủ thể, bên nào là đối tượng phải giống nhau. Trả JSON {"same": true|false}."""

JUDGE = """Bạn đánh giá câu tiếng Việt do máy ghép từ các cụm danh từ lồng nhau. Với MỖI câu, sensible = true khi câu đúng ngữ pháp
chấp nhận được, nghĩa rõ ràng, không lặp ý vô lý, không tự mâu thuẫn, và một người có thể thực sự hỏi như vậy; sensible = false khi câu
lủng củng đến mức không hiểu, vô nghĩa, hoặc hỏi một điều không ai hỏi.
Trả JSON: {"sensible": [true|false, ...]} đúng một giá trị cho mỗi câu, theo thứ tự."""

# Tên giả cho phép kiểm cách nói ở quan hệ mà graph không có đủ cặp tên rời nhau (ví dụ part_of: đích luôn là "Vinschool",
# nằm trong tên mọi trường). Chỉ dùng để thử cách nói, không vào bộ câu hỏi.
PLACEHOLDERS = {
    "Person": ["Hoàng Lan Anh", "Trần Quốc Bảo", "Lê Minh Châu"],
    "Company": ["Công ty Altair", "Công ty Borealis", "Công ty Cygnus"],
    "Organization": ["Câu lạc bộ Delta", "Câu lạc bộ Epsilon", "Đội Zephyr"],
    "School": ["Trường Orion", "Trường Pegasus", "Trường Lyra"],
    "Event": ["Giải Meridian", "Giải Solstice", "Hội thi Aurora"],
    "Project": ["Dự án Nimbus", "Dự án Quasar", "Dự án Vertex"],
}

TECHNICAL = re.compile(r"\b(?:bước|chuỗi|node|quan hệ|đồ thị|graph)\b|[\^\[\]_]|works_for|plays_for", re.I)


# ---------------------------------------------------------------------------------------------------
# Lấy mẫu đường đi

def build_adjacency(graph):
    """node -> [(tên quan hệ, ngược?, node kia, bộ ba)] trên bộ ba duy nhất (cùng ngữ nghĩa với expected_nodes)."""
    triples = {(r["relation_type"], r["source_id"], r["target_id"]) for r in graph["relationships"]}
    adjacency = {}
    for triple in sorted(triples):
        name, source, target = triple
        adjacency.setdefault(source, []).append((name, False, target, triple))
        adjacency.setdefault(target, []).append((name, True, source, triple))
    return adjacency


def eligible_starts(graph, index):
    """Node có tên gõ được và không trùng với node nào (cả khi bỏ dấu): câu hỏi về nó không mơ hồ."""
    starts = []
    for node in graph["nodes"]:
        name = node["name"]
        if len(name) > MAX_NAME or "\n" in name or name != name.strip():
            continue
        if len(resolve.candidates_all(index, name)) != 1 or len(resolve.candidates_all(index, resolve.fold(name).lower())) != 1:
            continue
        starts.append(node["node_id"])
    return sorted(starts)


def ontology_steps(ontology, types):
    """Các bước hợp lệ theo ontology từ tập loại node `types`: [(bước, tập loại node sau bước)]. Bỏ quan hệ đối xứng."""
    steps = []
    for name, rel in sorted(ontology.relations.items()):
        if rel.get("symmetric"):
            continue
        if types & set(rel["source"]["types"]):
            steps.append((name, set(rel["target"]["types"])))
        if types & set(rel["target"]["types"]):
            steps.append(("^" + name, set(rel["source"]["types"])))
    return steps


def sample_walk(rng, adjacency, starts_by_kind, hops, symmetric, allowed):
    """Một đường đi ngẫu nhiên có thật trong graph, chỉ qua bước thuộc `allowed`. Trả (start_id, chain) hoặc None."""
    pool = starts_by_kind["person"] if rng.random() < PERSON_START else starts_by_kind["other"]
    start = rng.choice(pool)
    node, chain, used = start, [], set()
    for _ in range(hops):
        options = [o for o in adjacency.get(node, [])
                   if o[3] not in used and o[0] not in symmetric and ("^" if o[1] else "") + o[0] in allowed]
        if not options:
            return None
        name, reverse, other, triple = rng.choice(options)
        chain.append(("^" if reverse else "") + name)
        used.add(triple)
        node = other
    return start, chain


def sample_empty(rng, graph, ontology, starts_by_kind, hops, allowed):
    """Chuỗi hợp lệ theo ontology từ một node xuất phát nhưng cho đáp án rỗng (bước đầu có kết quả khi hops = 2)."""
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    pool = starts_by_kind["person"] if rng.random() < PERSON_START else starts_by_kind["other"]
    start = rng.choice(pool)
    types, chain = {nodes[start]["node_type"]}, []
    for _ in range(hops):
        options = [o for o in ontology_steps(ontology, types) if o[0] in allowed]
        if not options:
            return None
        step, types = rng.choice(options)
        chain.append(step)
    if hops == 2 and not make_bench.expected_nodes(graph, start, chain[:1]):
        return None
    return start, chain


def candidates_for(rng, graph, ontology, adjacency, starts_by_kind, symmetric, allowed):
    """Ứng viên theo từng ô (loại, số bước): đã khử trùng, giới hạn số nhóm cùng chuỗi quan hệ, đáp án đã tính."""
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    plan = [("answer", h, QUOTA[h]) for h in QUOTA] + [("empty", h, QUOTA_EMPTY[h]) for h in QUOTA_EMPTY]
    found = {}
    for kind, hops, quota in plan:
        wanted, seen, per_sig, out = int(quota * SLACK) + 1, set(), {}, []
        for _ in range(60000):
            if len(out) >= wanted:
                break
            walk = (sample_walk(rng, adjacency, starts_by_kind, hops, symmetric, allowed) if kind == "answer"
                    else sample_empty(rng, graph, ontology, starts_by_kind, hops, allowed))
            if walk is None:
                continue
            start, chain = walk
            try:
                query.position_types(chain, ontology)
            except ValueError:
                continue
            answer = make_bench.expected_nodes(graph, start, chain)
            if kind == "answer" and not 1 <= len(answer) <= MAX_ANSWERS or kind == "empty" and answer:
                continue
            key, signature = (start, tuple(chain)), tuple(chain)
            if key in seen or per_sig.get(signature, 0) >= PER_SIGNATURE[hops]:
                continue
            seen.add(key)
            per_sig[signature] = per_sig.get(signature, 0) + 1
            out.append({"kind": kind, "hops": hops, "start": start, "chain": chain, "expected": answer})
        found[(kind, hops)] = out
    return found


# ---------------------------------------------------------------------------------------------------
# Mẫu cụm danh từ và ghép câu

def step_text(step, here, there):
    """Một bước bằng tiếng Việt, kèm chiều đi. Nhãn lấy từ RELATION_LABELS (bản xuôi); không có tên kỹ thuật.

    here: loại node đứng trước bước, there: loại node sau bước. Sự kiện luôn viết theo chiều xuôi của quan hệ
    ([nguồn] nhãn [đích]); bước ngược thì đi từ đích về nguồn.
    """
    reverse, name = step.startswith("^"), step.lstrip("^")
    label = RELATION_LABELS.get(name, (name.replace("_", " "),))[0]
    here_vn = "/".join(TYPE_VN[t] for t in here)
    there_vn = "/".join(TYPE_VN[t] for t in there)
    if reverse:
        return f"[{there_vn}] {label} [{here_vn}]; đi NGƯỢC, từ [{here_vn}] ra [{there_vn}]"
    return f"[{here_vn}] {label} [{there_vn}]; đi XUÔI, từ [{here_vn}] sang [{there_vn}]"


def describe(ontology, chain):
    """(các dòng mô tả từng bước, loại node theo vị trí). Để người duyệt đối chiếu, không đưa cho LLM viết câu."""
    types = query.position_types(chain, ontology)
    return [f"{i + 1}. " + step_text(step, types[i], types[i + 1]) for i, step in enumerate(chain)], types


class Cache:
    def __init__(self, path):
        self.path = path
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.calls = self.hits = 0

    def complete_json(self, client, system, user):
        key = hashlib.sha1((system + "\n--\n" + user).encode()).hexdigest()
        if key in self.data:
            self.hits += 1
            return self.data[key]
        if client is None:
            raise SystemExit("chưa có phản hồi LLM trong bộ nhớ đệm và chưa cấu hình LLM (CLOUD_*): không dựng được.")
        self.calls += 1
        self.data[key] = client.complete_json(system, user)
        return self.data[key]

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def form_shape_ok(text, kind):
    """Cách nói đúng khuôn: cụm ngắn, không dấu câu, không "của"/"mà". kind "after": không kèm danh từ chỉ loại (tránh "sự kiện sự kiện" khi lồng)."""
    if not isinstance(text, str):
        return False
    text = text.strip()
    if not 2 <= len(text) <= 30 or len(text.split()) > 5 or re.search(r"[?!.,;:(){}\[\]\"]", text) or TECHNICAL.search(text):
        return False
    if re.search(r"\b(?:của|mà)\b", text, re.I):
        return False
    return not (kind == "after" and TYPE_WORDS.search(text))


def placeholder_pair(ontology, name, i=0):
    """(tên nguồn giả, tên đích giả) cho quan hệ; khác nhau kể cả khi nguồn và đích cùng loại node."""
    rel = ontology.relations[name]
    source_pool = PLACEHOLDERS[rel["source"]["types"][0]]
    target_pool = PLACEHOLDERS[rel["target"]["types"][0]]
    return source_pool[i % len(source_pool)], target_pool[(i + 1) % len(target_pool)]  # +1: cùng loại thì vẫn khác tên


def former_prompt(ontology, name):
    rel = ontology.relations[name]
    label = RELATION_LABELS.get(name, (name.replace("_", " "),))[0]
    a, b = placeholder_pair(ontology, name)
    return (f'Sự thật: "{a} {label} {b}"\n'
            f"A ({a}) là {'/'.join(TYPE_VN[t] for t in rel['source']['types'])}, "
            f"B ({b}) là {'/'.join(TYPE_VN[t] for t in rel['target']['types'])}.\n"
            f'afters điền vào: "{a} ____ {b}". nouns điền vào: "{b} là ____ của {a}".')


def pair_examples(graph, ontology, name, rng):
    """Tối đa EDGE_CHECKS cặp (tên nguồn, tên đích) để kiểm cách nói: cạnh thật có tên rời nhau (không tên nào chứa tên kia,
    gõ được), thiếu thì bổ sung cặp tên giả theo loại node của quan hệ."""
    nodes = {n["node_id"]: n["name"] for n in graph["nodes"]}
    pairs = sorted({(r["source_id"], r["target_id"]) for r in graph["relationships"] if r["relation_type"] == name})
    rng.shuffle(pairs)
    out, seen = [], set()
    for src, dst in pairs:
        a, b = nodes[src], nodes[dst]
        if a.lower() in b.lower() or b.lower() in a.lower() or max(len(a), len(b)) > MAX_NAME or a in seen:
            continue
        seen.add(a)
        out.append((a, b))
        if len(out) == EDGE_CHECKS:
            return out
    out += [placeholder_pair(ontology, name, i) for i in range(EDGE_CHECKS - len(out))]
    return out


def paraphrase_prompt(first, second):
    return f"Câu 1: {first}\nCâu 2: {second}"


def build_forms(client, cache, graph, ontology, log=print):
    """(forms, dropped): forms là {quan hệ: {"afters": [...], "nouns": [...]}} đã qua kiểm khuôn và kiểm nghĩa, cho quan hệ không
    đối xứng có cạnh; dropped là {quan hệ: lý do} cho quan hệ không còn đủ MIN_FORMS cách nói mỗi loại (bị loại khỏi bộ, không
    hạ ngưỡng: cách nói yếu thì không dùng).

    Kiểm nghĩa trên mỗi cặp tên (A, B), với "A <nhãn> B" là câu gốc:
      after: "A <after> B" phải cùng nghĩa, còn "B <after> A" (đảo chủ thể và đối tượng) phải khác nghĩa;
      noun:  "B là <noun> của A" phải cùng nghĩa, còn "A là <noun> của B" phải khác nghĩa.
    Đối chứng chặn thói quen trả lời "có" cho mọi cặp.
    """
    used = sorted({r["relation_type"] for r in graph["relationships"]})
    forms, dropped, rng = {}, {}, random.Random(SEED + 1)
    for name in used:
        if ontology.relations[name].get("symmetric"):
            continue
        label = RELATION_LABELS.get(name, (name.replace("_", " "),))[0]
        reply = cache.complete_json(client, FORMER, former_prompt(ontology, name))
        examples = pair_examples(graph, ontology, name, rng)
        entry = {}
        for kind, key in (("after", "afters"), ("noun", "nouns")):
            candidates = []
            for text in reply.get(key) or []:
                if form_shape_ok(text, kind) and text.strip() not in candidates:
                    candidates.append(text.strip())
            kept = []
            for text in candidates:
                right = 0
                for a, b in examples:
                    base = f"{a} {label} {b}"
                    if kind == "after":
                        positive, control = f"{a} {text} {b}", f"{b} {text} {a}"
                    else:
                        positive, control = f"{b} là {text} của {a}", f"{a} là {text} của {b}"
                    same = cache.complete_json(client, PARAPHRASE, paraphrase_prompt(base, positive)).get("same")
                    swapped = cache.complete_json(client, PARAPHRASE, paraphrase_prompt(base, control)).get("same")
                    right += same is True and swapped is False
                if right >= min(EDGE_PASS, len(examples)):
                    kept.append(text)
            log(f"{name} {key}: {len(kept)}/{len(reply.get(key) or [])} đạt (khuôn + cùng nghĩa, cùng chiều trên {len(examples)} cặp)")
            if len(kept) < MIN_FORMS:
                dropped[name] = f"chỉ còn {len(kept)} {key} sau khi kiểm; cần ít nhất {MIN_FORMS}"
                log(f"loại quan hệ {name}: {dropped[name]}")
                break
            entry[key] = kept
        else:
            forms[name] = entry
    return forms, dropped


def result_nouns(types):
    """Danh từ gọi tên tập node kết quả, theo tập loại node ở cuối bước."""
    types = frozenset(types)
    if types in NOUN_SETS:
        return NOUN_SETS[types]
    if len(types) == 1:
        return NOUNS[next(iter(types))]
    return [" hoặc ".join(NOUNS[t][0] for t in sorted(types))]


def compose(chain, name, forms, ontology, offset):
    """Cụm danh từ lồng nhau, X (kết quả bước trước, hoặc tên node xuất phát) luôn đứng cuối.

    Đi ngược (X là đối tượng của quan hệ): "<danh từ loại> <after> X", ví dụ "những người làm việc tại X".
    Đi xuôi (X là chủ thể): "<danh từ quan hệ> của X", ví dụ "nơi làm việc của X".
    Bước i lấy cách nói và danh từ loại thứ (offset + i) mod số lựa chọn. Chiều do loại cách nói dùng cho bước quyết định.
    """
    types = query.position_types(chain, ontology)
    phrase = name
    for i, step in enumerate(chain):
        entry = forms[step.lstrip("^")]
        if step.startswith("^"):
            after = entry["afters"][(offset + i) % len(entry["afters"])]
            nouns = result_nouns(types[i + 1])
            phrase = f"{nouns[(offset + i) % len(nouns)]} {after} {phrase}"
        else:
            phrase = f"{entry['nouns'][(offset + i) % len(entry['nouns'])]} của {phrase}"
    return phrase


def question_texts(chain, name, forms, ontology, key):
    """[(kiểu, câu)] ba biến thể: mỗi biến thể dùng cách nói khác nhau và khung câu khác nhau. khong_dau là cụm trần, bỏ dấu."""
    base = int(hashlib.md5(key.encode()).hexdigest(), 16) % 97
    out = []
    for k, (style, frame) in enumerate(FRAMES.items()):
        text = frame.format(np=compose(chain, name, forms, ontology, base + k))
        if style == "khong_dau":
            text = re.sub(r"\s+", " ", resolve.fold(text).lower()).strip()
        out.append((style, unicodedata.normalize("NFC", text)))
    return out


def sensible_flags(client, cache, texts):
    reply = cache.complete_json(client, JUDGE, "\n".join(f"{i}. {t}" for i, t in enumerate(texts, 1)))
    flags = reply.get("sensible")
    if not isinstance(flags, list) or len(flags) != len(texts):
        return [False] * len(texts)
    return [f is True for f in flags]


def generate(client, cache, scale=1.0, log=print):
    graph = make_bench.load_graph(GRAPH_DIR)
    ontology = load_ontology(GRAPH_DIR)
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    index = resolve.NameIndex(graph)
    symmetric = {n for n, r in ontology.relations.items() if r.get("symmetric")}
    try:
        forms, dropped = build_forms(client, cache, graph, ontology, log)
    finally:
        cache.save()  # giữ phản hồi đã trả tiền kể cả khi dừng giữa chừng
    if not forms:
        raise SystemExit("không quan hệ nào còn đủ cách nói sau khi kiểm: " + "; ".join(f"{n}: {r}" for n, r in dropped.items()))
    adjacency = build_adjacency(graph)
    starts = [i for i in eligible_starts(graph, index) if i in adjacency]
    starts_by_kind = {"person": [i for i in starts if nodes[i]["node_type"] == "Person"],
                      "other": [i for i in starts if nodes[i]["node_type"] != "Person"]}
    log(f"node xuất phát đủ điều kiện: {len(starts_by_kind['person'])} người, {len(starts_by_kind['other'])} khác")
    rng = random.Random(SEED)
    allowed = {s for name in forms for s in (name, "^" + name)}
    found = candidates_for(rng, graph, ontology, adjacency, starts_by_kind, symmetric, allowed)
    reviews = make_bench.load_reviews(OUT_DIR / "reviews.json")

    groups, stats = [], {"not_sensible": 0, "relations_dropped": sorted(dropped)}
    for (kind, hops), items in sorted(found.items()):
        quota = int((QUOTA if kind == "answer" else QUOTA_EMPTY)[hops] * scale) or 1
        taken = examined = 0
        for item in items:
            if taken >= quota:
                break
            examined += 1
            node = nodes[item["start"]]
            key = f"{item['start']}|{'>'.join(item['chain'])}"
            variants = question_texts(item["chain"], node["name"], forms, ontology, key)
            # chỉ hai câu có khung câu thật được thẩm định; câu trần (khong_dau) là cùng cấu trúc, bỏ dấu
            flags = sensible_flags(client, cache, [text for style, text in variants if style != "khong_dau"])
            if not all(flags):
                stats["not_sensible"] += 1
                continue
            groups.append({**item, "variants": variants, "lines": describe(ontology, item["chain"])[0]})
            taken += 1
        log(f"{kind} {hops} bước: {taken}/{quota} (đã xét {examined}/{len(items)} ứng viên)")
    return graph, nodes, groups, stats, reviews


def split_by_hops(groups):
    """dev | test: trong mỗi (loại, số bước), xếp theo băm md5 của khóa nhóm rồi xen kẽ."""
    keys = {}
    for g in groups:
        keys.setdefault((g["kind"], g["hops"]), []).append(g)
    for members in keys.values():
        members.sort(key=lambda g: hashlib.md5(f"{g['start']}|{'>'.join(g['chain'])}".encode()).hexdigest())
        for i, g in enumerate(members):
            g["split"] = "dev" if i % 2 == 0 else "test"


def to_questions(groups, nodes, reviews):
    groups = sorted(groups, key=lambda g: (g["hops"], g["kind"], g["chain"], g["start"]))
    split_by_hops(groups)
    questions = []
    for n, g in enumerate(groups, 1):
        gid = f"G{n:03d}"
        directions = {s.startswith("^") for s in g["chain"]}
        direction = "reverse" if directions == {True} else "forward" if directions == {False} else "mixed"
        review = make_bench.review_label(reviews, gid)
        review = "llm-generated" if review == "claude-mock" else review
        for i, (style, text) in enumerate(g["variants"], 1):
            questions.append({
                "id": f"{gid}-{i}", "dataset": "mockb", "group": gid, "split": g["split"], "kind": g["kind"],
                "variant": style, "question": text, "hops": g["hops"], "direction": direction,
                "start": [g["start"]], "start_names": [nodes[g["start"]]["name"]], "chain": g["chain"],
                "expected": g["expected"], "expected_names": [nodes[e]["name"] for e in g["expected"]],
                "review": review, "note": "Sinh từ đường đi: " + " | ".join(g["lines"])})
    return questions


HEADER = """# [graph-query] Bộ câu hỏi SINH TỪ ĐƯỜNG ĐI trên graph mockb (eval/graph/bench/make_generated.py, không sửa tay).
# Không ai viết tay câu hỏi, đáp án hay luật cho bộ này: đường đi lấy mẫu ngẫu nhiên trên cạnh của graph (hạt giống {seed}),
# đáp án là tập node cuối do make_bench.expected_nodes duyệt, câu hỏi do máy ghép từ cụm danh từ lồng nhau; cách nói của quan hệ
# do LLM viết và đã kiểm cùng nghĩa, cùng chiều (ngày {today}). Câu ghép đúng nghĩa theo cấu trúc nhưng cứng hơn câu người dùng thật.
# review: llm-generated là chưa người nào đọc. Chấm bằng review.html (python eval/graph/bench/make_review.py --dataset mockb-gen).
#
# dataset: mockb (database phải đang nạp eval/graph/mockb). kind: answer | empty.
# split: dev (chỉnh luật, prompt) | test (chỉ để chấm); chia theo nhóm, xen kẽ trong từng (loại, số bước).
# variant: dau (khung "Cho biết ...") | dien_dat (khung "Hãy liệt kê ...", cách nói khác) | khong_dau (cụm trần, bỏ dấu, chữ thường).
# start, chain, expected: như bộ questions.yaml của mockb.
"""


def render(questions):
    return HEADER.format(seed=SEED, today=TODAY) + yaml.safe_dump(questions, allow_unicode=True, sort_keys=False, width=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="dựng từ bộ nhớ đệm, không gọi mạng; thoát 1 nếu lệch file đã ghi")
    parser.add_argument("--scale", type=float, default=1.0, help="nhân chỉ tiêu số nhóm (thử nhanh); ghi vào thư mục tạm")
    args = parser.parse_args()
    out_dir = OUT_DIR if args.scale == 1.0 else Path(tempfile.gettempdir()) / "mockb_generated_trial"
    cache = Cache(OUT_DIR / "llm_cache.json")  # chạy thử cũng dùng chung bộ nhớ đệm: cùng prompt, cùng phản hồi
    client = None if args.check else llm.ChatClient.from_env()
    if not args.check and client is None:
        print("chưa cấu hình LLM (CLOUD_BASE_URL, CLOUD_API_KEY, CLOUD_MODEL trong .env)", file=sys.stderr)
        return 2
    try:
        _, nodes, groups, stats, reviews = generate(client, cache, args.scale)
    finally:
        if not args.check:
            cache.save()
    text = render(to_questions(groups, nodes, reviews))
    out = out_dir / "questions.yaml"
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{out.relative_to(ROOT)} lệch graph hoặc bộ nhớ đệm: chạy lại make_generated.py", file=sys.stderr)
            return 1
        print("bộ câu hỏi sinh khớp graph mockb và bộ nhớ đệm")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    cache.save()
    questions = yaml.safe_load(text)
    split = {}
    for q in questions:
        split[q["split"]] = split.get(q["split"], 0) + 1
    shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"đã ghi {shown}: {len(questions)} câu, {len({q['group'] for q in questions})} nhóm; {split}; "
          f"LLM: {cache.calls} lần gọi, {cache.hits} từ bộ nhớ đệm; bỏ {stats}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
