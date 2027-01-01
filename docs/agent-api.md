# Admin agent API

Users cannot create agent tokens. An administrator creates agents at `/api/admin/agents`. The create response includes `token` once.

Agents sign requests with:

- `x-rs-agent-id`
- `x-rs-timestamp` (Unix milliseconds)
- `x-rs-signature` (`sha256=` plus HMAC-SHA256 of `timestamp + "." + body`)

`POST /api/agent/claim` returns the next packet for a user who has auto-apply enabled and accepted the current terms. The packet includes `resolved_apply_url`, `ats_type`, and `form_fields` when the listing resolved to Greenhouse, Lever, Ashby, or Workday guest apply.

`POST /api/agent/result` reports the outcome. Claims and reports are audited with the agent id.

Jobs that need an aggregator login are not served as packets.
