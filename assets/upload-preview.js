/* Local-only image preview. Files never leave the browser through this module. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.FotoMagUploadPreview = Object.freeze(api);
})(typeof window === 'object' ? window : null, function () {
  'use strict';

  const FORMATS = Object.freeze({
    '10x15': Object.freeze({short:1181, long:1772, ratio:'2 / 3'}),
    '15x21': Object.freeze({short:1772, long:2480, ratio:'5 / 7'}),
    '21x30': Object.freeze({short:2480, long:3543, ratio:'7 / 10'})
  });
  const IMAGE_EXTENSIONS = new Set(['jpg', 'jpeg', 'png', 'webp']);
  const urls = new Set();
  let generation = 0;

  function assess(width, height, format) {
    const spec = FORMATS[format];
    if (!spec || !Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) {
      return Object.freeze({level:'unknown', message:''});
    }
    const short = Math.min(width, height), long = Math.max(width, height);
    const enough = short >= spec.short && long >= spec.long;
    return Object.freeze({
      level: enough ? 'ok' : 'warn',
      message: enough
        ? 'Для выбранного формата достаточно пикселей для ориентира 300 dpi.'
        : `Для ориентира 300 dpi желательно не менее ${spec.short}×${spec.long} px.`
    });
  }

  function release() {
    generation++;
    for (const url of urls) URL.revokeObjectURL(url);
    urls.clear();
  }

  function render(list, files, context = {}) {
    release();
    list?.querySelectorAll?.('.upload-preview').forEach(node => node.remove());
    if (!list || !Array.isArray(files) || !['photos', 'id450'].includes(context.kind)) return;
    const run = generation;
    const spec = FORMATS[context.format];
    files.forEach((file, index) => {
      const extension = String(file.name || '').toLowerCase().split('.').pop();
      const item = list.children[index];
      if (!item || !IMAGE_EXTENSIONS.has(extension)) return;
      const url = URL.createObjectURL(file);
      urls.add(url);
      const preview = document.createElement('div');
      preview.className = 'upload-preview' + (context.framing === 'crop' ? ' is-crop' : '');
      if (spec) preview.style.setProperty('--preview-ratio', spec.ratio);
      const image = document.createElement('img');
      image.alt = `Локальный предпросмотр ${file.name}`;
      image.src = url;
      const note = document.createElement('small');
      note.textContent = 'Готовим локальный предпросмотр…';
      preview.append(image, note);
      item.append(preview);
      const finish = () => {
        if (urls.delete(url)) URL.revokeObjectURL(url);
      };
      image.addEventListener('load', () => {
        if (run !== generation || !image.isConnected) return finish();
        if (spec && image.naturalWidth >= image.naturalHeight) {
          preview.style.setProperty('--preview-ratio', `${spec.long} / ${spec.short}`);
        }
        const dimensions = `${image.naturalWidth}×${image.naturalHeight} px`;
        if (context.kind === 'id450') {
          note.textContent = `${dimensions} · пригодность снимка проверит сотрудник. Оригинал не изменяется.`;
        } else if (!context.format) {
          note.textContent = `${dimensions} · выберите формат для оценки разрешения. Оригинал не изменяется.`;
        } else {
          const result = assess(image.naturalWidth, image.naturalHeight, context.format);
          note.textContent = `${dimensions} · ${result.message} Оригинал не изменяется.`;
          note.classList.toggle('is-warning', result.level === 'warn');
        }
        finish();
      }, {once:true});
      image.addEventListener('error', () => {
        if (run === generation) note.textContent = 'Предпросмотр недоступен; исходный файл не изменён.';
        finish();
      }, {once:true});
    });
  }

  return {assess, render, release, formats:FORMATS};
});
