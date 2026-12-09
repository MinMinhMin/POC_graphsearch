"""Tinh chỉnh bộ mã hóa node người (thiết kế gom node người, mục 11 và 12).

nodes là danh sách (item, người, là vai) như wiki.read_nodes trả về. Ngoài lô Wikipedia còn dạy được bằng cặp có nhãn
trên data thật (pairs). torch chỉ được import khi thật sự dạy.
"""
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from pathlib import Path

from contract import ids
from src.entity import files, kinds, names
from src.entity.grouping import encoder, evaluate, grade, inputs, metrics, realpairs, rowtitle

RATES = {"drop": 0.4, "shorten": 0.1, "honorific": 0.1, "tone": 0.2, "punctuate": 0.05,   # xác suất mỗi biến thể
         "title": 0.5}                                          # "title" tính theo đoạn, các biến thể kia theo node
PERSON_ONLY = ("shorten", "honorific")           # biến thể chỉ có nghĩa với tên người (tên gọi, chức danh)
BATCH, EPOCHS, ACCUMULATE = 64, 2, 1
LEARNING_RATE, TEMPERATURE, WARMUP, DECAY = 2e-5, 0.05, 0.1, 0.01
SAME_NAME = 2           # số node lấy từ một người khác trùng tên (hai node thì lô có thêm một cặp cùng người)
ROLES = 4               # số lần nhắc vai của các người khác nhau thêm vào mỗi lô
ALIASES = 3             # số cặp hai tên của một người trên cùng một dòng thêm vào mỗi lô
PAIR_CENTER, PAIR_TEMPERATURE = 0.7, 0.1          # cặp có nhãn: độ giống trên mức này coi như đoán "cùng một thứ"


def rates_for(kind):
    """Xác suất các biến thể cho một loại: người giữ đủ; loại khác tắt hai biến thể chỉ dành cho tên người."""
    return dict(RATES) if kind == kinds.PERSON else {**RATES, **dict.fromkeys(PERSON_ONLY, 0.0)}


# ---- biến thể (mục 11) ----

def _renamed(item, change):
    """Item với change áp lên tên và lên chữ tại mọi vị trí đánh dấu."""
    sentences = []
    for sentence, spans in item.sentences:
        pieces, moved, last, length = [], [], 0, 0
        for start, end in spans:
            before, written = sentence[last:start], change(sentence[start:end])
            pieces += [before, written]
            moved.append((length + len(before), length + len(before) + len(written)))
            length += len(before) + len(written)
            last = end
        pieces.append(sentence[last:])
        sentences.append(("".join(pieces), tuple(moved)))
    return replace(item, name=change(item.name), sentences=tuple(sentences))


def _given_name(name):
    words = name.split()
    return words[-1] if len(words) > 1 and words[-1].istitle() else name


def shorten(item):
    """Tên chỉ còn tên gọi (từ cuối)."""
    return _renamed(item, _given_name)


def honorific(item, rng):
    """Bỏ chức danh đầu tên; không có thì thêm một chức danh."""
    if names.honorifics(item.name):
        return _renamed(item, names.strip_honorific)
    title = rng.choice(names.TITLES)
    return _renamed(item, lambda value: f"{title} {value}")


def _tone_swaps():
    """"òa" <-> "oà", "òe" <-> "oè", "ùy" <-> "uỳ" với mọi dấu thanh."""
    found = {}
    for first, second in (("o", "a"), ("o", "e"), ("u", "y")):
        for tone in "\u0300\u0301\u0309\u0303\u0323":      # huyền, sắc, hỏi, ngã, nặng
            for head in (first, first.upper()):
                old = unicodedata.normalize("NFC", head + tone + second)
                new = unicodedata.normalize("NFC", head + second + tone)
                found[old], found[new] = new, old
    return found


_SWAPS = _tone_swaps()
_TONE = re.compile("(?<![qQ])(" + "|".join(_SWAPS) + r")(?!\w)")     # chỉ ở cuối âm tiết; "qu" là phụ âm đầu


def move_tone(item):
    """Đổi chỗ đặt dấu thanh ("hòa" <-> "hoà")."""
    return _renamed(item, lambda value: _TONE.sub(lambda found: _SWAPS[found.group()], value))


def _punctuation(name):
    if "." in name:
        return " ".join(name.replace(".", " ").split())
    if re.search("[-–]", name):
        return " ".join(re.sub("[-–]", " ", name).split())
    head, _, last = name.rpartition(" ")
    return f"{head}-{last}" if head else name


