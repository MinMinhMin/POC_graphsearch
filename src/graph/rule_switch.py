"""Công tắc bật/tắt từng luật quyết định (bước 0: đo đạc/ablation).

Mặc định MỌI luật đều BẬT (enabled(rule_id) == True), không làm thay đổi hành vi parser.
Tắt một hoặc nhiều luật bằng:
  - biến môi trường GRAPH_DISABLED_RULES="id1,id2"
  - gọi set_disabled([...]) hoặc context manager with disabled_rules("id1"): ...
"""
from __future__ import annotations

import os
from contextlib import contextmanager

_HOOKS: list = []


def _from_env() -> set[str]:
    raw = os.environ.get("GRAPH_DISABLED_RULES") or ""
    return {item.strip() for item in raw.split(",") if item.strip()}


_DISABLED: set[str] = _from_env()


def register_reset_hook(fn) -> None:
    """Đăng ký hàm xóa bộ nhớ đệm (vd vn_nlp.encode.cache_clear) mỗi khi trạng thái công tắc đổi."""
    if fn not in _HOOKS:
        _HOOKS.append(fn)


def _notify() -> None:
    for fn in _HOOKS:
        fn()


def enabled(rule_id: str) -> bool:
    """True nếu luật `rule_id` đang BẬT (mặc định luôn True trừ khi được tắt tường minh)."""
    return rule_id not in _DISABLED


def disabled() -> frozenset[str]:
    """Tập các luật đang bị tắt."""
    return frozenset(_DISABLED)


def set_disabled(rule_ids) -> None:
    """Đặt lại danh sách luật bị tắt (rỗng = bật lại tất cả)."""
    global _DISABLED
    _DISABLED = {str(r).strip() for r in (rule_ids or ()) if str(r).strip()}
    _notify()


def reset() -> None:
    """Đưa trạng thái công tắc về đúng biến môi trường GRAPH_DISABLED_RULES (mặc định bật tất cả)."""
    set_disabled(_from_env())


@contextmanager
def disabled_rules(*rule_ids):
    """Tắt tạm thời một hoặc nhiều luật trong khối with, khôi phục lại trạng thái cũ khi thoát."""
    prev = set(_DISABLED)
    try:
        flat = []
        for item in rule_ids:
            if isinstance(item, (list, tuple, set, frozenset)):
                flat.extend(item)
            elif item:
                flat.append(item)
        set_disabled(prev | set(flat))
        yield
    finally:
        set_disabled(prev)
