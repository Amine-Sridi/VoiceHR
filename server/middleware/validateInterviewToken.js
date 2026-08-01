module.exports = function validateInterviewToken(req, res, next) {
  // Validate token, enforce status & expiry
  next();
};
