/**
 * Regression tests for the PDF.js text-layer highlighter.
 * Run: node core-viewer/tests/highlighter.test.mjs
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import url from 'node:url';

const here = path.dirname(url.fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(here, '..', 'public', 'highlighter.js'), 'utf8');
const TextHighlighter = new Function('window', `${source}; return TextHighlighter;`)(undefined);

function makeSpan(text) {
  const classes = new Set();
  return {
    textContent: text,
    classList: {
      add: (name) => classes.add(name),
      remove: (name) => classes.delete(name),
      contains: (name) => classes.has(name),
    },
    scrollIntoView() {},
    classes,
  };
}

function makeLayer(parts) {
  const spans = parts.map(makeSpan);
  return { spans, querySelectorAll: () => spans };
}

function highlight(parts, quote) {
  const layer = makeLayer(parts);
  const count = new TextHighlighter().highlightInTextLayer(layer, quote);
  return { count, spans: layer.spans };
}

const cases = [
  [['The evi', 'dence is strong'], 'evidence is strong', 'mid-word split'],
  [['The evidence is', 'strong today'], 'evidence is strong', 'space boundary'],
  [['peneli-', 'tian mendalam'], 'penelitian mendalam', 'hyphenated line break'],
  [['wide', 'spread adoption'], 'widespread adoption', 'mid-word, no space'],
  [['The \uFB01rst result'], 'the first result', 'fi ligature'],
  [['\u201CQuoted\u201D claim'], '"quoted" claim', 'typographic quotes'],
  [['Ambient\u00A0sensor data'], 'ambient sensor data', 'non-breaking space'],
];

let failed = 0;
for (const [parts, quote, label] of cases) {
  try {
    const { count } = highlight(parts, quote);
    assert.ok(count > 0, `expected a match, got ${count}`);
    console.log(`PASS  ${label}`);
  } catch (error) {
    failed += 1;
    console.log(`FAIL  ${label}: ${error.message}`);
  }
}

// Partial match must be reported as partial, never silently as full.
try {
  const highlighter = new TextHighlighter();
  const layer = makeLayer(['Stunting remains a significant public health issue globally.']);
  const count = highlighter.highlightInTextLayer(
    layer,
    'Stunting remains a significant public health issue globally and nationally in Indonesia.'
  );
  assert.ok(count > 0, 'partial prefix should still highlight');
  assert.equal(highlighter.lastMatchPartial, true, 'partial match must be flagged');
  console.log('PASS  partial prefix flagged');
} catch (error) {
  failed += 1;
  console.log(`FAIL  partial prefix flagged: ${error.message}`);
}

// An unrelated quote must not highlight anything.
try {
  const { count } = highlight(['Completely different content.'], 'no such sentence anywhere');
  assert.equal(count, 0);
  console.log('PASS  missing quote returns 0');
} catch (error) {
  failed += 1;
  console.log(`FAIL  missing quote returns 0: ${error.message}`);
}

console.log(failed === 0 ? '\nALL HIGHLIGHTER TESTS PASSED' : `\n${failed} HIGHLIGHTER TEST(S) FAILED`);
process.exit(failed === 0 ? 0 : 1);
