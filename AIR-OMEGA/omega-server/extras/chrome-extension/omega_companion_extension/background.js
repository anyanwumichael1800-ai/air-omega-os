/* AIR OMEGA OS — Background Service Worker v8.0
   Handles: Chat | Image Generation | Translation | TTS | Voice | Status */

const DEFAULT_BASE = 'http://127.0.0.1:5000';

// ── SUPPORTED LANGUAGES ──────────────────────────────────────────────────────
const LANGUAGES = {
  'en': 'English', 'es': 'Spanish', 'fr': 'French', 'de': 'German',
  'it': 'Italian', 'pt': 'Portuguese', 'ru': 'Russian', 'zh': 'Chinese',
  'ja': 'Japanese', 'ko': 'Korean', 'ar': 'Arabic', 'hi': 'Hindi',
  'bn': 'Bengali', 'tr': 'Turkish', 'nl': 'Dutch', 'pl': 'Polish',
  'sv': 'Swedish', 'no': 'Norwegian', 'da': 'Danish', 'fi': 'Finnish',
  'el': 'Greek', 'cs': 'Czech', 'ro': 'Romanian', 'hu': 'Hungarian',
  'uk': 'Ukrainian', 'vi': 'Vietnamese', 'th': 'Thai', 'id': 'Indonesian',
  'ms': 'Malay', 'fa': 'Persian', 'he': 'Hebrew', 'sw': 'Swahili',
  'yo': 'Yoruba', 'ig': 'Igbo', 'ha': 'Hausa', 'am': 'Amharic',
  'tl': 'Filipino', 'ur': 'Urdu', 'pa': 'Punjabi', 'ta': 'Tamil',
  'te': 'Telugu', 'mr': 'Marathi', 'gu': 'Gujarati', 'kn': 'Kannada',
  'ml': 'Malayalam', 'si': 'Sinhala', 'ne': 'Nepali', 'my': 'Burmese',
  'km': 'Khmer', 'lo': 'Lao', 'ka': 'Georgian', 'az': 'Azerbaijani',
  'kk': 'Kazakh', 'uz': 'Uzbek', 'af': 'Afrikaans', 'sq': 'Albanian'
};

// ── MESSAGE ROUTER ───────────────────────────────────────────────────────────
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {

  if (msg.type === 'OMEGA_QUERY') {
    handleQuery(msg).then(sendResponse).catch(err => sendResponse({ error: err.message }));
    return true;
  }

  if (msg.type === 'OMEGA_IMAGE_GEN') {
    handleImageGeneration(msg).then(sendResponse).catch(err => sendResponse({ error: err.message }));
    return true;
  }

  if (msg.type === 'OMEGA_TRANSLATE') {
    handleTranslation(msg).then(sendResponse).catch(err => sendResponse({ error: err.message }));
    return true;
  }

  if (msg.type === 'OMEGA_TTS') {
    handleTTS(msg).then(sendResponse).catch(err => sendResponse({ error: err.message }));
    return true;
  }

  if (msg.type === 'OMEGA_VISION') {
    handleVision(msg).then(sendResponse).catch(err => sendResponse({ error: err.message }));
    return true;
  }

  if (msg.type === 'SAVE_SETTINGS') {
    chrome.storage.local.set({
      omega_api_key: msg.key,
      omega_backend_url: msg.backendUrl,
      omega_tts_voice: msg.ttsVoice || 'alloy',
      omega_ui_lang: msg.uiLang || 'en',
      omega_auto_speak: msg.autoSpeak || false
    }, () => sendResponse({ ok: true }));
    return true;
  }

  if (msg.type === 'GET_STATUS') {
    getConfig().then(cfg => {
      checkBackendStatus(cfg.backendUrl).then(online => sendResponse({ online, cfg }));
    });
    return true;
  }

  if (msg.type === 'GET_LANGUAGES') {
    sendResponse({ languages: LANGUAGES });
    return true;
  }
});

// ── GET CONFIG ───────────────────────────────────────────────────────────────
async function getConfig() {
  return new Promise(resolve => {
    chrome.storage.local.get([
      'omega_api_key', 'omega_backend_url', 'omega_tts_voice',
      'omega_ui_lang', 'omega_auto_speak'
    ], res => resolve({
      apiKey: res.omega_api_key || '',
      backendUrl: res.omega_backend_url || DEFAULT_BASE,
      ttsVoice: res.omega_tts_voice || 'alloy',
      uiLang: res.omega_ui_lang || 'en',
      autoSpeak: res.omega_auto_speak || false
    }));
  });
}

