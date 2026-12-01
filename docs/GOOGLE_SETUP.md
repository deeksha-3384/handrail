# Google setup for Handrail

Handrail uses Google OAuth 2.0 in Testing mode. No Google account is needed
when `MOCK_MODE=true`; this guide is only for real Gmail and Calendar.

## Scopes (minimum only)

| Scope | Why |
|---|---|
| `https://www.googleapis.com/auth/gmail.readonly` | read messages |
| `https://www.googleapis.com/auth/gmail.compose` | create and delete drafts, send |
| `https://www.googleapis.com/auth/calendar.events` | create, read, update, delete events |

Open item: `insert_message` (Arena injection into the sandbox inbox) needs
`https://www.googleapis.com/auth/gmail.insert`, which is not in the list above.
Until the team decides, the Arena uses the mock inbox adapter. If the scope is
added, add it in both the consent screen and the backend OAuth start.

## 1. Google Cloud project

1. Open https://console.cloud.google.com and create a project (`handrail-hackathon`).
2. APIs & Services > Library: enable **Gmail API** and **Google Calendar API**.

## 2. Consent screen (Google Auth Platform)

1. Branding: app name `Handrail`, support and contact email.
2. Audience: **External**, publishing status **Testing**.
3. Data Access: add only the scopes listed above.
4. Audience > Test users: add every teammate, the sandbox account and the
   judges' accounts. Only listed test users can sign in.

## 3. OAuth client

1. Clients > Create client > **Web application**, name `Handrail local`.
2. Authorized redirect URIs:
   - `http://localhost:8000/v1/auth/google/callback`
   - the deployed backend callback URL, added when the backend is deployed
3. Download the JSON and store it **outside the repository**.
4. Give the client ID and secret to the backend owner privately. Never commit
   them or paste them into chat, issues or screenshots.

## 4. Environment variables

Set these in your local `.env` (never committed):

| Variable | Value |
|---|---|
| `GOOGLE_CLIENT_ID` | from the OAuth client |
| `GOOGLE_CLIENT_SECRET` | from the OAuth client |
| `GOOGLE_REDIRECT_URI` | `http://localhost:8000/v1/auth/google/callback` |
| `SANDBOX_USER_EMAIL` | the dedicated sandbox Google account |
| `MOCK_MODE` | `false` to use real Google |

## 5. Demo account rules

- Use a dedicated sandbox Google account for the demo, never a personal one.
- Use synthetic data only.
- In Testing mode, refresh tokens expire after 7 days. Re-authorize the sandbox
  account shortly before judging (Connect page, then Connect Google).
- To revoke access: Connect page > Disconnect, or
  https://myaccount.google.com/permissions

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| "Access blocked: app not verified" | the account is not in Test users |
| `redirect_uri_mismatch` | the redirect URI in Google differs from `GOOGLE_REDIRECT_URI` |
| Tokens stop working after about a week | re-authorize (Testing mode limit) |
| 403 on insert message | the `gmail.insert` scope was not granted |