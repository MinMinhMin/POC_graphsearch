"""Làm sạch một thư mục dữ liệu theo contract TRƯỚC khi nạp. Không sửa dữ liệu gốc: ghi bản sạch ra thư mục khác.

  python -m src.graph.clean --data data --out out/clean/data
  python load_real_data.py --clean --reset          # làm sạch rồi nạp, một lệnh

Nhóm địa điểm và tổ chức chỉ giữ mention là đầu của một cạnh (cộng mention mang mã nhóm, để mã không đổi): mention không có
quan hệ chỉ làm node phình to. Nhóm người giữ nguyên (derive.py suy năm sinh, giới tính từ mọi bản ghi của người đó).

Luật nằm ở clean_rules.yaml. Chỉ đổi ba file của contract: edges.jsonl (bỏ cạnh), membership.*.jsonl và
locations.jsonl / organizations.jsonl (tách, gộp nhóm). Các file khác là liên kết tới bản gốc. Node không còn cạnh nào thì bước
nạp tự bỏ (build.connected_only). Người KHÔNG bao giờ bị gộp theo tên.

Theo thứ tự:
  1. bỏ cạnh chạm node loại bị loại (Other);
  2. bỏ cạnh có đầu là mảnh địa danh bị cắt ("Nam" trong "Việt Nam"), xác định bằng vị trí mention;
  3. bỏ cạnh chạm địa điểm, tổ chức tên chỉ là một danh từ chung ("tỉnh", "Bộ");
  4. bỏ cạnh của "người" có tên trong danh sách not_a_person (thực ra là công ty bị gán nhầm loại);
  5. tách khỏi nhóm địa điểm thành viên CHẮC là nơi khác (địa danh rõ ràng khác nhau, hoặc hai đơn vị hành chính khác tên),
     và thành viên tổ chức mang cụm đổi danh tính hoặc là một tổ chức khác trong danh sách ("Vinschool" trong "Vingroup");
  6. gộp địa danh rõ ràng (danh sách), địa điểm cùng tên VÀ cùng cấp trên, tổ chức trong danh sách;
  7. bỏ cạnh nối một nhóm với chính nó sau khi gộp;
  8. bỏ cách viết khác (alias) của nhóm địa điểm, tổ chức khi nó là tên của thực thể khác.

Ghi kèm cleaned_report.json (số lượng theo luật), dropped_edges.jsonl (cạnh bỏ kèm lý do), merges.jsonl (nhóm đã gộp),
dropped_aliases.jsonl (cách viết đã bỏ) và id_remap.json (mã nhóm cũ -> mới, để đổi đáp án của bộ bench).
"""
import argparse
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import yaml

RULES_PATH = Path(__file__).with_name("clean_rules.yaml")
# loại node đã gom: (file thành viên, file nhóm, khóa mã nhóm)
GROUPED = {
    "Person": ("membership", "persons", "person_id"),
    "Organization": ("membership.organization", "organizations", "organization_id"),
    "Location": ("membership.location", "locations", "location_id"),
}
LINKED = ("nodes", "id_map", "persons", "membership", "mention_map", "branch_B")
PREFIXES = ("thành phố", "thủ đô", "thị xã", "thị trấn", "tỉnh", "tp", "tx", "tt", "trấn", "huyện", "quận", "xã", "phường",
            "làng", "thôn", "nước", "số")
# tiền tố đặt tên một đơn vị hành chính: hai tên đều có mà phần sau khác nhau thì là hai nơi
UNIT_PREFIXES = {"thành phố", "thị xã", "thị trấn", "tỉnh", "tp", "tx", "tt", "huyện", "quận", "xã", "phường", "làng", "thôn"}
# chữ đứng trước một địa danh mà KHÔNG làm nó thành mảnh của tên dài hơn
ADMIN_WORDS = {"tỉnh", "thành", "phố", "huyện", "xã", "phường", "quận", "thị", "làng", "thôn", "tp", "đảo", "sông", "núi",
               "vùng", "miền", "bang", "nước", "châu", "đường", "khu", "ấp", "tổ", "xóm"}
