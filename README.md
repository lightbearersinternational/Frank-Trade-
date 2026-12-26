# Frank Trade — Deriv Demo Options Bot

Mobile-first, demo-only Deriv Options prototype. Initial configuration: Synthetic markets, 5-minute contract duration, execution disabled by default.

## Current status

- Mobile dashboard UI: created.
- Secure server-side account lookup: created.
- Demo-only account validation: created.
- Demo WebSocket OTP handshake: created.
- Automated contract execution: intentionally NOT implemented yet.
- Real-money trading: blocked by design.

## Deploy using Vercel Hobby (free tier)

1. Sign in to Vercel using the same GitHub account that can access this repository.
2. Add a new project and import `lightbearersinternational/Frank-Trade-`.
3. Keep the default settings. This project uses static HTML and Vercel serverless functions.
4. In Project Settings → Environment Variables, add:
   - `DERIV_PAT` = your Deriv Personal Access Token.
   - `DERIV_APP_ID` = your Deriv application ID.
5. Apply the variables to Production and Preview, save, then redeploy.
6. Open the deployed URL on your Android phone and tap **Check Deriv connection**.

Never paste your PAT into ChatGPT, GitHub files, the website, browser storage, or screenshots. The PAT belongs only in Vercel's environment-variable settings.

## Safety rules

The API only returns active Options accounts whose `account_type` is exactly `demo`. The demo OTP endpoint re-fetches the account list and rejects any account that is not an active demo account immediately before issuing a WebSocket URL. It additionally verifies that Deriv returned a WebSocket URL on the `/demo` endpoint.

The browser receives only a short-lived demo WebSocket URL, never the PAT. There is no buy-contract endpoint or automatic execution in this starter.

## Official Deriv API references

- Options API overview: https://developers.deriv.com/docs/options/
- Get Options accounts: https://developers.deriv.com/docs/options/get-accounts/
- Generate WebSocket OTP: https://developers.deriv.com/docs/options/websocket/

## Next development stage

After the first secure demo connection is confirmed: add dynamic synthetic symbol discovery, contract availability checks, proposal-only signals, and paper-trade tracking. Only after those tests pass should demo contract buying be considered, with server-side risk limits and explicit user activation.
