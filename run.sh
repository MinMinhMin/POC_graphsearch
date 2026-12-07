#!/usr/bin/env bash
# [graph-query] Chạy Neo4j, nạp dữ liệu và mở giao diện hỏi đáp. Dùng được trên máy có Docker lẫn máy chỉ có Podman:
# script tự chọn engine, mọi lệnh bên dưới giống nhau ở cả hai. Neo4j chạy bằng `run` (không qua compose) vì
# docker-compose 1.x không nói chuyện được với socket của Podman, còn `docker compose` v2 thì cần cài thêm.
#
#   ./run.sh neo4j                 bật Neo4j (tạo container nếu chưa có), chờ tới khi nhận kết nối
#   ./run.sh load [bộ] [--reset]   nạp dữ liệu vào Neo4j. Bộ mặc định: data (dữ liệu thật theo contract: data/ + ontology/ chung, người đã
#                                  gom, có suy giới tính/năm sinh từ data/branch_B.jsonl). Bộ khác: eval/graph/<bộ> (realb: bản chuyển đổi cũ
#                                  của data thật; silver, mockb: bộ mock để hồi quy). Đổi bộ thì thêm --reset.
#   ./run.sh ui                    mở giao diện Streamlit ở cửa sổ này (http://127.0.0.1:8501), Ctrl+C để dừng
#   ./run.sh ui-bg                 như trên nhưng chạy nền, log ở out/streamlit.log
#   ./run.sh ui-stop               dừng giao diện chạy nền
#   ./run.sh all                   neo4j, nạp data nếu database rỗng, rồi ui-bg
#   ./run.sh status                Neo4j và giao diện đang chạy hay không
#   ./run.sh logs [số dòng]        log của Neo4j
#   ./run.sh stop                  dừng Neo4j (dữ liệu giữ trong volume)
#   ./run.sh destroy --yes         XÓA container và toàn bộ dữ liệu Neo4j
#
# Biến môi trường (tùy chọn): ENGINE=docker|podman (ép chọn engine), NEO4J_PASSWORD (mặc định đọc .env, rồi pocgraph123),
# NEO4J_CONTAINER (graph-neo4j), NEO4J_VOLUME (neo4j_data), NEO4J_IMAGE.
#
# Lệnh thô tương đương, nếu không muốn dùng script (thay `docker` bằng `podman` trên máy Podman):
#   docker run -d --name graph-neo4j -p 127.0.0.1:7474:7474 -p 127.0.0.1:7687:7687 \
#          -e NEO4J_AUTH=neo4j/pocgraph123 -v neo4j_data:/data docker.io/library/neo4j:5.26-community
#   docker start graph-neo4j                      # lần sau
#   docker stop graph-neo4j
#   PYTHONUTF8=1 .venv/bin/python -m src.graph load --in eval/graph/mockb --ontology eval/graph/mockb
#   PYTHONUTF8=1 .venv/bin/python -m streamlit run src/ui/app.py
# Máy có Docker và docker compose v2 còn chạy được cả ba dịch vụ trong docker-compose.yml:
#   docker compose up -d neo4j        |  docker compose up --build ui       (giao diện trong container, nạp dữ liệu ở thanh bên)
#
# Mật khẩu chỉ được đặt lúc volume được tạo lần đầu: đổi NEO4J_PASSWORD về sau không đổi mật khẩu trong database cũ
# (xóa bằng `./run.sh destroy --yes` rồi bật lại, hoặc đổi trong Neo4j Browser).
set -euo pipefail
cd "$(dirname "$0")"

NAME="${NEO4J_CONTAINER:-graph-neo4j}"
VOLUME="${NEO4J_VOLUME:-neo4j_data}"
IMAGE="${NEO4J_IMAGE:-docker.io/library/neo4j:5.26-community}"   # tên đầy đủ: Podman không đoán registry
export PYTHONUTF8=1

env_file_value() { grep -E "^$1=" .env 2>/dev/null | head -1 | cut -d= -f2- || true; }
NEO4J_PASSWORD="${NEO4J_PASSWORD:-$(env_file_value NEO4J_PASSWORD)}"
NEO4J_PASSWORD="${NEO4J_PASSWORD:-pocgraph123}"
export NEO4J_PASSWORD

