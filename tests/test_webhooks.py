import hashlib
import hmac
import json
import time

import pytest

from banklink.webhooks import construct_event, verify_webhook_signature

SECRET = "whsec_test_1234567890"
BODY = json.dumps({"event": "link_request.completed"})


def sign(secret, timestamp=None, body=BODY):
    timestamp = int(time.time()) if timestamp is None else timestamp
    digest = hmac.new(secret.encode(), f"{timestamp}.{body}".encode(), hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def test_accepts_a_recent_signature():
    assert verify_webhook_signature(BODY, sign(SECRET), SECRET)
    assert construct_event(BODY.encode(), sign(SECRET), SECRET)["event"] == "link_request.completed"


def test_refuses_wrong_secret_changed_body_old_timestamp_and_missing_header():
    assert not verify_webhook_signature(BODY, sign("whsec_other"), SECRET)
    assert not verify_webhook_signature(BODY + " ", sign(SECRET), SECRET)
    assert not verify_webhook_signature(BODY, sign(SECRET, int(time.time()) - 301), SECRET)
    for header in (None, "", "t=abc", f"t={int(time.time())}"):
        assert not verify_webhook_signature(BODY, header, SECRET)


@pytest.mark.parametrize("empty", ["", "  ", None])
def test_an_empty_secret_is_an_error_never_a_pass(empty):
    with pytest.raises(ValueError):
        verify_webhook_signature(BODY, sign(""), empty)
    with pytest.raises(ValueError):
        construct_event(BODY, sign(""), empty)