NUMBERED_UNIT = re.compile(r"(tổ|khu|khu phố|ấp|thôn|xóm|đội|khối|số) ?\d+\w?")
TONE_PLACEMENT = [("oà", "òa"), ("oá", "óa"), ("oả", "ỏa"), ("oã", "õa"), ("oạ", "ọa"), ("oè", "òe"), ("oé", "óe"),
                  ("uỳ", "ùy"), ("uý", "úy"), ("uỷ", "ủy"), ("uỹ", "ũy"), ("uỵ", "ụy")]
WORD = re.compile(r"\w+")


def bare(name):
    """Dạng so tên: NFC, bỏ phần trong ngoặc và dấu câu, một khoảng trắng, chữ thường, thống nhất chỗ đặt dấu thanh."""
    text = unicodedata.normalize("NFC", name)
    text = re.sub(r"\([^)]*\)", " ", text)
    text = " ".join(re.sub(r"[.\-–—,'\"“”‘’/]", " ", text).split()).casefold()
    for old, new in TONE_PLACEMENT:
        text = re.sub(old + r"(?!\w)", new, text)
    return text


def split_prefix(text):
    """("tỉnh", "nghệ an") từ "tỉnh nghệ an"; (None, text) khi không có tiền tố hành chính."""
    for prefix in PREFIXES:
        if text.startswith(prefix + " "):
            return prefix, text[len(prefix) + 1:]
    return None, text


class Places:
    """Danh sách địa danh rõ ràng của clean_rules.yaml: tên nào là gì, cách viết nào cùng chỉ một nơi."""

    # cấp của cha (located_in) mà một node vẫn được coi đúng là địa danh cấp đó
    PARENTS = {"country": {"region"}, "region": {"country", "region"}, "province": {"country", "region"},
               "central": {"country", "region"}, "city": {"country", "region", "province", "central"}}
    ACCEPTED_PREFIX = {"country": {None, "nước"}, "region": {None}, "province": {None, "tỉnh"},
                       "central": {None, "thành phố", "tp", "thủ đô"}, "city": {None, "thành phố", "tp"}}

    def __init__(self, rules):
        self.kind, self.display = {}, {}
        for kind, names in rules["places"].items():
            for name in names:
                self.kind[bare(name)] = kind
                self.display[bare(name)] = name
        self.synonym = {}
        for name, others in rules["synonyms"].items():
            for other in [name, *others]:
                self.synonym[bare(other)] = bare(name)

    def lookup(self, name):
        """(khóa chuẩn, cấp) khi tên là một địa danh rõ ràng, ngược lại (None, None)."""
        full = bare(name)
        if full in self.synonym:
            key = self.synonym[full]
            return (key, self.kind[key]) if key in self.kind else (None, None)
        if full in self.kind:
            return full, self.kind[full]
        prefix, rest = split_prefix(full)
        key = self.synonym.get(rest, rest)
        kind = self.kind.get(key)
        if kind and prefix in self.ACCEPTED_PREFIX[kind]:
            return key, kind
        return None, None


def core(name, places):
    """Phần tên dùng để hỏi "thành viên này có đúng là cùng tên với nhóm không": bỏ tiền tố hành chính, đổi tên đồng nghĩa."""
    full = bare(name)
    full = places.synonym.get(full, full)
    prefix, rest = split_prefix(full)
    return places.synonym.get(rest, rest) if prefix else full


def different_place(member, group, places):
    """Thành viên tên `member` có CHẮC là một nơi khác nhóm tên `group` không. Cách viết khác của cùng một nơi ("chợ Đồng Xuân
    Hà Nội", "KĐT Vinhomes ...") phải trả False: nghi ngờ thì tin bước gom của nhóm dữ liệu."""
    ours, theirs = core(member, places), core(group, places)
    if ours == theirs:
        return False
    short, long = sorted((ours, theirs), key=len)  # "quận Ba Đình Hà Nội" = "Quận Ba Đình": chỉ thêm tên tỉnh, nước phía sau
    if long.startswith(short + " ") and places.lookup(long[len(short) + 1:])[0] is not None:
        return False
    member_key, _ = places.lookup(member)
    group_key, _ = places.lookup(group)
    if member_key is not None:  # "Việt Nam" nằm trong nhóm "Nam", "Kiên Giang" trong nhóm "An Giang"
        return member_key != group_key
    member_prefix, _ = split_prefix(bare(member))
    group_prefix, _ = split_prefix(bare(group))
    # "huyện Chương Đức" / "huyện Chương Mỹ", "xã Thạch Liên" / "huyện Thạch Hà", "huyện Kiên Lương" / "Kiên Giang"
    return member_prefix in UNIT_PREFIXES and (group_prefix in UNIT_PREFIXES or group_key is not None)


