"""Customer-held key operations for Banklink v2."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any, Callable, Mapping, TypedDict

from ._v2_transport import Bridge


class Profile(TypedDict):
    id: str
    bankId: str
    data: Any


@dataclass(frozen=True)
class JobOptions:
    """Parameters sealed into a job and callbacks for interactive sign-in.

    Return True from on_status during qr_expired to request a new code.
    on_otp should collect and return the one-time PIN as a string.
    """

    from_date: str | None = None
    to_date: str | None = None
    accounts: list[str] | None = None
    timeout: float | None = None
    on_status: Callable[[dict[str, Any]], bool | None] | None = None
    on_otp: Callable[[], str] | None = None

    def _payload(self) -> dict[str, Any]:
        return _present(
            fromDate=self.from_date,
            toDate=self.to_date,
            accounts=self.accounts,
            timeoutMs=None if self.timeout is None else _milliseconds(self.timeout),
        )


def _present(**values: Any) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def _milliseconds(seconds: float) -> int:
    milliseconds = int(seconds * 1000)
    if not 0 < milliseconds <= 2_147_483_647:
        raise ValueError("Timeouts and poll intervals must be between 0.001 and 2147483 seconds")
    return milliseconds


class _Resources:
    def __init__(self, bridge: Bridge, group: str) -> None:
        self._bridge = bridge
        self._group = group

    def _call(self, operation: str, *args: Any) -> Any:
        return self._bridge.call(f"{self._group}.{operation}", *args)

    def _job(self, operation: str, *args: Any, options: JobOptions | None = None) -> Any:
        opts = options if options is not None else JobOptions()
        return self._bridge.call(
            f"{self._group}.{operation}", *args,
            job=True, on_status=opts.on_status, on_otp=opts.on_otp,
        )


class CustomerKeys(_Resources):
    @staticmethod
    def generate() -> str:
        """Generate a private seed locally. Back it up before registering."""
        return "blseed_v1_" + secrets.token_urlsafe(32)

    def public_key(self, org_id: str | None = None) -> str:
        """Export a signed public registration for Settings → Customer keys."""
        # The Node client treats omitted org_id as a request to look it up.
        return self._call("publicKey", org_id)

    def init(self, seed: str) -> str:
        """Register a seed's public half and load the seed in this client."""
        return self._call("init", seed)

    def current(self) -> dict[str, Any]:
        return self._call("current")

    def pending(self) -> dict[str, Any] | None:
        return self._call("pending")

    def rotate(
        self, new_seed: str, *, options: JobOptions | None = None, roll_data_keys: bool = False,
    ) -> dict[str, Any]:
        """Re-wrap saved connections. Retry with the same backed-up seed if interrupted."""
        payload = options._payload() if options is not None else {}
        payload["rollDataKeys"] = roll_data_keys
        return self._job("rotate", new_seed, payload, options=options)

    def upgrade_to_post_quantum(self, *, options: JobOptions | None = None) -> dict[str, Any]:
        """Re-wrap saved connections to the post-quantum suite using the existing seed."""
        return self._job(
            "upgradeToPostQuantum", options._payload() if options is not None else {}, options=options,
        )


class Banks(_Resources):
    def list(self) -> list[dict[str, Any]]:
        """List available banks and the login fields to collect."""
        return self._call("list")


class Profiles(_Resources):
    def list(self) -> list[dict[str, Any]]:
        return self._call("list")

    def delete(self, profile_id: str) -> None:
        self._call("delete", profile_id)

    def create(
        self, *, bank: str, fields: Mapping[str, str], nickname: str | None = None,
        options: JobOptions | None = None,
    ) -> Profile:
        """Link a profile with the registered key and decrypt its first result."""
        payload = _present(bank=bank, fields=dict(fields), nickname=nickname)
        if options is not None:
            payload.update(options._payload())
        return self._job("create", payload, options=options)

    def sync_once(
        self, *, bank: str, fields: Mapping[str, str], options: JobOptions | None = None,
    ) -> Any:
        """Fetch once with an ephemeral key. No saved login or customer seed is needed."""
        payload = {"bank": bank, "fields": dict(fields)}
        if options is not None:
            payload.update(options._payload())
        return self._job("syncOnce", payload, options=options)

    def result(self, job_id: str) -> dict[str, Any]:
        """Collect a job's result that never reached you.

        ``job_id`` is on the error that ``sync``, ``verify``, ``sync_once`` or a hosted ``result``
        raised. Contacts no bank and costs nothing. The result is there for 15 minutes after the job
        finished (24 hours for a hosted one), or until it has been opened once. Raises what ended a
        job that has none, and ``job_not_finished`` while it is still running. After ``sync_once``,
        only the client that made the call can open it, before it is closed.
        """
        return self._call("result", job_id)

    def sync(self, profile_id: str, *, options: JobOptions | None = None) -> Any:
        """Authorise and decrypt a fetch with the saved connection's customer key."""
        return self._job("sync", profile_id, options._payload() if options is not None else {}, options=options)

    def verify(self, profile_id: str, *, options: JobOptions | None = None) -> Any:
        """Sign in with a saved connection to verify the login."""
        return self._job("verify", profile_id, options._payload() if options is not None else {}, options=options)


