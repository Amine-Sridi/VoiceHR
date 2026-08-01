const express = require('express');
const router = express.Router();

// GET /api/recordings/:sessionId.mp3
router.get('/:sessionId.mp3', (req, res) => {
  res.status(501).json({ error: 'Not implemented' });
});

module.exports = router;
