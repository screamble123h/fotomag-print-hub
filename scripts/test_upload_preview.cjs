'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const preview = require('../assets/upload-preview.js');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const shell = fs.readFileSync(path.join(__dirname, '..', 'assets', 'app-shell.js'), 'utf8');
assert.match(html, /img-src 'self' data: blob:/, 'CSP must permit only local/data/blob image previews');
assert.doesNotMatch(shell, /uploadScriptPromise=Promise\.(?:all|allSettled)/, 'preview promises must not gate upload JS');
assert.match(shell, /FotoMagPreviewReady=true/, 'preview is enabled only after both optional assets load');

assert.equal(preview.assess(1181, 1772, '10x15').level, 'ok');
assert.equal(preview.assess(1772, 1181, '10x15').level, 'ok', 'orientation must not change the result');
assert.equal(preview.assess(1179, 3000, '10x15').level, 'warn', 'both dimensions are required');
assert.equal(preview.assess(1772, 2480, '15x21').level, 'ok');
assert.equal(preview.assess(2480, 3543, '21x30').level, 'ok');
assert.equal(preview.assess(9000, 9000, '').level, 'unknown', 'no selected format means no claim');
assert.match(preview.assess(1000, 1000, '10x15').message, /1181×1772/);
assert.deepEqual(Object.keys(preview.formats), ['10x15', '15x21', '21x30']);

const revoked = [], created = [];
const nativeURL = global.URL, nativeDocument = global.document;
global.URL = {
  createObjectURL(file) { const value = `blob:test-${created.length}`; created.push([value, file]); return value; },
  revokeObjectURL(value) { revoked.push(value); }
};
function element(tag) {
  return {
    tag, children: [], listeners: {}, isConnected: true, naturalWidth: 1181, naturalHeight: 1772,
    style: {setProperty() {}}, classList: {toggle() {}},
    append(...nodes) { this.children.push(...nodes); },
    addEventListener(name, callback) { this.listeners[name] = callback; }
  };
}
global.document = {createElement: element};
const stale = {removeCalled:false, remove() { this.removeCalled = true; }};
const item = element('li'), list = {children:[item], querySelectorAll() { return [stale]; }};
preview.render(list, [{name:'neutral.jpg', size:12}], {kind:'photos', format:'10x15', framing:'fit'});
assert.equal(stale.removeCalled, true, 'rerender removes the previous preview card');
assert.equal(created.length, 1);
assert.equal(item.children[0].children[0].alt, 'Локальный предпросмотр neutral.jpg');
item.children[0].children[0].listeners.load();
assert.deepEqual(revoked, ['blob:test-0'], 'decoded object URL is released immediately');
preview.render(list, [{name:'again.png', size:12}], {kind:'photos'});
preview.release();
assert.equal(revoked.at(-1), 'blob:test-1', 'open preview URL is released on form close');
global.URL = nativeURL; global.document = nativeDocument;
console.log('PASS upload preview independent fallback, quality and URL lifecycle: 17 assertions');
