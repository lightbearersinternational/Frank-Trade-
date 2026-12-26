export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "GET") return res.status(405).json({ error: "Method not allowed" });

  const pat = process.env.DERIV_PAT;
  const appId = process.env.DERIV_APP_ID;
  if (!pat || !appId) {
    return res.status(503).json({ connected: false, error: "Server credentials are not configured. Add DERIV_PAT and DERIV_APP_ID in Vercel Environment Variables." });
  }

  try {
    const response = await fetch("https://api.derivws.com/trading/v1/options/accounts", {
      method: "GET",
      headers: {
        "Authorization": `Bearer ${pat}`,
        "Deriv-App-ID": appId,
        "Accept": "application/json"
      }
    });
    const body = await response.json();
    if (!response.ok) {
      return res.status(response.status).json({ connected: false, error: "Deriv account lookup failed. Check the PAT, App ID and trade permission." });
    }

    const raw = Array.isArray(body.data) ? body.data : (body.data ? [body.data] : []);
    const demoAccounts = raw.filter(a => String(a.account_type || "").toLowerCase() === "demo" && String(a.status || "").toLowerCase() === "active");
    if (!demoAccounts.length) {
      return res.status(403).json({ connected: false, error: "No active demo Options account could be verified. Trading remains disabled." });
    }

    return res.status(200).json({
      connected: true,
      mode: "DEMO ONLY",
      accounts: demoAccounts.map(a => ({
        account_id: a.account_id,
        balance: a.balance,
        currency: a.currency,
        account_type: a.account_type,
        status: a.status
      }))
    });
  } catch {
    return res.status(502).json({ connected: false, error: "Could not reach Deriv. Please try again." });
  }
}
