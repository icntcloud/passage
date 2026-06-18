// Vercel Edge Middleware — gates the site behind a family PIN.
//
// Flow: every GET request hits this. If the visitor has a valid signed
// auth cookie, we let them through. If not, we rewrite the URL to
// /login.html (so they see the login page without the URL changing).
// The login page POSTs to /api/login which validates the PIN and sets
// the cookie.
//
// Allowed without auth: the login page itself, the login API endpoint,
// static assets (so the login page can load its favicon), the favicon
// at the root, and the OG preview page (served only via internal rewrite
// to known unfurler bots — see UNFURLER_UA below).

import { next, rewrite } from '@vercel/edge';

const COOKIE_NAME = 'trip-auth';
const SESSION_MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000; // 30 days, server-enforced

// User-Agent substrings for known link-unfurlers used by messaging apps.
// When one of these requests the site, we serve /og-preview.html (which
// has just the OG/Twitter meta tags) instead of /login.html so the chat
// app can render a real preview card. We deliberately keep this list
// scoped to MESSAGING/SOCIAL UNFURLERS, not general search engines —
// the site shouldn't end up in Google. Spoofing a UA only reveals what's
// already in og-preview.html (marketing copy + the OG card image), not
// the real itinerary content.
const UNFURLER_UA = /slackbot|facebookexternalhit|twitterbot|linkedinbot|discordbot|telegrambot|whatsapp|skypeuripreview|embedly|redditbot|mastodon/i;

export const config = {
  // Match every request EXCEPT login.html, the login API, assets, the
  // favicon, and og-preview.html itself. og-preview.html being excluded
  // means direct curl access still works without auth — harmless, since
  // its contents are public-by-design.
  matcher: '/((?!login\\.html|api/login|assets/|favicon|og-preview\\.html).*)',
};

export default async function middleware(request) {
  // Unfurler check runs BEFORE the cookie check so bots never need to
  // authenticate. Order matters here.
  const ua = request.headers.get('user-agent') || '';
  if (UNFURLER_UA.test(ua)) {
    return rewrite(new URL('/og-preview.html', request.url));
  }

  const cookieHeader = request.headers.get('cookie') || '';
  const cookie = parseCookie(cookieHeader, COOKIE_NAME);

  if (cookie && await isValidToken(cookie, process.env.AUTH_SECRET)) {
    return next();
  }

  // Not authenticated — show the login page (URL stays the same)
  return rewrite(new URL('/login.html', request.url));
}

function parseCookie(header, name) {
  const pairs = header.split(';').map(p => p.trim());
  for (const pair of pairs) {
    const [k, v] = pair.split('=');
    if (k === name) return decodeURIComponent(v || '');
  }
  return null;
}

async function isValidToken(token, secret) {
  if (!secret) return false;
  const dot = token.lastIndexOf('.');
  if (dot < 1) return false;
  const value = token.slice(0, dot);
  const sig = token.slice(dot + 1);

  // Server-enforced expiry. Without this, a stolen cookie would be valid
  // forever even after the browser's Max-Age elapses (since the browser
  // is the only thing enforcing client-side expiry, and a tampered client
  // could reset that). The HMAC signs the timestamp, so we can trust it.
  const issued = parseInt(value, 10);
  if (!Number.isFinite(issued)) return false;
  if (Date.now() - issued > SESSION_MAX_AGE_MS) return false;

  const expected = await hmacBase64(value, secret);
  // Timing-safe-ish comparison
  if (sig.length !== expected.length) return false;
  let diff = 0;
  for (let i = 0; i < sig.length; i++) diff |= sig.charCodeAt(i) ^ expected.charCodeAt(i);
  return diff === 0;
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
