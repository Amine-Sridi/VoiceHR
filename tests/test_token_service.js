const assert = require('assert');
const { generateToken, buildInterviewUrl, buildReportUrl } = require('../server/services/tokenService');

console.log('Testing tokenService...');
const token = generateToken();
assert.strictEqual(typeof token, 'string');
assert.strictEqual(token.length > 30, true);
console.log('tokenService tests passed!');