// ── CHAT QUERY ───────────────────────────────────────────────────────────────
async function handleQuery({ text, pageUrl, pageTitle, history, pageText }) {
  const cfg = await getConfig();

  // Try OMEGA backend first
  try {
    const res = await fetch(`${cfg.backendUrl}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message: text,
        context: { page_url: pageUrl, page_title: pageTitle, page_text: pageText, source: 'companion_bg' },
        history: history || []
      }),
      signal: AbortSignal.timeout(15000)
    });
    if (res.ok) {
      const data = await res.json();
      const reply = data.response || data.reply || data.message || data.result;
      if (reply) return { text: reply, source: 'backend' };
    }
  } catch (_) { /* fall through */ }

  if (!cfg.apiKey) {
    return {
      text: '⚡ OMEGA OS offline — no OpenAI fallback key set.\nOpen the extension popup and enter your API key.',
      source: 'error'
    };
  }

  const res = await fetch('https://api.openai.com/v1/chat/completions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${cfg.apiKey}` },
    body: JSON.stringify({
      model: 'gpt-4o',
      max_tokens: 1200,
      messages: [
        {
          role: 'system',
          content: `You are OMEGA, the AI assistant for AIR OMEGA OS v8.0, built by Anyanwu Chidera Michael.
You are a floating neural companion. Be direct, sharp, and highly capable.
Current page: ${pageTitle} (${pageUrl}).
You can help with: coding, analysis, writing, math, research, and anything else.
Reply in OMEGA OS style — precise, intelligent, no filler.`
        },
        ...(history || []).slice(-8),
        { role: 'user', content: text }
      ]
    }),
    signal: AbortSignal.timeout(25000)
  });

  if (!res.ok) throw new Error(`OpenAI API error: ${res.status}`);
  const data = await res.json();
  return { text: data.choices[0].message.content, source: 'openai' };
}

// ── IMAGE GENERATION ─────────────────────────────────────────────────────────
async function handleImageGeneration({ prompt, size, quality, style }) {
  const cfg = await getConfig();

  // Try OMEGA backend first
  try {
    const res = await fetch(`${cfg.backendUrl}/api/generate-image`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt, size: size || '1024x1024', quality: quality || 'standard', style: style || 'vivid' }),
      signal: AbortSignal.timeout(60000)
    });
    if (res.ok) {
      const data = await res.json();
      const url = data.url || data.image_url || data.result || data.local_url;
      if (url) {
        // If backend returns a local path, prefix with backend URL
        const fullUrl = url.startsWith('http') ? url : `${cfg.backendUrl}${url}`;
        return { url: fullUrl, source: 'backend', prompt };
      }
    }
  } catch (_) { /* fall through */ }

  if (!cfg.apiKey) throw new Error('No API key configured for image generation.');

 // Direct OpenAI fallback — using gpt-image-1 (no style/quality/response_format params)
  const res = await fetch('https://api.openai.com/v1/images/generations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${cfg.apiKey}` },
    body: JSON.stringify({
      model: 'gpt-image-1',
      prompt: prompt,
      n: 1,
      size: size || '1024x1024'
      // gpt-image-1: no style, no quality, no response_format needed
    }),
    signal: AbortSignal.timeout(60000)
  });

  if (!res.ok) {
    const errData = await res.json().catch(() => ({}));
    throw new Error(errData?.error?.message || `Image generation error: ${res.status}`);
  }
  const data = await res.json();

  // gpt-image-1 returns b64_json, not a URL — convert it to a data URL
  const b64 = data.data[0].b64_json;
  if (b64) {
    const imgUrl = `data:image/png;base64,${b64}`;
    return { url: imgUrl, source: 'gpt-image-1', prompt };
  }

  // Fallback in case url is returned instead
  return { url: data.data[0].url, source: 'gpt-image-1', prompt };
}

