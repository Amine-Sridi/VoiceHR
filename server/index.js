const express = require('express');
const config = require('./config');
const db = require('./db');

const app = express();
app.use(express.json());

// Routes
app.use('/api/sessions', require('./routes/sessions'));
app.use('/api/reports', require('./routes/reports'));
app.use('/api/recordings', require('./routes/recordings'));
app.use('/internal', require('./routes/internal'));

db.init();

app.listen(config.PORT, () => {
  console.log(`VoiceHR server listening on port ${config.PORT}`);
});