class Organizations:
    """Danh sách tổ chức rõ ràng của clean_rules.yaml: mỗi tên chỉ một pháp nhân, kèm cách viết tắt của nó."""

    def __init__(self, rules):
        self.display = {bare(n): n for n in rules["organizations"]}
        self.synonym = {bare(o): bare(n) for n, others in rules.get("organization_synonyms", {}).items() for o in others}
        self.markers = [bare(m) for m in rules.get("organization_identity_markers", ())]

    def lookup(self, name):
        """Khóa chuẩn khi tên là một tổ chức trong danh sách, ngược lại None."""
        full = bare(name)
        key = self.synonym.get(full, full)
        return key if key in self.display else None

    def changes_identity(self, member, group):
        return any(m in bare(member) and m not in bare(group) for m in self.markers)

    def different(self, member, group):
        """Hai tên chắc là hai tổ chức: lệch cụm đổi danh tính, hoặc là hai tổ chức khác nhau cùng có trong danh sách."""
        if self.changes_identity(member, group):
            return True
        ours, theirs = self.lookup(member), self.lookup(group)
        return ours is not None and theirs is not None and ours != theirs


def foreign_alias(alias, name, node_type, places, organizations, generic):
    """Cách viết `alias` mà nhóm tên `name` đang mang có là tên của thực thể KHÁC (hoặc chỉ là danh từ chung) không.
    Alias như vậy làm tra tên ra thêm node sai: hỏi "Việt Nam" lại phải chọn giữa Việt Nam và Nam Định."""
    if bare(alias) in generic:
        return True
    if node_type == "Location":
        return different_place(alias, name, places)
    if organizations.changes_identity(alias, name):
        return True
    key = organizations.lookup(alias)  # "Vingroup" gắn vào "Công ty GSM": tên đó đã có chủ
    return key is not None and key != organizations.lookup(name)


def fragment_of(mention, name, known):
    """Tên dài hơn mà mention này chỉ là một mảnh của nó ("Nam" trong "Việt Nam"), hoặc None.

    known: Counter tên địa điểm nhiều chữ (dạng bare). Chỉ kết luận khi chữ liền kề viết hoa, không phải chữ hành chính, và
    ghép lại thành địa danh có ít nhất hai nhóm trong dữ liệu.
    """
    text = unicodedata.normalize("NFC", mention.get("text") or "")
    start, end = mention.get("start"), mention.get("end")
    if start is None or end is None or bare(text[start:end]) != bare(name):
        return None
    left, right = text[:start], text[end:]
    if left.endswith(" "):
        word = left[:-1].split(" ")[-1]
        if (WORD.fullmatch(word) and word[:1].isupper() and word.casefold() not in ADMIN_WORDS
                and known[bare(f"{word} {name}")] >= 2):
            return f"{word} {name}"
    follow = re.match(r" (\w+)", right)
    if follow and follow.group(1)[:1].isupper() and known[bare(f"{name} {follow.group(1)}")] >= 2:
        return f"{name} {follow.group(1)}"
    return None


def read_jsonl(path):
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


class Data:
    """Phần dữ liệu cần để làm sạch: tên và loại của mọi node, mention của node địa điểm, bảng gom, cạnh."""

    def __init__(self, directory):
        directory = Path(directory)
        self.edges = list(read_jsonl(directory / "edges.jsonl"))
        ends = {e[side].get("node_id") for e in self.edges for side in ("source", "target")}
        self.name, self.type, self.mentions = {}, {}, {}
        for row in read_jsonl(directory / "nodes.jsonl"):
            node_id = row["node_id"]
            self.name[node_id], self.type[node_id] = row["name"], row["node_type"]
            if row["node_type"] == "Location" and node_id in ends:
                self.mentions[node_id] = (row.get("attributes") or {}).get("mentions") or []
        self.groups = {}  # node_type -> {mã nhóm: dòng nhóm}
        for node_type, (_, groups, key) in GROUPED.items():
            path = directory / f"{groups}.jsonl"
            self.groups[node_type] = {r[key]: r for r in read_jsonl(path)} if path.exists() else {}


