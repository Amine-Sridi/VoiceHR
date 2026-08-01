require('dotenv').config();

module.exports = {
  PORT: process.env.PORT || 3000,
  BASE_URL: process.env.BASE_URL || 'http://localhost:3000',
  DATA_DIR: process.env.DATA_DIR || './data',
  ELEVENLABS_API_KEY: process.env.ELEVENLABS_API_KEY || '',
  ELEVENLABS_VOICE_ID_EN: process.env.ELEVENLABS_VOICE_ID_EN || '',
  ELEVENLABS_VOICE_ID_FR: process.env.ELEVENLABS_VOICE_ID_FR || '',
  ELEVENLABS_AGENT_ID: process.env.ELEVENLABS_AGENT_ID || '',
  SMTP_HOST: process.env.SMTP_HOST || 'localhost',
  SMTP_PORT: parseInt(process.env.SMTP_PORT || '1025', 10),
  SMTP_USER: process.env.SMTP_USER || '',
  SMTP_PASS: process.env.SMTP_PASS || '',
  SMTP_FROM: process.env.SMTP_FROM || 'VoiceHR <noreply@voicehr.local>',
  ADMIN_EMAIL: process.env.ADMIN_EMAIL || 'admin@example.com'
};