class _HostedResults(_Resources):
    def get(self, request_id: str) -> dict[str, Any]:
        return self._call("get", request_id)

    def result(self, request_id: str) -> dict[str, Any]:
        """Collect and decrypt a completed request's result with its original key.

        Call it again if it fails on the way: the result is there until this has opened it once.
        """
        return self._call("result", request_id)

    def revoke(self, request_id: str) -> None:
        self._call("revoke", request_id)


class HostedRequests(_HostedResults):
    def create(
        self, *, reference: str, bank_id: str | None = None, customer_key_id: str | None = None,
        date_from: str | None = None, date_to: str | None = None, expires_at: str | None = None,
        redirect_url: str | None = None, webhook_url: str | None = None,
        fetch_transactions: bool | None = None, customization: str | None = None, banking_profile: str | None = None,
    ) -> dict[str, Any]:
        """Create a hosted request and return its URL and metadata.

        The URL ends in ``#protocol=v2&kid=ck_...``: the customer key the hosted page
        will lock the login to. Send it unchanged. Pass ``customer_key_id`` for the
        strongest binding. Saved links fetch transactions during sign-in by default.
        Set fetch_transactions=False for a setup-only link. Omit it for one-off access.
        ``customization`` names one of your link customizations (how the hosted page
        looks and reads); omitted, your ``default`` applies.
        """
        return self._call("create", _present(
            reference=reference, bankId=bank_id, customerKeyId=customer_key_id,
            dateFrom=date_from, dateTo=date_to, expiresAt=expires_at,
            redirectUrl=redirect_url, webhookUrl=webhook_url, fetchTransactions=fetch_transactions,
            customization=customization, bankingProfile=banking_profile,
        ))


class VerifyRequests(_HostedResults):
    def collect(self, request_id: str) -> dict[str, Any]:
        """Open the result without confirming delivery."""
        return self._call("collect", request_id)

    def evaluate(self, template: Mapping[str, Any], record: Mapping[str, Any], rent_cents: int | None = None) -> list[dict[str, Any]]:
        """Apply a rental template locally to a collected record. Makes no API call."""
        return self._call("evaluate", dict(template), dict(record), rent_cents)

    def acknowledge(self, job_id: str) -> None:
        """Confirm a durable save. Retry this step alone after a lost response."""
        self._call("acknowledge", job_id)

    def save_result(self, request_id: str, save: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
        """Upsert by jobId in a synchronous callback. Raise if the write fails."""
        record = self.collect(request_id)
        job_id = record["jobId"]
        if save(record) is not None:
            raise ValueError("The save callback must finish synchronously and return None")
        self.acknowledge(job_id)
        return record

    def create(
        self, *, purpose: str, reference: str, date_from: str, date_to: str,
        customer_key_id: str | None = None, expires_at: str | None = None,
    ) -> dict[str, Any]:
        """Request one period for the agreed purpose. Keep review rules in your application."""
        return self._call("create", _present(
            purpose=purpose, reference=reference, dateFrom=date_from, dateTo=date_to,
            customerKeyId=customer_key_id, expiresAt=expires_at,
        ))


class BanklinkV2:
    """Synchronous v2 client. Use a context manager to close its local runtime.

    Timeouts are in seconds. Use one client per concurrent operation.
    """

    def __init__(
        self, api_key: str, *, key: str | None = None,
        base_url: str = "https://api.banklink.co.za/v2", post_quantum: bool = True,
        timeout: float = 240, request_timeout: float = 10, poll_interval: float = 0.25,
        hosted_origin: str | None = None,
    ) -> None:
        # hosted_origin: the hosted page's origin (default https://link.banklink.co.za); hosted
        # request URLs on any other origin are refused. Change it only for a local stack.
        self._bridge = Bridge(_present(
            apiKey=api_key, key=key, baseUrl=base_url, postQuantum=post_quantum, hostedOrigin=hosted_origin,
            timeoutMs=_milliseconds(timeout), requestTimeoutMs=_milliseconds(request_timeout),
            pollIntervalMs=_milliseconds(poll_interval),
        ))
        self.keys = CustomerKeys(self._bridge, "keys")
        self.banks = Banks(self._bridge, "banks")
        self.profiles = Profiles(self._bridge, "profiles")
        self.link_requests = HostedRequests(self._bridge, "linkRequests")
        self.access_requests = HostedRequests(self._bridge, "accessRequests")
        self.verify_requests = VerifyRequests(self._bridge, "verifyRequests")

    def __enter__(self) -> BanklinkV2:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._bridge.close()
