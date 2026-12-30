const {
  default: makeWASocket,
  useMultiFileAuthState,
  DisconnectReason,
  downloadContentFromMessage,
} = require('@whiskeysockets/baileys');
const qrcode = require('qrcode-terminal');
const express = require('express');
const axios = require('axios');

const app = express();
app.use(express.json({ limit: '25mb' })); // səs mesajları üçün limit artırıldı
const PYTHON_WEBHOOK = process.env.PYTHON_WEBHOOK_URL || 'http://localhost:8000/wp-inbound';

let sock;

async function startSock() {
  const { state, saveCreds } = await useMultiFileAuthState('auth_session');
  sock = makeWASocket({ auth: state });
  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', ({ connection, qr, lastDisconnect }) => {
    if (qr) qrcode.generate(qr, { small: true });
    console.log('[DEBUG] connection.update:', connection, lastDisconnect?.error?.message || '');
    if (connection === 'close') {
      const shouldReconnect = lastDisconnect?.error?.output?.statusCode !== DisconnectReason.loggedOut;
      if (shouldReconnect) startSock();
    }
  });

  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    console.log('[DEBUG] messages.upsert fired, type:', type, 'count:', messages.length);
    const msg = messages[0];
    console.log('[DEBUG] fromMe:', msg.key.fromMe, 'remoteJid:', msg.key.remoteJid);
    if (!msg.message || msg.key.fromMe) return;
    const jid = msg.key.remoteJid;
    // Qrup (@g.us), status və broadcast-larda avtomatik satış cavabı göndərmirik.
    // Fərdi söhbətlər həm köhnə "@s.whatsapp.net" (telefon nömrəsi əsaslı), həm də
    // WhatsApp-ın yeni "@lid" (Linked Identity) formatında gələ bilər — hər ikisini qəbul edirik.
    const isIndividualChat = jid && (jid.endsWith('@s.whatsapp.net') || jid.endsWith('@lid'));
    if (!isIndividualChat) return;

    // ---------- Səsli mesaj (voice note) ----------
    const audioMsg = msg.message.audioMessage;
    if (audioMsg) {
      try {
        const stream = await downloadContentFromMessage(audioMsg, 'audio');
        let buffer = Buffer.from([]);
        for await (const chunk of stream) {
          buffer = Buffer.concat([buffer, chunk]);
        }
        await axios.post(PYTHON_WEBHOOK, {
          from: jid,
          id: msg.key.id,
          type: 'audio',
          audio_base64: buffer.toString('base64'),
          mime_type: audioMsg.mimetype || 'audio/ogg; codecs=opus',
        });
        console.log('[DEBUG] Səs mesajı Python-a ötürüldü:', PYTHON_WEBHOOK);
      } catch (e) {
        console.error('[XƏTA] Səs mesajı endirilə/ötürülə bilmədi:', e.message);
      }
      return;
    }

    // ---------- Mətn mesajı ----------
    const text = msg.message.conversation || msg.message.extendedTextMessage?.text || '';
    console.log('[DEBUG] extracted text:', text);
    if (!text) return;
    try {
      await axios.post(PYTHON_WEBHOOK, { from: jid, text, id: msg.key.id, type: 'text' });
      console.log('[DEBUG] Python-a göndərildi:', PYTHON_WEBHOOK);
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