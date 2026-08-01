const crypto = require('crypto');

function generateToken() {
  return crypto.randomBytes(32).toString('base64url');
}

function buildInterviewUrl(baseUrl, token) {
  return `${baseUrl}/interview/${token}`;
}

function buildReportUrl(baseUrl, reportToken) {
  return `${baseUrl}/report/${reportToken}`;
}

module.exports = { generateToken, buildInterviewUrl, buildReportUrl };
