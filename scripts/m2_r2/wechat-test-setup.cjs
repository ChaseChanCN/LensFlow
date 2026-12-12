// The live preview switch is not a test fixture and must never enable provider I/O.
jest.mock('../../../LensFlow-Wechat/miniprogram/config/env', () => ({
  env: { mode: 'mock', useMock: true, apiBaseUrl: 'https://test.invalid/api/v1',
    logLevel: 'error', requestTimeout: 15000, wechatPhoneEnabled: false },
  IS_MOCK: true, IS_PRODUCTION: false,
}));
jest.mock('../../../LensFlow-Wechat/miniprogram/config/account-consent', () => ({
  accountConsent: { version: 'client-account-v1', approved: false, text: '' },
}));
