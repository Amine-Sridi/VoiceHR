const express = require('express');
const router = express.Router();

// POST /api/sessions - Create new session
router.post('/', (req, res) => {
  res.status(501).json({ error: 'Not implemented' });
});

// GET /api/sessions/:token/status - Check session status
router.get('/:token/status', (req, res) => {
  res.status(501).json({ error: 'Not implemented' });
});

// PATCH /api/sessions/:token/:action (consent|start|retry|complete)
router.patch('/:token/:action', (req, res) => {
  res.status(501).json({ error: 'Not implemented' });
});

module.exports = router;
