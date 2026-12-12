const byId = id => document.getElementById(id);
async function request(op, body = {}) {
  const response = await fetch('/api/' + op, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Preparation-CSRF': CSRF }, body: JSON.stringify(body), credentials: 'omit', cache: 'no-store' });
  const value = await response.json();
  if (!value.ok) throw new Error(value.code === 'ADMIN_PASSWORD_LOGIN_FAILED' ? '密码未通过校验，请核对刚才设置的密码。' : '未完成此项验证（' + value.code + '），请告知结果。');
  return value.data;
}
request('status').then(data => { byId('status').textContent = '独立恢复副本已就绪。请本人填写密码并验证。'; byId('submit').disabled = false; byId('deadline').textContent = '操作截止：' + new Date(new Date(data.expiresAt).getTime() - 120000).toLocaleString('zh-CN', { hour12: false }); }).catch(error => { byId('status').textContent = error.message; });
byId('form').addEventListener('submit', async event => {
  event.preventDefault(); byId('submit').disabled = true; byId('status').textContent = '正在验证新版本登录、权限与注销…';
  try { await request('authenticate', { password: byId('password').value }); byId('form').reset(); byId('form').hidden = true; byId('status').textContent = '恢复副本的管理员登录、会话、权限与注销验证已通过。线上尚未切换，请告知我验证成功。'; }
  catch (error) { byId('status').textContent = error.message; byId('submit').disabled = false; }
});