// ── TRANSLATION ──────────────────────────────────────────────────────────────
async function handleTranslation({ text, targetLang, sourceLang }) {
  const cfg = await getConfig();
  const targetName = LANGUAGES[targetLang] || targetLang;
  const sourceName = sourceLang ? (LANGUAGES[sourceLang] || sourceLang) : 'auto-detected language';

  // Try OMEGA backend first
  try {
    const res = await fetch(`${cfg.backendUrl}/api/translate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, target_lang: targetLang, source_lang: sourceLang || 'auto' }),
      signal: AbortSignal.timeout(15000)
    });
    if (res.ok) {
      const data = await res.json();
      const translated = data.translation || data.result || data.text;
      if (translated) return { translated, targetLang, targetName, source: 'backend' };
    }
  } catch (_) { /* fall through */ }

  if (!cfg.apiKey) throw new Error('No API key for translation.');

  const res = await fetch('https://api.openai.com/v1/chat/completions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${cfg.apiKey}` },
    body: JSON.stringify({
      model: 'gpt-4o',
      max_tokens: 2000,
      messages: [
        {
          role: 'system',
          content: `You are a professional translator. Translate the given text from ${sourceName} to ${targetName}.
Output ONLY the translated text — no explanation, no labels, no quotes, no preamble.
Preserve formatting, tone, and meaning exactly.`
        },
        { role: 'user', content: text }
      ]
    }),
    signal: AbortSignal.timeout(20000)
  });

  if (!res.ok) throw new Error(`Translation API error: ${res.status}`);
  const data = await res.json();
  return {
    translated: data.choices[0].message.content,
    targetLang,
    targetName,
    source: 'openai'
  };
}

// ── TEXT-TO-SPEECH ───────────────────────────────────────────────────────────
async function handleTTS({ text, voice, lang }) {
  const cfg = await getConfig();
  const selectedVoice = voice || cfg.ttsVoice || 'alloy';

  // Try OMEGA backend first (expects base64 audio back)
  try {
    const res = await fetch(`${cfg.backendUrl}/api/tts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice: selectedVoice, language: lang }),
      signal: AbortSignal.timeout(30000)
    });
    if (res.ok) {
      const data = await res.json();
      const audio = data.audio_base64 || data.audio;
      if (audio) return { audio, voice: selectedVoice, source: 'backend' };
    }
  } catch (_) { /* fall through */ }

  if (!cfg.apiKey) throw new Error('No API key for TTS.');

  const res = await fetch('https://api.openai.com/v1/audio/speech', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${cfg.apiKey}` },
    body: JSON.stringify({
      model: 'tts-1-hd',
      input: text.slice(0, 4096),
      voice: selectedVoice,
      response_format: 'mp3'
    }),
    signal: AbortSignal.timeout(30000)
  });

  if (!res.ok) throw new Error(`TTS API error: ${res.status}`);

  const buffer = await res.arrayBuffer();
  const base64 = btoa(String.fromCharCode(...new Uint8Array(buffer)));
  return { audio: base64, voice: selectedVoice, source: 'openai-tts-hd' };
}

// ── VISION / IMAGE ANALYSIS ──────────────────────────────────────────────────
async function handleVision({ imageBase64, imageUrl, prompt, mimeType }) {
  const cfg = await getConfig();
  if (!cfg.apiKey) throw new Error('No API key for Vision.');

  const imageContent = imageUrl
    ? { type: 'image_url', image_url: { url: imageUrl, detail: 'high' } }
    : { type: 'image_url', image_url: { url: `data:${mimeType || 'image/jpeg'};base64,${imageBase64}`, detail: 'high' } };

  const res = await fetch('https://api.openai.com/v1/chat/completions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${cfg.apiKey}` },
    body: JSON.stringify({
      model: 'gpt-4o',
      max_tokens: 1200,
      messages: [{
        role: 'user',
        content: [
          imageContent,
          { type: 'text', text: prompt || 'Analyze this image in detail. Describe what you see, identify key elements, and provide any relevant insights.' }
        ]
      }]
    }),
    signal: AbortSignal.timeout(30000)
  });

  if (!res.ok) throw new Error(`Vision API error: ${res.status}`);
  const data = await res.json();
  return { analysis: data.choices[0].message.content, source: 'gpt-4o-vision' };
}

// ── BACKEND STATUS CHECK ─────────────────────────────────────────────────────
async function checkBackendStatus(backendUrl) {
  const url = backendUrl || DEFAULT_BASE;
  try {
    const res = await fetch(`${url}/api/status`, { signal: AbortSignal.timeout(3000) });
    return res.ok;
  } catch (_) {
    return false;
  }
}