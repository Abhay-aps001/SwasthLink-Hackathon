// Automatic WhatsApp via Twilio (Sandbox or a real sender). Off unless TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and
// TWILIO_WHATSAPP_FROM are set (server/.env). Never logs the token, the phone number or the message text.
const HINT = {   // common Twilio error codes -> what to do
  63015: 'patient has not joined the Twilio sandbox (send the join code first)',
  63016: 'outside the 24 h window: the patient must message the sandbox number first',
  21211: 'invalid phone number', 21608: 'number not verified for this Twilio trial account',
  20003: 'Twilio login failed (check SID / token)',
};
// Twilio error texts can contain the phone number: strip long digit runs so it never reaches the doctor view or logs.
const scrub = s => String(s || '').replace(/\+?\d[\d\s-]{5,}\d/g, '[number]').slice(0, 160);

function twilio(env) {
  const sid = env.TWILIO_ACCOUNT_SID, token = env.TWILIO_AUTH_TOKEN, from = env.TWILIO_WHATSAPP_FROM;
  if (!sid || !token || !from) return null;   // not configured: skip silently
  const base = env.TWILIO_API_BASE || 'https://api.twilio.com';   // tests point this at a local fake
  return async (phone10, body) => {
    try {
      const r = await fetch(`${base}/2010-04-01/Accounts/${encodeURIComponent(sid)}/Messages.json`, {
        method: 'POST',
        headers: { authorization: 'Basic ' + Buffer.from(sid + ':' + token).toString('base64'), 'content-type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ From: from.startsWith('whatsapp:') ? from : 'whatsapp:' + from, To: 'whatsapp:+91' + phone10, Body: body }).toString(),
        signal: AbortSignal.timeout(15000),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok && !j.error_code) return { state: 'sent', sid: j.sid || null };
      const code = j.code || j.error_code;
      return { state: 'failed', reason: scrub((code ? code + ': ' : 'HTTP ' + r.status + ': ') + (HINT[code] || j.message || j.error_message || 'send failed')) };
    } catch (e) {
      return { state: 'failed', reason: scrub('network: ' + (e.name === 'TimeoutError' ? 'Twilio did not answer in 15 s' : e.message)) };
    }
  };
}
module.exports = { twilio, scrub };
