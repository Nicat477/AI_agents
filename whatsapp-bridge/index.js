const { default: makeWASocket, useMultiFileAuthState, DisconnectReason } = require('@whiskeysockets/baileys');
const qrcode = require('qrcode-terminal');
const express = require('express');
const axios = require('axios');

const app = express();
app.use(express.json());
const PYTHON_WEBHOOK = process.env.PYTHON_WEBHOOK_URL || 'http://localhost:8000/wp-inbound';

let sock;

async function startSock() {
  const { state, saveCreds } = await useMultiFileAuthState('auth_session');
  sock = makeWASocket({ auth: state });
  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', ({ connection, qr, lastDisconnect }) => {
    if (qr) qrcode.generate(qr, { small: true });
    if (connection === 'close') {
      const shouldReconnect = lastDisconnect?.error?.output?.statusCode !== DisconnectReason.loggedOut;
      if (shouldReconnect) startSock();
    }
  });

  sock.ev.on('messages.upsert', async ({ messages }) => {
    const msg = messages[0];
    if (!msg.message || msg.key.fromMe) return;
    const text = msg.message.conversation || msg.message.extendedTextMessage?.text || '';
    if (!text) return;
    try {
      await axios.post(PYTHON_WEBHOOK, { from: msg.key.remoteJid, text });
    } catch (e) {
      console.error('Python-a ötürmə xətası:', e.message);
    }
  });
}
startSock();

app.post('/send', async (req, res) => {
  try {
    await sock.sendMessage(req.body.to, { text: req.body.message });
    res.json({ status: 'sent' });
  } catch (e) {
    res.status(500).json({ status: 'error', detail: e.message });
  }
});

app.listen(3001, () => console.log('WhatsApp körpüsü :3001-də dinləyir'));