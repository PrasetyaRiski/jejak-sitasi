/**
 * Jejak Sitasi — viewer application
 * Reviewer mode: evidence is highlighted on the cited page.
 * Author mode: block text in the PDF to create a new anchored citation.
 */

'use strict';

if (window.pdfjsLib) {
  pdfjsLib.GlobalWorkerOptions.workerSrc = './pdfjs/pdf.worker.min.js';
}

const state = {
  pdfDoc: null,
  pageNum: 1,
  pageRendering: false,
  pageNumPending: null,
  renderToken: 0,
  loadToken: 0,
  scale: 1.25,
  currentCitation: null,
  activeId: null,
  mode: 'reviewer',
  highlighter: window.TextHighlighter ? new window.TextHighlighter() : null,
  selectedText: '',
  pdfPath: '',
  citations: [],
  authorHintShown: false,
};

const el = {};

const IDS = [
  'headerDocTitle', 'badgeStatus', 'paperTitle', 'paperAuthors', 'paperJournal',
  'paperYear', 'paperDoi', 'evidencePage', 'quoteText', 'btnScrollToQuote',
  'btnCopyTag', 'citationTagDisplay', 'citationCount', 'btnRefreshList',
  'citationSearch', 'citationsList', 'viewerContainer', 'pdfPageWrapper',
  'pdfCanvas', 'textLayer', 'viewerState', 'selectionTooltip', 'btnCiteSelection',
  'citationModal', 'btnCancelModal', 'modalTitle', 'modalAuthors', 'modalYear',
  'modalPage', 'modalDoi', 'modalQuote', 'btnSaveModal', 'attachRow',
  'modalAttachExisting', 'attachTitle', 'btnPrevPage',
  'btnNextPage', 'pageNum', 'pageCount', 'zoomLevel', 'btnZoomIn', 'btnZoomOut',
  'btnReviewerMode', 'btnAuthorMode', 'toastStack',
];

function cacheElements() {
  IDS.forEach((id) => { el[id] = document.getElementById(id); });
}

/* ------------------------------------------------------------------ helpers */

function toast(message, kind = 'info') {
  if (!el.toastStack) return;
  const node = document.createElement('div');
  node.className = `toast toast--${kind}`;
  node.textContent = message;
  el.toastStack.appendChild(node);
  window.setTimeout(() => {
    node.classList.add('is-leaving');
    window.setTimeout(() => node.remove(), 240);
  }, 4200);
}

// Older imports stored a human-readable sentence in quoteText. Treat it as
// "no quote yet", otherwise the highlighter searches the PDF for that sentence
// and always reports "Kutipan tidak ditemukan".
const LEGACY_QUOTE_PLACEHOLDERS = new Set([
  'Kutipan bukti belum dipilih. Buka viewer untuk menyorot teks.',
]);

function quoteOf(citation) {
  if (!citation) return '';
  const raw = String(citation.quoteText || '').trim();
  if (!raw || LEGACY_QUOTE_PLACEHOLDERS.has(raw)) return '';
  return raw;
}

function setBadge(text, kind = 'muted') {
  el.badgeStatus.textContent = text;
  el.badgeStatus.className = `badge badge--${kind}`;
}

function setViewerState(kind, title = '', text = '') {
  const node = el.viewerState;
  node.classList.remove('is-visible', 'is-loading', 'is-error');
  if (!kind) return;
  node.classList.add('is-visible');
  if (kind === 'loading') node.classList.add('is-loading');
  if (kind === 'error') node.classList.add('is-error');
  node.querySelector('.state-title').textContent = title;
  node.querySelector('.state-text').textContent = text;
}

function hideTooltip() {
  el.selectionTooltip.classList.remove('is-visible');
}

function fileNameOf(path) {
  if (!path) return '';
  const parts = String(path).split(/[\\/]/);
  return parts[parts.length - 1] || path;
}