def punctuate(item):
    """Bỏ dấu chấm; không có thì bỏ gạch nối; không có cả hai thì nối hai từ cuối bằng gạch."""
    return _renamed(item, _punctuation)


def augment(item, role, rng, rates=RATES):
    """Một biến thể để dạy. Vai giữ nguyên câu vì chính câu cho biết đó là vai."""
    if not role and item.sentences and rng.random() < rates["drop"]:
        if not inputs.status(item.name, item.title, item.others, (), ()):    # không tạo node chỉ có cái tên (8.5)
            item = replace(item, sentences=())
    for key, change in (("shorten", shorten), ("honorific", lambda found: honorific(found, rng)),
                        ("tone", move_tone), ("punctuate", punctuate)):
        if rng.random() < rates[key]:
            item = change(item)
    return item


def varied(members, rng, rates=RATES):
    """Một lô đã đổi biến thể; members là [(item, là vai)]. Đoạn có từ hai node trong lô được đổi cả đoạn thành dòng
    chỉ có tiêu đề với xác suất rates["title"]; node không đổi theo cách đó thì đổi riêng từng node."""
    records = defaultdict(list)
    for index, (item, _) in enumerate(members):
        records[item.record_id].append(index)
    found = [None] * len(members)
    for places in records.values():
        if len(places) > 1 and rng.random() < rates["title"]:
            for index, item in zip(places, rowtitle.titled([members[i] for i in places])):
                if item is not members[index][0]:
                    found[index] = item
    return [augment(item, role, rng, rates) if changed is None else changed
            for (item, role), changed in zip(members, found)]


# ---- lô có cặp khó (mục 12) ----

def _near_key(name, near):
    """Khóa gom các "tên gần giống": tên người trùng chữ cuối (tên gọi); tên tổ chức hay nhầm vì trùng hai chữ đầu."""
    return " ".join(name.split()[:2]) if near == "leading" else name.rpartition(" ")[2]


def batches(nodes, seed, size=BATCH, near="last"):
    """Các lô chỉ số của một lượt. Mỗi người có ít nhất hai node thường góp một cặp, kèm các node khó của cặp đó:
    người khác trùng tên, người khác chung tên gọi, người khác cùng đoạn, và một lần nhắc vai của chính người đó.
    Mỗi lô thêm vai của vài người khác nhau, để vai với vai có cặp khác người, và vài cặp hai tên của một người trên
    cùng một dòng ("A (B)"), để chung dòng không có nghĩa là khác người."""
    rng = random.Random(seed)
    plain, roles, by_record = defaultdict(list), defaultdict(list), defaultdict(list)
    by_name = defaultdict(lambda: defaultdict(list))          # tên -> người -> node
    by_given = defaultdict(dict)                              # tên gọi -> các tên (dict giữ thứ tự)
    keys = []
    for index, (item, person, role) in enumerate(nodes):
        name = ids.normalize_name(item.name)
        keys.append(name)
        by_record[item.record_id].append(index)
        if role:
            roles[person].append(index)
            continue
        plain[person].append(index)
        by_name[name][person].append(index)
        by_given[_near_key(name, near)][name] = None
    by_name = {name: list(people.items()) for name, people in by_name.items()}
    by_given = {given: list(found) for given, found in by_given.items()}

    def other(pool, wanted, tries=8):
        """Một phần tử ngẫu nhiên của pool thỏa wanted; không tìm ra thì None."""
        for _ in range(tries if len(pool) > tries else 0):
            found = rng.choice(pool)
            if wanted(found):
                return found
        fitting = [found for found in pool if wanted(found)]
        return rng.choice(fitting) if fitting else None

    def group(person):
        pair = rng.sample(plain[person], 2)
        chosen = list(pair)
        name = keys[pair[0]]
        homonym = other(by_name[name], lambda found: found[0] != person)
        if homonym:
            chosen += rng.sample(homonym[1], min(SAME_NAME, len(homonym[1])))
        close = other(by_given[_near_key(name, near)],
                      lambda found: found != name and any(who != person for who, _ in by_name[found]))
        if close is not None:
            chosen.append(rng.choice(rng.choice([found for who, found in by_name[close] if who != person])))
        for index in pair:
            beside = other(by_record[nodes[index][0].record_id], lambda found: nodes[found][1] != person)
            if beside is not None:
                chosen.append(beside)
        if roles.get(person):
            chosen.append(rng.choice(roles[person]))
        return list(dict.fromkeys(chosen))[:size]

    second = defaultdict(list)                                # người -> cặp cùng dòng, hai tên, chung câu
    for places in by_record.values():
        for a, b in combinations(places, 2):
            (first, person, acts), (other_item, other_person, other_acts) = nodes[a], nodes[b]
            if (person == other_person and not acts and not other_acts
                    and {s for s, _ in first.sentences} & {s for s, _ in other_item.sentences}):
                second[person].append((a, b))
    acting, named = list(roles), list(second)
    extra, doubled = min(len(acting), ROLES), min(len(named), ALIASES)
    reserved = extra + 2 * doubled

    def closed(current):
        for person in rng.sample(named, doubled):
            current.update(dict.fromkeys(rng.choice(second[person])))
        for person in rng.sample(acting, extra):
            current[rng.choice(roles[person])] = None
        return list(current)[:size]

    people = [person for person, found in plain.items() if len(found) >= 2]
    rng.shuffle(people)
    found, current = [], {}
    for person in people:
        added = group(person)
        if current and len(current.keys() | set(added)) > size - reserved:
            found.append(closed(current))
            current = {}
        current.update(dict.fromkeys(added))
    if current:
        found.append(closed(current))
    return found


