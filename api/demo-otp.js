export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "POST") return res.status(405).json({ error: "Method not allowed" });

  const pat = process.env.DERIV_PAT;
  const appId = process.env.DERIV_APP_ID;
  const accountId = typeof req.body?.account_id === "string" ? req.body.account_id.trim() : "";
  if (!pat || !appId) return res.status(503).json({ error: "Server credentials are not configured." });
  if (!accountId || !/^[A-Za-z0-9]+$/.test(accountId)) return res.status(400).json({ error: "Invalid account ID." });

  try {
    const headers = {
      "Authorization": `Bearer ${pat}`,
      "Deriv-App-ID": appId,
      "Accept": "application/json"
    };
    const accountsResponse = await fetch("https://api.derivws.com/trading/v1/options/accounts", { headers });
    const accountsBody = await accountsResponse.json();
    if (!accountsResponse.ok) return res.status(502).json({ error: "Could not verify the Deriv account." });

    const all = Array.isArray(accountsBody.data) ? accountsBody.data : (accountsBody.data ? [accountsBody.data] : []);
    const selected = all.find(a => a.account_id === accountId);
    if (!selected || String(selected.account_type || "").toLowerCase() !== "demo" || String(selected.status || "").toLowerCase() !== "active") {
      return res.status(403).json({ error: "Blocked: only a verified active demo account is permitted." });
    }

    const otpResponse = await fetch(`https://api.derivws.com/trading/v1/options/accounts/${encodeURIComponent(accountId)}/otp`, {
      method: "POST",
      headers
    });
    const otpBody = await otpResponse.json();
    if (!otpResponse.ok || typeof otpBody?.data?.url !== "string" || !otpBody.data.url.startsWith("wss://api.derivws.com/trading/v1/options/ws/demo")) {
      return res.status(502).json({ error: "Deriv did not return a valid demo WebSocket URL." });
    }
    return res.status(200).json({ websocket_url: otpBody.data.url, mode: "DEMO ONLY" });
  } catch {
    return res.status(502).json({ error: "Could not establish a demo session with Deriv." });
  }
}
