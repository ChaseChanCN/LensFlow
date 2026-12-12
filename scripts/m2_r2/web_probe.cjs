// Observe the actual Edge renderer. No login, OTP, JWT injection or paid requests.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const out = path.resolve('docs/handoff/m2-r2-evidence/web-browser');
fs.mkdirSync(out, { recursive: true });
const origin = 'http://127.0.0.1:5188';
const report = { status: 'NOT_VERIFIED', origin, realProviderCalls: false, checks: [], captures: [] };
let socket, created;
const pending = new Map(); let serial = 0;
const events = [];
let blockedSmsRequests = 0;
function command(method, params = {}) {
  const id = ++serial;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { pending.delete(id); reject(Error('CDP_TIMEOUT_' + method)); }, 12000);
    pending.set(id, { resolve, reject, timer });
    socket.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const r = await command('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw Error('PAGE_EVALUATION_FAILED');
  return r.result.value;
}
async function until(expression) {
  const deadline = Date.now() + 12000;
  while (!await evaluate(expression)) {
    if (Date.now() > deadline) throw Error('PAGE_STATE_TIMEOUT');
    await new Promise(r => setTimeout(r, 100));
  }
}
async function capture(name) {
  const r = await command('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
  fs.writeFileSync(path.join(out, name), Buffer.from(r.data, 'base64'));
  report.captures.push(name);
}
async function clickText(text) {
  const found = await evaluate(`(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(text)});if(!b)return false;b.click();return true})()`);
  assert.ok(found, 'Observed button missing');
}
(async () => {
  const version = await (await fetch('http://127.0.0.1:61250/json/version')).json();
  report.browser = version.Browser;
  created = await (await fetch('http://127.0.0.1:61250/json/new?about:blank', { method: 'PUT' })).json();
  assert.equal(created.type, 'page');
  socket = new WebSocket(created.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  socket.onmessage = message => {
    const value = JSON.parse(message.data);
    if (value.id) {
      const p = pending.get(value.id); if (!p) return;
      clearTimeout(p.timer); pending.delete(value.id);
      if (value.error) p.reject(Error('CDP_ERROR_' + value.error.code)); else p.resolve(value.result);
    } else {
      // No request headers, payloads, storage or provider URLs retained.
      if (value.method === 'Runtime.exceptionThrown') events.push('uncaught-page-exception');
      if (value.method === 'Fetch.requestPaused') {
        blockedSmsRequests++;
        command('Fetch.failRequest', { requestId: value.params.requestId, errorReason: 'InternetDisconnected' }).catch(() => {});
      }
    }
  };
  await command('Page.enable'); await command('Runtime.enable');
  await command('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await command('Page.navigate', { url: origin + '/login' });
  await until(`!!document.querySelector('input[name="phone"]')`);
  assert.equal(await evaluate(`!!document.querySelector('input[name="password"]')`), false);
  report.checks.push('Actual default SMS form; password fields hidden until selected');
  for (const width of [1440, 390]) {
    await command('Emulation.setDeviceMetricsOverride', { width, height: width === 390 ? 844 : 1000, deviceScaleFactor: 1, mobile: false });
    for (const theme of ['light', 'dark']) {
      const switchLabel = theme === 'light' ? '切换浅色模式' : '切换深色模式';
      await evaluate(`document.querySelector('button[aria-label="${switchLabel}"]')?.click()`);
      await until(`!!document.querySelector('button[aria-label="${theme === 'light' ? '切换深色模式' : '切换浅色模式'}"]')`);
      await new Promise(r => setTimeout(r, 200));
      assert.equal(await evaluate(`document.documentElement.scrollWidth<=innerWidth+1`), true);
      await capture(`${width}-${theme}-sms.png`);
    }
  }
  report.checks.push('1440px and 390px light/dark rendered with no horizontal overflow');
  await clickText('密码登录');
  await until(`!!document.querySelector('input[name="password"]')`);
  await capture('390-password-compatibility.png');
  report.checks.push('Password compatibility entry reveals email/password fields');
  await clickText('短信登录');
  await until(`!!document.querySelector('input[name="phone"]')`);
  await command('Fetch.enable', { patterns: [{ urlPattern: origin + '/api/v1/auth/sms/codes', requestStage: 'Request' }] });
  await evaluate(`(()=>{const i=document.querySelector('input[name="phone"]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,'13800138000');i.dispatchEvent(new Event('input',{bubbles:true}));})()`);
  await until(`!![...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='发送验证码'&&!b.disabled)`);
  await clickText('发送验证码');
  await until(`!!document.querySelector('[role="alert"]')`);
  assert.equal(await evaluate(`document.querySelector('input[name="phone"]').value`), '13800138000');
  await until(`!![...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='发送验证码'&&!b.disabled)`);
  assert.equal(blockedSmsRequests, 1);
  await capture('390-network-error-no-send.png');
  report.checks.push('Intercepted transport failure preserves phone input and enables manual retry; zero upstream SMS calls');
  report.interceptedNetworkFailureRequests = blockedSmsRequests;
  await command('Fetch.disable');
  assert.equal(await evaluate(`fetch('/api/v1/auth/me').then(r=>r.status)`), 401);
  report.checks.push('Real HTTPS API proxy rejects anonymous /auth/me with 401');
  await command('Page.navigate', { url: origin + '/register' });
  await until(`!!document.querySelector('input[name="phone"]')`);
  report.registerText = await evaluate(`document.querySelector('h1')?.textContent`);
  await capture('390-client-registration.png');
  report.checks.push('Actual registration page renders; no account created or SMS sent');
  report.uncaughtExceptions = events;
  assert.equal(events.length, 0);
  report.status = 'REAL_BROWSER_RENDER_VERIFIED_AUTH_NOT_VERIFIED';
})().catch(error => {
  report.failure = error.message; process.exitCode = 1;
}).finally(async () => {
  socket?.close();
  if (created?.id) await fetch('http://127.0.0.1:61250/json/close/' + created.id).catch(() => {});
  fs.writeFileSync(path.join(out, 'result.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
});