def _end(edge, side):
    return edge[side].get("node_id")


def drop_edges(data, rules, places):
    """Luật 1-4. Trả (cạnh giữ lại, [(cạnh, lý do)])."""
    dropped_types = set(rules["drop_node_types"])
    generic = {bare(n) for n in rules["generic_names"]}
    known = Counter(bare(g["name"]) for g in data.groups["Location"].values() if len(g["name"].split()) > 1)
    fragments = {}
    for node_id, mentions in data.mentions.items():
        found = [fragment_of(m, data.name[node_id], known) for m in mentions]
        if mentions and all(found):
            fragments[node_id] = found[0]
    not_people = {bare(n) for n in rules.get("not_a_person", ())}
    person_group = {m: bare(g["name"]) for g in data.groups["Person"].values() for m in g["node_ids"]}

    kept, dropped = [], []
    for edge in data.edges:
        reason = None
        for node_id in (_end(edge, "source"), _end(edge, "target")):
            node_type, name = data.type.get(node_id), data.name.get(node_id, "")
            if node_type in dropped_types:
                reason = f"loại node {node_type}"
            elif node_id in fragments:
                reason = f'mảnh địa danh bị cắt: "{name}" trong "{fragments[node_id]}"'
            elif node_type in ("Location", "Organization") and bare(name) in generic:
                reason = f'tên chỉ là danh từ chung: "{name}"'
            elif node_type == "Person" and (bare(name) in not_people or person_group.get(node_id) in not_people):
                reason = f'không phải người: "{name}"'
            if reason:
                break
        (dropped if reason else kept).append((edge, reason) if reason else edge)
    return kept, dropped


def split_groups(data, node_type, places, organizations):
    """Luật 5. Trả [cụm]: {"members": [...], "name": tên, "old": mã nhóm gốc, "split": cụm này bị tách ra không}."""
    clusters = []
    for group_id, group in data.groups[node_type].items():
        parts = defaultdict(list)  # khóa tách (None = phần chính) -> thành viên
        for node_id in group["node_ids"]:
            name = data.name[node_id]
            key = None
            if node_type == "Location" and different_place(name, group["name"], places):
                key = core(name, places)
            elif node_type == "Organization" and organizations.different(name, group["name"]):
                key = bare(name)
            parts[key].append(node_id)
        for key, members in parts.items():
            name = group["name"] if key is None else Counter(data.name[m] for m in members).most_common(1)[0][0]
            clusters.append({"members": members, "name": name, "old": group_id, "split": key is not None})
    return clusters


def _union_find(size):
    parent = list(range(size))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        parent[find(a)] = find(b)

    return find, union


def _active(clusters, ends):
    """Chỉ số các cụm có ít nhất một mention là đầu cạnh. Cụm còn lại không vào graph nên không gộp."""
    return [i for i, c in enumerate(clusters) if not ends.isdisjoint(c["members"])]


def merge_locations(clusters, edges, data, places, ends):
    """Luật 6 cho địa điểm. Trả [(các chỉ số cụm gộp làm một, tên hiển thị hoặc None, lý do)]."""
    cluster_of = {m: i for i, c in enumerate(clusters) for m in c["members"]}
    parents = defaultdict(set)  # chỉ số cụm -> tên cha (bare) theo cạnh located_in giữa hai địa điểm
    for edge in edges:
        if edge["relation_type"] != "located_in":
            continue
        child, parent = cluster_of.get(_end(edge, "source")), cluster_of.get(_end(edge, "target"))
        if child is not None and parent is not None and child != parent:
            parents[child].add(clusters[parent]["name"])
    for i, c in enumerate(clusters):  # "Phú Vang (Huyện Phú Vang, Thừa Thiên Huế)": phần sau dấu phẩy là cấp trên
        for member in c["members"]:
            match = re.search(r"\(([^)]*,[^)]*)\)", data.name[member])
            if match:
                parents[i].add(match.group(1).split(",")[-1].strip())

    curated, rest = defaultdict(list), []
    for i in _active(clusters, ends):
        key, kind = places.lookup(clusters[i]["name"])
        if key is not None:
            own = [places.lookup(p) for p in parents[i]]
            if all(pk == key or pkind in Places.PARENTS[kind] for pk, pkind in own):
                curated[key].append(i)
                continue
        rest.append(i)
    merges = [(members, places.display[key], "địa danh rõ ràng") for key, members in curated.items() if len(members) > 1]

    # Cùng tên VÀ cùng một cấp trên đủ hẹp (tỉnh trở xuống). Cha là nước hay vùng không đủ: hai xã cùng tên đều "ở Việt Nam".
    find, union = _union_find(len(clusters))
    seen = {}
    for i in rest:
        name = bare(clusters[i]["name"])
        if NUMBERED_UNIT.fullmatch(name):
            continue
        for parent in parents[i]:
            key, kind = places.lookup(parent)
            if kind in ("country", "region") or re.search(r"\d", parent):
                continue
            first = seen.setdefault((name, key or split_prefix(bare(parent))[1]), i)
            if first != i:
                union(i, first)
    shared = defaultdict(list)
    for i in rest:
        shared[find(i)].append(i)
    merges += [(members, None, "cùng tên và cùng cấp trên") for members in shared.values() if len(members) > 1]
    return merges


