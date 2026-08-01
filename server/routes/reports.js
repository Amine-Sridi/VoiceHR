const express = require('express');
const router = express.Router();

// GET /api/reports/:token
router.get('/:token', (req, res) => {
  res.status(501).json({ error: 'Not implemented' });
});

module.exports = router;
