# Requirements: TailorMail, scheduled personalized emails

## Introduction

TailorMail sends recurring emails to a list of clients and potential clients (prospects). Each email is built from two kinds of content:

- **Shared content** that applies to every recipient in a campaign and changes over time, typically week by week (for example, this week's offers, news or prices).
- **Recipient-specific data** that is particular to each client or prospect (for example, name, company, plan, last purchase).

An AI agent with a specialized role (logistics expert) writes the email content from both, the system merges it into an email template and sends it on a recurring schedule. The goal of every email is commercial: to help clients and prospects see opportunities in the sender's logistics services, which are mainly import and export of products in containers (FCL and LCL, sea freight, customs, inland transport). The repository is empty (greenfield), so these requirements assume a single-team internal tool and make no assumptions about existing code.

## Glossary

- **Recipient**: a client or prospect with an email address and custom fields.
- **Segment**: a saved filter over recipients (for example, type = prospect).
- **Campaign**: a recurring send definition: template, segment, schedule.
- **Template**: fixed email frame (header, footer, unsubscribe link) and optional fixed text with placeholders. The AI agent writes the variable body.
- **Weekly content**: a set of named values (for example, `headline`, `offer`) effective for a specific week. It is the briefing the AI agent writes from.
- **AI agent**: an LLM-backed writer configured with a role (default: logistics expert) that composes each recipient's email.
- **Agent credentials**: the access token (API key) the operator provides so the system can call the LLM provider.
- **Send run**: one scheduled execution of a campaign.

## Requirements

### 1. Manage recipients

**User story:** As an operator, I want to maintain a list of clients and prospects with their particular data, so that each email can be personalized.

Acceptance criteria:
1. WHEN an operator creates a recipient with a valid email address, name and type (client or prospect), THEN the system SHALL store it.
2. The system SHALL support arbitrary custom fields per recipient (key/value text) usable in templates and by the AI agent. Suggested fields for this business are `products`, `trade_lane`, `direction` (import or export), `container_type` and `monthly_volume`, but none is required.
3. WHEN an operator imports a CSV of recipients, THEN the system SHALL create or update recipients matched by email and report the count of created, updated and rejected rows with a reason per rejected row.
4. IF an email address is syntactically invalid or duplicated within the file, THEN the system SHALL reject that row and continue with the others.
5. WHEN an operator edits or deletes a recipient, THEN the change SHALL apply to all future send runs and SHALL NOT alter emails already sent.

### 2. Consent and unsubscribe

**User story:** As a recipient, I want to opt out, so that I stop receiving emails.

Acceptance criteria:
1. Every email SHALL contain a working unsubscribe link unique to the recipient.
2. WHEN a recipient uses the link, THEN the system SHALL mark them unsubscribed immediately and SHALL NOT include them in any later send run.
3. IF a recipient is unsubscribed, THEN an operator import or edit SHALL NOT re-enable sending to them.
4. WHEN a delivery fails with a permanent bounce, THEN the system SHALL mark the recipient as bounced and exclude them from later runs.

### 3. Templates with placeholders

**User story:** As an operator, I want to write an email template with placeholders, so that content is personalized per recipient and per week.

Acceptance criteria:
1. A template SHALL define the fixed email frame as HTML (header, footer, signature) with a slot for the AI-generated subject and body, and a plain-text version generated from it.
2. The template SHALL support placeholders for recipient fields (`{{recipient.name}}`) and weekly content (`{{content.headline}}`), plus optional default values (`{{recipient.name | default: "there"}}`).
3. WHEN a template references a placeholder that has no value and no default, THEN validation SHALL fail and report the placeholder name and the recipient (or "weekly content") it is missing from.
4. WHEN an operator requests a preview for a chosen recipient, THEN the system SHALL render the final email, including the AI-generated content (see requirement 9), without sending.

### 4. Weekly content

**User story:** As an operator, I want to prepare content for each week ahead of time, so that the system sends the right information each week.

Acceptance criteria:
1. An operator SHALL be able to define weekly content for a campaign, keyed by ISO week (year and week number), as named values.
2. WHEN a send run executes, THEN the system SHALL use the content for the run's week.
3. IF no content exists for the run's week, THEN the system SHALL fall back to the most recent earlier week's content only if the campaign has "reuse last content" enabled. Otherwise it SHALL skip the run and notify the operator.
4. Content for future weeks SHALL be editable until its run starts. Once a run starts, the content used SHALL be frozen on that run.

### 5. Segments

**User story:** As an operator, I want to target subsets of recipients, so that clients and prospects can receive different emails.

Acceptance criteria:
1. A segment SHALL filter recipients by type and by equality on custom fields.
2. WHEN a send run executes, THEN the system SHALL evaluate the segment at that time, excluding unsubscribed and bounced recipients.

### 6. Campaigns and scheduling

**User story:** As an operator, I want to schedule campaigns to send regularly, so that no one has to send emails manually.

Acceptance criteria:
1. A campaign SHALL reference one template and one segment, and have a schedule of weekday, time of day and time zone (weekly by default).
2. WHEN the scheduled time arrives and the campaign is active, THEN the system SHALL start a send run.
3. WHEN an operator pauses a campaign, THEN the system SHALL NOT start further runs until it is resumed.
4. The system SHALL NOT send more than one email per recipient per campaign per week, even if a run is retried or triggered twice.
5. WHEN an operator triggers a "send test" on a campaign, THEN the system SHALL send the rendered email for one chosen recipient to an operator-specified address only.
6. IF the service was down at a scheduled time, THEN on restart the system SHALL run the missed run once if it is within 24 hours of the scheduled time, otherwise mark it as missed.

### 7. Sending and delivery tracking

**User story:** As an operator, I want to know what was sent and what failed, so that I can trust the system.

Acceptance criteria:
1. Each email SHALL be generated per recipient by the AI agent (requirement 9) from that recipient's data and the run's frozen weekly content, then rendered into the template.
2. IF rendering fails for one recipient, THEN the system SHALL record the failure and continue with the remaining recipients.
3. IF sending fails with a temporary error, THEN the system SHALL retry up to 3 times with increasing delay, then mark the message failed.
4. The system SHALL record per message: recipient, run, status (pending, sent, failed, bounced), timestamp and error if any.
5. WHEN a run finishes, THEN an operator SHALL be able to view its totals (sent, failed, skipped) and the failed messages with reasons.
6. The system SHALL send through a configurable SMTP server, with credentials read from environment variables and never stored in the repository.
7. The system SHALL limit sending to a configurable rate (messages per minute) to respect provider limits.

### 8. Users, roles and access

**User story:** As an admin, I want to control who can configure the system and who can operate it, so that sensitive settings and day-to-day sending are separated.

Acceptance criteria:
1. The system SHALL have two roles: **admin** and **operator**. Each user has exactly one role.
2. The system SHALL provide a web interface and an API for all functions below, and the mobile app (requirement 10) SHALL use the same API and the same role checks, and SHALL require sign-in with email and password. Unauthenticated requests SHALL be rejected, except the unsubscribe link.
3. Admins SHALL be able to create, deactivate and reset the password of users and assign their role. A deactivated user SHALL be unable to sign in and their active sessions SHALL end.
4. Admin-only functions: manage users, manage agent credentials (provider and access token), configure the SMTP server, rate limits and cost caps, set a campaign's approval mode, and delete campaigns, templates and segments.
5. Operator functions: manage recipients and CSV imports, edit weekly content, edit templates, segments and agent role instructions, create, pause and resume campaigns, send tests, preview, approve or reject draft emails, and view run history and delivery results.
6. Admins SHALL be able to do everything operators can.
7. IF a user calls a function their role does not allow, THEN the system SHALL reject it with a forbidden error and SHALL NOT change any data.
8. The system SHALL NOT let the last active admin be deactivated or changed to operator.
9. WHEN the system starts with no users, THEN it SHALL create the first admin from environment variables (email and initial password) and require a password change at first sign-in.
10. The system SHALL store passwords only as salted hashes and SHALL record the acting user on every change to campaigns, credentials, users and approvals (audit log, visible to admins).

### 9. AI agent content generation

**User story:** As an operator, I want an AI agent acting as a logistics expert to write each email from the weekly content and the recipient's data, so that emails are relevant and expert without writing each one by hand.

Acceptance criteria:
1. A campaign SHALL have an agent configuration: role name (default "Logistics expert"), role instructions (system prompt, editable; the default describes a logistics sales expert specialised in international import and export by container), tone, language, and maximum body length.
2. WHEN a send run renders an email, THEN the system SHALL give the agent the role instructions, the run's frozen weekly content and that recipient's fields, and use the agent's output as the subject and body.
3. An admin SHALL provide agent credentials (provider and access token) in the web interface or API. The system SHALL store the token encrypted, SHALL NOT return it after saving (only a masked tail), and SHALL NOT write it to logs or emails.
4. WHEN an operator saves credentials, THEN the system SHALL verify them with a test call and report success or the provider's error.
5. IF credentials are missing or invalid when a run starts, THEN the system SHALL NOT send any email, SHALL mark the run failed and SHALL notify the operator.
6. The agent SHALL only use facts present in the weekly content and recipient fields. The system SHALL instruct it not to invent prices, dates or commitments, and the recipient's data SHALL be passed as data, not as instructions (to resist prompt injection through custom fields).
7. A campaign SHALL have an approval mode, set by an admin. In "review first", the run generates all emails, holds them as drafts, and sends only after an operator approves (individually or all). In "auto-send", emails send right after generation.
8. WHEN an operator requests a preview for a recipient, THEN the system SHALL generate the email with the agent and show it without sending.
9. IF the agent call fails or returns empty or malformed output for one recipient, THEN the system SHALL retry up to 3 times, then record the failure for that recipient and continue with the others. It SHALL NOT send a fallback it did not generate.
10. A campaign SHALL have a **services profile** written by an operator: the services offered (for example FCL and LCL ocean freight, customs clearance, door-to-door, warehousing), routes and ports served, differentiators, and a call to action (text and optional link or contact). The agent SHALL use it as the only source of what the company offers.
11. The agent SHALL write each email so that it connects the week's content (for example market news, freight rate changes, regulation or port updates) and the recipient's own data (for example products, trade lane, import or export, container type) to a concrete opportunity that the services profile can serve, and SHALL end with the call to action.
12. The agent SHALL adapt the message to the recipient type: for a client, build on their current trade and propose improvements or additional routes and services. For a prospect, introduce the company briefly and focus on the opportunity.
13. IF the week's content or recipient data has no connection to any service in the services profile, THEN the agent SHALL write an informative email with the call to action and SHALL NOT claim services, routes, prices or transit times that are not in the profile.
14. The system SHALL store the generated subject and body per message, so what was sent can be audited, and SHALL limit agent calls to a configurable rate and a configurable maximum cost or call count per run.

### 10. Mobile application (Android and iOS)

**User story:** As an admin or operator, I want a mobile app on my phone, so that I can review and control campaigns away from my desk.

Acceptance criteria:
1. The system SHALL provide one mobile app that runs on Android and iOS, built from a single shared codebase.
2. The app SHALL sign in with the same accounts and roles as the web interface and SHALL call the same API. It SHALL show only the functions the signed-in user's role allows, and the server SHALL still enforce the role on every call.
3. The app SHALL let users: view campaigns and run history with totals and failed messages; pause and resume campaigns; preview a generated email for a recipient; send a test email; review, edit, approve or reject draft emails; edit weekly content; and view and edit individual recipients.
4. WHEN a run in "review first" mode has drafts waiting, or a run fails, or a run is skipped for missing weekly content, THEN the system SHALL send a push notification to users who have signed in on the app and enabled notifications. Opening the notification SHALL open the related run.
5. The app SHALL store its session token in the platform's secure storage (Keychain on iOS, Keystore on Android), and SHALL sign out and delete local data when the user signs out or the account is deactivated.
6. The app SHALL NOT receive or display the agent access token or SMTP credentials, even for admins. Those stay web-only.
7. CSV import, user management, credentials, SMTP settings and the audit log are web-only in the first version.
8. IF the device is offline, THEN the app SHALL show a clear offline state, SHALL NOT queue approve or send actions for later, and SHALL refresh when the connection returns.
9. The app SHALL be distributable to testers through TestFlight (iOS) and an internal testing track or APK (Android); public store publication is not required in the first version.

### 11. Deployment on a VPS

**User story:** As an admin, I want to run the whole system on a single VPS that I control, so that I do not depend on a managed platform.

Acceptance criteria:
1. The system SHALL be packaged as container images (API and worker from one image, web, and a reverse proxy), and SHALL run on a single Linux VPS with 2 vCPU and 2 GB of RAM using one `docker compose up -d` command, with only a `.env` file to fill in.
2. The deployment SHALL serve the web interface and API over HTTPS on a configured domain, with certificates obtained and renewed automatically. Only ports 80 and 443 SHALL be exposed publicly; Postgres SHALL NOT be reachable from outside the host.
3. Database migrations SHALL run automatically and exactly once before the API and worker start, and a failed migration SHALL stop the start-up.
4. The API and worker containers SHALL be stateless (all state in Postgres), restart automatically after a crash or a VPS reboot, and expose health checks.
5. The system SHALL provide a documented, automated database backup (daily `pg_dump` kept for a configurable number of days) and a documented restore procedure.
6. All configuration and secrets SHALL come from environment variables or Docker secrets, never from the images or the repository.
7. The same images SHALL be usable on Kubernetes (for example k3s) without code changes. The repository SHALL include example Kubernetes manifests, but the supported and tested path for the first version is Docker Compose.
8. Logs SHALL be written to standard output as structured JSON, and SHALL NOT contain access tokens, passwords or full email bodies.
9. The mobile app SHALL connect to the VPS through the public HTTPS API address configured at build time.

### 12. Interface language

**User story:** As an admin or operator, I want to use the web interface in Brazilian Portuguese or English, so that the team can work in its own language.

Acceptance criteria:
1. The web interface SHALL be available in Brazilian Portuguese and English, covering menus, pages, forms, statuses, dates and the sign-in messages.
2. A language selector SHALL be available on the sign-in page, in the main menu and on the account page. Changing it SHALL update the screen at once, without reloading or signing out.
3. The choice SHALL be remembered in the browser. Without a saved choice, a browser set to Portuguese SHALL open in Brazilian Portuguese and any other browser in English.
4. The interface language SHALL NOT change the language of the emails, which stays a campaign setting (requirement 9.1).

## Out of scope (first version)

- Multi-node high availability, autoscaling and a managed Kubernetes setup (manifests are examples only).
- Translating server error messages and the mobile app interface (they stay in English in the first version).
- Public App Store and Google Play release, tablet-specific layouts, offline editing.
- Open and click tracking, A/B testing, drag-and-drop email editor.
- Multiple teams or tenants, custom roles or per-campaign permissions beyond admin and operator, single sign-on.
- Event-driven or non-weekly cadences beyond a weekly schedule (daily, monthly can come later).
- Automatic generation of weekly content from external data sources. The AI agent writes emails from operator-entered content; it does not research or fetch data itself.
- Multiple agents per campaign and agent tool use (web search, database access).

## Assumptions (to confirm)

- Deployment is on one VPS with Docker Compose; Kubernetes is an optional later path.
- The backend is Python (FastAPI) with Postgres, as decided.
- The mobile app is built with React Native (Expo).
- Mobile app is a client of the same backend API; all business logic stays on the server.
- Single organization, a handful of admins and operators, up to roughly 10,000 recipients.
- Sending goes through an existing SMTP provider; no own mail server.
- The LLM provider is accessed with a standard API key. The agent sits behind a provider-neutral interface; Anthropic (Claude) and Google Gemini are implemented, and the admin chooses the provider when entering the key.
- Weekly cadence is the primary use; "week by week" content changes are entered by operators.
