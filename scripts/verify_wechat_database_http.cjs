/* Execute the actual compiled mini-program repositories over real loopback HTTP.
 * wx.request is a Node HTTP bridge here, not a WeChat device transport verdict.
 * Credentials arrive over stdin and are never printed or written to artifacts.
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');

async function main() {
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  const base = new URL(input.baseUrl);
  assert.equal(base.hostname, '127.0.0.1');
  assert.equal(base.protocol, 'http:');
  assert.equal(base.pathname, '/api/v1');
  let requests = 0;
  global.wx = {
    removeStorageSync() {},
    getNetworkType() {},
    request(options) {
      const url = new URL(options.url);
      assert.equal(url.origin, base.origin, 'No network outside the owned loopback API');
      requests++;
      const body = options.data === undefined ? undefined : JSON.stringify(options.data);
      const req = http.request(url, {
        method: options.method,
        headers: { ...options.header, ...(body ? {'Content-Length': Buffer.byteLength(body)} : {}) },
        timeout: 8000,
      }, res => {
        const parts = [];
        res.on('data', part => parts.push(part));
        res.on('end', () => {
          try { options.success({statusCode:res.statusCode,
            data:JSON.parse(Buffer.concat(parts).toString('utf8')),header:res.headers}); }
          catch { options.fail({errMsg:'Invalid JSON from loopback API'}); }
        });
      });
      req.on('timeout', () => req.destroy());
      req.on('error', () => options.fail({errMsg:'Loopback HTTP failure'}));
      if(body) req.write(body);
      req.end();
      return {abort:()=>req.destroy()};
    },
  };
  const root = path.resolve(input.clientRoot, 'miniprogram');
  const {env} = require(path.join(root,'config/env.js'));
  assert.equal(env.mode, 'production');
  assert.equal(env.useMock, false);
  const {HttpClient} = require(path.join(root,'services/http.js'));
  const {AuthAdapter} = require(path.join(root,'services/auth.js'));
  const {BookingRepository} = require(path.join(root,'services/bookings.js'));
  const {ServiceOrderRepository} = require(path.join(root,'services/service-orders.js'));
  const {CompanyRepository} = require(path.join(root,'services/companies.js'));
  async function login(credentials) {
    const client = new HttpClient(input.baseUrl);
    // This local-only harness admits loopback; production config stays HTTPS.
    const auth = new AuthAdapter(client,()=>true);
    const response = await client.post('/auth/login',credentials);
    if(response.user.role === 'client') await auth.withAuthentication(verify=>verify(response));
    else client.setToken(response.access_token);
    return {client,auth};
  }
  const {client,auth} = await login(input.customer);
  const studios = await new CompanyRepository(client).list();
  assert(studios.some(s=>s.id===input.companyId));
  const bookings = new BookingRepository(auth,client,()=>true);
  const payload = {company_id:input.companyId,photographer_id:input.photographerId,
    shoot_type:'HTTP integration',contact_info:'isolated loopback contact',
    preferred_date:null,preferred_time:'14:30',note:null,location:null,duration_hours:null};
  const booking = await bookings.create(payload,'live.database.http.0001');
  const retry = await bookings.create(payload,'live.database.http.0001');
  assert.equal(retry.id,booking.id);
  assert.equal(retry.service_order_id,booking.service_order_id);
  const services = new ServiceOrderRepository(auth,client);
  assert.equal((await services.forBooking(booking.id)).id,booking.service_order_id);
  assert.equal((await services.list()).items.length,1);
  const fresh = new ServiceOrderRepository(auth,new HttpClient(input.baseUrl));
  await assert.rejects(()=>fresh.get(booking.service_order_id),e=>e.statusCode===401);
  const owner = await login(input.photographer);
  await owner.client.patch(`/bookings/${booking.id}/confirm`,{photographer_id:input.photographerId});
  // Reopen a repository; the identity is persisted in the database, not in JS.
  const reopened = new ServiceOrderRepository(auth,client);
  const linked = await reopened.get(booking.service_order_id);
  assert.equal(linked.id,booking.service_order_id);
  assert(linked.production_order_id>0);
  const other = await login(input.otherCustomer);
  await assert.rejects(()=>new ServiceOrderRepository(other.auth,other.client).get(linked.id),
    e=>e.statusCode===404);
  const cancelBooking = await bookings.create({...payload,photographer_id:null},'live.database.http.0002');
  const cancelled = await services.cancel(cancelBooking.service_order_id);
  assert.equal(cancelled.status,'CANCELLED');
  assert.equal((await reopened.get(cancelBooking.service_order_id)).status,'CANCELLED');
  assert(!Object.keys(require.cache).some(p=>p.includes(path.sep+'services'+path.sep+'mock'+path.sep)));
  auth.clearToken();
  await assert.rejects(()=>services.list(),e=>e.code==='SESSION_REQUIRED');
  process.stdout.write(JSON.stringify({status:'PASS',requests,mockRepositoriesLoaded:0,
    databaseBacked:true,transport:'Node HTTP bridge to owned Uvicorn; not wx.request device acceptance',
    checks:['real login and me','public studio directory','booking write and idempotency',
      'stable service identity','studio confirmation','cross-client owner isolation',
      'cancel and reread','logout clears access']})+'\n');
}
main().catch(()=>{process.stderr.write('Live database HTTP integration failed; credentials and responses suppressed.\n');process.exitCode=1;});
