/* CSRF is prepended by the loopback server, never persisted or put in a URL. */
const el = id => document.getElementById(id);
let attempted = false;
const errors = {
  INVALID_PASSWORD: '密码需至少 8 个字符、不超过 72 个 UTF-8 字节，且两次输入相同。',
  INVALID_CODE: '请输入 6 位数字验证码。',
  UNAUTHORIZED: '验证码无效、已过期或尝试次数已用尽。请核对已收到的短信。',
  SMS_SEND_UNCERTAIN: '发送结果未知，请勿重复发送；若已收到短信，可继续填写。',
  SMS_SEND_FAILED: '短信发送失败。本次不重发，请将此页面结果告知我。',
  SMS_RATE_LIMIT: '短信服务限流。本次不重发，请将此页面结果告知我。',
  SMS_COOLDOWN: '手机号处于发送冷却期。本次不重发。',
  PASSWORD_ALREADY_EXISTS: '该账号已有密码，本入口不会覆盖。',
  PREPARATION_EXPIRED: '一次性通道已到期，尚未完成的操作不会自动重试。',
};
async function rpc(path, body = {}) {
  const response = await fetch('/api/' + path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Preparation-CSRF': CSRF }, body: JSON.stringify(body), cache: 'no-store', credentials: 'omit' });
  const result = await response.json();
  if (!result.ok) throw new Error(errors[result.code] || '通道未完成此操作（' + (result.code || 'UNKNOWN') + '），请告知页面结果，勿重复发送。');
  return result.data;
}
el('send').addEventListener('click', async () => {
  if (attempted) return;
  attempted = true; el('send').disabled = true; el('submit').disabled = false;
  el('status').textContent = '正在请求唯一一次短信发送…';
  try { await rpc('send'); el('status').textContent = '短信供应商已受理，请填写你本人收到的验证码和新密码。'; }
  catch (error) { el('status').textContent = error.message; }
});
el('form').addEventListener('submit', async event => {
  event.preventDefault();
  const password = el('password').value;
  if (password.length < 8 || new TextEncoder().encode(password).length > 72 || password.includes('\0') || password !== el('confirm').value) { el('status').textContent = errors.INVALID_PASSWORD; return; }
  el('submit').disabled = true; el('status').textContent = '正在验证并保存首次密码…';
  try {
    await rpc('initialize', { code: el('code').value, password, confirm: el('confirm').value });
    el('form').reset(); el('form').hidden = true;
    el('status').textContent = '首次密码已保存，账号仍为原微信客户身份。你可以关闭页面并告知我已完成；公网管理员登录将在版本切换后单独验收。';
  } catch (error) { el('status').textContent = error.message; el('submit').disabled = false; }
});
rpc('status').then(data => {
  el('phone').textContent = data.maskedPhone;
  el('send').disabled = !data.canInitialize || data.smsAttempted;
  attempted = data.smsAttempted;
  el('status').textContent = data.initialized ? '首次密码已保存。' : '账号核对通过。请本人点击获取一次短信验证码。';
  el('deadline').textContent = '通道截止：' + new Date(data.expiresAt).toLocaleString('zh-CN', { hour12: false });
}).catch(error => { el('status').textContent = error.message; });