function updateNav() {
  const total = state.pdfDoc ? state.pdfDoc.numPages : 0;
  el.pageCount.textContent = total || '–';
  el.pageNum.textContent = total ? state.pageNum : '–';
  el.btnPrevPage.disabled = !total || state.pageNum <= 1;
  el.btnNextPage.disabled = !total || state.pageNum >= total;
  el.zoomLevel.textContent = `${Math.round(state.scale * 100)}%`;
}

/* ---------------------------------------------------------------- data layer */

async function fetchCitations() {
  const res = await fetch('/api/citations', { cache: 'no-store' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const data = await res.json();
  return Array.isArray(data) ? data : [];
}

function renderCitations() {
  const needle = el.citationSearch.value.trim().toLowerCase();
  el.citationCount.textContent = String(state.citations.length);
  el.citationsList.innerHTML = '';

  if (state.citations.length === 0) {
    const box = document.createElement('div');
    box.className = 'list-empty';
    const strong = document.createElement('strong');
    strong.textContent = 'Belum ada rujukan';
    box.append(strong, document.createTextNode('Tambahkan lewat menu Impor, atau buat dari PDF ini dengan mode Penulis.'));
    el.citationsList.appendChild(box);
    return;
  }

  const visible = state.citations.filter((citation) => {
    if (!needle) return true;
    const authors = (citation.authors || []).join(' ');
    const haystack = [citation.title, citation.citeKey, citation.doi, citation.journal, citation.id, authors]
      .filter(Boolean).join(' ').toLowerCase();
    return haystack.includes(needle);
  });

  if (visible.length === 0) {
    const box = document.createElement('div');
    box.className = 'list-empty';
    const strong = document.createElement('strong');
    strong.textContent = 'Tidak ada hasil';
    box.append(strong, document.createTextNode(`Tidak ada rujukan yang cocok dengan “${el.citationSearch.value.trim()}”.`));
    el.citationsList.appendChild(box);
    return;
  }

  visible.forEach((citation) => {
    const item = document.createElement('button');
    item.type = 'button';
    item.className = 'citation-item';
    item.title = citation.title || '';
    if (citation.id === state.activeId) item.classList.add('is-active');

    const key = document.createElement('span');
    key.className = 'citation-item-key';
    key.textContent = citation.citeKey || `[${citation.id}]`;

    const title = document.createElement('span');
    title.className = 'citation-item-title';
    title.textContent = citation.title || 'Tanpa judul';

    const meta = document.createElement('span');
    meta.className = 'citation-item-meta';
    const author = (citation.authors || [])[0];
    const bits = [author ? String(author).split(',')[0] : 'Tanpa penulis'];
    if (citation.year) bits.push(String(citation.year));
    bits.push(`hal. ${citation.page || 1}`);
    meta.textContent = bits.join(' · ');

    item.append(key, title, meta);
    item.addEventListener('click', () => applyCitation(citation));
    el.citationsList.appendChild(item);
  });
}

async function loadCitationsList(options = {}) {
  try {
    state.citations = await fetchCitations();
    renderCitations();
    return true;
  } catch (err) {
    console.error('[Viewer] gagal memuat daftar rujukan:', err);
    state.citations = [];
    el.citationCount.textContent = '0';
    el.citationsList.innerHTML = '';
    const box = document.createElement('div');
    box.className = 'list-error';
    box.textContent = 'Tidak bisa memuat daftar rujukan. Pastikan server lokal berjalan, lalu muat ulang.';
    el.citationsList.appendChild(box);
    if (!options.silent) {
      setViewerState('error', 'Server tidak merespons', 'Jalankan aplikasi Jejak Sitasi, lalu muat ulang halaman ini.');
    }
    return false;
  }
}

/* ------------------------------------------------------------------- sidebar */

function setCitationActions(citation) {
  const hasCitation = Boolean(citation);
  const hasQuote = Boolean(quoteOf(citation));
  el.btnCopyTag.disabled = !hasCitation;
  el.btnScrollToQuote.disabled = !hasQuote;
}

function updateSidebar(citation) {
  el.headerDocTitle.textContent = citation.title || 'Dokumen rujukan';
  el.paperTitle.textContent = citation.title || 'Tanpa judul';
  el.paperAuthors.textContent = (citation.authors || []).join(', ') || '–';
  el.paperJournal.textContent = citation.journal || '–';
  el.paperYear.textContent = citation.year || '–';
  el.paperDoi.textContent = citation.doi || '–';
  el.evidencePage.textContent = citation.page || 1;

  const quote = quoteOf(citation);
  el.quoteText.textContent = quote || 'Belum ada kutipan bukti untuk rujukan ini.';
  el.quoteText.classList.toggle('is-empty', !quote);
  el.citationTagDisplay.textContent = citation.citeKey || `[${citation.id}]`;
  setCitationActions(citation);

  setBadge('Memeriksa…', 'muted');
  document.title = citation.title
    ? `${citation.title} — Jejak Sitasi`
    : 'Jejak Sitasi — Verifikasi Bukti Sitasi';
}

/* ---------------------------------------------------------------------- PDF */

async function loadPdf(url, originalPath, startPage) {
  state.pdfPath = originalPath || '';
  const label = fileNameOf(originalPath) || 'dokumen';

  // Free previous PDF document resources & worker memory
  if (state.pdfDoc) {
    try {
      state.pdfDoc.destroy();
    } catch (destroyErr) { /* ignore */ }
    state.pdfDoc = null;
  }

  const loadToken = ++state.loadToken;
  setViewerState('loading', 'Memuat dokumen…', label);
  el.pdfPageWrapper.hidden = true;

  let loading = true;

  try {
    const task = pdfjsLib.getDocument({
      url,
      cMapUrl: navigator.onLine ? 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/cmaps/' : '',
      cMapPacked: true,
    });

    task.onProgress = ({ loaded, total }) => {
      if (!loading || !total || loadToken !== state.loadToken) return;
      const percent = Math.min(100, Math.round((loaded / total) * 100));
      setViewerState('loading', 'Memuat dokumen…', `${label} · ${percent}%`);
    };

    const doc = await task.promise;
    loading = false;

    if (loadToken !== state.loadToken) {
      try { doc.destroy(); } catch (destroyErr) { /* ignore */ }
      return;
    }

    state.pdfDoc = doc;
    el.pdfPageWrapper.hidden = false;
    setViewerState(null);

    state.pageNum = Math.min(Math.max(1, Number(startPage) || 1), state.pdfDoc.numPages);
    updateNav();
    await renderPage(state.pageNum);
  } catch (err) {
    loading = false;
    if (loadToken !== state.loadToken) return;
    console.error('[Viewer] gagal memuat PDF:', err);
    state.pdfDoc = null;
    state.pageRendering = false;
    el.pdfPageWrapper.hidden = true;
    updateNav();
    setViewerState(
      'error',
      'PDF gagal dimuat',
      `${err && err.message ? err.message : err}. Periksa apakah file masih ada di: ${originalPath || url}`
    );
    toast('PDF gagal dimuat. Periksa path file pada rujukan ini.', 'error');
  }
}

function applyHighlightForPage(num, token) {
  const citation = state.currentCitation;
  if (!citation || !state.highlighter) {
    setBadge('Siap', 'muted');
    return;
  }

  const targetPage = Number(citation.page) || 1;
  if (targetPage !== num) {
    state.highlighter.clearHighlights();
    setBadge(`Bukti di hal. ${targetPage}`, 'muted');
    return;
  }

  const quote = quoteOf(citation);
  if (!quote) {
    state.highlighter.clearHighlights();
    setBadge('Tanpa kutipan', 'muted');
    return;
  }

  window.setTimeout(() => {
    if (token !== state.renderToken) return;
    const matches = state.highlighter.highlightInTextLayer(el.textLayer, quote);
    if (matches > 0 && state.highlighter.lastMatchPartial) {
      setBadge('Cocok sebagian · sorotan aktif', 'warn');
    } else if (matches > 0) {
      setBadge('Terverifikasi · sorotan aktif', 'ok');
    } else {
      setBadge('Kutipan tidak ditemukan', 'warn');
    }
  }, 90);
}

async function renderPage(num) {
  if (!state.pdfDoc) return;

  const token = ++state.renderToken;
  state.pageRendering = true;

  try {
    const page = await state.pdfDoc.getPage(num);
    if (token !== state.renderToken) return;

    const viewport = page.getViewport({ scale: state.scale });
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const cssWidth = Math.floor(viewport.width);
    const cssHeight = Math.floor(viewport.height);

    const canvas = el.pdfCanvas;
    const ctx = canvas.getContext('2d');
    canvas.width = Math.floor(viewport.width * dpr);
    canvas.height = Math.floor(viewport.height * dpr);
    canvas.style.width = `${cssWidth}px`;
    canvas.style.height = `${cssHeight}px`;

    el.pdfPageWrapper.style.width = `${cssWidth}px`;
    el.pdfPageWrapper.style.height = `${cssHeight}px`;

    if (state.highlighter) state.highlighter.clearHighlights();

    await page.render({
      canvasContext: ctx,
      viewport,
      transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : null,
    }).promise;

    if (token !== state.renderToken) {
      queueRenderPage(state.pageNum);
      return;
    }

    el.textLayer.innerHTML = '';
    el.textLayer.style.width = `${cssWidth}px`;
    el.textLayer.style.height = `${cssHeight}px`;
    // pdf.js 3.x sizes every span with calc(var(--scale-factor) * Npx).
    // Without it the spans inherit body text size and the highlight bands
    // no longer match the rendered PDF text.
    el.textLayer.style.setProperty('--scale-factor', String(state.scale));

    const textContent = await page.getTextContent();
    if (pdfjsLib.renderTextLayer) {
      await pdfjsLib.renderTextLayer({
        textContentSource: textContent,
        container: el.textLayer,
        viewport,
        textDivs: [],
      }).promise;
    }

    // Release page operator list, fonts & decoded images from memory
    try {
      page.cleanup();
    } catch (cleanErr) { /* ignore */ }

    if (token !== state.renderToken) return;

    state.pageNum = num;
    el.pageNum.textContent = num;
    updateNav();
    applyHighlightForPage(num, token);
  } catch (err) {
    if (token !== state.renderToken) return;
    console.error('[Viewer] gagal merender halaman:', err);
    setViewerState('error', 'Halaman gagal dirender', String(err && err.message ? err.message : err));
  } finally {
    if (token === state.renderToken) {
      state.pageRendering = false;
      if (state.pageNumPending !== null) {
        const pending = state.pageNumPending;
        state.pageNumPending = null;
        renderPage(pending);
      }
    }
  }
}

function queueRenderPage(num) {
  if (state.pageRendering) {
    state.pageNumPending = num;
  } else {
    renderPage(num);
  }
}

function goToPage(num) {
  if (!state.pdfDoc) return;
  const target = Math.min(Math.max(1, num), state.pdfDoc.numPages);
  if (target === state.pageNum) return;
  state.pageNum = target;
  el.pageNum.textContent = target;
  updateNav();
  queueRenderPage(target);
}

/* ----------------------------------------------------------------- citation */

async function applyCitation(citation) {
  state.currentCitation = citation;
  state.activeId = citation.id;
  state.pageNum = Number(citation.page) || 1;

  updateSidebar(citation);
  renderCitations();

  if (!citation.pdfPath) {
    state.pdfDoc = null;
    el.pdfPageWrapper.hidden = true;
    updateNav();
    setViewerState(
      'empty',
      'PDF belum tertaut',
      'Rujukan ini belum punya path file PDF. Impor ulang lewat .bib, atau daftarkan folder PDF dari aplikasi.'
    );
    toast('Rujukan ini belum punya file PDF tertaut.', 'warn');
    return;
  }

  const pdfUrl = `/api/pdf?path=${encodeURIComponent(citation.pdfPath)}`;
  await loadPdf(pdfUrl, citation.pdfPath, state.pageNum);
}

async function loadCitationById(id) {
  try {
    const res = await fetch(`/api/citations/${encodeURIComponent(id)}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    await applyCitation(await res.json());
  } catch (err) {
    console.error('[Viewer] rujukan tidak ditemukan:', err);
    setViewerState('error', 'Rujukan tidak ditemukan', `Tidak ada rujukan dengan ID “${id}” di server lokal.`);
    toast('Rujukan tidak ditemukan di server.', 'error');
  }
}

/* --------------------------------------------------------------------- mode */

function setMode(mode) {
  state.mode = mode;
  const isAuthor = mode === 'author';
  el.btnAuthorMode.classList.toggle('is-active', isAuthor);
  el.btnReviewerMode.classList.toggle('is-active', !isAuthor);
  el.btnAuthorMode.setAttribute('aria-pressed', String(isAuthor));
  el.btnReviewerMode.setAttribute('aria-pressed', String(!isAuthor));

  if (!isAuthor) {
    hideTooltip();
    return;
  }

  if (!state.authorHintShown) {
    state.authorHintShown = true;
    toast('Mode penulis aktif. Blok teks di PDF, lalu klik “Jadikan rujukan”.', 'info');
  }
}

/* -------------------------------------------------------------------- modal */

function openCitationModal() {
  if (!state.selectedText) {
    toast('Blok teks dulu di PDF (mode Penulis), lalu coba lagi.', 'warn');
    return;
  }

  hideTooltip();
  el.modalQuote.value = state.selectedText;
  el.modalPage.value = state.pageNum;

  const citation = state.currentCitation;
  if (citation) {
    el.modalTitle.value = citation.title || '';
    el.modalAuthors.value = (citation.authors || []).join(', ');
    el.modalYear.value = citation.year || new Date().getFullYear();
    el.modalDoi.value = citation.doi || '';
  }

  // Offer "update this reference" only for references that really exist in the
  // library, so selecting evidence does not create a duplicate record.
  const attachTo = getAttachTarget();
  el.attachRow.hidden = !attachTo;
  el.modalAttachExisting.checked = Boolean(attachTo);
  el.attachTitle.textContent = attachTo
    ? (attachTo.citeKey || `[${attachTo.id}]`)
    : '–';
  syncAttachFields();

  el.citationModal.classList.add('is-open');
  window.setTimeout(() => el.modalTitle.focus(), 40);
}

/** The active citation, but only when it is a real row in the library. */
function getAttachTarget() {
  const active = state.currentCitation;
  if (!active || !active.id) return null;
  return state.citations.find((item) => item.id === active.id) || null;
}

function syncAttachFields() {
  const attachTo = getAttachTarget();
  const attach = Boolean(attachTo) && el.modalAttachExisting.checked;
  el.attachRow.classList.toggle('is-inactive', Boolean(attachTo) && !attach);
  ['modalTitle', 'modalAuthors', 'modalYear', 'modalDoi'].forEach((key) => {
    const input = el[key];
    if (!input) return;
    input.disabled = attach;
    const field = input.closest('.field');
    if (field) field.classList.toggle('is-locked', attach);
  });
}

function closeCitationModal() {
  el.citationModal.classList.remove('is-open');
}

async function saveNewCitation() {
  const title = el.modalTitle.value.trim();
  const quoteText = el.modalQuote.value.trim();
  const authors = el.modalAuthors.value
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean);
  const year = parseInt(el.modalYear.value, 10) || new Date().getFullYear();
  const page = parseInt(el.modalPage.value, 10) || state.pageNum;
  const doi = el.modalDoi.value.trim();

  if (!title) {
    toast('Judul makalah wajib diisi.', 'warn');
    el.modalTitle.focus();
    return;
  }
  if (!quoteText) {
    toast('Teks bukti masih kosong.', 'warn');
    return;
  }
  if (!state.pdfPath) {
    toast('Tidak ada file PDF aktif untuk ditautkan.', 'warn');
    return;
  }

  const attachTo = el.modalAttachExisting.checked ? getAttachTarget() : null;
  const firstAuthor = authors[0] ? authors[0].split(',')[0].trim() : 'Cite';
  const payload = {
    ...(attachTo || {}),
    id: attachTo ? attachTo.id : `cite-${Date.now().toString(36)}`,
    citeKey: attachTo ? (attachTo.citeKey || `[${attachTo.id}]`) : `[${firstAuthor}, ${year}]`,
    title,
    authors,
    year,
    page,
    doi,
    pdfPath: state.pdfPath,
    quoteText,
  };

  el.btnSaveModal.disabled = true;
  try {
    const res = await fetch('/api/citations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const detail = await res.text().catch(() => '');
      throw new Error(detail || `HTTP ${res.status}`);
    }

    const result = await res.json();
    const saved = result.citation || payload;
    closeCitationModal();
    const label = saved.citeKey || `[${saved.id}]`;
    toast(
      attachTo ? `Bukti diperbarui pada ${label}` : `Rujukan tersimpan · ${label}`,
      'ok'
    );
    await loadCitationsList({ silent: true });
    await applyCitation(saved);
  } catch (err) {
    console.error('[Viewer] gagal menyimpan rujukan:', err);
    toast('Gagal menyimpan rujukan. Cek koneksi ke server lokal.', 'error');
  } finally {
    el.btnSaveModal.disabled = false;
  }
}

/* ------------------------------------------------------------------ actions */

async function copyTag() {
  const citation = state.currentCitation;
  if (!citation) {
    toast('Belum ada rujukan aktif.', 'warn');
    return;
  }

  const tag = `[AnchoredCite:${citation.id}]`;
  try {
    await navigator.clipboard.writeText(tag);
  } catch (err) {
    const area = document.createElement('textarea');
    area.value = tag;
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); } catch (fallbackErr) { /* ignore */ }
    area.remove();
  }
  toast(`Tag disalin: ${tag}`, 'ok');
}

function scrollToQuote() {
  const citation = state.currentCitation;
  if (!citation) {
    toast('Pilih rujukan terlebih dahulu.', 'warn');
    return;
  }
  const quote = quoteOf(citation);
  if (!quote) {
    toast('Rujukan ini belum punya kutipan bukti.', 'warn');
    return;
  }
  if (!state.pdfDoc) {
    toast('Tidak ada PDF aktif untuk disorot.', 'warn');
    return;
  }

  const target = Number(citation.page) || 1;
  if (state.pageNum !== target) {
    goToPage(target);
    return;
  }
  if (!state.highlighter) return;
  const matches = state.highlighter.highlightInTextLayer(el.textLayer, quote);
  if (matches === 0) {
    toast('Kutipan tidak ditemukan di halaman ini. Coba halaman lain atau periksa teks bukti.', 'warn');
  }
}

function handleTextSelection() {
  if (state.mode !== 'author') return;

  const selection = window.getSelection();
  const text = selection ? selection.toString().trim() : '';
  if (text.length <= 5) {
    hideTooltip();
    return;
  }

  state.selectedText = text;
  const range = selection.getRangeAt(0);
  const rect = range.getBoundingClientRect();
  const stage = el.viewerContainer;
  const stageRect = stage.getBoundingClientRect();

  const left = rect.left - stageRect.left + stage.scrollLeft + rect.width / 2;
  const top = rect.top - stageRect.top + stage.scrollTop - 10;

  el.selectionTooltip.style.left = `${Math.max(80, Math.min(left, stage.clientWidth - 80))}px`;
  el.selectionTooltip.style.top = `${Math.max(44, top)}px`;
  el.selectionTooltip.classList.add('is-visible');
}

/* ------------------------------------------------------------------- events */

function bindEvents() {
  el.btnPrevPage.addEventListener('click', () => goToPage(state.pageNum - 1));
  el.btnNextPage.addEventListener('click', () => goToPage(state.pageNum + 1));

  el.btnZoomIn.addEventListener('click', () => {
    if (state.scale >= 2.6) return;
    state.scale = Math.round((state.scale + 0.15) * 100) / 100;
    updateNav();
    queueRenderPage(state.pageNum);
  });

  el.btnZoomOut.addEventListener('click', () => {
    if (state.scale <= 0.6) return;
    state.scale = Math.round((state.scale - 0.15) * 100) / 100;
    updateNav();
    queueRenderPage(state.pageNum);
  });

  el.btnScrollToQuote.addEventListener('click', scrollToQuote);
  el.btnCopyTag.addEventListener('click', copyTag);

  el.btnReviewerMode.addEventListener('click', () => setMode('reviewer'));
  el.btnAuthorMode.addEventListener('click', () => setMode('author'));

  el.textLayer.addEventListener('mouseup', handleTextSelection);
  el.btnCiteSelection.addEventListener('click', openCitationModal);

  el.btnCancelModal.addEventListener('click', closeCitationModal);
  el.btnSaveModal.addEventListener('click', saveNewCitation);
  el.modalAttachExisting.addEventListener('change', syncAttachFields);
  el.citationModal.addEventListener('click', (event) => {
    if (event.target === el.citationModal) closeCitationModal();
  });

  el.btnRefreshList.addEventListener('click', async () => {
    const ok = await loadCitationsList();
    if (ok) toast('Daftar rujukan dimuat ulang.', 'ok');
  });

  el.citationSearch.addEventListener('input', renderCitations);

  document.addEventListener('keydown', (event) => {
    const tag = (event.target.tagName || '').toLowerCase();
    const typing = tag === 'input' || tag === 'textarea' || event.target.isContentEditable;

    if (event.key === 'Escape') {
      closeCitationModal();
      hideTooltip();
      if (typing) event.target.blur();
      return;
    }
    if (typing) return;

    if (event.key === 'ArrowLeft') goToPage(state.pageNum - 1);
    if (event.key === 'ArrowRight') goToPage(state.pageNum + 1);
    if (event.key === '/') {
      event.preventDefault();
      el.citationSearch.focus();
    }
  });

  el.viewerContainer.addEventListener('scroll', hideTooltip, { passive: true });
}

/* --------------------------------------------------------------------- init */

async function initViewer() {
  cacheElements();
  bindEvents();
  updateNav();
  setCitationActions(null);
  setViewerState('loading', 'Menyiapkan viewer…', 'Memuat pustaka rujukan dari server lokal.');

  const params = new URLSearchParams(window.location.search);
  const citeId = params.get('citeId');
  const directPdf = params.get('pdf');
  const targetPage = parseInt(params.get('page') || '1', 10);
  const targetQuote = params.get('quote') || '';

  const loaded = await loadCitationsList({ silent: Boolean(citeId || directPdf) });

  if (citeId) {
    await loadCitationById(citeId);
    return;
  }

  if (directPdf) {
    const citation = {
      id: 'direct-param',
      title: fileNameOf(directPdf) || 'Dokumen kustom',
      pdfPath: directPdf,
      page: targetPage,
      quoteText: targetQuote,
    };
    await applyCitation(citation);
    return;
  }

  if (state.citations.length > 0) {
    await applyCitation(state.citations[0]);
    return;
  }

  if (loaded) {
    state.pdfDoc = null;
    el.pdfPageWrapper.hidden = true;
    updateNav();
    setViewerState(
      'empty',
      'Pustaka masih kosong',
      'Tambahkan rujukan lewat menu Impor di aplikasi, atau buka PDF dengan mode Penulis untuk membuat rujukan pertama.'
    );
    setBadge('Belum dipilih', 'muted');
  }
}

window.addEventListener('DOMContentLoaded', initViewer);
