'use strict';
(() => {
  const params = new URLSearchParams(location.search);
  const raw = (params.get('service') || '').trim().normalize('NFC');
  const service = raw.length <= 120 && /^[\p{L}\p{N}\s.,:;()«»"№+&/×–—-]+$/u.test(raw) && !/[\r\n\t]/.test(raw) ? raw : '';
  const src = params.get('source');
  const source = src === '2gis' ? '2ГИС' : src === 'yandex' ? 'Яндекс Карты' : '';
  const title = service || 'Услуги FotoMag';
  const draft = ['Здравствуйте! Хочу уточнить условия по услуге FotoMag.', service && 'Услуга: ' + service, source && 'Обращение из: ' + source].filter(Boolean).join('\n');
  const enc = encodeURIComponent;
  const byId = id => document.getElementById(id);
  byId('service').textContent = title;
  byId('wa').href = 'https://wa.me/79124665090?text=' + enc(draft);
  byId('tg').href = 'https://t.me/Gug18aa?text=' + enc(draft);
  byId('mail').href = 'mailto:kodakprint@yandex.ru?subject=' + enc('FotoMag — ' + title) + '&body=' + enc(draft);
  byId('draft').value = draft;
  byId('copy-tools').hidden = false;
  byId('copy').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(draft);
      byId('status').textContent = 'Текст скопирован.';
    } catch (_) {
      byId('draft').focus();
      byId('draft').select();
      byId('status').textContent = 'Выделенный текст можно скопировать вручную.';
    }
  });
})();
