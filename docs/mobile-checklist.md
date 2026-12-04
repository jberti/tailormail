# Mobile app: manual device checklist

Push notifications and secure storage cannot run in CI (Expo push needs a real device and a real project id).
Run this checklist on one iPhone and one Android phone before each release to testers.

Preparation: an API reachable over HTTPS, an admin and an operator account, a campaign in "review first" mode with
weekly content for the current week, and the agent token and SMTP settings configured in the web app.

## Sign-in and session
- [ ] Sign in as the operator. The tabs Campaigns, Runs, Recipients, Alerts and Account appear.
- [ ] Force-quit and reopen the app. You are still signed in (the refresh credential is in Keychain or Keystore).
- [ ] Web app: deactivate the operator. In the app, pull to refresh. The app returns to the sign-in screen and shows no
      cached data after signing in as someone else.
- [ ] Sign in with a temporary password from the web app. The app asks for a new password before anything else.

## Push notifications
- [ ] On first sign-in the app asks for notification permission. Accept.
- [ ] Trigger a run (web app: "Run now" is not available, so wait for the schedule or use a campaign scheduled a few minutes ahead).
      A "Drafts waiting for approval" push arrives while the app is in the background.
- [ ] Tap the notification: the app opens the run screen for that run (also when the app was fully closed).
- [ ] A run with no weekly content sends "Run skipped: no weekly content".
- [ ] Sign out in the app, then trigger another notification: this device receives nothing.

## Review and approval
- [ ] Open the run, open a draft, edit the subject, approve it. The web app shows the edit and the approval.
- [ ] Reject another draft. "Approve all drafts" approves the remaining ones. The run then moves to sending.

## Other actions
- [ ] Campaigns: pause and resume. The web app shows the new status.
- [ ] Campaign detail: pick a recipient, generate a preview, send a test to your own address. Only that address receives it.
- [ ] Weekly content: save next week's content. The current week frozen by a started run cannot be saved.
- [ ] Recipients: search, open one, change the name, save. A bounced or unsubscribed recipient shows a notice.

## Offline
- [ ] Turn on airplane mode. A banner appears, lists still show the last loaded data and every action button is disabled.
- [ ] Turn airplane mode off. The banner disappears and lists refresh.

## Web-only functions
- [ ] The Account tab states that users, credentials, SMTP settings, CSV import and the audit log are web-only. As an admin,
      none of these appear in the app and the app never shows the agent token.
