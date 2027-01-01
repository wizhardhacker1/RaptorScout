# How it works

## Matching

Each discovered job is scored against your target titles, skills, location, and salary floor. A resume with no skills scores the skills portion as missing.

## Materials

For a matched role, the app builds a tailored resume and a cover letter from the uploaded resume and the resume builder. Builder edits win when both exist. It reorders skills and experience for the job and does not add employers, dates, or degrees that are not in the source resume. The materials page names the source that was used. The PDF contains the resume and, when present, the cover letter.

## Review

Quality checks compare the tailored materials with the master resume. A failed check holds the application in Action Required until you approve or the issue is fixed.

## Apply

Auto-apply stays off until you turn it on. CAPTCHA or an unsupported form stops the submission and marks Action Required. The app does not solve CAPTCHAs.

When a job was found on LinkedIn, Indeed, Monster, or another aggregator, RaptorScout looks for the employer's own posting. If Greenhouse, Lever, Ashby, or a Workday guest apply page is available, the card says Applying via that site (employer site) and the application goes there without an aggregator login. If the job can only be submitted after signing in on the aggregator, the status is Needs login (extension coming). Those jobs are left out of auto-apply and are not marked failed. A browser extension for that case is planned and is not included yet.

## Notifications

Email and SMS use the SMTP or SMS integration when those are configured. Otherwise alerts stay in the app.
