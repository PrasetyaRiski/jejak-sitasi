/**
 * Jejak Sitasi - Word Add-in Taskpane Controller
 * Mendeley-like Side Panel with Smart Document-Order Renumbering
 */

const SERVER_URL = 'http://127.0.0.1:8989';
const CC_TITLES = ['JejakSitasi', 'AnchoredCitation'];

// Word limits a content-control w:tag to 64 characters, so the tag only
// carries a short reference. Full metadata lives in the database and in the
// per-document settings map (ref -> bibliographic snapshot).
const TAG_VERSION = 'JS1';
const TAG_MAX_REF = 48; // 64 - len("JS1|author-year|")
const SETTINGS_KEY = 'jejak.refs';
const FORMAT_KEY = 'jejak.lastFormat';

let knownCitations = [];
let filteredCitations = [];
let selectedCitation = null; // Currently selected in Panel 1 (Insert/Pustaka)
let activeCursorCitation = null; // Currently detected under cursor in Panel 2 (Review)
let lastCursorCiteId = '';
let selectionTimer = null;

Office.onReady((info) => {
  if (info.host === Office.HostType.Word) {
    console.log('[JejakSitasi] Office.js initialized in Word.');
    // Listen for cursor position changes
    Office.context.document.addHandlerAsync(
      Office.EventType.DocumentSelectionChanged,
      handleSelectionChanged,
      (res) => {
        if (res.status === Office.AsyncResultStatus.Failed) {
          console.warn('[JejakSitasi] SelectionChanged handler warning:', res.error.message);
        }
      }
    );
  } else {
    console.log('[JejakSitasi] Running in non-Office browser environment.');
  }

  // Initialize UI & load citations
  initUI();
  fetchCitations();
});

// -----------------------------------------------------------------------------
// Formatting Helpers
// -----------------------------------------------------------------------------
function toSuperscript(num) {
  const map = { '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹' };
  return String(num).split('').map((ch) => map[ch] || ch).join('');
}

function formatAuthorYear(c) {
  if (!c) return '(Anonim, t.t.)';
  let authorStr = 'Anonim';
  if (c.authors && c.authors.length > 0) {
    const lastName = (c.authors[0] || '').trim().split(/\s+/).pop();
    if (c.authors.length === 1) {
      authorStr = lastName;
    } else if (c.authors.length === 2) {
      const secondLastName = (c.authors[1] || '').trim().split(/\s+/).pop();
      authorStr = `${lastName} & ${secondLastName}`;
    } else {
      authorStr = `${lastName} et al.`;
    }
  } else if (c.title) {
    authorStr = c.title.trim().split(/\s+/).slice(0, 2).join(' ');
  }
  const yearStr = c.year || 't.t.';
  return `(${authorStr}, ${yearStr})`;
}

function getCitationDisplayHeader(c) {
  let authorPart = 'Anonim';
  if (c.authors && c.authors.length > 0) {
    const lastName = (c.authors[0] || '').trim().split(/\s+/).pop();
    if (c.authors.length === 1) authorPart = lastName;
    else if (c.authors.length === 2) {
      const second = (c.authors[1] || '').trim().split(/\s+/).pop();
      authorPart = `${lastName} & ${second}`;
    } else {
      authorPart = `${lastName} et al.`;
    }
  }
  const yearPart = c.year ? String(c.year) : 't.t.';
  return `${authorPart} (${yearPart})`;
}

// -----------------------------------------------------------------------------
// Short Tag Helpers (Word w:tag is limited to 64 characters)
// -----------------------------------------------------------------------------
function shortHash(value) {
  let h1 = 0x811c9dc5;
  let h2 = 0x9e3779b9;
  const text = String(value || '');
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ code, 16777619) >>> 0;
    h2 = Math.imul(h2 ^ code, 2246822519) >>> 0;
  }
  return (h1.toString(16).padStart(8, '0') + h2.toString(16).padStart(8, '0')).slice(0, 12);
}