def merge_organizations(clusters, organizations, ends):
    """Luật 6 cho tổ chức: chỉ tên có trong danh sách (và cách viết tắt đã khai của nó)."""
    found = defaultdict(list)
    for i in _active(clusters, ends):
        key = organizations.lookup(clusters[i]["name"])
        if key is not None:
            found[key].append(i)
    return [(members, organizations.display[key], "tổ chức rõ ràng") for key, members in found.items() if len(members) > 1]


def rebuild(data, node_type, clusters, merges, ends, keep_alias):
    """(dòng nhóm, dòng thành viên, id_remap, nhật ký gộp) của một loại sau khi tách và gộp."""
    _, _, group_key = GROUPED[node_type]
    merged_into = {}
    for number, (indexes, display, why) in enumerate(merges):
        for i in indexes:
            merged_into[i] = number
    parts = defaultdict(list)
    for i in range(len(clusters)):
        parts[("m", merged_into[i]) if i in merged_into else ("c", i)].append(i)

    groups, memberships, remap, log, taken, removed = [], [], {}, [], set(), []
    # phần chính (không bị tách) và nhóm lớn được chọn mã trước
    ordered = sorted(parts.items(), key=lambda kv: (all(clusters[i]["split"] for i in kv[1]),
                                                    -sum(len(clusters[i]["members"]) for i in kv[1])))
    for key, indexes in ordered:
        members = sorted(m for i in indexes for m in clusters[i]["members"])
        largest = sorted(indexes, key=lambda i: (clusters[i]["split"], -len(clusters[i]["members"]), clusters[i]["old"]))
        group_id = next((clusters[i]["old"] for i in largest if clusters[i]["old"] in members
                         and clusters[i]["old"] not in taken), None)
        if group_id is None:
            group_id = next(m for m in members if m not in taken)
        taken.add(group_id)
        if not ends.isdisjoint(members):
            members = [m for m in members if m in ends or m == group_id]
        if key[0] == "m" and merges[key[1]][1]:
            name = merges[key[1]][1]
        else:
            name = clusters[largest[0]]["name"]
        spellings = [clusters[i]["name"] for i in indexes]
        old_rows = [data.groups[node_type][clusters[i]["old"]] for i in indexes if not clusters[i]["split"]]
        aliases = {a for row in old_rows for a in row.get("aliases", ())} | set(spellings)
        aliases |= {data.name[m] for i in indexes if clusters[i]["split"] for m in clusters[i]["members"] if m in ends}
        foreign = {a for a in aliases - {name} if not keep_alias(a, name)}
        removed += [{"node_type": node_type, "id": group_id, "name": name, "alias": a} for a in sorted(foreign)]
        sources = sorted({m.split("~")[0] for m in members})
        row = {group_key: group_id, "name": name, "aliases": sorted(aliases - foreign - {name}), "node_ids": members,
               "source_ids": sources}
        groups.append(row)
        memberships += [{"node_id": m, group_key: group_id} for m in members]
        for i in indexes:
            if not clusters[i]["split"]:
                remap[clusters[i]["old"]] = group_id
        if key[0] == "m":
            log.append({"node_type": node_type, "name": name, "id": group_id, "reason": merges[key[1]][2],
                        "merged": len(indexes), "spellings": sorted(set(spellings)),
                        "old_ids": sorted(clusters[i]["old"] for i in indexes)})
    return groups, memberships, remap, log, removed


