/* Structured preferences stay optional. A shop receipt still comes from the receiver. */
(() => {
  'use strict';

  const schema = {
    photos: {
      format: ['Формат', {'10x15': '10×15 см', '15x21': '15×21 см', '21x30': '21×30 см'}],
      paper: ['Бумага', {matte: 'Матовая', glossy: 'Глянцевая'}],
      framing: ['Размещение', {fit: 'Целиком с полями', crop: 'С обрезкой по формату'}],
      copies: ['Экземпляров каждого фото']
    },
    documents: {
      color: ['Цветность', {mono: 'Чёрно-белая', color: 'Цветная'}],
      sides: ['Стороны', {single: 'Односторонняя', duplex: 'Двусторонняя'}],
      pages: ['Страницы, например 1,3–5'],
      scale: ['Масштаб', {actual: '100%', fit: 'Вписать в лист'}],
      copies: ['Экземпляров каждого документа']
    }
  };
  const get = id => document.getElementById(id);
  const fields = kind => Object.hasOwn(schema, kind) ? schema[kind] : {};
  const group = kind => get(kind === 'photos' ? 'photo-options' : 'document-options');
  const fieldId = (kind, key) => 'print-' + kind + '-' + key;

  function normalize(key, value, choices) {
    if (value === '' || value == null) return undefined;
    if (choices) return typeof value === 'string' && Object.hasOwn(choices, value) ? value : null;
    if (key === 'copies') {
      return /^[1-9]\d{0,2}$/.test(String(value)) && ['number','string'].includes(typeof value)
        ? Number(value) : null;
    }
    if (typeof value !== 'string' || value.length > 80) return null;
    const pages = value.trim().replace(/\s*([,–-])\s*/g, '$1').replace(/–/g, '-');
    if (!/^[1-9]\d{0,3}(?:-[1-9]\d{0,3})?(?:,[1-9]\d{0,3}(?:-[1-9]\d{0,3})?)*$/.test(pages)) return null;
    return pages.split(',').every(part => {
      const [start, end = start] = part.split('-');
      return Number(start) <= Number(end);
    }) ? pages : null;
  }

  function sanitize(kind, input) {
    const result = {};
    if (!input || typeof input !== 'object' || Array.isArray(input)) return result;
    for (const [key, [, choices]] of Object.entries(fields(kind))) {
      if (!Object.hasOwn(input, key)) continue;
      const value = normalize(key, input[key], choices);
      if (value != null) result[key] = value;
    }
    return result;
  }

  function read(kind) {
    const values = {}, lines = [];
    for (const [key, [label, choices]] of Object.entries(fields(kind))) {
      const control = get(fieldId(kind, key));
      if (!control) continue;
      const value = normalize(key, control.value, choices);
      if (value === null || control.validity?.badInput) {
        return {values, summary: '', error: key === 'pages' ? 'Укажите страницы в виде 1,3–5.' : 'Укажите от 1 до 999 экземпляров.'};
      }
      if (value === undefined) continue;
      values[key] = value;
      lines.push((key === 'pages' ? 'Страницы' : label) + ': ' + (choices ? choices[value] : value));
    }
    return {values, summary: lines.join(' · ')};
  }

  function build(kind, section) {
    if (section.querySelector('label')) return;
    for (const [key, [label, choices]] of Object.entries(fields(kind))) {
      const wrapper = document.createElement('label');
      wrapper.textContent = label;
      const control = document.createElement(choices ? 'select' : 'input');
      control.id = fieldId(kind, key);
      if (choices) {
        control.add(new Option('Уточнить', ''));
        for (const [value, text] of Object.entries(choices)) control.add(new Option(text, value));
      } else if (key === 'copies') {
        control.type = 'number'; control.min = '1'; control.max = '999'; control.step = '1';
        control.inputMode = 'numeric'; control.placeholder = 'Уточнить';
      } else {
        control.maxLength = 80; control.placeholder = 'Все страницы';
      }
      wrapper.appendChild(control);
      section.appendChild(wrapper);
    }
  }

  function review() {
    const box = get('upload-review-box');
    if (!box) return;
    box.hidden = false;
    const kind = get('upload-kind').value;
    const {summary, error} = read(kind);
    const format = get('upload-format')?.selectedOptions[0]?.textContent;
    const service = {id450: 'Фото на документы · ' + format, documents: 'Печать документов', photos: 'Фотопечать'};
    const count = get('upload-file-list').querySelectorAll('li').length;
    const contact = [get('upload-name').value, get('upload-phone').value].filter(Boolean).join(', ');
    const lines = [service[kind], 'Файлов выбрано: ' + count, error || summary,
      get('upload-comment').value, contact, kind === 'id450' ? 'Услуга — 450 ₽' : 'Стоимость уточним перед изготовлением.'];
    get('upload-review').textContent = lines.filter(Boolean).join('\n');
  }

  function show(kind) {
    for (const key of Object.keys(schema)) {
      const section = group(key);
      if (!section) continue;
      section.hidden = key !== kind;
      if (!section.hidden) build(key, section);
      section.disabled = key !== kind || get('upload-kind').disabled;
    }
    review();
    const list = get('upload-file-list');
    if (list && !list.dataset.reviewBound) {
      list.dataset.reviewBound = 'true';
      new MutationObserver(review).observe(list, {childList: true});
    }
  }

  function apply(kind, input) {
    show(kind);
    const values = sanitize(kind, input);
    for (const key of Object.keys(fields(kind))) {
      const control = get(fieldId(kind, key));
      if (control) control.value = values[key] ?? '';
    }
    review();
  }

  function decorateFiles(list, statuses = []) {
    Array.from(list.children).forEach((item, index) => {
      const name = item.querySelector('.upload-file-name').textContent;
      const state = document.createElement('small');
      state.className = 'upload-file-state';
      state.textContent = statuses[index] || 'К отправке';
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.dataset.removeUpload = String(index);
      remove.textContent = 'Удалить';
      remove.setAttribute('aria-label', 'Удалить ' + name);
      item.append(state, remove);
    });
  }

  function lock(locked) {
    for (const button of document.querySelectorAll('[data-remove-upload]')) button.disabled = locked;
    for (const kind of Object.keys(schema)) {
      const section = group(kind);
      if (section) section.disabled = section.hidden || locked;
    }
  }

  document.addEventListener('input', event => {
    if (event.target.closest('#direct-upload-form')) review();
  });
  window.FotoMagPrintOptions = Object.freeze({read, show, apply, sanitize, decorateFiles, lock});
})();
