// Khung ba cột: danh sách | đồ thị quan hệ | bằng chứng. Dữ liệu: src/ui/data.py.
// Mọi chữ lấy từ database đi vào DOM bằng textContent, không bao giờ qua innerHTML.

const SVG = "http://www.w3.org/2000/svg";
const TYPE_NAMES = { Person: "Người", Organization: "Tổ chức", Location: "Địa điểm" };
const ROLE_RELATIONS = new Set(["works_for", "member_of", "owns"]);
const NODE_CAP = 40;       // số node vẽ lúc đầu; "Hiện thêm" mở thêm từng đợt
const NODE_STEP = 40;
const LABEL_ALL = 18;      // ít cạnh hơn số này thì ghi tên mọi cạnh; nhiều hơn thì chỉ cạnh đang chọn hoặc đang trỏ chuột
const LABEL_CHARS = 34;
// Màu theo loại quan hệ: [đường, chữ]. Chữ đậm hơn đường để đủ tương phản trên nền khung. Quá 8 loại thì dùng màu xám.
const RELATION_COLORS = [
  ["#2f8a9a", "#1d6070"], ["#c4693d", "#94461f"], ["#6f9234", "#4b6620"], ["#8b6cc0", "#634594"],
  ["#c69a1a", "#7f5f00"], ["#d0607f", "#9c3a57"], ["#4d7c66", "#335a48"], ["#8c7356", "#5e4a33"],
];
const OTHER_RELATION = ["#9aa7b0", "#4e5c68"];

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function svg(tag, attrs) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs || {})) node.setAttribute(key, value);
  return node;
}

const fold = (text) => (text || "").normalize("NFC").toLocaleLowerCase("vi");
const decimal = (value) => value === null || value === undefined ? "" : value.toFixed(2).replace(".", ",");
const typeName = (type) => TYPE_NAMES[type] || type || "";

function loadSerif() {
  if (document.getElementById("ws-serif")) return;
  document.head.append(el("link", {
    id: "ws-serif", rel: "stylesheet",
    href: "https://fonts.googleapis.com/css2?family=Literata:opsz,wght@7..72,400;7..72,600&display=swap",
  }));
}

