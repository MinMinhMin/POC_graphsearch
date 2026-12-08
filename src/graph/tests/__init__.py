
# Test không đọc/ghi ngân hàng câu ví dụ thật (out/cache/qbank.jsonl): ngân hàng rỗng, chỉ đọc, trong bộ nhớ; test nào cần thì tự đặt.
from src.graph import qbank as _qbank  # noqa: E402

_qbank.set_default(_qbank.Bank(None, frozen=True))