if [ -x .venv/bin/python ]; then PY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe
else PY=python3; fi

pick_engine() {
  if [ -n "${ENGINE:-}" ]; then echo "$ENGINE"; return; fi
  # `docker` trên nhiều máy Podman chỉ là lối tắt tới podman: coi là Podman. Docker thật phải có daemon đang chạy.
  if command -v docker >/dev/null 2>&1 && ! docker --version 2>/dev/null | grep -qi podman && docker info >/dev/null 2>&1; then
    echo docker; return
  fi
  if command -v podman >/dev/null 2>&1; then echo podman; return; fi
  if command -v docker >/dev/null 2>&1; then echo docker; return; fi
  echo ""
}

need_engine() {
  ENGINE="$(pick_engine)"
  if [ -z "$ENGINE" ]; then
    echo "không thấy docker lẫn podman. Cài một trong hai, hoặc chạy Neo4j theo cách khác rồi đặt NEO4J_URI trong .env" >&2
    exit 1
  fi
  if ! "$ENGINE" info >/dev/null 2>&1; then
    echo "$ENGINE có trên máy nhưng chưa dùng được (daemon chưa chạy?). Docker: sudo systemctl start docker" >&2
    exit 1
  fi
}

is_running() { [ "$("$ENGINE" container inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null || echo false)" = true ]; }

wait_neo4j() {
  echo -n "chờ Neo4j nhận kết nối"
  for _ in $(seq 1 60); do
    # mật khẩu truyền qua biến môi trường (chỉ nêu tên biến), không nằm trong dòng lệnh
    if "$ENGINE" exec -e NEO4J_PASSWORD "$NAME" cypher-shell -u neo4j "RETURN 1" >/dev/null 2>&1; then
      echo " xong"
      echo "Bolt: bolt://localhost:7687   Browser: http://localhost:7474 (đăng nhập neo4j / mật khẩu trong .env)"
      return
    fi
    echo -n "."; sleep 2
  done
  echo
  echo "Neo4j chưa sẵn sàng sau 120 giây. Xem: ./run.sh logs" >&2
  exit 1
}

cmd_neo4j() {
  need_engine
  if "$ENGINE" container inspect "$NAME" >/dev/null 2>&1; then
    if is_running; then echo "container $NAME ($ENGINE) đang chạy"; else "$ENGINE" start "$NAME" >/dev/null; echo "đã bật lại $NAME ($ENGINE)"; fi
  else
    echo "tạo container $NAME bằng $ENGINE (lần đầu phải tải image khoảng 600 MB)"
    NEO4J_AUTH="neo4j/$NEO4J_PASSWORD" "$ENGINE" run -d --name "$NAME" \
      -p 127.0.0.1:7474:7474 -p 127.0.0.1:7687:7687 \
      -e NEO4J_AUTH -v "$VOLUME":/data "$IMAGE" >/dev/null
  fi
  wait_neo4j
}

cmd_load() {
  local set="${1:-data}"
  [ "$#" -gt 0 ] && shift
  if [ "$set" = data ]; then
    for f in nodes id_map edges membership persons branch_B; do
      [ -f "data/$f.jsonl" ] || { echo "thiếu data/$f.jsonl (dữ liệu thật gửi tay, xem docs/handoff/graph-query.md mục 2)" >&2; exit 1; }
    done
    "$PY" -m src.graph load --in data --ontology ontology "$@"
    return
  fi
  local dir="eval/graph/$set"
  if [ ! -d "$dir" ]; then echo "không có thư mục $dir (các bộ có sẵn: $(ls eval/graph | grep -v bench | tr '\n' ' '))" >&2; exit 1; fi
  # realb: file *.jsonl không nằm trong git (sinh lại được từ data/, cũng gitignore); chưa có thì dựng trước khi nạp
  if [ "$set" = realb ] && [ ! -f "$dir/nodes.jsonl" ]; then
    if [ ! -f data/edges.jsonl ]; then echo "chưa có $dir/nodes.jsonl và cũng không có data/ để dựng (cần data/edges.jsonl, nodes, id_map, persons, membership, branch_B)" >&2; exit 1; fi
    echo "dựng realb từ data/"
    "$PY" "$dir/make_realb.py"
  fi
  "$PY" -m src.graph load --in "$dir" --ontology "$dir" "$@"
}

