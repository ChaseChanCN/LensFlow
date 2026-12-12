// Reuses existing tests in an explicitly offline/unconfigured test environment.
const path = require('node:path');
const root = path.resolve(__dirname, '../../../LensFlow-Wechat');
module.exports = {
  ...require(path.join(root, 'jest.config.js')),
  rootDir: root,
  setupFilesAfterEnv: [path.join(root, 'tests/setup.ts'), path.join(__dirname, 'wechat-test-setup.cjs')],
};
