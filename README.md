# Banklink Python SDK

Official Python SDK (0.7.0) for the [Banklink](https://banklink.co.za) Open Finance API. Fetch data from South African bank accounts with v1 or with customer-held keys in v2.

## Install

```bash
pip install banklink
```

## v2 with customer-held keys

Use `banklink` 0.3.0 or later, Python 3.9 or later, and Node.js 22 or later on
`PATH`. The Python client runs the bundled ceremony locally. No npm install is
needed. The v1 clients `Banklink` and `AsyncBanklink` only need Python and httpx.

To test against synthetic data, install `banklink` 0.4.0 or later from
[PyPI](https://pypi.org/project/banklink/) and enable v2 on a test API key.
Follow the [Python sandbox example](https://docs.banklink.co.za/v2/python#try-the-sandbox).

For live data, turn on v2 for a live API key in the Banklink dashboard. Use
`BanklinkV2` to fetch once with a temporary key:

```python
import os
from banklink import BanklinkV2, JobOptions

with BanklinkV2(api_key=os.environ["BANKLINK_API_KEY"]) as client:
    result = client.profiles.sync_once(
        bank="fnb",
        fields=collect_bank_login_privately(),
        options=JobOptions(on_otp=collect_otp_privately, on_status=show_progress),
    )
```

Implement the login, one-time PIN and progress functions in your application.
For a saved connection, back up a seed before registering it with
`client.keys.init(seed)`. Relink with `client.profiles.create()` or
`client.link_requests.create()`. Load the seed as `key` for later refreshes.

From 0.5.0, saved hosted links fetch transactions during sign-in by default.
The first fetch and later refreshes respect the accounts selected on the hosted page.
A bank without account choice returns all accounts.
Collect the first batch within 24 hours of completion. If the call fails on the way, call it again.

```python
link = client.link_requests.create(reference="customer-4821", fetch_transactions=True)
# Send link["url"] unchanged and wait for completion.
result = client.link_requests.result(link["id"])
data = result["data"]
profile_id = result["profileId"]
```

Pass `customization="lending_v1"` to use one of your
[link customizations](https://docs.banklink.co.za/v2/hosted-links#customize-the-hosted-page)
for the hosted page; without it, your `default` applies.

Each successful live fetch costs one credit per started ten accounts, or one credit
for all accounts on trial. Call `client.profiles.sync(profile_id)` only for a later
refresh. For setup alone, use
`fetch_transactions=False`. Omit this option for one-time access requests.

If a fetch ends with `transport_error` or `timeout`, it may have finished without you.
`client.profiles.result(error.job_id)["data"]` returns its result again within 15 minutes, without
contacting the bank and without another charge. After `sync_once`, call it before you close the client.

Use the [Python v2 guide](https://docs.banklink.co.za/v2/python) for the full
method reference, progress callbacks and hosted-result collection. The
[migration guide](https://docs.banklink.co.za/v2/migrating) covers recurring fetches.

## v1 quickstart

```python
from banklink import Banklink

client = Banklink(api_key="bl_live_...")

# List all linked accounts
accounts = client.accounts.list()
for account in accounts.data:
    print(account.id, account.bank, account.account_number)

# Fetch a single page of transactions
page = client.transactions.list("acc_123", limit=50)
for txn in page.data:
    print(txn.date, txn.description, txn.amount, txn.direction)

# Auto-paginate through all transactions
for txn in client.transactions.list_auto_paginate("acc_123"):
    print(txn.date, txn.amount)

# Get account balance
balance = client.balances.get("acc_123")
print(balance.balance, balance.currency)

# Trigger an on-demand sync with fresh login details
result = client.accounts.sync("acc_123", credentials=collect_bank_login_privately())
print(f"Synced {result.synced} transactions, skipped {result.skipped}")
```

## Async Support

```python
import asyncio
from banklink import AsyncBanklink

async def main():
    async with AsyncBanklink(api_key="bl_live_...") as client:
        accounts = await client.accounts.list()
        for account in accounts.data:
            print(account.id, account.bank)

        # Async auto-pagination
        async for txn in client.transactions.list_auto_paginate("acc_123"):
            print(txn.date, txn.amount)

asyncio.run(main())
```

## Bank Linking

```python
from banklink import Banklink

client = Banklink(api_key="bl_live_...")

# Initiate a link flow
result = client.link.create(
    bank_id="fnb",
    credentials={"username": "your_username", "password": "your_password"},
    nickname="My FNB Account",
)

print("Linked:", result.profile_id, result.account_number)
```

For Capitec, credentials are `{ "username": account_number }` and each sign-in
needs a QR scan in the Capitec app. Pass an
`on_progress` callback to `link.create` or `accounts.sync`:

```python
def progress(event):
    if event["stage"] == "awaiting_qr_scan":
        show_qr(event["qr"]["image"], event["qr"]["expiresAt"])
    elif event["stage"] == "qr_expired":
        if wants_new_code(event["retryUntil"]):
            client.link.request_qr_retry(event["retryId"])

result = client.link.create(
    bank_id="capitec", credentials={"username": account_number}, on_progress=progress,
)
```

`show_qr` and `wants_new_code` are your UI functions. Retry offers last 15 seconds,
with three codes at most. Async clients also accept async callbacks and expose
`await client.link.request_qr_retry(...)`. Without a progress callback, live
Capitec returns `qr_handoff_required`. The old `submit_otp` method is removed.

## Hosted request links

Live requests need a verified link profile: see
[Verify your organisation](https://banklink.co.za/resources/verify-organisation-link-requests).
Until then they raise `OrgNotVerifiedError`; test keys (`sk_test_`) work straight away.
Live webhook and redirect URLs must be https on your verified domain.

```python
link_request = client.requests.create_link(
    reference="customer-4821",
    bank_id="fnb",
    return_options={"dateFrom": "2026-08-01", "dateTo": "2026-08-31"},
    destinations=[{"type": "webhook", "url": "https://example.co.za/banklink"}],
    save_data=True,
    # Optional. Banklink appends banklink_status and banklink_reference.
    redirect_url="https://example.co.za/onboarding/bank-done",
)

access_request = client.requests.create_access(
    reference="affordability-check-774",
    destinations=[{"type": "webhook", "url": "https://example.co.za/banklink"}],
)

print(link_request.url, access_request.url)
```

## Verify a rental application (enabled workspaces)

In **Verify → Rules**, select the checks, then **Export rules**. Keep that template and the monthly
rent in cents with the application. Use the original registered customer key. A Verify-only key for
this example needs `verify:requests:read`, `verify:results:read` and `verify:results:ack`.
The website creating links can use a separate `verify:requests:create` key and the public customer
key ID. Only send the complete SDK link to the intended applicant.

```python
request = client.verify_requests.create(
    purpose="rental_application", reference=reference, date_from=date_from,
    date_to=date_to, customer_key_id=customer_key_id,
)
# Send request["url"] privately. Keep request["id"] with the application.
```

Use `verify_requests.get` with the request ID to check its status, or `verify_requests.revoke` to cancel a pending request.
Once the API request is completed, save by job ID. In this example `cases.upsert` is your own durable
database operation. The synchronous callback must return None after commit and raise an error if the write fails.

```python
import json

with open("banklink-rental-rules.json") as file:
    template = json.load(file)

def save(record):
    checks = client.verify_requests.evaluate(template, record, rent_cents)
    cases.upsert(record["jobId"], record, template, rent_cents, checks)

client.verify_requests.save_result(request_id, save)
```

The callback receives the opened records, consent, request period and job ID. Treat this as private
data. Evaluation runs locally. Each check returns `meets`, `does_not_meet` or `cant_tell`, with
a reason and note. No decision is made. Evaluate the saved record again without another bank call.
Templates are restricted to the rental purpose and never contain applicant details or a rent amount.

If the write fails, retry `verify_requests.save_result` for the same request within 24 hours of completion.
If a saved job only needs confirmation, call `verify_requests.acknowledge` with its saved job ID.
For separate steps use `collect`, save, then `acknowledge`. The original `result` method still
confirms on opening. Never issue another paid request just to retry saving.

## Verifying webhooks

Every webhook carries a `Banklink-Signature` header signed with your webhook
signing secret (dashboard → Settings → Webhook signing). Verify it against the
**raw** request body before trusting the payload:

```python
from banklink import construct_event, WebhookSignatureError

@app.post("/banklink")
def banklink_webhook():
    try:
        event = construct_event(request.get_data(), request.headers.get("Banklink-Signature"), WEBHOOK_SECRET)
    except WebhookSignatureError:
        return "", 400
    if event["event"] == "access_request.completed":
        ...  # event["reference"], event["transactions"]
    return "", 200
```

`verify_webhook_signature(raw_body, header, secret, tolerance=300)` returns a
bool if you'd rather handle it yourself. Signatures older than the tolerance are
rejected, and either secret is accepted during the 24 hours after a rotation.
Use the `Banklink-Delivery` header to ignore duplicate deliveries.

## Error Handling

```python
from banklink import Banklink, AuthenticationError, NotFoundError, OrgNotVerifiedError, RateLimitError, BanklinkError

client = Banklink(api_key="bl_live_...")

try:
    account = client.accounts.get("acc_does_not_exist")
except AuthenticationError:
    print("Invalid or missing API key")
except NotFoundError:
    print("Account not found")
except RateLimitError:
    print("Rate limit exceeded — back off and retry")
except OrgNotVerifiedError:
    print("Verify your link profile before creating live link requests")
except BanklinkError as e:
    print(f"API error {e.status}: [{e.code}] {e.message}")
```

## Configuration

```python
from banklink import Banklink

client = Banklink(
    api_key="bl_live_...",
    base_url="https://api.banklink.co.za/v1",  # default
    timeout=30.0,                               # seconds, default 30
)
```

Use the context manager to ensure connections are closed:

```python
with Banklink(api_key="bl_live_...") as client:
    accounts = client.accounts.list()
```

## Requirements

- Python 3.9+
- [httpx](https://www.python-httpx.org/) >= 0.24 (installed automatically)

## License

MIT — Copyright (c) 2026 Aurvex Labs
