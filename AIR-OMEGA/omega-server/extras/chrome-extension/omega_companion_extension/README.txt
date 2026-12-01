
text

# AIR OMEGA OS — Neural Companion Extension v8.0
# Chrome Extension | Built by Anyanwu Chidera Michael

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## WHAT'S NEW IN v8.0
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

✦ IMAGE GENERATION — DALL·E 3 (Standard & HD)
  Generate images from text prompts in 3 sizes:
  • 1024×1024 Square  • 1792×1024 Wide  • 1024×1792 Portrait
  Download, copy URL, or send directly to chat.

✦ TRANSLATION — 60+ Languages
  Translate any text, selected page content, or entire pages.
  Languages include: English, Spanish, French, German, Chinese,
  Japanese, Korean, Arabic, Hindi, Yoruba, Igbo, Hausa, Swahili,
  Portuguese, Russian, and 50+ more. Auto-detect source language.

✦ TEXT-TO-SPEECH (TTS) — OpenAI TTS HD
  6 voices: Alloy, Echo, Fable, Onyx, Nova, Shimmer
  Speaks any language. Download as MP3. Auto-play option.
  Works on translated text, AI responses, any custom text.

✦ VOICE INPUT (Speech-to-Text)
  Click the mic button to speak your message.
  Browser Web Speech API — works offline, no extra API cost.
  Transcribed directly into the chat input.

✦ UPGRADED CHAT — GPT-4o
  Full conversation history. Page context sent with every message.
  Every AI reply has: SPEAK | TRANSLATE | COPY action buttons.
  Notification badge on the avatar when new AI replies arrive.

✦ VISION / IMAGE ANALYSIS (via Chat)
  Ask OMEGA to analyze images on the page you're visiting.

✦ BRAND NEW POPUP UI
  Full-featured popup with tabs: Home | Image | Translate | Speak | Config
  Generate images, translate, and speak — all from the toolbar icon.
  No need to open the floating widget for these features.

✦ MINIMIZE BUTTON
  Collapse the widget to just the header bar without closing.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## INSTALL IN CHROME (3 steps)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. Open Chrome → chrome://extensions
2. Enable "Developer mode" (top-right toggle)
3. Click "Load unpacked" → select THIS FOLDER

Done. The OMEGA brain icon appears in your Chrome toolbar.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## SETUP
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. Start your backend:  python mains.py
2. Click the OMEGA icon → CONFIG tab
3. Set backend URL (default: http://127.0.0.1:5000)
4. Add your OpenAI API key for full feature access:
   • Used when backend is offline
   • Required for DALL·E 3, OpenAI TTS HD, translation
   • Get one at: https://platform.openai.com/api-keys

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## FLOATING WIDGET TABS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CHAT        — Full GPT-4o conversation with page context
IMAGE       — DALL·E 3 image generation
TRANSLATE   — 60+ language translator + page selection
SPEAK       — TTS synthesis, voice input, MP3 download
CONFIG      — Settings, backend URL, API key, toggles

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## BACKEND ENDPOINTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The extension calls these endpoints on your OMEGA OS backend.
They fall back to OpenAI directly if the backend is offline.

POST /api/chat            — Chat (already exists in v7)
POST /api/generate-image  — Image generation
POST /api/translate       — Translation
POST /api/tts             — Text-to-speech (returns base64 audio)
GET  /api/status          — Health check

Image gen request body:
{
  "prompt": "...",
  "size": "1024x1024",
  "quality": "standard",
  "style": "vivid"
}
Expected response: { "url": "https://..." }

TTS request body:
{
  "text": "...",
  "voice": "alloy",
  "language": "en"
}
Expected response: { "audio_base64": "..." }

Translation request body:
{
  "text": "...",
  "target_lang": "es",
  "source_lang": "auto"
}
Expected response: { "translation": "..." }

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## FILES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

manifest.json    — Extension config (v3)
content.js       — Floating widget injected into every page
companion.css    — Widget styles (OMEGA dark cyan theme)
background.js    — Service worker: chat, image gen, TTS, translate
popup.html       — Full-featured toolbar popup
icon16/48/128    — Extension icons

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## SUPPORTED LANGUAGES (60+)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

English, Spanish, French, German, Italian, Portuguese, Russian,
Chinese (Simplified), Japanese, Korean, Arabic, Hindi, Bengali,
Turkish, Dutch, Polish, Swedish, Norwegian, Danish, Finnish,
Greek, Czech, Romanian, Hungarian, Ukrainian, Vietnamese, Thai,
Indonesian, Malay, Persian, Hebrew, Swahili, Yoruba, Igbo,
Hausa, Amharic, Filipino, Urdu, Punjabi, Tamil, Telugu, Marathi,
Gujarati, Kannada, Malayalam, Sinhala, Nepali, Burmese, Khmer,
Lao, Georgian, Azerbaijani, Kazakh, Uzbek, Afrikaans, Albanian,
Serbian, Croatian, Slovak, Lithuanian, Latvian, Estonian,
Slovenian, Bulgarian

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## TTS VOICES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 Alloy   — Neutral, balanced
🔊 Echo    — Male, authoritative
📖 Fable   — British, expressive
🎙️ Onyx   — Deep, powerful
⭐ Nova    — Female, warm
✨ Shimmer — Soft, gentle

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## KEYBOARD SHORTCUTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Enter          → Send chat message
Shift+Enter    → New line in chat input
Escape         → Close the floating widget

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Built by Anyanwu Chidera Michael — AIR OMEGA OS v8.0
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━