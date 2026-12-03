"""A2A task states distinguish admission from Graph Worker execution."""

from lib.a2a_http_binding import _task_state


def test_run_queued_before_first_worker_claim_is_submitted():
    assert _task_state("RUNNING", has_attempt=False) == "TASK_STATE_SUBMITTED"


def test_run_with_a_worker_attempt_is_working():
    assert _task_state("RUNNING", has_attempt=True) == "TASK_STATE_WORKING"


def test_graph_terminal_states_keep_their_a2a_projection():
    assert _task_state("SUCCEEDED", has_attempt=False) == "TASK_STATE_COMPLETED"
    assert _task_state("FAILED", has_attempt=True) == "TASK_STATE_FAILED"
