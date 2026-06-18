// POST handler for the login form. Validates PIN against AUTH_PIN env var,
// sets a signed cookie, redirects to the homepage.

export const config = { runtime: 'edge' };

const COOKIE_NAME = 'trip-auth';
const COOKIE_MAX_AGE = 60 * 60 * 24 * 30; // 30 days

export default async function handler(request) {
  if (request.method !== 'POST') {
    return new Response('Method not allowed', { status: 405 });
  }

  const pin = process.env.AUTH_PIN;
  const secret = process.env.AUTH_SECRET;
  if (!pin || !secret) {
    return new Response('Server not configured', { status: 500 });
  }

  let submitted;
  try {
    const formData = await request.formData();
    submitted = formData.get('pin');
  } catch {
    return new Response('Bad request', { status: 400 });
  }

  if (!submitted || String(submitted) !== pin) {
    // Bad PIN — bounce back to the login page with an error flag
    return new Response(null, {
      status: 303,
      headers: { 'Location': '/login.html?error=1' }
    });
  }

  // Issue a signed token: <issued-timestamp-ms>.<base64(HMAC-SHA256(value, secret))>
  const value = String(Date.now());
  const sig = await hmacBase64(value, secret);
  const token = `${value}.${sig}`;

  return new Response(null, {
    status: 303,
    headers: {
      'Location': '/',
      'Set-Cookie': `${COOKIE_NAME}=${encodeURIComponent(token)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${COOKIE_MAX_AGE}`
    }
  });
}

async function hmacBase64(message, secret) {
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    'raw', enc.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false, ['sign']
  );
  const sig = await crypto.subtle.sign('HMAC', key, enc.encode(message));
  return btoa(String.fromCharCode(...new Uint8Array(sig)));
}