export default function workspace({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector(".ws");
  const view = data.view;
  loadSerif();

  if (!root.wsState || root.wsState.signature !== data.signature) {
    root.wsState = { signature: data.signature, query: view.query || "", item: null, edge: null, cap: NODE_CAP,
      labels: null, layout: null, camera: null };
  }
  const state = root.wsState;
  const searchable = new Map(view.items.map((item) => {
    const words = [view.nodes[item.node].name, ...view.nodes[item.node].aliases, ...item.meta];
    for (const id of item.edges) {
      const edge = view.edges[id];
      words.push(edge.relation, ...edge.facts.map((f) => f[1]));
      for (const quote of edge.evidence) words.push(quote.segments.map((s) => s[0]).join(""));
    }
    return [item.slot, fold(words.join("\n"))];
  }));

  const search = el("input", {
    type: "search", value: state.query, "aria-label": "Lọc theo tên hoặc chữ trong câu bằng chứng",
    placeholder: "Lọc theo tên hoặc chữ trong câu bằng chứng",
    oninput: (event) => { state.query = event.target.value; state.edge = null; render(); },
  });
  const count = el("p", { class: "count", "aria-live": "polite" });
  const list = el("section", { class: "list", "aria-label": view.grouped ? "Các quan hệ" : "Kết quả" });
  const board = svg("svg", { class: "graph", role: "group", "aria-label": "Đồ thị quan hệ: kéo nền để di chuyển, cuộn để phóng to" });
  const tools = el("div", { class: "tools" });
  const legend = el("div", { class: "legend" });
  const map = el("section", { class: "map", "aria-label": "Đồ thị quan hệ" }, el("div", { class: "plot" }, board, tools), legend);
  const proof = el("section", { class: "proof", "aria-label": "Bằng chứng", "aria-live": "polite" });
  // Bố cục: "wide" (mặc định) đồ thị chiếm cả hàng trên, danh sách và bằng chứng ở dưới; "columns" ba cột như cũ.
  const stored = () => { try { return localStorage.getItem("ws-layout"); } catch { return null; } };
  const panes = el("div", { class: stored() === "columns" ? "panes" : "panes wide" }, list, map, proof);
  root.replaceChildren(el("div", { class: "bar" }, search, count), panes);

  let shown = [];
  const visibleItems = () => {
    const wanted = fold(state.query.trim());
    return wanted ? view.items.filter((item) => searchable.get(item.slot).includes(wanted)) : view.items;
  };
  const current = () => shown.find((item) => item.slot === state.item) || null;

  function select(slot, edge = null) {
    state.item = slot;
    state.edge = edge;
    render();
    list.querySelector('[aria-current="true"]')?.scrollIntoView({ block: "nearest" });
  }

  function renderList() {
    list.replaceChildren();
    if (!shown.length) {
      list.append(el("p", { class: "empty" }, state.query ? "Không dòng nào khớp chữ đang lọc." : "Không có dòng nào."));
      return;
    }
    const sizes = new Map();
    for (const item of shown) sizes.set(item.group, (sizes.get(item.group) || 0) + 1);
    let group = null;
    for (const item of shown) {
      if (item.group && item.group !== group) {
        group = item.group;
        list.append(el("h3", {}, group, el("span", {}, sizes.get(group))));
      }
      const node = view.nodes[item.node];
      list.append(el("button", {
        class: `row t-${node.type}`, type: "button", "aria-current": item.slot === state.item ? "true" : null,
        onclick: () => select(item.slot),
      },
        el("span", { class: "dot" }),
        el("span", { class: "name" }, node.name, item.meta.length ? el("small", {}, item.meta.join("; ")) : null),
        el("span", { class: "score", title: "Độ tin cậy của cạnh" }, decimal(item.confidence))));
    }
  }

  // ---- đồ thị: node là chấm tròn tô theo loại, cạnh có mũi tên theo chiều thật và ghi tên quan hệ ----

  // Node và cạnh sẽ vẽ: dòng đang chọn trước, rồi theo thứ tự danh sách, tới khi đủ state.cap node.
  function graphOf() {
    const ids = new Set([view.start]);
    const edges = new Set();
    let hidden = 0;
    const chosen = current();
    const ordered = chosen ? [chosen, ...shown.filter((i) => i !== chosen)] : shown;
    for (const item of ordered) {
      const ends = new Set([item.node]);
      for (const id of item.edges) ends.add(view.edges[id].source).add(view.edges[id].target);
      const extra = [...ends].filter((n) => !ids.has(n)).length;
      if (item !== chosen && ids.size + extra > state.cap) { hidden += 1; continue; }
      ends.forEach((n) => ids.add(n));
      item.edges.forEach((id) => edges.add(id));
    }
    return { ids: [...ids], edges: [...edges].filter((id) => view.edges[id].source !== view.edges[id].target), hidden };
  }

  const radius = (id) => (id === view.start ? 13 : 8);

  // Bố cục: vòng theo số bước từ node xuất phát làm điểm đầu, rồi đẩy-kéo (lực đẩy giữa node, lò xo trên cạnh).
  // Tính một lần cho mỗi tập node, không chạy hoạt ảnh.
  function layout(ids, edgeIds) {
    const key = [...ids].sort().join("|");
    if (state.layout?.key === key) return state.layout.pos;
    const old = state.layout?.pos || new Map();
    const near = new Map(ids.map((id) => [id, new Set()]));
    for (const id of edgeIds) {
      const { source, target } = view.edges[id];
      near.get(source)?.add(target);
      near.get(target)?.add(source);
    }
    const depth = new Map([[view.start, 0]]);
    const parent = new Map();
    const queue = [view.start];
    while (queue.length) {
      const at = queue.shift();
      for (const next of near.get(at) || []) {
        if (!depth.has(next)) { depth.set(next, depth.get(at) + 1); parent.set(next, at); queue.push(next); }
      }
    }
    const rings = new Map();
    for (const id of ids) {
      const d = depth.get(id) ?? 1;
      if (!rings.has(d)) rings.set(d, []);
      rings.get(d).push(id);
    }
    const angle = new Map([[view.start, 0]]);
    const pos = new Map();
    for (const d of [...rings.keys()].sort((a, b) => a - b)) {
      const ring = rings.get(d);
      if (d > 0) ring.sort((a, b) => (angle.get(parent.get(a)) ?? 0) - (angle.get(parent.get(b)) ?? 0));
      ring.forEach((id, i) => {
        const a = d === 0 ? 0 : (2 * Math.PI * (i + 0.5)) / ring.length + d * 0.35;
        angle.set(id, a);
        const r = d === 0 ? 0 : 200 + (d - 1) * 220 + Math.min(ring.length, 40) * 3;
        const kept = old.get(id);
        pos.set(id, kept ? { ...kept } : { x: r * Math.cos(a), y: r * Math.sin(a), vx: 0, vy: 0, fixed: false });
      });
    }
    pos.get(view.start).fixed = true;
    pos.get(view.start).x = pos.get(view.start).y = 0;

    const nodes = ids.map((id) => pos.get(id));
    const held = new Set(ids.filter((id) => old.has(id)).map((id) => pos.get(id)));  // node đã đặt thì đứng yên
    const links = edgeIds.map((id) => [pos.get(view.edges[id].source), pos.get(view.edges[id].target)]);
    const rounds = old.size ? 120 : 320;
    for (let round = 0; round < rounds; round += 1) {
      const heat = 1 - round / rounds;
      for (let i = 0; i < nodes.length; i += 1) {
        for (let j = i + 1; j < nodes.length; j += 1) {
          const a = nodes[i], b = nodes[j];
          let dx = b.x - a.x, dy = b.y - a.y;
          let d2 = dx * dx + dy * dy;
          if (d2 < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 1; }
          const d = Math.sqrt(d2);
          // đẩy mạnh hơn theo chiều ngang: tên node viết ngang dưới chấm tròn
          let push = 9000 / d2 + (d < 80 ? (80 - d) * 0.5 : 0);
          push = Math.min(push, 40);
          const fx = (dx / d) * push * 1.25, fy = (dy / d) * push;
          a.vx -= fx; a.vy -= fy; b.vx += fx; b.vy += fy;
        }
      }
      for (const [a, b] of links) {
        const dx = b.x - a.x, dy = b.y - a.y;
        const d = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
        const pull = (d - 230) * 0.03;
        const fx = (dx / d) * pull, fy = (dy / d) * pull;
        a.vx += fx; a.vy += fy; b.vx -= fx; b.vy -= fy;
      }
      for (const n of nodes) {
        if (n.fixed || held.has(n)) { n.vx = n.vy = 0; continue; }
        n.vx -= n.x * 0.0015; n.vy -= n.y * 0.0015;
        n.x += Math.max(-30, Math.min(30, n.vx)) * heat;
        n.y += Math.max(-30, Math.min(30, n.vy)) * heat;
        n.vx *= 0.55; n.vy *= 0.55;
      }
    }
    state.layout = { key, pos };
    return pos;
  }

  function edgeText(edge) {
    const role = edge.facts.filter(([label]) => label === "Chức vụ" || label === "Vị trí").map(([, value]) => value);
    return { name: edge.label, role: role.join("; ") };
  }

  const clip = (text, room = LABEL_CHARS) => {
    const most = Math.min(room, LABEL_CHARS);
    return text.length > most ? `${text.slice(0, most - 1)}…` : text;
  };

  function renderMap() {
    const { ids, edges: edgeIds, hidden } = graphOf();
    const pos = layout(ids, edgeIds);
    const chosen = current();
    const active = new Set(state.edge ? [state.edge] : chosen ? chosen.edges : []);
    const onPath = new Set([...active].flatMap((id) => [view.edges[id].source, view.edges[id].target]));
    const labelAll = state.labels ?? edgeIds.length <= LABEL_ALL;

    board.replaceChildren();
    board.classList.toggle("focus", active.size > 0);
    // loại quan hệ đông cạnh nhất lấy màu trước
    const tally = new Map();
    for (const id of edgeIds) tally.set(view.edges[id].relation, (tally.get(view.edges[id].relation) || 0) + 1);
    const relations = [...tally.keys()].sort((a, b) => tally.get(b) - tally.get(a) || a.localeCompare(b));
    const colorOf = new Map(relations.map((r, i) => [r, RELATION_COLORS[i] || OTHER_RELATION]));
    const defs = svg("defs");
    relations.forEach((relation, i) => {
      for (const [suffix, size] of [["", 9], ["-on", 12]]) {
        const marker = svg("marker", {
          id: `ws-arrow-${i}${suffix}`, viewBox: "0 0 10 10", refX: "9", refY: "5", markerWidth: String(size),
          markerHeight: String(size), markerUnits: "userSpaceOnUse", orient: "auto",
        });
        marker.append(svg("path", { d: "M0 1L10 5L0 9z", fill: colorOf.get(relation)[0] }));
        defs.append(marker);
      }
    });
    const stage = svg("g", { class: "stage" });
    const edgeLayer = svg("g", { class: "edges" });
    const labelLayer = svg("g", { class: "labels" });
    const nodeLayer = svg("g", { class: "nodes" });
    stage.append(edgeLayer, nodeLayer, labelLayer);
    board.append(defs, stage);

    // cạnh song song giữa cùng hai node: cong ra hai bên cho khỏi chồng lên nhau
    const pairs = new Map();
    for (const id of edgeIds) {
      const { source, target } = view.edges[id];
      const key = [source, target].sort().join("|");
      if (!pairs.has(key)) pairs.set(key, []);
      pairs.get(key).push(id);
    }
    const byNode = new Map(ids.map((id) => [id, []]));
    const drawn = [];
    const ordered = [...edgeIds].sort((a, b) => Number(active.has(a)) - Number(active.has(b)));
    for (const id of ordered) {
      const edge = view.edges[id];
      const [lowId, highId] = [edge.source, edge.target].sort();
      const group = pairs.get(`${lowId}|${highId}`);
      const offset = (group.indexOf(id) - (group.length - 1) / 2) * 38;
      const on = active.has(id);
      const [stroke, ink] = colorOf.get(edge.relation);
      const line = svg("path", {
        class: `link${on ? " on" : ""}`, stroke,
        "marker-end": `url(#ws-arrow-${relations.indexOf(edge.relation)}${on ? "-on" : ""})`,
      });
      const hit = svg("path", { class: "hit" });
      const title = svg("title");
      const ends = `${view.nodes[edge.source].name} ${edge.label} ${view.nodes[edge.target].name}`;
      const { name, role } = edgeText(edge);
      title.textContent = role ? `${ends} (${role})` : ends;
      hit.append(title);
      hit.addEventListener("click", () => {
        const item = shown.find((i) => i.edges.includes(id));
        if (item) select(item.slot, id);
      });
      const label = svg("text", { class: `elabel${on ? " on" : ""}${labelAll || on ? " show" : ""}`, fill: ink });
      const first = svg("tspan", { x: "0", y: "-5" });
      label.append(first);
      const second = role ? svg("tspan", { x: "0", y: "12", class: "role" }) : null;
      if (second) label.append(second);
      edgeLayer.append(line, hit);
      labelLayer.append(label);
      const entry = { id, edge, offset, line, hit, label, first, second, name, role };
      drawn.push(entry);
      byNode.get(edge.source)?.push(entry);
      byNode.get(edge.target)?.push(entry);
    }

    const marks = new Map();
    for (const id of ids) {
      const info = view.nodes[id];
      const r = radius(id);
      const name = svg("text", { class: "nlabel", y: String(r + 13) });
      name.textContent = info.name.length > 28 ? `${info.name.slice(0, 27)}…` : info.name;
      const title = svg("title");
      title.textContent = `${info.name} (${typeName(info.type)})`;
      const isChosen = chosen && chosen.node === id;
      const group = svg("g", {
        class: `node t-${info.type}${id === view.start ? " start" : ""}${onPath.has(id) ? " on" : ""}${isChosen ? " chosen" : ""}`,
        tabindex: "0", role: "button", "aria-label": `${info.name}, ${typeName(info.type)}`,
      });
      group.append(title, svg("circle", { r: String(r) }), name);
      nodeLayer.append(group);
      marks.set(id, group);
      grab(group, id);
      group.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); pickNode(id); }
      });
      group.addEventListener("pointerenter", () => byNode.get(id).forEach((e) => e.label.classList.add("show", "hover")));
      group.addEventListener("pointerleave", () => byNode.get(id).forEach((e) => {
        e.label.classList.remove("hover");
        if (!labelAll && !active.has(e.id)) e.label.classList.remove("show");
      }));
    }

    // Phóng to chỉ giãn khoảng cách: vị trí đổi theo camera, cỡ chữ và cỡ node giữ nguyên để luôn đọc được.
    function place() {
      const { k, sx, x: tx, y: ty } = state.camera;
      const at = new Map(ids.map((id) => { const p = pos.get(id); return [id, { x: p.x * k * sx + tx, y: p.y * k + ty }]; }));
      for (const [id, group] of marks) {
        const p = at.get(id);
        group.setAttribute("transform", `translate(${p.x.toFixed(1)} ${p.y.toFixed(1)})`);
      }
      for (const { id: edgeId, edge, offset, line, hit, label, first, second, name, role } of drawn) {
        const a = at.get(edge.source), b = at.get(edge.target);
        const [low, high] = edge.source < edge.target ? [a, b] : [b, a];
        const dx = high.x - low.x, dy = high.y - low.y;
        const length = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
        const nx = -dy / length, ny = dx / length;
        const mx = (a.x + b.x) / 2 + nx * offset, my = (a.y + b.y) / 2 + ny * offset;
        const cx = (a.x + b.x) / 2 + nx * offset * 2, cy = (a.y + b.y) / 2 + ny * offset * 2;
        const trim = (from, size) => {
          const ux = cx - from.x, uy = cy - from.y;
          const u = Math.max(Math.sqrt(ux * ux + uy * uy), 1);
          return [from.x + (ux / u) * size, from.y + (uy / u) * size];
        };
        const [x1, y1] = trim(a, radius(edge.source) + 2);
        const [x2, y2] = trim(b, radius(edge.target) + 3);
        const d = `M${x1.toFixed(1)} ${y1.toFixed(1)}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`;
        line.setAttribute("d", d);
        hit.setAttribute("d", d);
        // nhãn nằm dọc theo cạnh (tên quan hệ phía trên đường, chức vụ phía dưới), luôn đọc xuôi từ trái sang phải
        let angle = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
        if (angle > 90) angle -= 180;
        if (angle < -90) angle += 180;
        label.setAttribute("transform", `translate(${mx.toFixed(1)} ${my.toFixed(1)}) rotate(${angle.toFixed(1)})`);
        // nhãn không dài quá đoạn cạnh nằm giữa hai node (khoảng 6 px một chữ); tên đầy đủ ở tooltip của cạnh
        const room = Math.max(active.has(edgeId) ? 26 : 6, Math.floor((Math.hypot(x2 - x1, y2 - y1) - 24) / 6));
        first.textContent = clip(name, room);
        if (second) second.textContent = clip(role, room);
      }
    }

    function pickNode(id) {
      const own = shown.find((i) => i.node === id);
      const touching = own || shown.find((i) => i.edges.some((e) => view.edges[e].source === id || view.edges[e].target === id));
      if (touching) select(touching.slot);
    }

    // kéo node: thả ra thì node đứng yên ở chỗ mới; bấm không kéo là chọn
    function grab(group, id) {
      group.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        event.stopPropagation();
        const p = pos.get(id);
        const startX = event.clientX, startY = event.clientY, fromX = p.x, fromY = p.y;
        let moved = false;
        group.setPointerCapture(event.pointerId);
        const move = (e) => {
          const { k, sx } = state.camera;
          if (!moved && Math.hypot(e.clientX - startX, e.clientY - startY) < 4) return;
          moved = true;
          p.x = fromX + (e.clientX - startX) / (k * sx);
          p.y = fromY + (e.clientY - startY) / k;
          p.fixed = true;
          place();
        };
        const up = () => {
          group.removeEventListener("pointermove", move);
          group.removeEventListener("pointerup", up);
          group.removeEventListener("pointercancel", up);
          if (!moved) pickNode(id);
        };
        group.addEventListener("pointermove", move);
        group.addEventListener("pointerup", up);
        group.addEventListener("pointercancel", up);
      });
    }

    const box = board.getBoundingClientRect();
    const width = Math.max(box.width, 200), height = Math.max(box.height, 200);
    board.setAttribute("viewBox", `0 0 ${width} ${height}`);
    if (!state.camera) state.camera = fit(pos, ids, width, height);
    place();
    board.wsCamera = place;

    renderTools(hidden, edgeIds.length, labelAll);
    renderLegend(ids, relations.map((r) => [view.edges[edgeIds.find((id) => view.edges[id].relation === r)].label,
      colorOf.get(r)[0], r, tally.get(r)]));
  }

  // Camera vừa khung: chừa lề cho tên node (ngang), thanh nút ở trên và chú thích ở dưới.
  function fit(pos, ids, width, height) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const id of ids) {
      const p = pos.get(id);
      x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x);
      y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y);
    }
    const left = 80, top = 56, bottom = 60;
    const across = (width - 2 * left) / Math.max(x1 - x0, 1);
    const k = Math.min(3, across, (height - top - bottom) / Math.max(y1 - y0, 1));
    const sx = Math.max(1, Math.min(1.9, across / k));  // khung ngang: giãn thêm theo chiều ngang cho hết chỗ
    return { k, sx, x: width / 2 - ((x0 + x1) / 2) * k * sx,
             y: top + (height - top - bottom) / 2 - ((y0 + y1) / 2) * k, manual: false };
  }

  function renderTools(hidden, edgeCount, labelAll) {
    const wide = panes.classList.contains("wide");
    tools.replaceChildren(...[
      el("button", {
        type: "button", class: "arrange", title: wide ? "Danh sách, đồ thị và bằng chứng nằm cạnh nhau" : "Đồ thị chiếm cả hàng trên",
        onclick: () => {
          panes.classList.toggle("wide", !wide);
          try { localStorage.setItem("ws-layout", wide ? "columns" : "wide"); } catch { /* trình duyệt chặn lưu */ }
          state.camera = null;
          renderMap();
        },
      }, wide ? "Xếp ba cột" : "Đồ thị rộng"),
      el("button", { type: "button", onclick: () => { state.camera = null; renderMap(); } }, "Vừa khung"),
      el("button", {
        type: "button", "aria-pressed": labelAll ? "true" : "false",
        title: edgeCount > LABEL_ALL ? "Nhiều cạnh: mặc định chỉ ghi tên cạnh đang chọn hoặc đang trỏ chuột" : null,
        onclick: () => { state.labels = !labelAll; renderMap(); },
      }, "Tên mọi cạnh"),
      hidden ? el("button", {
        type: "button", class: "grow",
        onclick: () => { state.cap += NODE_STEP; state.camera = null; render(); },
      }, `Hiện thêm (${hidden} dòng chưa vẽ)`) : null].filter(Boolean));
  }

  function renderLegend(ids, relations) {
    const types = [...new Set(ids.map((id) => view.nodes[id].type))];
    legend.replaceChildren(
      el("p", { class: "kinds" },
        ...types.map((type) => el("span", { class: `t-${type}` }, el("span", { class: "dot" }), typeName(type))),
        el("span", {}, el("span", { class: "dot big" }), "node xuất phát")),
      el("p", { class: "relations" }, ...relations.map(([label, color, code, n]) =>
        el("span", { title: `${code}: ${n} cạnh` },
          el("span", { class: "swatch", style: `background:${color}` }), `${label} (${n})`))));
  }

  // kéo nền để di chuyển, cuộn để phóng to quanh con trỏ
  board.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || !state.camera || event.target.closest(".hit")) return;
    const from = { x: event.clientX, y: event.clientY, cx: state.camera.x, cy: state.camera.y };
    board.setPointerCapture(event.pointerId);
    board.classList.add("panning");
    const move = (e) => {
      state.camera.x = from.cx + e.clientX - from.x;
      state.camera.y = from.cy + e.clientY - from.y;
      state.camera.manual = true;
      board.wsCamera?.();
    };
    const up = () => {
      board.classList.remove("panning");
      board.removeEventListener("pointermove", move);
      board.removeEventListener("pointerup", up);
    };
    board.addEventListener("pointermove", move);
    board.addEventListener("pointerup", up);
  });
  board.addEventListener("wheel", (event) => {
    if (!state.camera) return;
    event.preventDefault();
    const box = board.getBoundingClientRect();
    const px = event.clientX - box.left, py = event.clientY - box.top;
    const k = Math.min(6, Math.max(0.1, state.camera.k * Math.exp(-event.deltaY * 0.0015)));
    state.camera.x = px - ((px - state.camera.x) * k) / state.camera.k;
    state.camera.y = py - ((py - state.camera.y) * k) / state.camera.k;
    state.camera.k = k;
    state.camera.manual = true;
    board.wsCamera?.();
  }, { passive: false });

  // tách thêm các đoạn trùng chữ đang lọc để tô như từ đang hỏi
  function pieces([text, kind]) {
    const wanted = state.query.trim().normalize("NFC");
    if (!wanted || kind === "q") return [[text, kind]];
    const pattern = new RegExp(`(${wanted.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "giu");
    return text.split(pattern).filter(Boolean).map((part) => [part, fold(part) === fold(wanted) ? "q" : kind]);
  }

  const endName = (id) => el("b", { class: `end t-${view.nodes[id].type}` }, view.nodes[id].name);

  function renderEdge(id) {
    const edge = view.edges[id];
    const facts = edge.facts.map(([label, value]) => el("li", {}, el("span", {}, label), value));
    if (ROLE_RELATIONS.has(edge.relation) && !edge.facts.some(([label]) => label === "Chức vụ")) {
      facts.push(el("li", { class: "missing" }, "Cạnh này không ghi chức vụ"));
    }
    return el("article", { class: "edge" },
      el("p", { class: "statement" }, endName(edge.source), ` ${edge.label} `, endName(edge.target)),
      el("p", { class: "tech" }, el("code", {}, edge.relation),
        edge.confidence === null ? null : el("span", {}, `độ tin cậy ${decimal(edge.confidence)}`),
        el("span", {}, `${edge.evidence.length} câu bằng chứng`)),
      facts.length ? el("ul", { class: "facts" }, facts) : null,
      edge.conflicts.map(([label, value]) => el("p", { class: "conflict" }, `Bằng chứng khác ghi ${label.toLowerCase()}: ${value}`)),
      edge.evidence.map((quote) => el("figure", {},
        el("blockquote", {}, quote.segments.flatMap(pieces).map(([text, kind]) =>
          kind === "s" ? el("span", { class: `name t-${view.nodes[edge.source].type}` }, text)
            : kind === "t" ? el("span", { class: `name t-${view.nodes[edge.target].type}` }, text)
              : kind === "q" ? el("mark", {}, text)
                : kind === "r" ? el("span", { class: "role", title: "Giá trị này được ghi trên cạnh" }, text)
                  : text)),
        el("figcaption", {},
          el("button", {
            type: "button", class: "record", title: `Chép mã bản ghi ${quote.record}`,
            onclick: (event) => {
              navigator.clipboard?.writeText(quote.record);
              event.target.textContent = "Đã chép mã";
            },
          }, `Bản ghi ${quote.record.slice(0, 8)}`),
          el("span", {}, `trường ${quote.field}`),
          el("span", {}, quote.method),
          el("span", {}, decimal(quote.confidence))))));
  }

  function renderProof() {
    proof.replaceChildren();
    const item = current();
    if (!item) {
      proof.append(el("p", { class: "empty" }, "Chọn một dòng hoặc một đường nối để đọc câu bằng chứng."));
      return;
    }
    const node = view.nodes[item.node];
    proof.append(el("header", { class: `t-${node.type}` },
      el("h2", {}, node.name),
      el("p", {}, typeName(node.type), node.aliases.length ? `, còn viết: ${node.aliases.slice(0, 4).join("; ")}` : ""),
      el("button", { type: "button", class: "go", onclick: () => setTriggerValue("open", item.node) }, "Xem quan hệ quanh node này")));
    const ids = state.edge ? [state.edge] : item.edges;
    if (state.edge && item.edges.length > 1) {
      proof.append(el("button", { type: "button", class: "more", onclick: () => select(item.slot) },
        `Xem cả ${item.edges.length} cạnh của dòng này`));
    }
    for (const id of ids) proof.append(renderEdge(id));
  }

  function render() {
    shown = visibleItems();
    if (!shown.some((item) => item.slot === state.item)) {
      state.item = shown.length ? shown[0].slot : null;
      state.edge = null;
    }
    count.textContent = shown.length === view.items.length
      ? `${view.items.length} ${view.grouped ? "node liên quan" : "kết quả"}`
      : `${shown.length} trong ${view.items.length} dòng khớp`;
    renderList();
    renderProof();
    proof.scrollTop = 0;
    renderMap();
  }

  list.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const at = shown.findIndex((item) => item.slot === state.item);
    const next = shown[Math.max(0, Math.min(shown.length - 1, at + (event.key === "ArrowDown" ? 1 : -1)))];
    if (next) {
      select(next.slot);
      list.querySelector('[aria-current="true"]')?.focus();
    }
  });

  render();
  // khung đổi cỡ: vừa khung lại nếu người dùng chưa tự phóng hay kéo
  const refit = new ResizeObserver(() => { if (!state.camera?.manual) { state.camera = null; renderMap(); } });
  refit.observe(map);
  return () => refit.disconnect();
}
