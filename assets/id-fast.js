// A single portrait stays in memory until the customer chooses how to send it.
const get = id => document.getElementById(id);
const style = document.createElement('link');
style.rel = 'stylesheet';
style.href = 'assets/id-fast.css?v=d0be5c91ca1853ba';
document.head.append(style);
const local = location.origin === 'https://fotomag-izhevsk.dynv6.net:8443' &&
  document.querySelector('meta[name="fotomag-upload-api"]')?.content.replace(/\/$/, '') === location.origin;
const sizes = {'35x45':[35,45], '3x4':[30,40], '4x6':[40,60]};
const node = (tag, cls, text) => {
  const el = document.createElement(tag);
  el.className = cls;
  if (text) el.textContent = text;
  return el;
};
function quality(dim, format) {
  if (!dim) return 'Предпросмотр недоступен. Убедитесь, что лицо хорошо видно.';
  const [w,h] = sizes[format];
  return Math.round(25.4 * Math.min(dim[0]/w, dim[1]/h)) < 150
    ? 'Низкое разрешение. Переснимите фото при хорошем свете или выберите оригинал без сжатия.' : '';
}
function retained() {
  const s = window.FotoMagDirectUpload?.getState();
  return s?.hasDraft || s?.pending || s?.sending || s?.received || s?.receipt || window.FotoMagOrderSession?.read();
}
function compact(form, dim) {
  const intro = get('sheet-body').querySelector('.upload-intro');
  const heading = intro.querySelector('h3'), note = intro.querySelector('p');
  const title = heading.textContent, copy = note.textContent;
  const kind = form.querySelector('.upload-kind-field');
  const contact = form.querySelector('h3.upload-heading');
  const extra = node('details','');
  extra.append(node('summary','','Контакты и пожелания · по желанию'));
  contact.after(extra);
  while (extra.nextElementSibling && extra.nextElementSibling.id !== 'upload-review-box') {
    extra.append(extra.nextElementSibling);
  }
  contact.hidden = kind.hidden = true;
  form.classList.add('id-fast-lan');
  const review = get('upload-review-box');
  review.open = false;
  const picker = form.querySelector('.upload-picker strong');
  const originalLabel = picker.textContent;
  picker.textContent = 'Добавить ещё фото';
  heading.textContent = '3. Отправьте заказ';
  const format = get('upload-format');
  const refresh = () => {
    const warning = quality(dim, format.value);
    note.textContent = warning;
    note.hidden = !warning;
    note.classList.toggle('id-warning', Boolean(warning));
  };
  refresh();
  format.addEventListener('change', refresh);
  const list = get('upload-file-list');
  const reset = new MutationObserver(() => {
    if (list.children.length === 1) return;
    reset.disconnect();
    format.removeEventListener('change', refresh);
    kind.hidden = false;
    note.hidden = false;
    review.open = true;
    picker.textContent = originalLabel;
    form.classList.remove('id-fast-lan');
    heading.textContent = title;
    note.textContent = copy;
    note.classList.remove('id-warning');
  });
  reset.observe(list,{childList:true});
}
// Use the existing LAN form, preserving its validation, consent and receipt flow.
function transfer(file, dim, format) {
  const body = get('sheet-body'), dialog = get('sheet');
  const data = new DataTransfer();
  data.items.add(file);
  const control = new AbortController();
  const signal = control.signal;
  let target;
  const watch = new MutationObserver(() => {
    if (target || !get('direct-upload-form')) control.abort();
    else target = get('direct-upload-form');
  });
  watch.observe(body, {childList:true});
  const timer = setTimeout(() => control.abort(), 15000);
  signal.addEventListener('abort', () => { watch.disconnect(); clearTimeout(timer); });
  dialog.addEventListener('close', () => control.abort(), {signal});
  body.addEventListener('fm-upload-ready', () => {
    control.abort();
    const form = get('direct-upload-form');
    if (!form || (target && target !== form) || retained() || get('upload-kind').value !== 'id450' ||
        get('upload-format').value !== format || !dialog.open) return;
    const input = get('upload-files');
    try {
      input.files = data.files;
      if (input.files.length !== 1) throw Error();
      input.dispatchEvent(new Event('change', {bubbles:true}));
    } catch {
      body.querySelector('.upload-intro p').textContent = 'Выберите фото ещё раз в форме.';
      return;
    }
    compact(form, dim);
  }, {signal});
  get('id450-upload').click();
}
export function mount(box) {
  const dialog = get('sheet'), body = get('sheet-body');
  if (!box.isConnected || !dialog.open || box.childElementCount) return;
  const input = node('input','');
  input.type = 'file';
  input.accept = '.jpg,.jpeg,.png,.webp,.heic,.heif';
  input.hidden = true;
  input.id = 'id-photo-file';
  const button = (text, fn, cls='') => {
    const b = node('button',cls,text);
    b.type = 'button';
    b.addEventListener('click',fn);
    return b;
  };
  const pick = button('2. Выбрать фото', () => input.click(), 'id-action');
  const preview = node('div','id-file');
  const tip = node('p','id-tip');
  const status = node('p','id-alert');
  status.setAttribute('role','status');
  const send = button('3. Оформить заказ', () => {
    routes.hidden = false;
    bot.focus();
    routes.scrollIntoView({block:'nearest'});
  }, 'id-action');
  const routes = node('div','id-routes');
  const modes = node('div','id-options');
  const bot = button('Через бота', () => choose(false));
  const direct = button('Напрямую', () => choose(true));
  modes.append(bot,direct);
  const channels = node('div','id-options');
  const targets = ['max','tg','vk'].map(key => [
    get('id450-bot-'+key).textContent, key,
    get('screen-personal').content.querySelector('#direct-'+key).href
  ]);
  const title = get('id-bot-title');
  const panel = title.nextElementSibling;
  title.hidden = panel.hidden = panel.nextElementSibling.hidden = true;
  panel.classList.add('id-old-panel');
  const chat = node('a','id-chat');
  chat.target = '_blank';
  chat.rel = 'noopener noreferrer';
  const tools = node('div','id-tools');
  const copy = get('copy-order450').cloneNode(true);
  copy.removeAttribute('id');
  copy.textContent = 'Скопировать текст заказа';
  tools.append(chat,copy,node('p','id-tip','Ссылка открывает чат без фото. Прикрепите оригинал и проверьте текст перед отправкой.'));
  let personal, selected;
  function choose(mode) {
    personal = mode;
    selected = null;
    bot.setAttribute('aria-pressed',String(!mode));
    direct.setAttribute('aria-pressed',String(mode));
    channels.hidden = false;
    tools.hidden = true;
    for (const b of channels.children) b.setAttribute('aria-pressed','false');
    status.textContent = supported ? (mode
      ? 'В меню «Поделиться» выберите личный чат FotoMag. В Telegram — @Gug18aa. Если чата нет, отмените выбор и откройте ссылку.'
      : 'В меню «Поделиться» выберите бота FotoMag. Если его нет, отмените выбор и откройте ссылку.') : 'Выберите мессенджер. Оригинал нужно будет прикрепить вручную.';
    routes.scrollIntoView({block:'nearest'});
  }
  function updateLink() {
    if (!selected) return;
    const [label,key,url] = selected;
    chat.href = personal ? url + (key === 'tg' ? '?text='+encodeURIComponent(payload().text) : '') : get('id450-bot-'+key).href;
    chat.textContent = 'Открыть '+(personal ? 'личный чат' : 'бота')+' в '+label;
  }
  for (const target of targets) {
    const b = button(target[0], () => {
      if (busy) return;
      selected = target;
      for (const other of channels.children) other.setAttribute('aria-pressed',String(other === b));
      updateLink();
      tools.hidden = false;
      if (supported) submit();
      else {
        status.textContent = 'Скопируйте текст, откройте чат и прикрепите оригинал вручную.';
        chat.focus();
      }
    });
    channels.append(b);
  }
  routes.append(modes,channels,tools);
  box.append(input,pick,preview,tip,send,routes,status);
  let file, dim, url, busy, supported, seq = 0;
  const format = () => body.querySelector('[data-format][aria-pressed=true]').dataset.format;
  const payload = () => ({files:[file],text:get('copy-order450').dataset.copy});
  function clear() {
    seq++;
    if (url) URL.revokeObjectURL(url);
    file = url = dim = null;
    input.value = '';
    preview.replaceChildren();
    preview.hidden = routes.hidden = channels.hidden = tools.hidden = true;
    selected = null;
    for (const b of modes.children) b.setAttribute('aria-pressed','false');
    pick.hidden = pick.disabled = false;
    send.hidden = true;
    tip.classList.remove('id-warning');
    tip.textContent = 'Смотрите прямо в камеру. Лицо должно быть в фокусе.';
    status.textContent = '';
  }
  function refresh() {
    if (!file) return;
    const message = quality(dim, format());
    tip.classList.toggle('id-warning', !!message);
    tip.textContent = message;
    copy.textContent = 'Скопировать текст заказа';
    copy.dataset.copy = payload().text;
    updateLink();
    status.textContent = selected ? 'Размер изменён. Отправьте актуальный текст заказа.' : '';
  }
  async function submit() {
    if (!file || busy) return;
    if (!supported) return;
    busy = send.disabled = true;
    const token = seq;
    try {
      await navigator.share(payload());
      if (seq === token) status.textContent = 'Проверьте фото и размер в чате. Дождитесь ответа FotoMag. После перевода пришлите чек в этот же чат.';
    } catch (e) {
      if (seq !== token) return;
      const cancel = e.name === 'AbortError';
      status.textContent = cancel ? 'Отправка отменена. Можно повторить.' : 'Не удалось открыть меню отправки.';
      routes.scrollIntoView({block:'nearest'});
    } finally { busy = send.disabled = false; }
  }
  input.addEventListener('change', async () => {
    const next = input.files[0];
    if (!next) return;
    clear();
    if (!next.size || next.size > 25*1024*1024 || !/\.(jpe?g|png|webp|heic|heif)$/i.test(next.name)) {
      status.textContent = 'Выберите фото JPG, PNG, WebP или HEIC/HEIF до 25 МБ.';
      return;
    }
    const token = seq;
    const img = new Image();
    img.alt = 'Выбранное фото';
    img.src = url = URL.createObjectURL(next);
    status.textContent = 'Проверяем фото…';
    try {
      await img.decode();
      if (seq !== token) return;
      dim = [img.naturalWidth,img.naturalHeight];
    } catch {
      if (seq !== token) return;
      if (!/\.hei[cf]$/i.test(next.name)) {
        clear();
        status.textContent = 'Фото не открылось. Выберите другой снимок или переснимите.';
        return;
      }
    }
    file = next;
    if (local && !retained()) {
      try { transfer(file, dim, format()); pick.disabled = true; return; }
      catch { /* Older browsers can still use the chat or the standard form. */ }
    }
    const info = node('div','');
    info.append(node('strong','','2. Фото выбрано'),node('br',''),
      button('Заменить', () => input.click()), button('Убрать', () => { clear(); pick.focus(); }));
    if (dim) preview.append(img);
    preview.append(info);
    pick.hidden = true;
    send.hidden = preview.hidden = false;
    try { supported = navigator.share && navigator.canShare?.(payload()); }
    catch { supported = false; }
    refresh();
    if (local && retained()) status.textContent = 'В форме уже есть заявка. Откройте её ниже или отправьте новый снимок в чат отдельно.';
    send.focus({preventScroll:true});
    box.scrollIntoView({block:'nearest'});
  });
  clear();
  const change = new MutationObserver(refresh);
  change.observe(get('id-format-summary'), {childList:true});
  const leave = new MutationObserver(() => { if (!box.isConnected) dispose(); });
  leave.observe(body,{childList:true});
  function dispose() {
    change.disconnect();
    leave.disconnect();
    dialog.removeEventListener('close',dispose);
    clear();
  }
  dialog.addEventListener('close',dispose);
}
