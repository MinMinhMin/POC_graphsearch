"""Sinh review.html: trang để người duyệt chấm đáp án của bộ câu hỏi.

  python eval/graph/bench/make_review.py                    # silver: eval/graph/bench/review.html
  python eval/graph/bench/make_review.py --dataset mockb    # mockb: eval/graph/bench/mockb/review.html

Trang là một file HTML tự chứa (không cần mạng, không cần server): mở thẳng trong trình duyệt. Mỗi nhóm câu hỏi
hiện: các biến thể câu hỏi, node xuất phát, chuỗi quan hệ, từng node đáp án kèm đường đi và câu bằng chứng
nguyên văn từ bản ghi. Người duyệt chọn Đúng / Sai / Nghi ngờ, đánh dấu node thừa, ghi node thiếu và ghi chú.
Kết quả lưu tự động trong trình duyệt; bấm "Xuất JSON" rồi lưu thành reviews.json cạnh questions.yaml, chạy lại
make_bench.py (cùng --dataset) để trường review trong questions.yaml đổi theo.

File chứa tên và mô tả của người thật lấy từ bản ghi (như eval/graph/gold): giữ cục bộ, không đăng lên nơi công khai.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import make_bench  # noqa: E402
from src.graph import nl  # noqa: E402

MAX_EVIDENCE = 2  # câu bằng chứng tối đa cho mỗi bước của một đường


def evidence_of(rels):
    """Câu bằng chứng khác nhau của các cạnh cùng bộ ba, kèm vai trò và thời gian nếu có."""
    seen, out = set(), []
    for rel in rels:
        attrs = {k: v for k, v in rel["attributes"].items() if k in ("role", "start_date", "end_date") and v}
        for prov in rel["provenance"]:
            if prov["evidence"] in seen:
                continue
            seen.add(prov["evidence"])
            out.append({"text": prov["evidence"], "record": prov["record_id"][:8], "field": prov["field"],
                        "attrs": attrs})
    return out[:MAX_EVIDENCE]


def describe_path(path, names):
    """'A —works_for→ B ←works_for— C': mũi tên theo chiều cạnh thật trong graph."""
    parts = [names[path[0]["from"]]]
    for hop in path:
        name = hop["step"].lstrip("^")
        parts.append(f"←{name}—" if hop["step"].startswith("^") else f"—{name}→")
        parts.append(names[hop["to"]])
    return " ".join(parts)


def neighbours(graph, nodes, node_id, limit=6):
    rels = []
    for rel in graph["relationships"]:
        if rel["source_id"] == node_id:
            rels.append(f"{rel['relation_type']} → {nodes[rel['target_id']]['name']}")
        elif rel["target_id"] == node_id:
            rels.append(f"{rel['relation_type']} ← {nodes[rel['source_id']]['name']}")
    return sorted(set(rels))[:limit] or ["(chưa có quan hệ nào)"]


BEHAVIOUR = {
    "ambiguous": "Tên khớp nhiều node. Hệ thống phải HỎI LẠI và liệt kê đủ các ứng viên ở mục Node xuất phát, "
                 "không được tự chọn một node.",
    "out_of_scope": "Hệ thống phải TỪ CHỐI: câu hỏi không có thực thể trong graph, hoặc hỏi một thuộc tính mà node "
                    "không có (graph chưa lưu thuộc tính nào của node).",
    "attribute": "Câu hỏi thuộc tính của node. Có giá trị trong graph thì hệ thống phải trả đúng giá trị đó; "
                 "graph không có thì phải báo không có thông tin, không được đoán.",
    "overview": "Câu chỉ nêu thực thể ('X là ai?'). Hệ thống phải hiểu là hỏi tổng quan và hiện các quan hệ "
                "quanh node xuất phát, không chọn một quan hệ cụ thể.",
}


def build_data(dataset="silver"):
    config = make_bench.DATASETS[dataset]
    graph = make_bench.load_graph(config["graph"])
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    questions = yaml.safe_load((config["dir"] / "questions.yaml").read_text(encoding="utf-8"))
    groups = {}
    for q in questions:
        g = groups.setdefault(q["group"], {
            "group": q["group"], "kind": q["kind"], "split": q["split"], "hops": q["hops"],
            "direction": q["direction"], "review": q["review"], "note": q["note"], "variants": [],
            "chain": [{"step": s, "label": nl.step_label(s)} for s in q["chain"]],
            "behaviour": BEHAVIOUR.get(q["kind"], ""),
            "start": [{"id": i, "name": nodes[i]["name"], "type": nodes[i]["node_type"],
                       "aliases": nodes[i]["aliases"][:4], "relations": neighbours(graph, nodes, i)}
                      for i in q["start"]],
            "expected": []})
        if q["kind"] == "attribute":
            stored = nodes[q["start"][0]]["attributes"].get(q["attribute"])
            g["attribute"] = {"key": q["attribute"], "value": q["expected_value"], "stored": stored}
        g["variants"].append({"id": q["id"], "variant": q["variant"], "question": q["question"]})
        if q["kind"] in ("answer", "empty") and not g["expected"]:
            names = {i: n["name"] for i, n in nodes.items()}
            paths = make_bench.expected_paths(graph, q["start"][0], q["chain"])
            assert sorted(paths) == q["expected"], q["id"]
            g["expected"] = [{
                "id": i, "name": nodes[i]["name"], "type": nodes[i]["node_type"],
                "paths": [{"text": describe_path(p, names),
                           "evidence": [{"step": hop["step"], "to": names[hop["to"]], **ev}
                                        for hop in p for ev in evidence_of(hop["relations"])]}
                          for p in paths[i]]} for i in q["expected"]]
    data = {"groups": list(groups.values())}
    data["hash"] = hashlib.sha1(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]
    return data


def render(data):
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", blob)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chấm đáp án bộ câu hỏi tiếng Việt</title>
<style>
:root { --bg:#f6f7f9; --card:#fff; --ink:#1c2330; --mute:#5b6577; --line:#d9dee7; --acc:#2557d6;
        --ok:#13795b; --okbg:#e3f5ee; --bad:#b42318; --badbg:#fde8e6; --warn:#a15c00; --warnbg:#fff2d6; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#12151b; --card:#1b2029; --ink:#e7eaf0; --mute:#9aa4b5; --line:#2e3644; --acc:#7da2ff;
          --ok:#4cc9a0; --okbg:#133229; --bad:#ff8a80; --badbg:#3a1a18; --warn:#f5b84a; --warnbg:#3a2d12; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
header { position:sticky; top:0; z-index:5; background:var(--card); border-bottom:1px solid var(--line); padding:10px 20px; }
header h1 { font-size:17px; margin:0 0 6px; }
.bar { display:flex; flex-wrap:wrap; gap:10px 16px; align-items:center; }
.bar label { color:var(--mute); font-size:13px; display:flex; gap:6px; align-items:center; }
select, input[type=text], textarea { font:inherit; color:var(--ink); background:var(--bg); border:1px solid var(--line);
  border-radius:6px; padding:5px 8px; }
button { font:inherit; cursor:pointer; color:var(--ink); background:var(--card); border:1px solid var(--line);
  border-radius:6px; padding:5px 12px; }
button:hover { border-color:var(--acc); }
button.primary { background:var(--acc); color:#fff; border-color:var(--acc); }
#progress { font-size:13px; color:var(--mute); }
#progress b { color:var(--ink); }
main { max-width:980px; margin:0 auto; padding:16px 20px 80px; }
.help { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:10px 14px; margin-bottom:14px;
  color:var(--mute); font-size:13.5px; }
.help b { color:var(--ink); }
.card { background:var(--card); border:1px solid var(--line); border-left:5px solid var(--line); border-radius:8px;
  padding:14px 16px; margin-bottom:14px; }
.card.v-dung { border-left-color:var(--ok); } .card.v-sai { border-left-color:var(--bad); }
.card.v-nghi { border-left-color:var(--warn); }
.card.hidden { display:none; }
.head { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:8px; }
.head .id { font-weight:700; font-size:16px; }
.tag { font-size:12px; padding:1px 8px; border-radius:99px; background:var(--bg); border:1px solid var(--line); color:var(--mute); }
.tag.kind { color:var(--acc); border-color:var(--acc); }
.tag.mock { color:var(--warn); border-color:var(--warn); }
h3 { font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--mute); margin:14px 0 4px; }
.variants div { display:flex; gap:10px; align-items:baseline; padding:3px 0; }
.variants .q { flex:1; font-size:16px; }
.variants .vt { font-size:12px; color:var(--mute); min-width:70px; }
.flag button { padding:1px 8px; font-size:12px; }
.flag button.on-ok { background:var(--okbg); border-color:var(--ok); color:var(--ok); }
.flag button.on-bad { background:var(--badbg); border-color:var(--bad); color:var(--bad); }
.chain { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
.step { background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:2px 8px; font-size:13.5px; }
.step code { color:var(--acc); }
.node { padding:6px 0; border-top:1px solid var(--line); }
.node:first-child { border-top:0; }
.node .nm { font-weight:600; }
.node .ty { color:var(--mute); font-size:12px; margin-left:6px; }
.rel { color:var(--mute); font-size:13px; margin:2px 0 0 0; }
.expected .row { display:flex; gap:10px; align-items:flex-start; padding:6px 0; border-top:1px solid var(--line); }
.expected .row:first-child { border-top:0; }
.expected .row.wrong { background:var(--badbg); }
.expected .main { flex:1; }
details { margin-top:3px; }
summary { cursor:pointer; color:var(--acc); font-size:13px; }
.path { font-size:13.5px; margin:6px 0 2px; font-weight:600; }
.ev { margin:2px 0 6px 12px; padding-left:10px; border-left:3px solid var(--line); font-size:13.5px; }
.ev small { color:var(--mute); }
.empty { color:var(--mute); font-style:italic; }
.behave { background:var(--warnbg); border:1px solid var(--warn); border-radius:6px; padding:8px 10px; font-size:14px; }
.note { font-size:13px; color:var(--warn); background:var(--warnbg); border-radius:6px; padding:6px 10px; margin-top:8px; }
.verdict { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:14px; padding-top:12px; border-top:1px solid var(--line); }
.verdict button.on-dung { background:var(--okbg); border-color:var(--ok); color:var(--ok); font-weight:600; }
.verdict button.on-sai { background:var(--badbg); border-color:var(--bad); color:var(--bad); font-weight:600; }
.verdict button.on-nghi { background:var(--warnbg); border-color:var(--warn); color:var(--warn); font-weight:600; }
.fields { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:8px; }
.fields label { font-size:12px; color:var(--mute); display:block; }
.fields textarea { width:100%; min-height:44px; resize:vertical; }
@media (max-width:700px) { .fields { grid-template-columns:1fr; } }
</style>
</head>
<body>
<header>
  <h1>Chấm đáp án bộ câu hỏi tiếng Việt</h1>
  <div class="bar">
    <label>Người chấm <input type="text" id="reviewer" size="16" placeholder="tên của bạn"></label>
    <label>Tập <select id="fSplit"><option value="">tất cả</option><option>dev</option><option>test</option><option>fresh</option></select></label>
    <label>Loại <select id="fKind"><option value="">tất cả</option><option value="answer">có đáp án</option>
      <option value="empty">đáp án rỗng</option><option value="ambiguous">trùng tên</option>
      <option value="out_of_scope">ngoài phạm vi</option><option value="attribute">hỏi thuộc tính</option>
      <option value="overview">chỉ nêu thực thể</option></select></label>
    <label>Trạng thái <select id="fState"><option value="">tất cả</option><option value="todo">chưa chấm</option>
      <option value="dung">đúng</option><option value="sai">sai</option><option value="nghi">nghi ngờ</option></select></label>
    <button class="primary" id="export">Xuất JSON</button>
    <button id="import">Nhập JSON</button><input type="file" id="file" accept=".json,application/json" hidden>
    <button id="reset">Xóa kết quả chấm</button>
    <span id="progress"></span>
  </div>
</header>
<main>
  <div class="help">
    <b>Cách chấm.</b> Với mỗi nhóm, đọc node xuất phát, chuỗi quan hệ và danh sách đáp án, mở
    <i>Bằng chứng</i> để xem đường đi và câu nguyên văn từ bản ghi. Chọn <b>Đúng</b> khi tập node cuối là thứ một graph
    đúng phải trả về (không tính kiến thức ngoài câu bằng chứng). Chọn <b>Sai</b> khi có node thừa (đánh dấu ở dòng đó) hoặc
    thiếu (ghi tên vào ô Node thiếu), hoặc chuỗi quan hệ không đúng ý câu hỏi. Chọn <b>Nghi ngờ</b> khi cần xem thêm.
    Nút Tốt/Lạ cạnh mỗi câu để đánh giá cách diễn đạt. Kết quả tự lưu trong trình duyệt này; xong thì bấm
    <b>Xuất JSON</b>, lưu thành <code>reviews.json</code> cạnh <code>questions.yaml</code> của bộ này rồi chạy lại
    <code>python eval/graph/bench/make_bench.py</code> (mockb: thêm <code>--dataset mockb</code>).
  </div>
  <div id="list"></div>
</main>
<script>
const DATA = __DATA__;
const KEY = 'bench-review:' + DATA.hash;
let state;
try { state = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { state = null; }
state = state || { reviewer: '', groups: {} };
const $ = (id) => document.getElementById(id);
const KIND = { answer: 'có đáp án', empty: 'đáp án rỗng', ambiguous: 'trùng tên', out_of_scope: 'ngoài phạm vi',
  attribute: 'hỏi thuộc tính', overview: 'chỉ nêu thực thể' };
const VARIANT = { dau: 'có dấu', khong_dau: 'không dấu', alias: 'alias', dien_dat: 'diễn đạt khác' };
const DIRECTION = { forward: 'đi xuôi', reverse: 'đi ngược', mixed: 'xuôi và ngược' };

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat(Infinity)) if (c != null) el.append(c.nodeType ? c : document.createTextNode(c));
  return el;
}
function save() { state.reviewer = $('reviewer').value.trim(); localStorage.setItem(KEY, JSON.stringify(state)); refresh(); }
function entry(g) {
  return state.groups[g] || (state.groups[g] = { verdict: '', wrong_nodes: [], missing: '', note: '', question_flags: {} });
}
function stateOf(g) { const e = state.groups[g.group]; return e && e.verdict ? e.verdict : 'todo'; }

function card(g) {
  const e = entry(g.group);
  const el = h('section', { class: 'card', id: 'g-' + g.group, 'data-group': g.group });
  el.append(h('div', { class: 'head' },
    h('span', { class: 'id' }, g.group),
    h('span', { class: 'tag kind' }, KIND[g.kind]),
    h('span', { class: 'tag' }, g.split),
    g.hops ? h('span', { class: 'tag' }, g.hops + ' bước, ' + DIRECTION[g.direction]) : null,
    g.review === 'claude-mock' ? h('span', { class: 'tag mock' }, 'chưa người duyệt') : h('span', { class: 'tag' }, 'review: ' + g.review)));

  el.append(h('h3', {}, 'Câu hỏi (' + g.variants.length + ' biến thể, cùng một đáp án)'));
  el.append(h('div', { class: 'variants' }, g.variants.map((v) => {
    const flag = h('span', { class: 'flag' });
    const draw = () => {
      flag.replaceChildren(
        h('button', { class: e.question_flags[v.id] === 'ok' ? 'on-ok' : '', title: 'Câu hỏi tự nhiên, đúng ý',
          onclick: () => { e.question_flags[v.id] = e.question_flags[v.id] === 'ok' ? '' : 'ok'; save(); draw(); } }, 'Tốt'),
        ' ',
        h('button', { class: e.question_flags[v.id] === 'bad' ? 'on-bad' : '', title: 'Câu hỏi lạ, mơ hồ hoặc sai ý',
          onclick: () => { e.question_flags[v.id] = e.question_flags[v.id] === 'bad' ? '' : 'bad'; save(); draw(); } }, 'Lạ'));
    };
    draw();
    return h('div', {}, h('span', { class: 'vt' }, VARIANT[v.variant] || v.variant), h('span', { class: 'q' }, v.question), flag);
  })));

  if (g.start.length) {
    el.append(h('h3', {}, g.kind === 'ambiguous' ? 'Các node trùng tên (phải hỏi lại, liệt kê đủ)' : 'Node xuất phát'));
    el.append(h('div', {}, g.start.map((s) => h('div', { class: 'node' },
      h('span', { class: 'nm' }, s.name), h('span', { class: 'ty' }, s.type),
      s.aliases.length ? h('div', { class: 'rel' }, 'cách viết khác: ' + s.aliases.join('; ')) : null,
      h('div', { class: 'rel' }, s.relations.join('  ·  '))))));
  }
  if (g.chain.length) {
    el.append(h('h3', {}, 'Chuỗi quan hệ'));
    el.append(h('div', { class: 'chain' }, g.chain.map((c, i) => [
      i ? '→' : null,
      h('span', { class: 'step' }, h('code', {}, c.step), ' ', c.label)])));
  }
  if (g.attribute) {
    el.append(h('h3', {}, 'Thuộc tính được hỏi'));
    el.append(h('div', { class: 'node' }, h('code', {}, g.attribute.key), ' → ',
      g.attribute.value == null ? h('b', {}, 'graph không lưu: hệ thống phải trả "không có thông tin"')
                                : h('b', {}, 'giá trị graph lưu: ' + g.attribute.value)));
  }
  if (g.behaviour) el.append(h('div', { class: 'behave', style: 'margin-top:10px' }, g.behaviour));

  if (g.kind === 'answer' || g.kind === 'empty') {
    el.append(h('h3', {}, 'Đáp án (' + g.expected.length + ' node)' + (g.kind === 'empty' ? ' — rỗng: không có đường đi nào' : '')));
    if (!g.expected.length) el.append(h('div', { class: 'empty' }, 'Không có node nào. Chấm Đúng nếu quả thật không có đường đi hợp lệ từ node xuất phát.'));
    el.append(h('div', { class: 'expected' }, g.expected.map((x) => {
      const row = h('div', { class: 'row' + (e.wrong_nodes.includes(x.id) ? ' wrong' : '') });
      const cb = h('input', { type: 'checkbox', title: 'Node này không nên có trong đáp án', checked: e.wrong_nodes.includes(x.id),
        onchange: (ev) => {
          e.wrong_nodes = e.wrong_nodes.filter((i) => i !== x.id);
          if (ev.target.checked) e.wrong_nodes.push(x.id);
          row.classList.toggle('wrong', ev.target.checked); save();
        } });
      row.append(h('label', { title: 'Đánh dấu nếu node này thừa' }, cb), h('div', { class: 'main' },
        h('span', { class: 'nm' }, x.name), h('span', { class: 'ty' }, x.type),
        h('details', {}, h('summary', {}, 'Bằng chứng (' + x.paths.length + ' đường)'),
          x.paths.map((p) => [h('div', { class: 'path' }, p.text),
            p.evidence.map((ev) => h('div', { class: 'ev' }, '“' + ev.text + '”', h('br'),
              h('small', {}, 'bản ghi ' + ev.record + ', ' + ev.field + (ev.attrs.role ? ', chức vụ: ' + ev.attrs.role : '') +
                (ev.attrs.start_date ? ', từ ' + ev.attrs.start_date : '') + (ev.attrs.end_date ? ' đến ' + ev.attrs.end_date : ''))))]))));
      return row;
    })));
    if (g.expected.length) el.append(h('div', { class: 'rel' }, 'Tích ô bên trái một dòng nếu node đó thừa.'));
  }
  if (g.note) el.append(h('div', { class: 'note' }, g.note));

  const btn = (v, label) => h('button', { 'data-v': v, onclick: () => {
    e.verdict = e.verdict === v ? '' : v; save(); paintVerdict(); } }, label);
  const verdict = h('div', { class: 'verdict' }, btn('dung', 'Đúng'), btn('sai', 'Sai'), btn('nghi', 'Nghi ngờ'));
  const paintVerdict = () => {
    verdict.querySelectorAll('button').forEach((b) => { b.className = e.verdict === b.dataset.v ? 'on-' + b.dataset.v : ''; });
    el.className = 'card' + (e.verdict ? ' v-' + e.verdict : '') + (el.classList.contains('hidden') ? ' hidden' : '');
  };
  el.append(verdict);
  const missing = h('textarea', { placeholder: 'tên các node đáng ra phải có', oninput: (ev) => { e.missing = ev.target.value; save(); } });
  missing.value = e.missing;
  const note = h('textarea', { placeholder: 'ghi chú cho người sửa', oninput: (ev) => { e.note = ev.target.value; save(); } });
  note.value = e.note;
  el.append(h('div', { class: 'fields' },
    g.kind === 'answer' || g.kind === 'empty' ? h('div', {}, h('label', {}, 'Node thiếu'), missing) : h('div'),
    h('div', {}, h('label', {}, 'Ghi chú'), note)));
  paintVerdict();
  return el;
}

function refresh() {
  const f = { split: $('fSplit').value, kind: $('fKind').value, state: $('fState').value };
  const count = { dung: 0, sai: 0, nghi: 0, todo: 0 };
  let shown = 0;
  for (const g of DATA.groups) {
    const s = stateOf(g);
    count[s]++;
    const el = $('g-' + g.group);
    const hide = (f.split && g.split !== f.split) || (f.kind && g.kind !== f.kind) || (f.state && s !== f.state);
    el.classList.toggle('hidden', !!hide);
    if (!hide) shown++;
  }
  const done = DATA.groups.length - count.todo;
  $('progress').innerHTML = '<b>' + done + '/' + DATA.groups.length + '</b> nhóm đã chấm · đúng ' + count.dung +
    ' · sai ' + count.sai + ' · nghi ngờ ' + count.nghi + ' · đang hiện ' + shown;
}

function exportJson() {
  const groups = {};
  for (const [g, e] of Object.entries(state.groups)) {
    if (!e.verdict) continue;
    groups[g] = { verdict: e.verdict, wrong_nodes: e.wrong_nodes, missing: e.missing.trim(), note: e.note.trim(),
      question_flags: Object.fromEntries(Object.entries(e.question_flags).filter(([, v]) => v)) };
  }
  const body = { reviewer: $('reviewer').value.trim(), dataset: DATA.hash,
    exported_at: new Date().toISOString().slice(0, 10), groups };
  const url = URL.createObjectURL(new Blob([JSON.stringify(body, null, 2) + '\n'], { type: 'application/json' }));
  const a = h('a', { href: url, download: 'reviews.json' });
  document.body.append(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

function importJson(text) {
  const body = JSON.parse(text);
  if (body.dataset && body.dataset !== DATA.hash &&
      !confirm('File này chấm một phiên bản khác của bộ câu hỏi (' + body.dataset + ', trang này là ' + DATA.hash + '). Vẫn nhập?')) return;
  if (body.reviewer) $('reviewer').value = body.reviewer;
  for (const [g, e] of Object.entries(body.groups || {})) {
    state.groups[g] = { verdict: e.verdict || '', wrong_nodes: e.wrong_nodes || [], missing: e.missing || '',
      note: e.note || '', question_flags: e.question_flags || {} };
  }
  save(); build();
}

function build() {
  $('list').replaceChildren(...DATA.groups.map(card));
  refresh();
}

$('reviewer').value = state.reviewer || '';
$('reviewer').addEventListener('input', save);
['fSplit', 'fKind', 'fState'].forEach((id) => $(id).addEventListener('change', refresh));
$('export').addEventListener('click', exportJson);
$('import').addEventListener('click', () => $('file').click());
$('file').addEventListener('change', async (ev) => {
  const file = ev.target.files[0];
  if (file) { try { importJson(await file.text()); } catch (e) { alert('Không đọc được file: ' + e.message); } }
  ev.target.value = '';
});
$('reset').addEventListener('click', () => {
  if (confirm('Xóa toàn bộ kết quả chấm trong trình duyệt này?')) { state = { reviewer: state.reviewer, groups: {} }; save(); build(); }
});
build();
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", choices=sorted(make_bench.DATASETS), default="silver")
    args = parser.parse_args()
    data = build_data(args.dataset)
    out = make_bench.DATASETS[args.dataset]["dir"] / "review.html"
    out.write_text(render(data), encoding="utf-8")
    print(f"đã ghi {out.relative_to(ROOT)}: {len(data['groups'])} nhóm, mã bộ {data['hash']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
