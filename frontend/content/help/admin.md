# Admin guide

## Users

Search by name or email. Filter by role, account status, and trial. Results appear in a table.

Each row shows the current trial, such as "Trial: 14 days left, 20 applications left" or "No trial". An admin sets trial days and trial applications, then presses Save trial. A confirmation appears after the save. End trial clears the trial.

Disable or enable an account, reset a password, or reset MFA. A password reset shows a temporary password once.

Each user shows a role badge. An admin changes the role with the User / Support / Admin selector and confirms the change.

Support can search users, open a user record, reset a password, reset MFA, open Billing admin, view billing settings, list invoices, export the invoice CSV, and mark an invoice paid or disputed.

Support cannot change roles, disable or enable an account, grant a trial, change billing settings, create invoices for people already marked hired, waive or discount an invoice, open System, manage agents, or read the admin activity log.

## Agents

Only an admin can open Agents. Create an agent, give it a name such as a Grok Bot, and copy the instruction block. The token is shown once.

The list shows Connected, Waiting, Paused, or Revoked, the last check-in, and how many packets were claimed, applied, or failed. Pause, resume, regenerate, or revoke an agent from the same page. Send test packet creates a practice packet that agent can claim.

By default an agent serves every user who turned on auto-apply and accepted the terms. You can limit it to selected users or boards. Leave both lists empty to keep the default.

Agents never receive job-site passwords. Packets include the resolved employer apply URL when the public listing exposes Greenhouse, Lever, Ashby, or a Workday guest apply page.

## Boards

Board health shows each board's last check, last error, login check, and selector check. An admin can disable a board, set hourly and daily apply limits, and choose whether workers honor robots.txt and board terms. A board pauses itself after three failed health checks. Users can also put a board or company on a do-not-apply list.

## Billing

Set a flat fee or a percent of first-month salary, the grace period, optional installments, and the Venmo or Zelle destination. Users see those payment details on their invoices. Mark an invoice paid after the payment arrives. Support can mark paid or disputed. Only an admin can waive or discount.

## System

The System page shows version, commit, and whether the AI provider is the mock or a live key. Keep live keys out of screenshots and logs.