def _write(path, rows):
    with open(path, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def run(data_dir, out_dir, rules_path=RULES_PATH):
    """Làm sạch data_dir, ghi ra out_dir; trả báo cáo (dict). Không đụng data_dir."""
    data_dir, out_dir = Path(data_dir).resolve(), Path(out_dir).resolve()
    if data_dir == out_dir:
        raise ValueError("thư mục ra phải khác thư mục dữ liệu gốc")
    rules = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8"))
    places, organizations = Places(rules), Organizations(rules)
    generic = {bare(n) for n in rules["generic_names"]}
    data = Data(data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in LINKED:
        target, link = data_dir / f"{name}.jsonl", out_dir / f"{name}.jsonl"
        if link.is_symlink():
            link.unlink()
        elif link.exists():
            raise ValueError(f"{link} đã tồn tại và không phải liên kết: không ghi đè")
        if target.exists():
            os.symlink(target, link)

    edges, dropped = drop_edges(data, rules, places)
    ends = {_end(e, side) for e in edges for side in ("source", "target")}
    report = {"edges_in": len(data.edges), "splits": {}, "merges": {}, "groups": {}}
    cluster_of, remap, log, removed = {}, {}, [], []
    for node_type, (members_file, groups_file, _) in GROUPED.items():
        if node_type == "Person" or not (data_dir / f"{groups_file}.jsonl").exists():
            continue
        clusters = split_groups(data, node_type, places, organizations)
        merges = (merge_locations(clusters, edges, data, places, ends) if node_type == "Location"
                  else merge_organizations(clusters, organizations, ends))
        groups, memberships, moved, merged, foreign = rebuild(
            data, node_type, clusters, merges, ends,
            lambda alias, name, t=node_type: not foreign_alias(alias, name, t, places, organizations, generic))
        removed += foreign
        _write(out_dir / f"{groups_file}.jsonl", groups)
        _write(out_dir / f"{members_file}.jsonl", memberships)
        cluster_of.update({r["node_id"]: r[GROUPED[node_type][2]] for r in memberships})
        remap.update(moved)
        log += merged
        report["splits"][node_type] = sum(len(c["members"]) for c in clusters if c["split"])
        report["merges"][node_type] = {"result_groups": len(merged), "groups_absorbed": sum(m["merged"] for m in merged)}
        report["groups"][node_type] = {
            "connected_before": sum(not ends.isdisjoint(g["node_ids"]) for g in data.groups[node_type].values()),
            "connected_after": sum(not ends.isdisjoint(g["node_ids"]) for g in groups)}

    membership = data_dir / "membership.jsonl"
    if membership.exists():
        cluster_of.update({r["node_id"]: r["person_id"] for r in read_jsonl(membership)})
    final = []
    for edge in edges:
        a, b = _end(edge, "source"), _end(edge, "target")
        if cluster_of.get(a, a) == cluster_of.get(b, b):
            dropped.append((edge, "nối một thực thể với chính nó sau khi gộp"))
        else:
            final.append(edge)
    _write(out_dir / "edges.jsonl", final)
    _write(out_dir / "dropped_edges.jsonl", [{"reason": why, "edge": edge} for edge, why in dropped])
    _write(out_dir / "merges.jsonl", sorted(log, key=lambda r: (r["node_type"], -r["merged"], r["name"])))
    _write(out_dir / "dropped_aliases.jsonl", removed)
    (out_dir / "id_remap.json").write_text(json.dumps({k: v for k, v in remap.items() if k != v}, ensure_ascii=False),
                                           encoding="utf-8")
    report["edges_out"] = len(final)
    report["dropped_aliases"] = dict(Counter(r["node_type"] for r in removed))
    report["dropped"] = dict(Counter(why.split(":")[0] for _, why in dropped))
    (out_dir / "cleaned_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Làm sạch dữ liệu theo contract trước khi nạp.")
    parser.add_argument("--data", default="data")
    parser.add_argument("--out", default="out/clean/data")
    parser.add_argument("--rules", default=str(RULES_PATH))
    args = parser.parse_args(argv)
    print(json.dumps(run(args.data, args.out, args.rules), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
