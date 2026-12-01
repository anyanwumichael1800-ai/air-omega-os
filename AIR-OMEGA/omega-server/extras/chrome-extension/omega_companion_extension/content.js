/* AIR OMEGA OS — Neural Companion Content Script v8.0
   Features: Chat | Image Generation | Translation (50+ langs) | TTS | Voice Input | Vision */

(function () {
  if (document.getElementById('omega-companion-root')) return;

  const OMEGA_BASE = 'http://127.0.0.1:5000';
  const STORAGE_KEY = 'omega_companion_history';
  const MAX_HISTORY = 30;

  // ── LANGUAGES ──────────────────────────────────────────────────────────────
  const LANGUAGES = {
    'en':'English','es':'Spanish','fr':'French','de':'German','it':'Italian',
    'pt':'Portuguese','ru':'Russian','zh':'Chinese (Simplified)','ja':'Japanese',
    'ko':'Korean','ar':'Arabic','hi':'Hindi','bn':'Bengali','tr':'Turkish',
    'nl':'Dutch','pl':'Polish','sv':'Swedish','no':'Norwegian','da':'Danish',
    'fi':'Finnish','el':'Greek','cs':'Czech','ro':'Romanian','hu':'Hungarian',
    'uk':'Ukrainian','vi':'Vietnamese','th':'Thai','id':'Indonesian','ms':'Malay',
    'fa':'Persian','he':'Hebrew','sw':'Swahili','yo':'Yoruba','ig':'Igbo',
    'ha':'Hausa','am':'Amharic','tl':'Filipino','ur':'Urdu','pa':'Punjabi',
    'ta':'Tamil','te':'Telugu','mr':'Marathi','gu':'Gujarati','kn':'Kannada',
    'ml':'Malayalam','si':'Sinhala','ne':'Nepali','my':'Burmese','km':'Khmer',
    'lo':'Lao','ka':'Georgian','az':'Azerbaijani','kk':'Kazakh','uz':'Uzbek',
    'af':'Afrikaans','sq':'Albanian','sr':'Serbian','hr':'Croatian','sk':'Slovak',
    'lt':'Lithuanian','lv':'Latvian','et':'Estonian','sl':'Slovenian','bg':'Bulgarian'
  };

  const TTS_VOICES = [
    { id:'alloy',   label:'Alloy',   emoji:'🤖', desc:'Neutral' },
    { id:'echo',    label:'Echo',    emoji:'🔊', desc:'Male' },
    { id:'fable',   label:'Fable',   emoji:'📖', desc:'British' },
    { id:'onyx',    label:'Onyx',    emoji:'🎙️', desc:'Deep' },
    { id:'nova',    label:'Nova',    emoji:'⭐', desc:'Female' },
    { id:'shimmer', label:'Shimmer', emoji:'✨', desc:'Soft' }
  ];

  // ── BUILD UI ────────────────────────────────────────────────────────────────
  const root = document.createElement('div');
  root.id = 'omega-companion-root';

  const langOptions = Object.entries(LANGUAGES)
    .map(([code, name]) => `<option value="${code}">${name}</option>`)
    .join('');

  const voiceCards = TTS_VOICES.map(v => `
    <div class="omega-voice-card${v.id==='alloy'?' selected':''}" data-voice="${v.id}">
      <span class="voice-emoji">${v.emoji}</span>${v.label}<br>
      <span style="font-size:8.5px;opacity:0.6">${v.desc}</span>
    </div>`).join('');

  root.innerHTML = `
    <div id="omega-toast"></div>
    <div id="omega-chat-panel" class="omega-hidden">

      <!-- HEADER -->
      <div id="omega-panel-header">
        <div class="omega-dot"></div>
        <span class="omega-title">AIR OMEGA OS</span>
        <span class="omega-site-badge" id="omega-site-name"></span>
        <span id="omega-backend-status"></span>
        <button id="omega-minimize-btn" title="Minimize">—</button>
        <button id="omega-close-btn" title="Close">✕</button>
      </div>

      <!-- TAB BAR -->
      <div id="omega-tabs">
        <button class="omega-tab active" data-tab="chat">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
          CHAT
        </button>
        <button class="omega-tab" data-tab="image">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
          IMAGE
        </button>
        <button class="omega-tab" data-tab="translate">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="m22 22-5-10-5 10"/><path d="M14 18h6"/></svg>
          TRANSLATE
        </button>
        <button class="omega-tab" data-tab="speak">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>
          SPEAK
        </button>
        <button class="omega-tab" data-tab="settings">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
          CONFIG
        </button>
      </div>

      <!-- CHAT TAB -->
      <div class="omega-tab-panel active" id="omega-tab-chat">
        <div id="omega-messages"></div>
        <div id="omega-context-strip">
          <span class="ctx-label">PAGE</span>
          <span class="ctx-url" id="omega-ctx-url"></span>
        </div>
        <div id="omega-input-row">
          <textarea id="omega-input" rows="1" placeholder="ASK OMEGA ANYTHING... (Shift+Enter = new line)" maxlength="4000"></textarea>
          <div class="omega-send-btn-group">
            <button id="omega-send-btn" title="Send (Enter)">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>
              </svg>
            </button>
            <button id="omega-voice-btn" title="Voice Input (hold to record)">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/></svg>
            </button>
          </div>
        </div>
      </div>

      <!-- IMAGE GENERATION TAB -->
      <div class="omega-tab-panel" id="omega-tab-image">
        <div id="omega-image-panel">
          <div>
            <span class="omega-field-label">Prompt</span>
            <textarea class="omega-textarea" id="omega-img-prompt" placeholder="A cyberpunk cityscape at dusk, neon reflections on wet streets, ultra-detailed..."></textarea>
          </div>
          <div class="omega-row">
            <div>
              <span class="omega-field-label">Size</span>
              <select class="omega-select" id="omega-img-size">
                <option value="1024x1024">1024×1024 (Square)</option>
                <option value="1792x1024">1792×1024 (Wide)</option>
                <option value="1024x1792">1024×1792 (Portrait)</option>
              </select>
            </div>
            <div>
              <span class="omega-field-label">Quality</span>
              <select class="omega-select" id="omega-img-quality">
                <option value="standard">Standard</option>
                <option value="hd">HD</option>
              </select>
            </div>
          </div>
          <div class="omega-row">
            <div>
              <span class="omega-field-label">Style</span>
              <select class="omega-select" id="omega-img-style">
                <option value="vivid">Vivid</option>
                <option value="natural">Natural</option>
              </select>
            </div>
          </div>
          <div id="omega-gen-status">// DALL·E 3 ready — describe your vision</div>
          <button class="omega-gen-btn" id="omega-gen-btn">⚡ GENERATE IMAGE</button>
          <img id="omega-generated-image" alt="Generated image" />
          <div class="omega-image-actions" id="omega-img-download-row">
            <button class="omega-action-btn" id="omega-img-download">⬇ DOWNLOAD</button>
            <button class="omega-action-btn" id="omega-img-copy-url">📋 COPY URL</button>
            <button class="omega-action-btn" id="omega-img-to-chat">💬 SEND TO CHAT</button>
          </div>
          <div class="omega-small" id="omega-img-revised-prompt"></div>
        </div>
      </div>

      <!-- TRANSLATE TAB -->
      <div class="omega-tab-panel" id="omega-tab-translate">
        <div id="omega-translate-panel">
          <!-- Page selection quick bar -->
          <div class="omega-page-selection-bar" id="omega-selection-bar">
            <div class="omega-selection-text" id="omega-selected-text-preview"></div>
            <div class="omega-selection-actions">
              <button class="omega-action-btn" id="omega-translate-selection">🌐 TRANSLATE SELECTION</button>
              <button class="omega-action-btn" id="omega-speak-selection">🔊 SPEAK SELECTION</button>
            </div>
          </div>
          <div>
            <span class="omega-field-label">Text to Translate</span>
            <textarea class="omega-textarea" id="omega-translate-input" placeholder="Enter text, or select text on the page above..."></textarea>
          </div>
          <div class="omega-row">
            <div>
              <span class="omega-field-label">From</span>
              <select class="omega-select" id="omega-source-lang">
                <option value="auto">Auto-Detect</option>
                ${langOptions}
              </select>
            </div>
            <div>
              <span class="omega-field-label">To</span>
              <select class="omega-select" id="omega-target-lang">
                ${langOptions}
              </select>
            </div>
          </div>
          <div class="omega-row">
            <button class="omega-gen-btn" id="omega-translate-btn">🌐 TRANSLATE</button>
            <button class="omega-gen-btn" id="omega-translate-page-btn" style="background:rgba(167,139,250,0.08);border-color:rgba(167,139,250,0.3);color:#a78bfa;">📄 TRANSLATE PAGE</button>
          </div>
          <div>
            <span class="omega-field-label">Translation</span>
            <div id="omega-translate-output"><span class="placeholder-text">Translation will appear here...</span></div>
            <div class="omega-lang-detect-badge" id="omega-lang-detect-badge"></div>
          </div>
          <div class="omega-row" id="omega-translate-actions" style="display:none">
            <button class="omega-action-btn" id="omega-copy-translation">📋 COPY</button>
            <button class="omega-action-btn" id="omega-speak-translation">🔊 SPEAK</button>
            <button class="omega-action-btn" id="omega-translate-to-chat">💬 TO CHAT</button>
          </div>
        </div>
      </div>

      <!-- SPEAK / TTS TAB -->
      <div class="omega-tab-panel" id="omega-tab-speak">
        <div id="omega-speak-panel">
          <div>
            <span class="omega-field-label">Text to Speak</span>
            <textarea class="omega-textarea" id="omega-tts-input" placeholder="Type or paste text to convert to speech in any language..."></textarea>
          </div>
          <div>
            <span class="omega-field-label">Language</span>
            <select class="omega-select" id="omega-tts-lang">
              ${langOptions}
            </select>
          </div>
          <div>
            <span class="omega-field-label">Voice</span>
            <div class="omega-voice-grid" id="omega-voice-grid">${voiceCards}</div>
          </div>
          <button class="omega-gen-btn" id="omega-tts-btn">🔊 SYNTHESIZE SPEECH</button>
          <audio id="omega-tts-player" controls></audio>
          <div class="omega-row" id="omega-tts-actions" style="display:none">
            <button class="omega-action-btn" id="omega-tts-download">⬇ DOWNLOAD MP3</button>
            <button class="omega-action-btn" id="omega-tts-to-chat">💬 TO CHAT</button>
          </div>
          <div class="omega-divider"></div>
          <div>
            <span class="omega-field-label">Live Voice Input (Speech-to-Text)</span>
            <button class="omega-gen-btn" id="omega-stt-btn" style="background:rgba(251,191,36,0.08);border-color:rgba(251,191,36,0.3);color:#fbbf24;">🎤 START RECORDING</button>
            <div class="omega-small" id="omega-stt-status">Click to record. Your speech will be transcribed into the Chat input.</div>
          </div>
        </div>
      </div>

      <!-- SETTINGS TAB -->
      <div class="omega-tab-panel" id="omega-tab-settings">
        <div id="omega-settings-panel">
          <div class="omega-section-divider">BACKEND</div>
          <div id="omega-settings-status-row" style="display:flex;align-items:center;justify-content:space-between;">
            <span class="omega-small">OMEGA OS Status</span>
            <span id="omega-settings-status-pill" class="omega-status-pill offline"><span class="pill-dot"></span>CHECKING...</span>
          </div>
          <div>
            <span class="omega-field-label">Backend URL</span>
            <input class="omega-text-input" id="omega-cfg-backend" type="text" placeholder="http://127.0.0.1:5000" />
          </div>

          <div class="omega-section-divider">API KEY (FALLBACK)</div>
          <div>
            <span class="omega-field-label">OpenAI API Key</span>
            <input class="omega-text-input" id="omega-cfg-apikey" type="password" placeholder="sk-..." autocomplete="off"/>
          </div>

          <div class="omega-section-divider">BEHAVIOR</div>
          <div class="omega-toggle-row">
            <span class="omega-toggle-label">Auto-speak AI responses</span>
            <label class="omega-toggle"><input type="checkbox" id="omega-cfg-autospeak"><span class="slider"></span></label>
          </div>
          <div class="omega-toggle-row">
            <span class="omega-toggle-label">Show page context strip</span>
            <label class="omega-toggle"><input type="checkbox" id="omega-cfg-showctx" checked><span class="slider"></span></label>
          </div>
          <div>
            <span class="omega-field-label">Default TTS Voice</span>
            <select class="omega-select" id="omega-cfg-voice">
              ${TTS_VOICES.map(v => `<option value="${v.id}">${v.emoji} ${v.label} — ${v.desc}</option>`).join('')}
            </select>
          </div>

          <button class="omega-gen-btn" id="omega-cfg-save">⚡ SAVE CONFIGURATION</button>
          <div class="omega-divider"></div>
          <button class="omega-gen-btn" id="omega-cfg-clear" style="background:rgba(255,50,80,0.06);border-color:rgba(255,50,80,0.25);color:rgba(255,80,100,0.8);">🗑 CLEAR CHAT HISTORY</button>
        </div>
      </div>

    </div>

    <!-- AVATAR BUTTON -->
    <button id="omega-avatar-btn" title="AIR OMEGA OS — Neural Companion v8.0">
      <div id="omega-notif-badge">0</div>
      <svg viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg">
        <circle cx="14" cy="14" r="9" stroke="#00e5ff" stroke-width="1.5"/>
        <path d="M10 11 Q10 8 14 8 Q18 8 18 11 Q20 11 20 13.5 Q20 16 18 16 L10 16 Q8 16 8 13.5 Q8 11 10 11Z" fill="rgba(0,229,255,0.12)" stroke="#00e5ff" stroke-width="1.2"/>
        <line x1="14" y1="8" x2="14" y2="16" stroke="#00e5ff" stroke-width="1" opacity="0.5"/>
        <circle cx="11" cy="12" r="1" fill="#00e5ff" opacity="0.8"/>
        <circle cx="17" cy="12" r="1" fill="#00e5ff" opacity="0.8"/>
        <path d="M11 16 L11 19 M14 16 L14 20 M17 16 L17 19" stroke="#00e5ff" stroke-width="1.2" stroke-linecap="round" opacity="0.6"/>
        <circle cx="14" cy="20.5" r="1.2" fill="#00e5ff" opacity="0.5"/>
      </svg>
    </button>
  `;

  document.body.appendChild(root);

  // ── ELEMENT REFS ────────────────────────────────────────────────────────────
  const avatarBtn   = document.getElementById('omega-avatar-btn');
  const chatPanel   = document.getElementById('omega-chat-panel');
  const closeBtn    = document.getElementById('omega-close-btn');
  const minimizeBtn = document.getElementById('omega-minimize-btn');
  const messagesEl  = document.getElementById('omega-messages');
  const inputEl     = document.getElementById('omega-input');
  const sendBtn     = document.getElementById('omega-send-btn');
  const voiceBtn    = document.getElementById('omega-voice-btn');
  const ctxUrl      = document.getElementById('omega-ctx-url');
  const siteName    = document.getElementById('omega-site-name');
  const toast       = document.getElementById('omega-toast');
  const notifBadge  = document.getElementById('omega-notif-badge');
  const bkStatus    = document.getElementById('omega-backend-status');

  // ── STATE ───────────────────────────────────────────────────────────────────
  let isOpen = false;
  let isMinimized = false;
  let isProcessing = false;
  let chatHistory = [];
  let activeTab = 'chat';
  let selectedVoice = 'alloy';
  let autoSpeak = false;
  let currentTtsAudio = null;
  let currentImageUrl = null;
  let lastTranslation = '';
  let notifCount = 0;
  let mediaRecorder = null;
  let isRecording = false;

  // ── INIT ────────────────────────────────────────────────────────────────────
  const pageUrl   = location.hostname + location.pathname;
  const pageTitle = document.title.slice(0, 50) || location.hostname;
  ctxUrl.textContent   = pageUrl.slice(0, 55);
  siteName.textContent = location.hostname.replace('www.', '').slice(0, 20);

  // Load settings and history
  chrome.storage.local.get([
    STORAGE_KEY, 'omega_api_key', 'omega_backend_url',
    'omega_tts_voice', 'omega_auto_speak', 'omega_showctx'
  ], (result) => {
    selectedVoice = result.omega_tts_voice || 'alloy';
    autoSpeak = result.omega_auto_speak || false;

    // Populate settings form
    const cfgBackend = document.getElementById('omega-cfg-backend');
    const cfgKey     = document.getElementById('omega-cfg-apikey');
    const cfgVoice   = document.getElementById('omega-cfg-voice');
    const cfgSpeak   = document.getElementById('omega-cfg-autospeak');
    const cfgCtx     = document.getElementById('omega-cfg-showctx');

    if (cfgBackend) cfgBackend.value = result.omega_backend_url || 'http://127.0.0.1:5000';
    if (cfgKey && result.omega_api_key) cfgKey.value = result.omega_api_key;
    if (cfgVoice) cfgVoice.value = selectedVoice;
    if (cfgSpeak) cfgSpeak.checked = autoSpeak;
    if (cfgCtx) cfgCtx.checked = result.omega_showctx !== false;

    // Select correct voice card
    document.querySelectorAll('.omega-voice-card').forEach(c => {
      c.classList.toggle('selected', c.dataset.voice === selectedVoice);
    });

    // Restore history
    const saved = result[STORAGE_KEY] || [];
    if (saved.length > 0) {
      saved.slice(-8).forEach(m => renderMessage(m.role === 'user' ? 'user' : 'ai', m.content, false));
      chatHistory = saved.slice(-MAX_HISTORY);
    } else {
      renderMessage('ai', '// OMEGA NEURAL LINK v8.0 ESTABLISHED\n// DALL·E 3 image generation — active\n// Translation engine — 60+ languages\n// TTS / Voice synthesis — HD quality\n// Ask me anything.', false);
    }

    // Set default target lang to English
    const tgtLang = document.getElementById('omega-target-lang');
    if (tgtLang) tgtLang.value = 'en';
    const ttsLang = document.getElementById('omega-tts-lang');
    if (ttsLang) ttsLang.value = 'en';
  });

  // Check backend status
  checkAndShowStatus();

  // ── PANEL OPEN / CLOSE / MINIMIZE ──────────────────────────────────────────
  function openPanel() {
    isOpen = true;
    isMinimized = false;
    chatPanel.classList.remove('omega-hidden');
    chatPanel.style.maxHeight = '600px';
    avatarBtn.classList.add('omega-open');
    notifCount = 0;
    notifBadge.textContent = '0';
    notifBadge.classList.remove('show');
    if (activeTab === 'chat') setTimeout(() => inputEl.focus(), 150);
    scrollToBottom();
  }

  function closePanel() {
    isOpen = false;
    chatPanel.classList.add('omega-hidden');
    avatarBtn.classList.remove('omega-open');
  }

  function minimizePanel() {
    isMinimized = !isMinimized;
    chatPanel.style.maxHeight = isMinimized ? '42px' : '600px';
    chatPanel.style.overflow = isMinimized ? 'hidden' : '';
  }

  avatarBtn.addEventListener('click', () => isOpen ? closePanel() : openPanel());
  closeBtn.addEventListener('click', closePanel);
  minimizeBtn.addEventListener('click', minimizePanel);

  // ── TABS ────────────────────────────────────────────────────────────────────
  document.querySelectorAll('.omega-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      const target = tab.dataset.tab;
      activeTab = target;
      document.querySelectorAll('.omega-tab').forEach(t => t.classList.toggle('active', t.dataset.tab === target));
      document.querySelectorAll('.omega-tab-panel').forEach(p => {
        p.classList.toggle('active', p.id === `omega-tab-${target}`);
      });
      if (target === 'settings') checkAndShowStatus();
    });
  });

  // ── CHAT SEND ───────────────────────────────────────────────────────────────
  async function sendMessage() {
    const text = inputEl.value.trim();
    if (!text || isProcessing) return;
    inputEl.value = '';
    inputEl.style.height = 'auto';
    isProcessing = true;
    avatarBtn.classList.add('thinking');

    renderMessage('user', text, true);
    const pageContext = `[PAGE: ${document.title} | URL: ${location.href}]\n${text}`;
    chatHistory.push({ role: 'user', content: pageContext });
    const typingEl = showTyping();

    try {
      const response = await sendToBackground('OMEGA_QUERY', {
        text,
        pageUrl: location.href,
        pageTitle: document.title,
        pageText: getPageSummary(),
        history: chatHistory.slice(-10)
      });
      typingEl.remove();
      const reply = response?.text || 'No response.';
      renderMessage('ai', reply, true);
      chatHistory.push({ role: 'assistant', content: reply });
      saveHistory();

      if (autoSpeak) speakText(reply);
      bumpNotif();
    } catch (err) {
      typingEl.remove();
      renderMessage('ai', `// ERROR: ${err.message || 'Connection failed'}\n// Ensure backend is running or API key is set.`, true);
    }

    isProcessing = false;
    avatarBtn.classList.remove('thinking');
    if (activeTab === 'chat') inputEl.focus();
  }

  function bumpNotif() {
    if (!isOpen) {
      notifCount++;
      notifBadge.textContent = notifCount;
      notifBadge.classList.add('show');
    }
  }

  // ── IMAGE GENERATION ─────────────────────────────────────────────────────
  const genBtn     = document.getElementById('omega-gen-btn');
  const genStatus  = document.getElementById('omega-gen-status');
  const genImg     = document.getElementById('omega-generated-image');
  const imgActions = document.getElementById('omega-img-download-row');
  const imgRevised = document.getElementById('omega-img-revised-prompt');

  genBtn.addEventListener('click', async () => {
    const prompt  = document.getElementById('omega-img-prompt').value.trim();
    const size    = document.getElementById('omega-img-size').value;
    const quality = document.getElementById('omega-img-quality').value;
    const style   = document.getElementById('omega-img-style').value;

    if (!prompt) { showToast('Enter a prompt first', 'error'); return; }

    genBtn.disabled = true;
    genBtn.classList.add('loading');
    genBtn.textContent = '⚡ GENERATING...';
    genStatus.textContent = '// Sending to DALL·E 3...';
    genStatus.className = '';
    genImg.classList.remove('show');
    imgActions.classList.remove('show');
    imgRevised.textContent = '';

    try {
      const result = await sendToBackground('OMEGA_IMAGE_GEN', { prompt, size, quality, style });
      currentImageUrl = result.url;
      genImg.src = result.url;
      genImg.classList.add('show');
      imgActions.classList.add('show');
      if (result.revised_prompt && result.revised_prompt !== prompt) {
        imgRevised.textContent = `// DALL·E revised: "${result.revised_prompt.slice(0, 120)}..."`;
      }
      genStatus.textContent = `// Image generated ✓ (${quality.toUpperCase()} · ${size})`;
      genStatus.className = 'success';
      showToast('Image generated!', 'success');
    } catch (err) {
      genStatus.textContent = `// ERROR: ${err.message}`;
      genStatus.className = 'error';
      showToast('Generation failed', 'error');
    }

    genBtn.disabled = false;
    genBtn.classList.remove('loading');
    genBtn.textContent = '⚡ GENERATE IMAGE';
  });

  document.getElementById('omega-img-download').addEventListener('click', () => {
    if (!currentImageUrl) return;
    const a = document.createElement('a');
    a.href = currentImageUrl;
    a.download = 'omega-image.png';
    a.target = '_blank';
    a.click();
  });

  document.getElementById('omega-img-copy-url').addEventListener('click', () => {
    if (!currentImageUrl) return;
    navigator.clipboard.writeText(currentImageUrl).then(() => showToast('URL copied!', 'success'));
  });

  document.getElementById('omega-img-to-chat').addEventListener('click', () => {
    if (!currentImageUrl) return;
    switchTab('chat');
    renderImageInChat(currentImageUrl, document.getElementById('omega-img-prompt').value);
  });

  function renderImageInChat(url, prompt) {
    const msgEl = document.createElement('div');
    msgEl.className = 'omega-msg omega-msg-image omega-msg-ai';
    msgEl.innerHTML = `
      <div class="omega-msg-label">OMEGA — IMAGE</div>
      <div class="omega-bubble">
        <img src="${url}" alt="Generated image" style="max-width:100%;border-radius:6px;"/>
        <div class="omega-img-caption">// ${prompt.slice(0, 80)}${prompt.length > 80 ? '...' : ''}</div>
        <div class="omega-img-actions">
          <button class="omega-action-btn" onclick="window.open('${url}','_blank')">🔗 OPEN</button>
          <a class="omega-action-btn" href="${url}" download="omega-image.png" target="_blank">⬇ SAVE</a>
        </div>
      </div>`;
    messagesEl.appendChild(msgEl);
    scrollToBottom();
  }

  // ── TRANSLATION ─────────────────────────────────────────────────────────────
  const translateBtn     = document.getElementById('omega-translate-btn');
  const translatePageBtn = document.getElementById('omega-translate-page-btn');
  const translateOutput  = document.getElementById('omega-translate-output');
  const translateActions = document.getElementById('omega-translate-actions');
  const detectBadge      = document.getElementById('omega-lang-detect-badge');

  async function doTranslation(textToTranslate) {
    const srcLang = document.getElementById('omega-source-lang').value;
    const tgtLang = document.getElementById('omega-target-lang').value;

    if (!textToTranslate) { showToast('Enter text to translate', 'error'); return; }

    translateBtn.disabled = true;
    translateBtn.textContent = '🌐 TRANSLATING...';
    translateOutput.innerHTML = '<span class="placeholder-text">// Translating...</span>';
    translateActions.style.display = 'none';

    try {
      const result = await sendToBackground('OMEGA_TRANSLATE', {
        text: textToTranslate,
        targetLang: tgtLang,
        sourceLang: srcLang === 'auto' ? null : srcLang
      });
      lastTranslation = result.translated;
      translateOutput.textContent = result.translated;
      detectBadge.textContent = `// Translated to ${result.targetName}`;
      translateActions.style.display = 'flex';
      showToast(`Translated to ${result.targetName}`, 'success');
    } catch (err) {
      translateOutput.innerHTML = `<span style="color:#ff3355">// ERROR: ${err.message}</span>`;
      showToast('Translation failed', 'error');
    }

    translateBtn.disabled = false;
    translateBtn.textContent = '🌐 TRANSLATE';
  }

  translateBtn.addEventListener('click', () => {
    doTranslation(document.getElementById('omega-translate-input').value.trim());
  });

  translatePageBtn.addEventListener('click', async () => {
    const pageText = getPageSummary(1500);
    document.getElementById('omega-translate-input').value = pageText;
    doTranslation(pageText);
  });

  document.getElementById('omega-copy-translation').addEventListener('click', () => {
    navigator.clipboard.writeText(lastTranslation).then(() => showToast('Copied!', 'success'));
  });

  document.getElementById('omega-speak-translation').addEventListener('click', () => {
    if (lastTranslation) {
      const tgtLang = document.getElementById('omega-target-lang').value;
      speakText(lastTranslation, tgtLang);
    }
  });

  document.getElementById('omega-translate-to-chat').addEventListener('click', () => {
    if (lastTranslation) {
      switchTab('chat');
      renderMessage('ai', `// TRANSLATION:\n${lastTranslation}`, true);
    }
  });

  // Page selection detection
  document.addEventListener('mouseup', () => {
    const sel = window.getSelection()?.toString()?.trim();
    const bar = document.getElementById('omega-selection-bar');
    const preview = document.getElementById('omega-selected-text-preview');
    if (sel && sel.length > 10 && sel.length < 2000) {
      preview.textContent = sel.length > 80 ? sel.slice(0, 80) + '...' : sel;
      bar.classList.add('show');
      // pre-fill translate input
      document.getElementById('omega-translate-input').value = sel;
    } else {
      bar.classList.remove('show');
    }
  });

  document.getElementById('omega-translate-selection').addEventListener('click', () => {
    const sel = window.getSelection()?.toString()?.trim();
    if (sel) {
      document.getElementById('omega-translate-input').value = sel;
      doTranslation(sel);
    }
  });

  document.getElementById('omega-speak-selection').addEventListener('click', () => {
    const sel = window.getSelection()?.toString()?.trim();
    if (sel) speakText(sel);
  });

  // ── TTS / SPEAK ─────────────────────────────────────────────────────────────
  const ttsBtn     = document.getElementById('omega-tts-btn');
  const ttsPlayer  = document.getElementById('omega-tts-player');
  const ttsActions = document.getElementById('omega-tts-actions');

  async function speakText(text, lang) {
    const voice = selectedVoice;
    ttsBtn.disabled = true;
    ttsBtn.textContent = '🔊 SYNTHESIZING...';

    try {
      const result = await sendToBackground('OMEGA_TTS', { text, voice, lang: lang || 'en' });
      const audioSrc = `data:audio/mp3;base64,${result.audio}`;
      ttsPlayer.src = audioSrc;
      ttsPlayer.classList.add('show');
      ttsPlayer.play();
      currentTtsAudio = { base64: result.audio, voice: result.voice };
      ttsActions.style.display = 'flex';
    } catch (err) {
      showToast(`TTS failed: ${err.message}`, 'error');
    }

    ttsBtn.disabled = false;
    ttsBtn.textContent = '🔊 SYNTHESIZE SPEECH';
  }

  ttsBtn.addEventListener('click', () => {
    const text = document.getElementById('omega-tts-input').value.trim();
    const lang = document.getElementById('omega-tts-lang').value;
    if (!text) { showToast('Enter text to speak', 'error'); return; }
    speakText(text, lang);
  });

  document.getElementById('omega-tts-download').addEventListener('click', () => {
    if (!currentTtsAudio) return;
    const a = document.createElement('a');
    a.href = `data:audio/mp3;base64,${currentTtsAudio.base64}`;
    a.download = `omega-speech-${currentTtsAudio.voice}.mp3`;
    a.click();
    showToast('Downloading MP3...', 'success');
  });

  document.getElementById('omega-tts-to-chat').addEventListener('click', () => {
    const text = document.getElementById('omega-tts-input').value.trim();
    if (text) {
      switchTab('chat');
      renderMessage('ai', `// SYNTHESIZED SPEECH:\n${text.slice(0, 150)}${text.length > 150 ? '...' : ''}`, true);
    }
  });

  // Voice card selection
  document.getElementById('omega-voice-grid').addEventListener('click', (e) => {
    const card = e.target.closest('.omega-voice-card');
    if (!card) return;
    document.querySelectorAll('.omega-voice-card').forEach(c => c.classList.remove('selected'));
    card.classList.add('selected');
    selectedVoice = card.dataset.voice;
  });

  // AI message TTS buttons (delegated)
  messagesEl.addEventListener('click', (e) => {
    if (e.target.classList.contains('omega-action-btn') && e.target.dataset.action === 'speak') {
      const text = e.target.dataset.text;
      if (text) {
        switchTab('speak');
        document.getElementById('omega-tts-input').value = text;
        speakText(text);
      }
    }
    if (e.target.classList.contains('omega-action-btn') && e.target.dataset.action === 'translate') {
      const text = e.target.dataset.text;
      if (text) {
        switchTab('translate');
        document.getElementById('omega-translate-input').value = text;
      }
    }
    if (e.target.classList.contains('omega-action-btn') && e.target.dataset.action === 'copy') {
      navigator.clipboard.writeText(e.target.dataset.text || '').then(() => showToast('Copied!', 'success'));
    }
  });

  // ── VOICE INPUT (STT) ────────────────────────────────────────────────────────
  const sttBtn    = document.getElementById('omega-stt-btn');
  const sttStatus = document.getElementById('omega-stt-status');

  // Browser Web Speech API for real-time transcription
  if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = 'en-US';

    recognition.onstart = () => {
      isRecording = true;
      sttBtn.textContent = '🔴 RECORDING... (click to stop)';
      sttStatus.textContent = '// Listening...';
      voiceBtn.classList.add('recording');
    };

    recognition.onresult = (e) => {
      const transcript = Array.from(e.results).map(r => r[0].transcript).join('');
      inputEl.value = transcript;
      sttStatus.textContent = `// "${transcript.slice(0, 60)}"`;
    };

    recognition.onend = () => {
      isRecording = false;
      sttBtn.textContent = '🎤 START RECORDING';
      voiceBtn.classList.remove('recording');
      if (inputEl.value.trim()) sttStatus.textContent = '// Transcription complete. Press Enter to send.';
    };

    recognition.onerror = (e) => {
      isRecording = false;
      sttBtn.textContent = '🎤 START RECORDING';
      voiceBtn.classList.remove('recording');
      sttStatus.textContent = `// Error: ${e.error}`;
    };

    sttBtn.addEventListener('click', () => {
      if (isRecording) { recognition.stop(); }
      else { recognition.start(); }
    });

    voiceBtn.addEventListener('click', () => {
      if (isRecording) { recognition.stop(); }
      else { switchTab('chat'); recognition.start(); }
    });
  } else {
    sttBtn.textContent = '🎤 NOT SUPPORTED';
    sttBtn.disabled = true;
    sttStatus.textContent = '// Use Chrome for voice input support.';
    voiceBtn.style.display = 'none';
  }

  // ── SETTINGS ────────────────────────────────────────────────────────────────
  document.getElementById('omega-cfg-save').addEventListener('click', () => {
    const backend  = document.getElementById('omega-cfg-backend').value.trim() || 'http://127.0.0.1:5000';
    const apiKey   = document.getElementById('omega-cfg-apikey').value.trim();
    const voice    = document.getElementById('omega-cfg-voice').value;
    const autoTTS  = document.getElementById('omega-cfg-autospeak').checked;
    const showCtx  = document.getElementById('omega-cfg-showctx').checked;

    selectedVoice = voice;
    autoSpeak = autoTTS;
    document.getElementById('omega-context-strip').style.display = showCtx ? 'flex' : 'none';

    chrome.storage.local.set({
      omega_backend_url: backend,
      omega_api_key: apiKey,
      omega_tts_voice: voice,
      omega_auto_speak: autoTTS,
      omega_showctx: showCtx
    }, () => {
      showToast('Configuration saved!', 'success');
      checkAndShowStatus();
    });
  });

  document.getElementById('omega-cfg-clear').addEventListener('click', () => {
    chrome.storage.local.remove([STORAGE_KEY], () => {
      chatHistory = [];
      messagesEl.innerHTML = '';
      renderMessage('ai', '// Chat history cleared. OMEGA link re-established.', false);
      showToast('History cleared', 'success');
    });
  });

  // ── STATUS CHECK ─────────────────────────────────────────────────────────────
  async function checkAndShowStatus() {
    sendToBackground('GET_STATUS', {}).then(res => {
      const pill = document.getElementById('omega-settings-status-pill');
      if (res?.online) {
        if (pill) { pill.className = 'omega-status-pill online'; pill.innerHTML = '<span class="pill-dot"></span>ONLINE ✓'; }
        bkStatus.innerHTML = `<span style="font-size:9px;color:#00e5aa;margin-left:4px;">● ON</span>`;
      } else {
        if (pill) { pill.className = 'omega-status-pill offline'; pill.innerHTML = '<span class="pill-dot"></span>OFFLINE'; }
        bkStatus.innerHTML = `<span style="font-size:9px;color:#ff3355;margin-left:4px;">● OFF</span>`;
      }
    }).catch(() => {});
  }

  // ── HELPERS ─────────────────────────────────────────────────────────────────
  function sendToBackground(type, payload) {
    return new Promise((resolve, reject) => {
      chrome.runtime.sendMessage({ type, ...payload }, (response) => {
        if (chrome.runtime.lastError) reject(chrome.runtime.lastError);
        else if (response?.error) reject(new Error(response.error));
        else resolve(response);
      });
    });
  }

  function getPageSummary(limit = 800) {
    const clone = document.body.cloneNode(true);
    clone.querySelectorAll('script,style,noscript,[hidden]').forEach(el => el.remove());
    return (clone.innerText || clone.textContent || '').replace(/\s+/g, ' ').trim().slice(0, limit);
  }

  function renderMessage(role, text, animate) {
    const msgEl = document.createElement('div');
    msgEl.className = `omega-msg omega-msg-${role}`;
    if (!animate) msgEl.style.animation = 'none';

    const label = document.createElement('div');
    label.className = 'omega-msg-label';
    label.textContent = role === 'user' ? 'YOU' : 'OMEGA';

    const bubble = document.createElement('div');
    bubble.className = 'omega-bubble';
    bubble.textContent = text;

    if (role === 'ai') {
      const actions = document.createElement('div');
      actions.className = 'omega-bubble-actions';
      actions.innerHTML = `
        <button class="omega-action-btn" data-action="speak" data-text="${encodeText(text)}">🔊 SPEAK</button>
        <button class="omega-action-btn" data-action="translate" data-text="${encodeText(text)}">🌐 TRANSLATE</button>
        <button class="omega-action-btn" data-action="copy" data-text="${encodeText(text)}">📋 COPY</button>`;
      // Decode on click
      actions.querySelectorAll('.omega-action-btn').forEach(btn => {
        const raw = btn.dataset.text;
        btn.dataset.text = decodeText(raw);
      });
      msgEl.appendChild(label);
      msgEl.appendChild(bubble);
      msgEl.appendChild(actions);
    } else {
      msgEl.appendChild(bubble);
      msgEl.appendChild(label);
    }

    messagesEl.appendChild(msgEl);
    scrollToBottom();
    return msgEl;
  }

  function encodeText(t) { return t.replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
  function decodeText(t) { return t.replace(/&quot;/g, '"').replace(/&#39;/g, "'"); }

  function showTyping() {
    const el = document.createElement('div');
    el.className = 'omega-msg omega-msg-ai';
    el.innerHTML = `<div class="omega-msg-label">OMEGA</div>
      <div class="omega-bubble omega-typing-dots"><span></span><span></span><span></span></div>`;
    messagesEl.appendChild(el);
    scrollToBottom();
    return el;
  }

  function scrollToBottom() {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function saveHistory() {
    chrome.storage.local.set({ [STORAGE_KEY]: chatHistory.slice(-MAX_HISTORY) });
  }

  function switchTab(tabName) {
    document.querySelectorAll('.omega-tab').forEach(t => t.classList.toggle('active', t.dataset.tab === tabName));
    document.querySelectorAll('.omega-tab-panel').forEach(p => {
      p.classList.toggle('active', p.id === `omega-tab-${tabName}`);
    });
    activeTab = tabName;
    if (!isOpen) openPanel();
  }

  let toastTimeout;
  function showToast(msg, type = '') {
    toast.textContent = msg;
    toast.className = `show ${type}`;
    clearTimeout(toastTimeout);
    toastTimeout = setTimeout(() => { toast.className = ''; }, 2500);
  }

  // ── INPUT EVENTS ─────────────────────────────────────────────────────────────
  sendBtn.addEventListener('click', sendMessage);
  inputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });
  inputEl.addEventListener('input', () => {
    inputEl.style.height = 'auto';
    inputEl.style.height = Math.min(inputEl.scrollHeight, 90) + 'px';
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && isOpen) closePanel();
  });

  // ── DRAGGABLE ────────────────────────────────────────────────────────────────
  let isDragging = false, dragOffX = 0, dragOffY = 0;
  avatarBtn.addEventListener('mousedown', (e) => {
    if (e.button !== 0) return;
    isDragging = false;
    dragOffX = e.clientX; dragOffY = e.clientY;
    const onMove = (ev) => {
      if (Math.abs(ev.clientX - dragOffX) > 5 || Math.abs(ev.clientY - dragOffY) > 5) isDragging = true;
      if (!isDragging) return;
      const rect = root.getBoundingClientRect();
      root.style.right  = Math.max(8, Math.min(window.innerWidth - 70, window.innerWidth - ev.clientX - rect.width / 2)) + 'px';
      root.style.bottom = Math.max(8, Math.min(window.innerHeight - 70, window.innerHeight - ev.clientY - rect.height / 2)) + 'px';
    };
    const onUp = () => {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
    };
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  });
  avatarBtn.addEventListener('click', (e) => {
    if (isDragging) { e.stopImmediatePropagation(); isDragging = false; }
  }, true);

})();