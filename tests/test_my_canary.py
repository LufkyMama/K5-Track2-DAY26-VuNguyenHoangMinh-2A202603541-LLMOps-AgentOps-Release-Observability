"""Bonus B1 — Test riêng cho StickyRouter (session-sticky canary routing & controlled drain)."""

import pytest

from lab.canary import StickyRouter


def _find_session_in_bucket_range(router: StickyRouter, low: int, high: int) -> str:
    """Tìm một session_id có bucket nằm trong [low, high)."""
    for i in range(10_000):
        sid = f"ticket-sess-{i}"
        if low <= router.bucket(sid) < high:
            return sid
    raise AssertionError(f"Không tìm được session trong khoảng bucket [{low}, {high})")


def test_sticky_across_percent_changes():
    """Tăng tỉ lệ canary 5% -> 25% -> 50% (hoặc giảm về 5%) không được đổi bundle của session đang mở.

    Nếu `assign` chỉ tính `bucket(session_id) < canary_percent` ở mỗi lượt mà không lưu cohort,
    session có bucket trong [5, 25) sẽ bị nhảy từ 'stable' sang 'canary' ở lượt thứ 2 -> test này sẽ FAIL.
    """
    router = StickyRouter(salt="logix")

    sid_mid = _find_session_in_bucket_range(router, 5, 25)
    sid_low = _find_session_in_bucket_range(router, 0, 5)

    router.set_percent(5)
    assert router.assign(sid_mid) == "stable"
    assert router.assign(sid_low) == "canary"

    # Tăng canary lên 25% rồi 50%: ticket đang mở ở stable vẫn phải giữ nguyên stable
    router.set_percent(25)
    assert router.assign(sid_mid) == "stable"
    router.set_percent(50)
    assert router.assign(sid_mid) == "stable"

    # Giảm canary về 0%: ticket đang mở ở canary vẫn giữ nguyên canary cho tới khi đóng
    router.set_percent(0)
    assert router.assign(sid_low) == "canary"


def test_abort_drains_inflight_canary_and_routes_new_sessions_to_stable():
    """Khi abort: trả về danh sách canary đang mở đã sắp xếp, giữ nguyên cohort cho lượt tiếp theo,
    và đưa mọi session mới (kể cả bucket = 0) về stable.
    """
    router = StickyRouter(salt="logix")
    router.set_percent(50)

    sessions = [f"sess-{i:03d}" for i in range(40)]
    expected_canary = sorted(s for s in sessions if router.assign(s) == "canary")
    assert expected_canary, "Cần ít nhất một session vào canary ở mức 50%"

    draining = router.abort()
    assert router.aborted is True
    assert router.canary_percent == 0
    assert draining == expected_canary

    # Session canary đang mở vẫn tiếp tục ở canary cho tới khi drain xong (end_session)
    for s in draining:
        assert router.assign(s) == "canary"

    # Mọi session mới mở sau abort (kể cả bucket nhỏ nhất, hoặc dù gọi set_percent lại) đều phải vào stable
    sid_zero = _find_session_in_bucket_range(router, 0, 1) + "-new"
    while router.bucket(sid_zero) >= 5:
        sid_zero += "x"
    router.set_percent(100)
    assert router.assign(sid_zero) == "stable"

    # Sau khi đóng ticket canary, session đó được giải phóng khỏi danh sách assignments
    for s in draining:
        router.end_session(s)
    assert router.abort() == []


def test_end_session_allows_reassignment():
    """Sau khi ticket đóng bằng end_session, session mới được xét lại theo tỉ lệ hiện tại."""
    router = StickyRouter(salt="logix")
    sid = _find_session_in_bucket_range(router, 10, 20)

    router.set_percent(5)
    assert router.assign(sid) == "stable"

    router.end_session(sid)
    router.set_percent(25)
    assert router.assign(sid) == "canary"
