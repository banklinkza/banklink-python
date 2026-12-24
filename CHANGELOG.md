# Changelog

## 0.7.0 — 2026-12-24

- Use `verify_requests.create`, `get` and `revoke` for one-time Verify requests. Use `result` to confirm delivery on opening. Requires a Verify-enabled workspace.
- In Verify-enabled workspaces, `verify_requests.save_result` waits for your application to save a result before confirming delivery. Use `collect` and `acknowledge` for separate steps.
- `verify_requests.evaluate` applies exported rental checks to a collected record locally. Each check returns an answer and an explanation. Decisions remain manual.

## 0.6.0 — 2026-12-24

- A lost reply no longer loses a paid v2 fetch. The client asks the API to keep a finished result and
  confirms it once it has opened it. While a job runs, a status check that fails on the way is
  repeated for about half a minute. Before, the first failure ended the job.
- `profiles.result(job_id)` returns a finished result that never reached you. It contacts no bank and
  costs nothing. You have 15 minutes after the job finished, or 24 hours for a hosted request.
  `job_id` is on every `CeremonyError` raised once a job existed. After `sync_once`, call it before
  you close the client. `link_requests.result(id)` and `access_requests.result(id)` can be called
  again too. Needs an API with `Banklink-Keep-Result`.
- `verify_webhook_signature` and `construct_event` raise `ValueError` when the secret is empty. An
  unset environment variable used to accept webhooks anyone could sign.
- `customization` on `link_requests.create` / `access_requests.create` (v2) and
  `requests.create_link` / `requests.create_access` (v1): the name of one of your link
  customizations, which sets how the hosted page looks and reads. Omitted, your `default`
  applies; an unknown name is `customization_not_found`. `HostedRequest.customization`
  returns the name.
- Test logins `user_one_fails` (one of three accounts can't be read) and `user_password_changed`
  (every fetch after the link fails with `bank_login_failed`).

## 0.5.0 — 2026-12-12

- Saved hosted links now fetch transactions in the same sign-in. Collect the first batch with `link_requests.result(id)`. Use `fetch_transactions=False` for account setup only. Successful live fetches use credits. The bundled v2 runtime is built from `@banklink/sdk` 0.9.0.

## 0.4.0

- Hosted requests: `link_requests.create` / `access_requests.create` (and `get`)
  return a `url` ending in `#protocol=v2&kid=ck_…`, naming the customer key the
  hosted page will lock the login to. Send the URL unchanged. `create` raises
  `KeyMismatchError` (and revokes the new link) if the API answers with a different
  key than the `customer_key_id` you passed.
- v2 sandbox: `BanklinkV2` with a test key (`sk_test_…`) that has the `v2` scope runs every v2 call
  against synthetic data, with the same results, progress events and errors as live. No bank is
  contacted and nothing is billed. Results are sealed to your test customer key and decrypted
  locally, as in live. Built from `@banklink/sdk` 0.8.0.
- With a test key the customer key is derived from the seed under a sandbox label, so a test-key
  client can never unwrap a live saved login. Use a separate seed for test mode all the same.
- With a test key, `profiles.create` and `profiles.sync_once` accept only the sandbox test
  usernames and raise `SandboxLoginOnlyError` before any request otherwise. Every other field
  is replaced with a fixed test value before anything is encrypted.
- Hosted request URLs must be on the hosted page (`hosted_origin`, default
  `https://link.banklink.co.za`) with a token matching the key's mode, or `HostedUrlInvalidError`
  is raised (and a link just created is revoked).

## 0.3.0

- Added the synchronous `BanklinkV2` client for one-off fetches, saved connections,
  hosted requests and customer key management. It runs the bundled ceremony
  locally and requires Node.js 22 or later.
- New v2 customer keys and one-off keys use the post-quantum suite by default.
  Existing classical customer seeds continue to work.
- Kept `BankLink`, `AsyncBankLink` and `BankLinkError` as aliases for the names
  used by the first PyPI release.

- Capitec QR progress for v1 link and manual sync, with an explicit retry within
  15 seconds. The old Capitec OTP method and session token are removed.
- Sync and async progress callbacks consume the streaming response.

## 0.2.0 — 2026-10-01

### Added
- `construct_event()` and `verify_webhook_signature()` to verify the
  `Banklink-Signature` header on webhook deliveries, with replay protection and
  support for both secrets during a rotation. `WebhookSignatureError` is raised
  when verification fails.
- `OrgNotVerifiedError` (HTTP 403, `org_not_verified`), raised when creating a
  live link or access request before your link profile is verified.
- `HostedRequest` gains `kind`, `redirect_url`, `completed_at`, `last_error` and
  `delivery_error`. `requests.create_link()` / `create_access()` accept
  `redirect_url`.

### Fixed
- API errors are parsed from the `{"error": {"code", "message"}}` envelope.
  Previously every error had code `unknown_error` and the raw response body as
  its message.

### Changed
- Live webhook URLs for link and access requests must be https on your verified
  domain (enforced by the API).

## 0.1.0

- Initial release: accounts, transactions, balances, bank linking, hosted link
  and access requests.
