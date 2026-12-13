/**
 * Smart Text Highlighter for PDF.js Text Layers
 * Handles text items split mid-word, hyphenated line breaks, ligatures,
 * whitespace normalisation and typographic quote/dash variants.
 */

const CHAR_FOLD = {
  '\u2018': "'", '\u2019': "'", '\u201A': "'", '\u201B': "'",
  '\u201C': '"', '\u201D': '"', '\u201E': '"',
  '\u2013': '-', '\u2014': '-', '\u2212': '-',
  '\u00A0': ' ',
  '\uFB01': 'fi', '\uFB02': 'fl', '\uFB03': 'ffi', '\uFB04': 'ffl',
};

const ZERO_WIDTH = /[\u00AD\u200B-\u200D\uFEFF]/;

class TextHighlighter {
  constructor() {
    this.currentHighlights = [];
    this.lastMatchPartial = false;
  }

  /**
   * Normalises text for robust matching (NFKC, lowercase, whitespace).
   * Kept public for backwards compatibility.
   */
  normalize(str) {
    return this._normalizeText(str).trim();
  }

  _normalizeText(str) {
    if (!str) return '';
    let out = '';
    for (const original of String(str)) {
      if (ZERO_WIDTH.test(original)) continue;
      const normalized = original.normalize ? original.normalize('NFKC') : original;
      for (let piece of normalized) {
        piece = piece.toLowerCase();
        piece = CHAR_FOLD[piece] || piece;
        if (/\s/.test(piece)) {
          if (out && !out.endsWith(' ')) out += ' ';
        } else {
          out += piece;
        }
      }
    }
    return out;
  }

  /**
   * Builds normalised haystacks for every plausible way PDF.js split the text:
   *  - compact: text items glued together (mid-word splits, "evi" + "dence")
   *  - spaced: a space between items (ordinary word boundaries)
   *  - dehyphenated: compact with a trailing hyphen/soft hyphen at item breaks
   */
  _buildVariants(textLayerElement) {
    const spans = Array.from(textLayerElement.querySelectorAll('span'));
    if (spans.length === 0) return [];

    const definitions = [
      { separator: '', dehyphenate: false },
      { separator: ' ', dehyphenate: false },
      { separator: '', dehyphenate: true },
    ];

    return definitions.map((definition) => {
      let raw = '';
      const rawMap = [];
      spans.forEach((span) => {
        let text = span.textContent || '';
        if (definition.dehyphenate && /[-\u00AD]$/.test(text)) {
          text = text.replace(/[-\u00AD]$/, '');
        }
        for (let i = 0; i < text.length; i += 1) {
          raw += text[i];
          rawMap.push({ span, index: i, virtual: false });
        }
        if (definition.separator) {
          raw += definition.separator;
          rawMap.push({ span, index: text.length, virtual: true });
        }
      });

      const normalized = this._normalizeWithMap(raw);
      return {
        text: normalized.text,
        map: normalized.map,
        rawMap,
      };
    });
  }

  _normalizeWithMap(raw) {
    let text = '';
    const map = [];
    for (let i = 0; i < raw.length; i += 1) {
      const original = raw[i];
      if (ZERO_WIDTH.test(original)) continue;
      const normalized = original.normalize ? original.normalize('NFKC') : original;
      for (let piece of normalized) {
        piece = piece.toLowerCase();
        piece = CHAR_FOLD[piece] || piece;
        if (/\s/.test(piece)) {
          if (text && !text.endsWith(' ')) {
            text += ' ';
            map.push(i);
          }
          continue;
        }
        for (const character of piece) {
          text += character;
          map.push(i);
        }
      }
    }
    return { text, map };
  }

  _findMatch(variants, needle) {
    for (const variant of variants) {
      const index = variant.text.indexOf(needle);
      if (index !== -1) {
        return { variant, index, length: needle.length };
      }
    }
    return null;
  }

  /**
   * Highlight targetQuote inside the textLayerElement
   * @param {HTMLElement} textLayerElement The container element for PDF.js text layer
   * @param {string} targetQuote The exact text snippet to locate and highlight
   * @returns {number} Number of matched text spans highlighted
   */
  highlightInTextLayer(textLayerElement, targetQuote) {
    this.clearHighlights();
    this.lastMatchPartial = false;
    if (!textLayerElement || !targetQuote) return 0;

    const target = this._normalizeText(targetQuote).trim();
    if (target.length < 3) return 0;

    const variants = this._buildVariants(textLayerElement);
    if (variants.length === 0) return 0;

    let match = this._findMatch(variants, target);
    if (!match && target.length > 24) {
      // Tolerate citations/footnotes changing the tail of a quote, but never
      // claim a full verification for a partial hit.
      const cut = Math.max(16, Math.floor(target.length * 0.65));
      const prefix = target.slice(0, cut).trim();
      match = this._findMatch(variants, prefix);
      if (match) {
        this.lastMatchPartial = true;
        console.warn('[Highlighter] Exact match failed, highlighted partial prefix match.');
      }
    }

    if (!match) {
      console.warn('[Highlighter] Text not found on this page:', targetQuote);
      return 0;
    }

    const startRaw = match.variant.map[match.index];
    const endRaw = match.variant.map[
      Math.min(match.index + match.length - 1, match.variant.map.length - 1)
    ];
    if (startRaw === undefined || endRaw === undefined) return 0;

    const matchedSpans = new Set();
    for (let i = startRaw; i <= endRaw; i += 1) {
      const entry = match.variant.rawMap[i];
      if (entry && !entry.virtual) matchedSpans.add(entry.span);
    }
    if (matchedSpans.size === 0) return 0;

    let firstElement = null;
    matchedSpans.forEach((span) => {
      span.classList.add('anchored-highlight');
      this.currentHighlights.push(span);
      if (!firstElement) firstElement = span;
    });

    if (firstElement && typeof firstElement.scrollIntoView === 'function') {
      setTimeout(() => {
        try {
          firstElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
        } catch (scrollError) {
          /* ignore browsers without smooth scrolling */
        }
      }, 150);
    }

    return matchedSpans.size;
  }

  clearHighlights() {
    this.currentHighlights.forEach((el) => {
      if (el && el.classList) {
        el.classList.remove('anchored-highlight');
      }
    });
    this.currentHighlights = [];
  }
}

// Export as global or module
if (typeof window !== 'undefined') {
  window.TextHighlighter = TextHighlighter;
}
