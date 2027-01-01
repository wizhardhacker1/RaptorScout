# Getting started

SierraX-RaptorScout finds roles, prepares application materials, and waits for your approval before anything is submitted.

## First login

1. Register or sign in.
2. If an admin gave you a temporary password, change it before continuing.
3. Set up multi-factor authentication. Onboarding stays locked until MFA is on.

## Onboarding

1. Upload a text PDF or DOCX resume. The parse fills empty resume fields and does not replace fields you already entered.
2. Open My Profile. That page is the only place for the resume, target roles, location and work setting, assessment, and job-search settings.
3. Add one or more target roles. Discovery searches each role, and each application card shows which role matched.
4. Save location once. Street address is not stored.
5. Discovery can run after onboarding. You can also start it later from Applications.

Resume and Preferences links open My Profile.

## Resume upload

The file is parsed in a separate process with time and memory limits. Readable text becomes the draft headline, summary, skills, and education when those facts are present. Binary or unreadable output is not stored.

## Integrations

Open Integrations and choose a service. Each card lists only the fields that service uses. Secrets are encrypted and are not shown again. Use Test connection after saving.

## AI setup

AI is the first card on Integrations. It powers resume drafting, job-match explanations, tailored materials, and suggested answers. Pick a provider, paste the key, choose a model, save, then press Test.

- xAI is the default. The default model is `grok-4-1-fast-non-reasoning`.
- OpenAI and Anthropic use their own keys and model lists.
- A generic OpenAI-compatible endpoint needs the HTTPS base URL as well as the key and model.
- Agents are created by an administrator. Users cannot create agent tokens. RaptorScout does not store job-site passwords.

In development and CI, Test uses a mock and does not call a paid model or spend tokens. On a live install, Test asks the provider for its model list with your saved key and does not send a completion. The AI card shows Connected or the reason the test failed. The key is encrypted and is never shown again.

Status reads Connected, Not configured, or Error with the reason from the last test.

Job boards such as Adzuna need their own credentials. SMTP needs host, port, security, and a from address. Username and password are optional.

## Discover jobs and approve submissions

Applications shows match scores. Some roles wait in Action Required for quality review. Open the card, read the materials, and approve only when the resume and cover letter match your record.

## Pipeline statuses

Queued, Submitted, Viewed, Action Required, Interview, Offer, Hired, Rejected, and Withdrawn. Status changes follow that order. Hired is available after Offer.

## Billing

If the operator turns billing on, you accept the pay-after-hire terms during onboarding. An invoice is created after a hire is recorded. Pay with the Venmo or Zelle details on the invoice, then mark the payment as sent.
