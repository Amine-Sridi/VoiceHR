const express = require('express');
const router = express.Router();

// POST /internal/notify - Internal endpoint to trigger notifications
router.post('/notify', (req, res) => {
  res.status(501).json({ error: 'Not implemented' });
});

module.exports = router;
