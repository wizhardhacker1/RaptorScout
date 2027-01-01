# Agents

Users cannot create agent tokens. An administrator creates and names each agent on the Agents page.

RaptorScout does not store passwords for Monster, Indeed, LinkedIn, or other job sites, and it does not log into those sites.

## What an admin agent can do

The agent receives application packets only for users who turned on auto-apply and accepted the current terms. Each packet includes the job link, the resolved employer apply URL when one was found, the ATS type, form field names, the tailored resume, the cover letter, and drafted answers.

Jobs that can only be submitted after a login on the aggregator stay in Needs login (extension coming). They are not auto-applied and they are not marked failed.

## Browser extension

A browser extension for login-only aggregator sites is planned. It is not part of this release.

## Packet API

The administrator copies a one-time instruction block when the agent is created. The agent signs every request:

- `x-rs-agent-id`: token id
- `x-rs-timestamp`: Unix time in milliseconds
- `x-rs-signature`: `sha256=` plus hex HMAC-SHA256 of `timestamp + "." + body`

A signature works once. The timestamp must be within 5 minutes.

`POST /api/agent/claim` returns the next packet and claims it. Claiming again returns the same packet. `POST /api/agent/result` reports `applied`, `failed`, `action_required`, `viewed`, `interview`, `offer`, `hired`, or `rejected`.

Paused or revoked agents cannot fetch packets. Support cannot manage agents.