def views(nodes, chosen):
    """Các chỉ số được mã hóa của một lô: mỗi lần nhắc vai thêm một bản, để vai cũng có cặp dương trong hàm mất mát."""
    return list(chosen) + [index for index in chosen if nodes[index][2]]


# ---- hàm mất mát ----

def loss(vectors, truth, temperature=TEMPERATURE, views=None):
    """Contrastive có giám sát trên một lô: cặp cùng người kéo lại gần; cặp khác người, gồm vai với người thật và vai
    của hai người khác nhau, đẩy ra xa; hai lần nhắc vai của một người không tính.

    views[i] là node gốc của hàng i: hai hàng cùng node là hai bản của một lần nhắc, luôn là cặp dương. Chỉ hàng có cặp
    dương mới đẩy các hàng khác ra, nên vai cần bản thứ hai."""
    import torch
    def verdict(i, j):
        if i == j:
            return None
        return True if views is not None and views[i] == views[j] else metrics.same(truth[i], truth[j])

    verdicts = [[verdict(i, j) for j in range(len(truth))] for i in range(len(truth))]
    positive = torch.tensor([[v is True for v in row] for row in verdicts], device=vectors.device)
    counted = torch.tensor([[v is not None for v in row] for row in verdicts], device=vectors.device)
    anchors = positive.any(dim=1)
    if not anchors.any():
        return vectors.sum() * 0.0
    positive, counted = positive[anchors], counted[anchors]
    scores = (vectors[anchors] @ vectors.T / temperature).masked_fill(~counted, float("-inf"))
    logs = scores - torch.logsumexp(scores, dim=1, keepdim=True)
    return -(logs.masked_fill(~positive, 0.0).sum(dim=1) / positive.sum(dim=1)).mean()


# ---- cặp có nhãn trên data thật ----

def labelled_pairs(rows, items, measured=()):
    """[(item a, item b, cùng một thứ)] để dạy, từ cặp đã chấm [(loại, node a, node b, nhãn)].

    Cặp đối chứng, đáp án "unsure", node không còn trong data và cặp dính tới bộ đo (measured: các node_id) thì bỏ, xem
    realpairs.teachable. Node thuộc phần chấm cổng thì từ chối cả lần dạy."""
    by_id = {item.node_id: item for item in items}
    found = []
    for _, first, second, label in realpairs.teachable(rows, items, measured):
        pair = by_id[first], by_id[second]
        if any(realpairs.part_of(item.record_id) != "calibration" for item in pair):
            raise ValueError(f"cặp {first} – {second} thuộc phần chấm cổng, không được dùng để dạy")
        found.append((*pair, label == "same"))
    return found


def pair_loss(left, right, same, center=PAIR_CENTER, temperature=PAIR_TEMPERATURE):
    """Mất mát của các cặp có nhãn: left[i] và right[i] là vector đã chuẩn hóa của hai bên cặp i."""
    import torch
    scores = ((left * right).sum(dim=1) - center) / temperature
    truth = torch.tensor(same, dtype=scores.dtype, device=scores.device)
    return torch.nn.functional.binary_cross_entropy_with_logits(scores, truth)


def _pair_batches(count, seed, size, repeat):
    """Các lô chỉ số cặp của một lượt; mỗi cặp được dạy repeat lần."""
    rng = random.Random(seed)
    found = []
    for _ in range(repeat):
        order = rng.sample(range(count), count)
        found += [order[start:start + size] for start in range(0, count, size)]
    return found


