"""Policy for the dashboard's "Retry Failures" action.

The button must attempt the failed uploads *now*. It must never clear the
failure records and defer the work to the next scheduled sync: that loses the
failure history and reports success for work that has not happened yet.

This module is Flask-free so the decision logic is testable in isolation.
"""

import logging

logger = logging.getLogger("github_sync")


def request_manual_retry(sync_state, failure_manager, retry_trigger):
    """Decide what to do for a Retry Failures request.

    Returns (payload, http_status). retry_trigger is the callback that starts
    the immediate retry; it returns (started, message).
    """
    if sync_state.is_running:
        return {"ok": False, "message": "Cannot retry while a sync or retry is running."}, 409

    records = failure_manager.get_all_failures()
    if not records:
        return {"ok": False, "message": "No failure records to retry."}, 200

    if retry_trigger is None:
        return {
            "ok": False,
            "message": "Manual retry is not available in this build.",
        }, 503

    try:
        started, message = retry_trigger()
    except Exception as e:
        logger.exception("Could not start the manual retry: %s", e)
        return {"ok": False, "message": f"Could not start retry: {e}"}, 500

    if not started:
        return {"ok": False, "message": message}, 409

    logger.info(
        "Manual retry requested from dashboard for %d failure record(s): %s",
        len(records), message,
    )
    return {"ok": True, "message": message}, 202