ui_pid() { [ -f out/streamlit.pid ] && kill -0 "$(cat out/streamlit.pid)" 2>/dev/null && cat out/streamlit.pid || true; }

cmd_ui() { exec "$PY" -m streamlit run src/ui/app.py; }

cmd_ui_bg() {
  if [ -n "$(ui_pid)" ]; then echo "giao diện đang chạy (pid $(ui_pid)): http://127.0.0.1:8501"; return; fi
  mkdir -p out
  nohup "$PY" -m streamlit run src/ui/app.py >out/streamlit.log 2>&1 &
  echo $! > out/streamlit.pid
  for _ in $(seq 1 30); do
    if (echo > /dev/tcp/127.0.0.1/8501) 2>/dev/null; then echo "giao diện: http://127.0.0.1:8501 (pid $(cat out/streamlit.pid), log out/streamlit.log)"; return; fi
    sleep 1
  done
  echo "Streamlit chưa mở cổng 8501 sau 30 giây. Xem out/streamlit.log" >&2
  exit 1
}

cmd_ui_stop() {
  if [ -n "$(ui_pid)" ]; then kill "$(ui_pid)" && rm -f out/streamlit.pid && echo "đã dừng giao diện"; else echo "giao diện không chạy"; fi
}

cmd_all() {
  cmd_neo4j
  local count
  count="$("$PY" -c "from src.graph.store import Neo4jStore; print(Neo4jStore().read('MATCH (n:Entity) RETURN count(n) AS n')[0]['n'])")"
  if [ "$count" = 0 ]; then echo "database rỗng: nạp data"; cmd_load data; else echo "database đã có $count node, giữ nguyên"; fi
  cmd_ui_bg
}

cmd_status() {
  ENGINE="$(pick_engine)"
  echo "engine: ${ENGINE:-không có}"
  if [ -n "$ENGINE" ] && "$ENGINE" info >/dev/null 2>&1; then
    if "$ENGINE" container inspect "$NAME" >/dev/null 2>&1; then
      echo "Neo4j: $NAME $(is_running && echo đang chạy || echo đã dừng)"
    else
      echo "Neo4j: chưa có container $NAME (chạy ./run.sh neo4j)"
    fi
  fi
  for port in 7687 7474 8501; do
    if (echo > "/dev/tcp/127.0.0.1/$port") 2>/dev/null; then echo "cổng $port: mở"; else echo "cổng $port: đóng"; fi
  done
  [ -n "$(ui_pid)" ] && echo "giao diện chạy nền: pid $(ui_pid)" || true
}

cmd_destroy() {
  if [ "${1:-}" != "--yes" ]; then
    echo "lệnh này XÓA container $NAME và volume $VOLUME (toàn bộ dữ liệu Neo4j). Chạy lại với --yes để xác nhận" >&2
    exit 1
  fi
  need_engine
  "$ENGINE" rm -f "$NAME" >/dev/null 2>&1 || true
  "$ENGINE" volume rm "$VOLUME" >/dev/null 2>&1 || true
  echo "đã xóa $NAME và $VOLUME"
}

usage() { sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }

case "${1:-help}" in
  neo4j)    cmd_neo4j ;;
  load)     shift; cmd_load "$@" ;;
  ui)       cmd_ui ;;
  ui-bg)    cmd_ui_bg ;;
  ui-stop)  cmd_ui_stop ;;
  all)      cmd_all ;;
  status)   cmd_status ;;
  logs)     need_engine; "$ENGINE" logs --tail "${2:-50}" "$NAME" ;;
  stop)     need_engine; "$ENGINE" stop "$NAME" >/dev/null && echo "đã dừng $NAME (dữ liệu còn trong volume $VOLUME)" ;;
  destroy)  shift; cmd_destroy "${1:-}" ;;
  help|-h|--help) usage ;;
  *) echo "lệnh không có: $1" >&2; usage >&2; exit 2 ;;
esac