function loadRefMap() {
  try {
    const raw = Office.context.document.settings.get(SETTINGS_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch (e) {
    return {};
  }
}

function saveRefMap(map) {
  try {
    Office.context.document.settings.set(SETTINGS_KEY, JSON.stringify(map));
    Office.context.document.settings.saveAsync();
  } catch (e) {
    console.warn('[JejakSitasi] Could not persist reference map:', e);
  }
}

function rememberRef(map, ref, citation) {
  map[ref] = {
    id: citation.id,
    citeKey: citation.citeKey || '',
    authors: citation.authors || [],
    year: citation.year || '',
    title: citation.title || '',
    journal: citation.journal || '',
  };
}

function refFor(citation, map) {
  const id = String((citation && citation.id) || '');
  let ref = id;
  if (!id || id.length > TAG_MAX_REF || id.indexOf('|') !== -1) {
    ref = 'h' + shortHash(id);
  }
  rememberRef(map, ref, citation || { id });
  return ref;
}

function tagFor(format, ref) {
  const safeFormat = format === 'author-year' || format === 'superscript' ? format : 'number';
  return `${TAG_VERSION}|${safeFormat}|${ref}`;
}

/**
 * Reads a content-control tag written by any version of the add-in.
 * Returns { id, format, legacy } where `format` may be '' when unknown.
 */
function parseCitationTag(tag, map) {
  const text = String(tag || '').trim();
  if (!text) return { id: '', format: '', legacy: false };

  if (text.startsWith(`${TAG_VERSION}|`)) {
    const parts = text.split('|');
    const format = parts[1] || '';
    let ref = parts[2] || '';
    let id = ref;
    if (ref.charAt(0) === 'h') {
      const entry = map[ref];
      id = entry && typeof entry === 'object' ? String(entry.id || '') : '';
    }
    return { id, format, legacy: false };
  }

  if (text.charAt(0) === '{') {
    try {
      const meta = JSON.parse(text);
      return {
        id: String(meta.id || ''),
        format: String(meta.format || ''),
        legacy: true,
        meta,
      };
    } catch (e) {
      // Word used to truncate this JSON at 64 characters. Salvage the id and
      // format when the first fields survived the cut.
      const idMatch = text.match(/"id"\s*:\s*"([A-Za-z0-9._:\/-]+)/);
      const formatMatch = text.match(/"format"\s*:\s*"([a-z-]+)/);
      return {
        id: idMatch ? idMatch[1] : '',
        format: formatMatch ? formatMatch[1] : '',
        legacy: true,
      };
    }
  }

  const wrapped = text.match(/\[?AnchoredCite:\s*([^\]]+)\]?/i);
  return {
    id: (wrapped ? wrapped[1] : text).trim(),
    format: '',
    legacy: true,
  };
}

function getLastFormat() {
  try {
    return localStorage.getItem(FORMAT_KEY) || 'number';
  } catch (e) {
    return 'number';
  }
}

function setLastFormat(format) {
  try {
    localStorage.setItem(FORMAT_KEY, format);
  } catch (e) {
    /* ignore storage failures */
  }
}

function citationFor(citeId, map, fallback) {
  const live = knownCitations.find((c) => c.id === citeId);
  if (live) return live;
  if (fallback && fallback.id === citeId) return fallback;
  const cached = Object.values(map).find((entry) => entry && entry.id === citeId);
  return cached || null;
}

async function refreshCitationCache() {
  try {
    const res = await fetch(`${SERVER_URL}/api/citations`);
    if (res.ok) {
      knownCitations = await res.json();
    }
  } catch (e) {
    /* offline: keep the previous cache */
  }
  return knownCitations;
}

// -----------------------------------------------------------------------------
// Data Fetching & Filtering
// -----------------------------------------------------------------------------
async function fetchCitations(query = '') {
  const badge = document.getElementById('statusBadge');
  try {
    const url = query
      ? `${SERVER_URL}/api/citations?q=${encodeURIComponent(query)}`
      : `${SERVER_URL}/api/citations`;
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    if (!query) {
      knownCitations = data;
    }
    filteredCitations = data;

    badge.textContent = 'Server Aktif';
    badge.className = 'server-badge';

    renderCitationList(filteredCitations);
  } catch (err) {
    console.warn('[JejakSitasi] Could not fetch citations:', err);
    badge.textContent = 'Server Offline';
    badge.className = 'server-badge is-offline';
    document.getElementById('citeListContainer').innerHTML = `
      <div class="empty-state">
        Gagal terhubung ke aplikasi desktop Jejak Sitasi.<br>
        Pastikan aplikasi Jejak Sitasi sedang berjalan di komputer.
      </div>
    `;
    document.getElementById('citeCountBadge').textContent = '0 rujukan';
  }
}

// -----------------------------------------------------------------------------
// UI Rendering
// -----------------------------------------------------------------------------
function renderCitationList(citations) {
  const container = document.getElementById('citeListContainer');
  const countBadge = document.getElementById('citeCountBadge');
  countBadge.textContent = `${citations.length} rujukan`;

  if (!citations || citations.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        Tidak ada rujukan yang cocok dengan pencarian.
      </div>
    `;
    return;
  }

  container.innerHTML = '';
  citations.forEach((c) => {
    const item = document.createElement('div');
    item.className = 'cite-item';
    if (selectedCitation && selectedCitation.id === c.id) {
      item.classList.add('selected');
    }

    const header = document.createElement('div');
    header.className = 'cite-item-header';

    const authorSpan = document.createElement('span');
    authorSpan.className = 'cite-item-author';
    authorSpan.textContent = getCitationDisplayHeader(c);
    header.appendChild(authorSpan);

    if (c.quoteText && c.quoteText.trim()) {
      const badge = document.createElement('span');
      badge.className = 'cite-item-badge';
      badge.textContent = c.page ? `Hlm. ${c.page}` : 'Bukti';
      header.appendChild(badge);
    }

    const titleDiv = document.createElement('div');
    titleDiv.className = 'cite-item-title';
    titleDiv.textContent = c.title || c.citeKey || c.id;

    item.appendChild(header);
    item.appendChild(titleDiv);

    item.addEventListener('click', () => {
      selectCitation(c);
    });

    container.appendChild(item);
  });
}

function selectCitation(citation) {
  selectedCitation = citation;

  // Highlight list item
  const items = document.querySelectorAll('.cite-item');
  items.forEach((it) => it.classList.remove('selected'));
  const container = document.getElementById('citeListContainer');
  const allCards = container.getElementsByClassName('cite-item');
  const idx = filteredCitations.findIndex((c) => c.id === citation.id);
  if (idx >= 0 && allCards[idx]) {
    allCards[idx].classList.add('selected');
  }

  // Update detail card
  const card = document.getElementById('citeDetailCard');
  card.style.display = 'block';

  document.getElementById('detailTitle').textContent = citation.title || citation.citeKey || citation.id;
  const authorsStr = (citation.authors && citation.authors.length > 0)
    ? citation.authors.join(', ')
    : 'Penulis belum terdata';
  document.getElementById('detailAuthors').textContent = `Penulis: ${authorsStr}`;
  document.getElementById('detailJournalYear').textContent = `Tahun: ${citation.year || 't.t.'} | Jurnal: ${citation.journal || '-'}`;
  document.getElementById('detailPage').textContent = `Halaman PDF: ${citation.page || 1}`;

  const hasQuote = citation.quoteText && citation.quoteText.trim().length > 0;
  const quoteEl = document.getElementById('detailQuoteText');
  const badgeEl = document.getElementById('detailBadgeEvidence');

  if (hasQuote) {
    quoteEl.textContent = `"${citation.quoteText}"`;
    quoteEl.style.display = 'block';
    badgeEl.textContent = 'Ada Bukti Teks';
    badgeEl.style.display = 'inline-block';
  } else {
    quoteEl.textContent = '(Belum ada kalimat bukti yang ditandai pada PDF ini)';
    badgeEl.textContent = 'Tanpa Bukti';
    badgeEl.style.display = 'inline-block';
  }
}

// -----------------------------------------------------------------------------
// Document-Order Renumbering in Word
// -----------------------------------------------------------------------------
async function renumberAllWordCitations(context, skipRefresh = false) {
  try {
    if (!skipRefresh) await refreshCitationCache();

    const ccs = context.document.contentControls;
    ccs.load('items/title,items/tag,items/text');
    await context.sync();

    const refMap = loadRefMap();
    const jejakControls = [];
    const numberById = {};
    let nextNumber = 1;

    for (let i = 0; i < ccs.items.length; i++) {
      const cc = ccs.items[i];
      if (!CC_TITLES.includes(cc.title)) continue;

      const parsed = parseCitationTag(cc.tag, refMap);
      jejakControls.push({ cc, parsed });

      const consumesNumber = parsed.format === 'number' || parsed.format === 'superscript';
      if (parsed.id && consumesNumber && !numberById[parsed.id]) {
        numberById[parsed.id] = nextNumber;
        nextNumber += 1;
      }
    }

    let updated = 0;
    for (const { cc, parsed } of jejakControls) {
      // Unknown format (legacy tag without metadata): never guess, never
      // rewrite the visible text. This used to turn APA citations into [n].
      if (!parsed.id || !parsed.format) continue;

      const citation = citationFor(parsed.id, refMap, parsed.meta || null);
      const num = numberById[parsed.id] || 0;

      let newText = null;
      if (parsed.format === 'author-year') {
        if (citation) newText = formatAuthorYear(citation);
      } else if (parsed.format === 'superscript') {
        if (num > 0) newText = toSuperscript(num);
      } else if (num > 0) {
        newText = `[${num}]`;
      }
      if (newText === null) continue;

      const currentText = String(cc.text || '').trim();
      if (currentText !== newText) {
        cc.insertText(newText, Word.InsertLocation.replace);
      }

      // Heal older long tags so they fit the 64-character limit.
      const knownFormats = ['number', 'author-year', 'superscript'];
      if (parsed.legacy && knownFormats.includes(parsed.format)) {
        const ref = refFor(citation || { id: parsed.id }, refMap);
        cc.tag = tagFor(parsed.format, ref);
      }
      updated += 1;
    }

    await context.sync();
    saveRefMap(refMap);
    return updated;
  } catch (err) {
    console.warn('[JejakSitasi] Document renumbering warning:', err);
    return 0;
  }
}

// -----------------------------------------------------------------------------
// Insertion Handlers
// -----------------------------------------------------------------------------
async function insertCitationIntoWord(andFocus = false) {
  if (!selectedCitation) {
    alert('Pilih salah satu rujukan pada daftar terlebih dahulu.');
    return;
  }

  const formatStyle = document.getElementById('citeFormatStyle').value;
  const citation = selectedCitation;
  setLastFormat(formatStyle);

  try {
    await refreshCitationCache();

    await Word.run(async (context) => {
      const selection = context.document.getSelection();
      selection.load('text');
      await context.sync();

      // Never wrap/overwrite text the user had selected: move the insertion
      // point to the end of the selection instead.
      const selectedText = String(selection.text || '');
      const target = selectedText.length > 0
        ? selection.getRange(Word.RangeLocation.end)
        : selection;

      const refMap = loadRefMap();
      const ref = refFor(citation, refMap);
      const tag = tagFor(formatStyle, ref);

      const cc = target.insertContentControl();
      cc.title = 'JejakSitasi';
      cc.tag = tag;

      const previewText = formatStyle === 'author-year'
        ? formatAuthorYear(citation)
        : formatStyle === 'superscript'
          ? toSuperscript(1)
          : '[1]';
      cc.insertText(previewText, Word.InsertLocation.replace);
      cc.appearance = Word.ContentControlAppearance.boundingBox;
      await context.sync();
      saveRefMap(refMap);

      // Renumber the whole document in appearance order.
      await renumberAllWordCitations(context, true);
    });

    if (andFocus) {
      fetch(`${SERVER_URL}/api/focus?citeId=${encodeURIComponent(citation.id)}`).catch(() => {});
    }
  } catch (err) {
    console.warn('[JejakSitasi] Word API insertion fallback:', err);
    // Fallback: copy tag to clipboard if running outside real Word
    const fallbackTag = `[AnchoredCite:${citation.id}]`;
    navigator.clipboard.writeText(fallbackTag);
    alert(`Tag sitasi ${fallbackTag} berhasil disalin ke clipboard.`);
    if (andFocus) {
      fetch(`${SERVER_URL}/api/focus?citeId=${encodeURIComponent(citation.id)}`).catch(() => {});
    }
  }
}

// -----------------------------------------------------------------------------
// Selection Changed (Cursor Detection)
// -----------------------------------------------------------------------------
// Passive cursor movement only refreshes the Review tab. It must NOT call
// /api/focus, otherwise every arrow key steals focus and reloads the PDF.
async function handleSelectionChanged() {
  if (selectionTimer) clearTimeout(selectionTimer);
  selectionTimer = setTimeout(() => {
    detectCitationAtCursor().catch(() => {});
  }, 350);
}

async function detectCitationAtCursor() {
  await Word.run(async (context) => {
    const selection = context.document.getSelection();
    const contentControls = selection.parentContentControlOrNullObject;
    contentControls.load('tag,title,text');
    selection.load('text');
    await context.sync();

    if (!contentControls.isNullObject && CC_TITLES.includes(contentControls.title)) {
      const refMap = loadRefMap();
      const parsed = parseCitationTag(contentControls.tag, refMap);
      if (parsed.id) {
        await showLiveCitation(parsed.id, refMap, parsed.meta || null);
      }
    } else {
      const match = String(selection.text || '').match(/\[AnchoredCite:([^\]]+)\]/);
      if (match) {
        await showLiveCitation(match[1].trim(), loadRefMap(), null);
      }
    }
  });
}

async function showLiveCitation(citeId, refMap, fallbackMeta) {
  if (!citeId) return;

  let citation = citationFor(citeId, refMap, fallbackMeta);
  if (!citation || citation === fallbackMeta) {
    try {
      const res = await fetch(`${SERVER_URL}/api/citations/${encodeURIComponent(citeId)}`);
      if (res.ok) {
        citation = await res.json();
        const index = knownCitations.findIndex((c) => c.id === citation.id);
        if (index === -1) knownCitations.push(citation);
      }
    } catch (e) {
      /* offline: fall back to cached snapshot below */
    }
  }

  displayReviewCitation(citation || {
    id: citeId,
    title: `Rujukan ID: ${citeId}`,
    authors: [],
    journal: '-',
    page: 1,
    quoteText: 'Data rujukan tidak ditemukan di pustaka. Jalankan ulang impor atau pulihkan tautan.',
  });

  // Only refocus the desktop viewer when the citation under the cursor really
  // changed, not on every caret move inside the same control.
  if (citeId !== lastCursorCiteId) {
    lastCursorCiteId = citeId;
  }
}

function displayReviewCitation(c) {
  activeCursorCitation = c;
  document.getElementById('noCitationSelected').style.display = 'none';
  document.getElementById('citationDetail').style.display = 'block';

  document.getElementById('citeIdBadge').textContent = c.id || '--';
  document.getElementById('revTitle').textContent = c.title || c.citeKey || c.id;
  document.getElementById('revAuthors').textContent = `Penulis: ${
    c.authors && c.authors.length > 0 ? c.authors.join(', ') : '-'
  }`;
  document.getElementById('revJournal').textContent = `Jurnal: ${c.journal || '-'}`;
  document.getElementById('revPage').textContent = `Halaman PDF: ${c.page || 1}`;
  document.getElementById('revQuote').textContent = `"${c.quoteText || 'Tidak ada teks bukti tersimpan.'}"`;
}

// -----------------------------------------------------------------------------
// UI Bindings
// -----------------------------------------------------------------------------
function initUI() {
  // Tabs
  const tabInsert = document.getElementById('tabInsert');
  const tabReview = document.getElementById('tabReview');
  const tabViewer = document.getElementById('tabViewer');

  const pInsert = document.getElementById('panelInsert');
  const pReview = document.getElementById('panelReview');
  const pViewer = document.getElementById('panelViewer');

  tabInsert.addEventListener('click', () => {
    tabInsert.className = 'tab-btn active';
    tabReview.className = 'tab-btn';
    tabViewer.className = 'tab-btn';
    pInsert.style.display = 'block';
    pReview.style.display = 'none';
    pViewer.style.display = 'none';
  });

  tabReview.addEventListener('click', () => {
    tabReview.className = 'tab-btn active';
    tabInsert.className = 'tab-btn';
    tabViewer.className = 'tab-btn';
    pReview.style.display = 'block';
    pInsert.style.display = 'none';
    pViewer.style.display = 'none';
  });

  tabViewer.addEventListener('click', () => {
    tabViewer.className = 'tab-btn active';
    tabInsert.className = 'tab-btn';
    tabReview.className = 'tab-btn';
    pViewer.style.display = 'block';
    pInsert.style.display = 'none';
    pReview.style.display = 'none';

    const targetCite = selectedCitation || activeCursorCitation;
    const iframe = document.getElementById('embeddedViewerFrame');
    if (targetCite && iframe) {
      iframe.src = `${SERVER_URL}/viewer?citeId=${encodeURIComponent(targetCite.id)}&inApp=1`;
    }
  });

  // Restore the format the user picked last time (panel reloads reset it).
  const formatSelect = document.getElementById('citeFormatStyle');
  if (formatSelect) {
    formatSelect.value = getLastFormat();
    formatSelect.addEventListener('change', () => setLastFormat(formatSelect.value));
  }

  // Search input
  const searchInput = document.getElementById('citeSearchInput');
  const btnClear = document.getElementById('btnClearSearch');

  let debounceTimer = null;
  searchInput.addEventListener('input', () => {
    const q = searchInput.value.trim();
    btnClear.style.display = q ? 'block' : 'none';
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      fetchCitations(q);
    }, 180);
  });

  btnClear.addEventListener('click', () => {
    searchInput.value = '';
    btnClear.style.display = 'none';
    fetchCitations('');
  });

  // Refresh button
  document.getElementById('btnRefreshList').addEventListener('click', () => {
    fetchCitations(searchInput.value.trim());
  });

  // Insertion buttons
  document.getElementById('btnInsertToDoc').addEventListener('click', () => {
    insertCitationIntoWord(false);
  });

  document.getElementById('btnInsertAndFocus').addEventListener('click', () => {
    insertCitationIntoWord(true);
  });

  document.getElementById('btnFocusSelected').addEventListener('click', () => {
    if (selectedCitation) {
      fetch(`${SERVER_URL}/api/focus?citeId=${encodeURIComponent(selectedCitation.id)}`).catch(() => {});
    }
  });

  // Renumber document tool
  document.getElementById('btnRenumberDoc').addEventListener('click', async () => {
    try {
      await Word.run(async (context) => {
        const count = await renumberAllWordCitations(context);
        alert(`Berhasil merapikan penomoran ${count} sitasi di dokumen sesuai urutan kemunculan.`);
      });
    } catch (err) {
      alert('Fitur ini aktif saat dibuka di dalam Microsoft Word.');
    }
  });

  // Launch Studio button
  document.getElementById('btnLaunchAuthorViewer').addEventListener('click', async () => {
    try {
      await fetch(`${SERVER_URL}/api/focus`);
    } catch (err) {
      console.warn('[JejakSitasi] Focus error:', err);
    }
    const iframe = document.getElementById('embeddedViewerFrame');
    if (iframe) iframe.src = `${SERVER_URL}/viewer?inApp=1`;
  });

  // Review panel button
  document.getElementById('btnOpenInViewer').addEventListener('click', async () => {
    if (activeCursorCitation) {
      try {
        await fetch(`${SERVER_URL}/api/focus?citeId=${encodeURIComponent(activeCursorCitation.id)}`);
      } catch (err) {
        console.warn('[JejakSitasi] Focus error:', err);
      }
    }
  });
}