def _interleaved(wiki, real):
    """[(là lô cặp có nhãn, lô)]: hai loại lô được rải đều xen nhau trong một lượt."""
    placed = [((number + 0.5) / len(found), labelled, chosen)
              for labelled, found in ((False, wiki), (True, real)) for number, chosen in enumerate(found)]
    return [(labelled, chosen) for _, labelled, chosen in sorted(placed, key=lambda row: row[:2])]


# ---- dạy ----

def _marker_rows(model):
    """Đông cứng bảng embedding từ, chỉ dạy hai hàng của [M] và [/M] (bảng 250.000 hàng không vừa 6 GB khi dạy).

    Trả (tham số hai hàng, hàm ghi chúng trở lại bảng)."""
    import torch
    table = model.net.get_input_embeddings()
    tokens = model.tokenizer.convert_tokens_to_ids([inputs.OPEN, inputs.CLOSE])
    table.weight.requires_grad_(False)
    rows = torch.nn.Parameter(table.weight[tokens].detach().clone())

    def replaced(module, arguments, output):
        for row, token in zip(rows, tokens):
            output = torch.where((arguments[0] == token)[..., None], row, output)
        return output

    hook = table.register_forward_hook(replaced)

    def restore():
        hook.remove()
        with torch.no_grad():
            table.weight[tokens] = rows.to(table.weight.dtype)

    return rows, restore


