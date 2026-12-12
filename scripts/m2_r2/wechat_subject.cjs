// Native wx.login only, after a current private grant. AppSecret stays in Python.
const fs = require('node:fs'), path = require('node:path'), cp = require('node:child_process');
const root = path.resolve(__dirname, '../..');
const privateDir = path.join(process.env.LOCALAPPDATA, 'LensFlow/M2-R2');
let mini;
const deadline = setTimeout(() => { console.log('WECHAT_SUBJECT_TIMEOUT_NO_AUTOMATIC_RETRY'); process.exit(2); }, 20000);
(async () => {
  const grant = JSON.parse(fs.readFileSync(path.join(privateDir, 'pilot-grant.json')));
  if (grant.wechatSubjectBootstrapApproved !== true || !(Date.parse(grant.issuedAt) <= Date.now() && Date.now() < Date.parse(grant.expiresAt))) throw Error('CURRENT_BOOTSTRAP_APPROVAL_REQUIRED');
  const automator = require(path.join(root, '../LensFlow-Wechat/node_modules/miniprogram-automator'));
  mini = await automator.connect({ wsEndpoint: 'ws://127.0.0.1:9482' });
  const appId = await mini.evaluate(() => wx.getAccountInfoSync().miniProgram.appId);
  if (appId !== 'wx17b8a71f38932e97') throw Error('WECHAT_APPID_MISMATCH');
  // Does not trigger or simulate getPhoneNumber, consent, registration or LensFlow login.
  const result = await mini.evaluate(() => new Promise(resolve => wx.login({
    success: r => resolve({ code: r.code }), fail: () => resolve({ unavailable: true }),
  })));
  if (!result.code) throw Error('NATIVE_LOGIN_CODE_NOT_AVAILABLE');
  const child = cp.spawnSync('python', ['-m', 'scripts.m2_r2.wechat_subject'], {
    cwd: root, input: JSON.stringify(result), encoding: 'utf8', timeout: 12000,
    windowsHide: true,
  });
  // Python prints a fixed, redacted schema. Never print raw native/evaluate errors.
  let proof; try { proof = JSON.parse(child.stdout); } catch { throw Error('PRIVATE_SUBJECT_OPERATOR_FAILED'); }
  console.log(JSON.stringify(proof));
  if (child.status !== 0) process.exitCode = 2;
})().catch(() => { console.log('NATIVE_SUBJECT_NOT_VERIFIED_NO_RETRY'); process.exitCode = 2; })
.finally(async () => { clearTimeout(deadline); await mini?.disconnect(); });
