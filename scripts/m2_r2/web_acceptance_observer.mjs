// Local Vite acceptance only. Observes real upstream responses for the controlled
// client. Never reads OTP request bodies or writes headers, tokens, phone or names.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const directory = path.join(root, 'docs/handoff/m2-r2-evidence');
const expected = JSON.parse(fs.readFileSync(path.join(directory, 'wechat-real-customer-business.json')));
const live = JSON.parse(fs.readFileSync(path.join(directory, 'live-state.json')));
if (expected.status !== 'REAL_WECHAT_CLIENT_BUSINESS_VERIFIED' || expected.user.role !== 'client') {
  throw Error('REAL_CONTROLLED_CUSTOMER_REQUIRED');
}
const expectedId = expected.user.id;
const target = path.join(directory, 'web-real-auth-events.json');
const observed = fs.existsSync(target) ? JSON.parse(fs.readFileSync(target)) : {
  scope: 'Real user-operated Web browser through local HTTPS proxy',
  expectedUserId: expectedId, expiresAt: live.expiresAt, tokenPersisted: false,
  otpRequestBodiesRead: false, events: [] };
if (observed.expectedUserId !== expectedId || observed.expiresAt !== live.expiresAt) {
  throw Error('ACCEPTANCE_EVIDENCE_OWNER_OR_WINDOW_CHANGED');
}
// The JWT is retained only in this process until logout/expiry to verify revocation.
let activeToken;
let activeSessionId;
const valid = () => Date.now() < Date.parse(live.expiresAt);
function record(event) {
  if (!valid() || observed.events.length >= 100) return;
  observed.events.push({ utc: new Date().toISOString(), ...event });
  fs.writeFileSync(target, JSON.stringify(observed, null, 2));
}
setTimeout(() => { activeToken = undefined; }, Math.max(1, Date.parse(live.expiresAt) - Date.now())).unref();

export function observeControlledAuth(proxy) {
  proxy.on('proxyRes', (response, request) => {
    if (!valid()) return;
    const route = new URL(request.url, 'http://127.0.0.1:5188').pathname;
    if (!['/api/v1/auth/sms/codes', '/api/v1/auth/login', '/api/v1/auth/me',
      '/api/v1/auth/logout', '/api/v1/customer/bookings', '/api/v1/customer/orders',
      '/api/v1/bookings', '/api/v1/orders'].includes(route)) return;
    const header = request.headers.authorization;
    const matchedToken = activeToken && header === 'Bearer ' + activeToken ? activeToken : undefined;
    const matchedSessionId = activeSessionId;
    const matches = !!matchedToken;
    const copied = []; let length = 0;
    response.on('data', chunk => {
      length += chunk.length;
      if (length <= 32768) copied.push(Buffer.from(chunk));
    });
    response.on('end', () => {
      try {
        if (!valid() || length > 32768) return;
        let body;
        try {
          let raw = Buffer.concat(copied);
          const encoding = response.headers['content-encoding'];
          const options = { maxOutputLength: 32768 };
          if (encoding === 'gzip') raw = zlib.gunzipSync(raw, options);
          else if (encoding === 'br') raw = zlib.brotliDecompressSync(raw, options);
          else if (encoding === 'deflate') raw = zlib.inflateSync(raw, options);
          body = JSON.parse(raw.toString('utf8'));
        } catch { body = {}; }
        const status = response.statusCode;
        if (route === '/api/v1/auth/sms/codes') {
          record({ event: 'SMS_SUBMISSION', status, accepted: status === 202 && body.delivery_status === 'accepted' });
        } else if (route === '/api/v1/auth/login') {
          if (status === 200 && body.user?.id === expectedId && body.user.role === 'client'
              && body.token_type?.toLowerCase() === 'bearer' && typeof body.access_token === 'string') {
            activeToken = body.access_token;
            activeSessionId = crypto.randomUUID();
            record({ event: 'REAL_CLIENT_LOGIN', status, userId: expectedId, role: 'client', sessionId: activeSessionId });
          } else record({ event: 'LOGIN_NOT_VERIFIED', status });
        } else if (route === '/api/v1/auth/me' && status === 200 && body.id === expectedId && body.role === 'client') {
          // A full browser reload restores its own token from normal Web storage.
          // The real server /me response must establish this controlled client first.
          if (!activeToken && typeof header === 'string' && header.startsWith('Bearer ')
              && header.length <= 8192) {
            activeToken = header.slice(7);
            activeSessionId = crypto.randomUUID();
          }
          record({ event: 'SERVER_SESSION_VERIFIED', status, userId: body.id, role: body.role });
        } else if (matches && ['/api/v1/customer/bookings', '/api/v1/bookings'].includes(route)
            && status === 200 && (Array.isArray(body) || Array.isArray(body.items))) {
          const bookings = Array.isArray(body) ? body : body.items;
          record({ event: 'OWN_BOOKINGS_READ', status, userId: expectedId,
            bookingIds: bookings.filter(b => b.client_id === expectedId).map(b => b.id) });
        } else if (matches && ['/api/v1/customer/orders', '/api/v1/orders'].includes(route)
            && status === 200 && (Array.isArray(body) || Array.isArray(body.items))) {
          const orders = Array.isArray(body) ? body : body.items;
          record({ event: 'OWN_ORDERS_READ', status, userId: expectedId, orderIds: orders.map(b => b.id) });
        } else if (matches && route === '/api/v1/auth/logout' && status >= 200 && status < 300) {
          const old = matchedToken;
          record({ event: 'LOGOUT_ACCEPTED', status, userId: expectedId, sessionId: matchedSessionId });
          fetch('https://lensflow.icu/api/v1/auth/me', { headers: { Authorization: 'Bearer ' + old },
            redirect: 'error', signal: AbortSignal.timeout(6000) }).then(async reply => {
            record({ event: 'REVOKED_WEB_TOKEN_CHECK', status: reply.status, rejected: reply.status === 401,
              userId: expectedId, sessionId: matchedSessionId });
            await reply.body?.cancel();
          }).catch(() => record({ event: 'REVOCATION_CHECK_NOT_VERIFIED' }))
          .finally(() => { if (activeToken === old) { activeToken = undefined; activeSessionId = undefined; } });
        }
      } finally { for (const chunk of copied) chunk.fill(0); }
    });
  });
}