def train(nodes, base, out, pooling="mean", epochs=EPOCHS, batch=BATCH, lr=LEARNING_RATE, accumulate=ACCUMULATE,
          temperature=TEMPERATURE, seed=1, device="auto", progress=print, about=None, checkpointing=True, rates=None,
          near="last", pairs=(), pair_repeat=1):
    """Tinh chỉnh mô hình ở thư mục base, ghi mô hình và train.json vào out. Trả nội dung train.json.

    rates: xác suất các biến thể (rates_for); không nêu thì RATES của người.
    pairs: cặp có nhãn (labelled_pairs), dạy bằng pair_loss trong các lô riêng xen giữa lô Wikipedia, mỗi lô số cặp
    bằng nửa batch, mỗi cặp pair_repeat lần mỗi lượt. nodes rỗng thì chỉ dạy bằng cặp (dạy tiếp một mô hình ở base).
    checkpointing: tính lại phần giữa khi lan ngược; chậm hơn khoảng 30% nhưng một lô tốn VRAM bằng nửa."""
    import torch
    rates = RATES if rates is None else rates
    torch.manual_seed(seed)
    model = encoder.Encoder("marked", base, device, pooling=pooling, half=False)
    on_gpu = str(model.device).startswith("cuda")
    if checkpointing:
        model.net.config.use_cache = False                # không đi cùng tính lại phần giữa
        model.net.gradient_checkpointing_enable()
    rows, restore = _marker_rows(model)
    trained = [found for found in model.net.parameters() if found.requires_grad] + [rows]
    optimizer = torch.optim.AdamW(trained, lr=lr, weight_decay=DECAY, fused=on_gpu)
    pairs = list(pairs)
    plan = [_interleaved(batches(nodes, seed + epoch, batch, near),
                         _pair_batches(len(pairs), seed + epoch, max(1, batch // 2), pair_repeat))
            for epoch in range(epochs)]
    steps = sum(len(found) for found in plan)
    updates = max(1, math.ceil(steps / accumulate))
    warmup = max(1, round(updates * WARMUP))
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda n: min((n + 1) / warmup, max(0.0, (updates - n) / max(1, updates - warmup))))
    scaler = torch.amp.GradScaler("cuda", enabled=on_gpu)
    rng = random.Random(seed)
    model.net.train()
    if on_gpu:
        torch.cuda.reset_peak_memory_stats()
    began, done, recent, history, skipped, doubled = time.perf_counter(), 0, [], [], 0, 0
    for epoch, found in enumerate(plan):
        for number, (labelled, chosen) in enumerate(found):
            if labelled:
                members = [augment(pairs[i][side], False, rng, rates) for side in (0, 1) for i in chosen]
            else:
                seen = views(nodes, chosen)
                doubled += len(seen) - len(chosen)
                members = varied([(nodes[i][0], nodes[i][2]) for i in seen], rng, rates)
            prepared = model.prepare(members)
            with torch.autocast("cuda", dtype=torch.float16, enabled=on_gpu):
                vectors = model.vectors(prepared)
            if labelled:
                value = pair_loss(vectors[:len(chosen)].float(), vectors[len(chosen):].float(),
                                  [pairs[i][2] for i in chosen])
            else:
                value = loss(vectors.float(), [(nodes[i][1], nodes[i][2]) for i in seen], temperature, seen)
            scaler.scale(value / accumulate).backward()
            done += 1
            if done % accumulate == 0 or done == steps:
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(trained, 1.0)
                scale = scaler.get_scale()
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad(set_to_none=True)
                if scaler.get_scale() < scale:          # tràn số 16 bit: lần cập nhật này bị bỏ
                    skipped += 1
                else:
                    schedule.step()
            recent.append(value.item())
            if done % 200 == 0 or number == len(found) - 1:
                average = sum(recent) / len(recent)
                history.append([done, average])
                spent = time.perf_counter() - began
                progress(f"  lượt {epoch + 1}/{epochs}, lô {done}/{steps}, mất mát {average:.4f}, "
                         f"{spent:.0f} giây, còn khoảng {spent / done * (steps - done) / 60:.0f} phút")
                recent = []
    restore()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "train.json").unlink(missing_ok=True)             # train.json có mặt nghĩa là mô hình đã ghi xong
    model.net.save_pretrained(out)
    model.tokenizer.save_pretrained(out)
    summary = {"base": f"{encoder.REPO}@{encoder.REVISION}", "pooling": pooling, "seed": seed, "epochs": epochs,
               "batch": batch, "accumulate": accumulate, "lr": lr, "temperature": temperature,
               "max_length": model.max_length, "rates": rates, **({} if near == "last" else {"near": near}),
               **({"real_pairs": len(pairs), "real_same": sum(same for _, _, same in pairs), "pair_repeat": pair_repeat,
                   "pair_center": PAIR_CENTER, "pair_temperature": PAIR_TEMPERATURE} if pairs else {}),
               "frozen": "bảng embedding từ, trừ hàng [M] và [/M]",
               "checkpointing": checkpointing, "skipped": skipped, "role_views": doubled,
               "nodes": len(nodes), "steps": steps, "seconds": round(time.perf_counter() - began),
               "peak_vram_mb": torch.cuda.max_memory_reserved() // 2**20 if on_gpu else None,
               "loss": history, **(about or {})}
    (out / "train.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return summary


def places(args):
    """(thư mục dữ liệu, thư mục ghi mô hình) của lệnh group-train: do người dùng nêu, không thì theo loại."""
    return (Path(args.data) if args.data else kinds.wiki_dir(args.kind),
            Path(args.out) if args.out else kinds.model_dir("out", args.kind))


def main(args):
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")    # đỡ phân mảnh VRAM
    try:
        data, out = places(args)
        if args.only_pairs and not args.pairs:
            raise ValueError("--only-pairs cần --pairs")
        if args.pairs and not args.measured:
            raise ValueError("--pairs cần --measured (các file cặp của bộ đo) để kiểm lẫn dữ liệu trước khi dạy")
        nodes = []
        if not args.only_pairs:
            items, truth = evaluate.load(data / "nodes.train.jsonl", args.limit)
            nodes = [(item, person, role) for item, (person, role) in zip(items, truth) if not item.status]
        about = {"data": None if args.only_pairs else str(data), "dump": args.dump, "dump_sha1": args.dump_sha1,
                 "kind": args.kind, **({"started_from": str(args.base)} if args.base else {})}
        pairs = []
        if args.pairs:
            real = Path(args.real)
            found = inputs.items(files.read_rows(real / "nodes.jsonl"), files.read_rows(real / "id_map.jsonl"),
                                 args.kind)
            rows = grade.labelled(args.pairs)
            pairs = labelled_pairs(rows, found, grade.nodes_of(args.measured))
            if not pairs:
                raise ValueError(f"không cặp nào trong {' '.join(args.pairs)} dạy được trên node của {real}")
            about["dropped_leaking"] = len(realpairs.teachable(rows, found)) - len(pairs)
            print(f"dạy {len(pairs)} cặp có nhãn; loại {about['dropped_leaking']} cặp dính tới bộ đo", flush=True)
            about["pair_files"] = [str(path) for path in args.pairs]
            about["measured_files"] = [str(path) for path in args.measured]
        summary = train(nodes, Path(args.base) if args.base else encoder.directory(), out, args.pooling, args.epochs,
                        args.batch, args.lr, args.accumulate, args.temperature, args.seed, args.device,
                        progress=lambda line: print(line, flush=True), about=about, rates=rates_for(args.kind),
                        near=args.near, pairs=pairs, pair_repeat=args.pair_repeat)
    except (encoder.EncoderError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error!r}", file=sys.stderr)
        return 1
    print(f"đã ghi {out}: {summary['steps']} lô, {summary['seconds']} giây, "
          f"đỉnh VRAM {summary['peak_vram_mb']} MB")
    return 0
