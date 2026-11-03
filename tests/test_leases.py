import threading
import time

from app.leases import LeaseHeartbeat, LeaseLostError


def test_heartbeat_detects_lost_lease():
    attempted = threading.Event()
    heartbeat = LeaseHeartbeat(lambda: attempted.set() and False, lease_seconds=1)
    try:
        with heartbeat:
            assert attempted.wait(timeout=2)
    except LeaseLostError:
        return
    raise AssertionError("Un heartbeat rechazado debe invalidar el fencing local.")


def test_heartbeat_renews_while_external_work_runs():
    renewals = []
    heartbeat = LeaseHeartbeat(lambda: renewals.append(time.monotonic()) or True, lease_seconds=1)
    with heartbeat:
        time.sleep(1.1)
    assert renewals
