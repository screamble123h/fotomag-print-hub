#!/usr/bin/env python3
"""FotoMag public smartphone release gate — no network and no third-party dependencies."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit,quote
import json,re,sys,subprocess
from consent_revision import check_consent
from release_assets import asset_url, update
ROOT=Path(__file__).resolve().parents[1]
HTML=ROOT/'index.html'
CSS=ROOT/'assets/app-shell.css'
JS=ROOT/'assets/app-shell.js'
UPLOAD_JS=ROOT/'assets/direct-upload.js'
PREVIEW_JS=ROOT/'assets/upload-preview.js'
errors=[]
if update(ROOT):
    errors.append('Asset versions are stale; run scripts/release_assets.py --write')
try:
    check_consent(ROOT)
except ValueError as error:
    errors.append(str(error))
for f in (HTML,CSS,JS,UPLOAD_JS,PREVIEW_JS,ROOT/'assets/fotomag_logo_official.svg',ROOT/'assets/FotoMag_FACADE_APPROVED_web.webp',ROOT/'site.webmanifest'):
    if not f.exists():errors.append('Required asset missing: '+str(f.relative_to(ROOT)))
if errors:
    print('\n'.join(errors));sys.exit(1)
html=HTML.read_text(encoding='utf-8')
css=CSS.read_text(encoding='utf-8')
js=JS.read_text(encoding='utf-8')
upload_js=UPLOAD_JS.read_text(encoding='utf-8')
preview_js=PREVIEW_JS.read_text(encoding='utf-8')
allowed_hosts={'vk.com','t.me','max.ru','yandex.com','kantstovary-dlja-shkoly-i.clients.site'}
store_2gis='https://2gis.ru/izhevsk/firm/70000001061965152'
smart_routes={screen:'assets/smart-order/index.html#fm431='+quote(json.dumps({'v':1,'s':service,'c':cfg},separators=(',',':')),safe='') for screen,service,cfg in (
 ('photos','photos',{}),('id450','id',{'idFormat':'35x45'}),('documents','documents',{}))}
# Wi-Fi resumes the existing draft without introducing a different service.
smart_routes['wifi']='assets/smart-order/index.html'
required_links={
 'bot-vk':'https://vk.com/write-20848548',
 'bot-max':'https://max.ru/id180904019369_bot',
 'bot-tg':'https://t.me/fotomag_orders_bot',
 'direct-vk':'https://vk.com/write103477713',
 'direct-max':'https://max.ru/u/f9LHodD0cOJ4xQH5eXwmG7FE-sm42CyZd4DzqF_2BbIDG9GFNtKI4fbc5LU',
 'direct-email':'mailto:kodakprint@yandex.ru?subject=FotoMag%20%E2%80%94%20%D0%BB%D0%B8%D1%87%D0%BD%D0%BE%D0%B5%20%D1%81%D0%BE%D0%BE%D0%B1%D1%89%D0%B5%D0%BD%D0%B8%D0%B5',
 'direct-tg':'https://t.me/Gug18aa',
 'studio-2gis':store_2gis,
 'location-2gis':store_2gis,
 'map-route':'https://yandex.com/maps/org/fotomag/1005628718/?lang=ru',
 'store-photo-map':'https://yandex.com/maps/org/fotomag/1005628718/?lang=ru',

}
client_scripts = ['assets/app-shell.js']
if (ROOT/'sw.js').is_file():
    client_scripts = ['assets/print-options.js', 'assets/order-session.js', 'assets/app-shell.js', 'assets/client-tools.js']
missing_scripts = [name for name in client_scripts if not (ROOT/name).is_file()]
if missing_scripts:
    sys.exit('Missing required client scripts: ' + ', '.join(missing_scripts))
approved_scripts = [asset_url(ROOT, name) for name in client_scripts]
class Auditor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.buttons=[];self.scripts=[];self.templates=[];self.meta={};self.css=[];self.images=[];self.h1=0;self.main=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        for name,value in attrs:
            if name.lower().startswith('on'):errors.append('Inline event handler: '+str(name))
            if name.lower()=='style':errors.append('Inline style detected')
        if tag=='script':
            self.scripts.append(a)
            if not (a.get('src') in approved_scripts or (a.get('type')=='application/ld+json' and not a.get('src'))):errors.append('Unexpected script tag')
        if tag=='form' and (a.get('id')!='direct-upload-form' or 'action' in a):
            errors.append('Unknown HTML form / unexpected form action')
        if tag in ('iframe','object','embed','base'):
            errors.append('Forbidden HTML element '+tag)
        if tag=='style':errors.append('Inline style not permitted')
        if tag=='template':self.templates.append(a.get('id'))
        if tag=='meta' and 'http-equiv' in a:self.meta[a['http-equiv'].lower()]=a.get('content','')
        if tag=='link':self.css.append(a)
        if tag=='img':self.images.append(a)
        if tag=='main':self.main+=1
        if tag=='h1':self.h1+=1
        if tag=='button':self.buttons.append(a)
        if tag=='a':
            href=a.get('href','')
            self.links.append(a)
            if href.startswith('#') or href in ('privacy.html', 'privacy.html#consent', 'souvenirs.html#gift-request', 'mugs.html?resume=1') or href in smart_routes.values():pass
            elif href.startswith('tel:'):
                if href!='tel:+79124665090':errors.append('Unexpected telephone destination')
            elif href.startswith('sms:'):
                if href!='sms:+79124665090':errors.append('Unexpected SMS destination')
            elif href.startswith('mailto:'):
                if not href.startswith('mailto:kodakprint@yandex.ru'):errors.append('Unexpected email destination')
                if '\n' in href or '\r' in href:errors.append('Unsafe email link')
            else:
                u=urlsplit(href)
                if href not in (store_2gis, store_2gis + '/tab/reviews') and (u.scheme!='https' or u.hostname not in allowed_hosts or u.username or u.password):errors.append('Unapproved URL host / scheme')
            if a.get('target')=='_blank' and not all(x in a.get('rel','').split() for x in ('noopener','noreferrer')):
                errors.append('Unsafe new tab link')
a=Auditor();a.feed(html)
smart='href="assets/smart-order/index.html'
if html.count(smart)!=len(smart_routes) or smart in html.split('<template id="screen-upload">',1)[0]:errors.append('Smart Order links must be limited to service screens and Wi-Fi return')
for screen,url in smart_routes.items():
    match=re.search(r'<template id="screen-'+screen+r'">(.*?)</template>',html,re.S)
    if not match or match[1].count(smart)!=1 or match[1].count('href="'+url+'"')!=1:errors.append('Missing scoped Smart Order route: '+screen)
wifi_return=[link for link in a.links if link.get('id')=='wifi-order']
if len(wifi_return)!=1 or wifi_return[0].get('href')!=smart_routes['wifi'] or any(key in wifi_return[0] for key in ('data-action','target')):
    errors.append('Wi-Fi must resume the same-origin order without bypassing its AGFA confirmation')
if a.main!=1 or a.h1!=1:errors.append('Main/heading hierarchy mismatch')
if html.count('data-action="photos"')<1 or html.count('data-action="id450"')<1:errors.append('First-screen services missing')
if len([x for x in a.buttons if 'app-tile' in x.get('class','').split()])!=6:errors.append('Expected exactly 6 smartphone tiles')
dock_actions=[x.get('data-action') for x in a.buttons if 'dock-btn' in x.get('class','').split()]
if dock_actions!=['home','services','bots','reviews','location']:errors.append('Unexpected 5-item dock navigation')
for ident in ('quick-personal','bot-primary-cta','quick-documents','quick-online-order','quick-reviews','quick-contacts','personal-details'):
    if len([x for x in a.buttons if x.get('id')==ident])!=1:errors.append('Missing or duplicated approved action: '+ident)
for name in ('photos','id450','documents','upload','studio','shop','personal','bots','location','prices','help'):
    if 'screen-'+name not in a.templates:errors.append('Service screen missing: '+name)
for key,url in required_links.items():
    links=[x['href'] for x in a.links if x.get('id')==key]
    if not links or any(h!=url for h in links):errors.append('Critical link mismatch: '+key)
if (ROOT/'sw.js').is_file():
    review_urls = {'Яндекс Карты':'https://yandex.com/maps/org/fotomag/1005628718/reviews/?lang=ru',
                   '2ГИС':store_2gis + '/tab/reviews'}
    for provider, url in review_urls.items():
        for action in ('Читать отзывы', 'Оставить отзыв'):
            label = action + ' о FotoMag — ' + provider
            actions = [row for row in a.links if row.get('aria-label') == label]
            if len(actions) != 1 or actions[0].get('href') != url:
                errors.append('Review destination mismatch: ' + label)
    for name in client_scripts:
        if name == 'assets/app-shell.js':
            continue
        code = (ROOT/name).read_text(encoding='utf-8')
        if any(mark in code for mark in ('innerHTML','eval(','new Function(','document.write(',
                                          'XMLHttpRequest','fetch(','localStorage','document.cookie')):
            errors.append('Unexpected browser capability in ' + name)
# Check the HTML also preserves service discovery routes in its nonexecutable templates.
for s in ('Фото на документы','450 ₽','35 ₽','55 ₽','750 ₽','850 ₽','35×45','8 шт.','3×4','6 шт.','4×6','4 шт.','любом фоне','Белый фон','Ровные плечи','В разработке','Не показываем неподтверждённые'):
    if s not in html:errors.append('Expected service text missing: '+s)
if 'id="store-photo-map"' not in html or 'assets/FotoMag_FACADE_APPROVED_web.webp' not in html:errors.append('Store location photo missing')
# Guard against burying the primary bot action under all app tiles.
idx_bot=html.find('id="bot-primary-cta"')
idx_grid=html.find('class="app-grid"')
if idx_bot < 0 or idx_grid < 0 or idx_bot>idx_grid:errors.append('Primary bot ordering action must be before app tiles')
if not (0 <= idx_bot < html.find('id="quick-personal"') < idx_grid):errors.append('Bot choice must precede personal choice, both before services')
choices=re.search(r'<section class="fm-order-choices"[^>]*>(.*?)</section>',html,re.S)
if not choices:
    errors.append('Two order choices missing')
else:
    choice_audit=Auditor();choice_audit.feed(choices[1])
    if choice_audit.links or [(x.get('id'),x.get('data-action')) for x in choice_audit.buttons]!=[('bot-primary-cta','bots'),('quick-personal','personal')]:
        errors.append('Homepage must show only the bot and personal choice buttons')
    if any(x.get('type')!='button' or x.get('aria-haspopup')!='dialog' or x.get('aria-controls')!='sheet' for x in choice_audit.buttons):
        errors.append('Order choices must open the existing accessible dialog')
for screen,ids in (('bots',('bot-max','bot-tg','bot-vk')),('personal',('direct-max','direct-tg','direct-vk','direct-email'))):
    match=re.search(r'<template id="screen-'+screen+r'">(.*?)</template>',html,re.S)
    channels=Auditor()
    if match: channels.feed(match[1])
    if [(x.get('id'),x.get('href')) for x in channels.links]!=[(ident,required_links[ident]) for ident in ids]:
        errors.append('Incorrect channel count, order or destination in '+screen)
if not (ROOT/'assets/home-approved.webp').is_file():errors.append('Approved hero and service illustrations missing')
if len(re.findall(r'data-format="(?:35x45|3x4|4x6)"',html))!=3:errors.append('Three photo formats selector missing')
if 'id="id-format-summary"' not in html or 'id="copy-order450"' not in html:errors.append('Dynamic format summary and copy control missing')
if 'id="id450-personal"' not in html:errors.append('Personal order action missing in photo service')
if html.count('id="order450-vk"') or html.count('id="order450-max"'):errors.append('Duplicate personal links in photo order: use personal screen only')
if 'portrait-demo' not in html or 'ФОТОСТУДИЙНАЯ ПОДГОТОВКА' not in html:errors.append('Studio processing promo missing')
if 'formatOptions' not in js or 'updateFormatUI' not in js:errors.append('Photo size selection not wired')
if 'fetch(' in js or 'XMLHttpRequest' in js or 'localStorage' in js:errors.append('Unexpected data upload or persistent storage')

if any('alt' not in img for img in a.images):errors.append('Image alt text missing')
if html.count('<meta http-equiv="Content-Security-Policy"')>1:errors.append('Duplicated CSP policy')
csp=a.meta.get('content-security-policy','')
for keyword in ("default-src 'none'","script-src 'self'","style-src 'self'","object-src 'none'","form-action 'none'","base-uri 'none'"):
    if keyword not in csp:errors.append('CSP is too broad: '+keyword)
if 'unsafe-inline' in csp or 'unsafe-eval' in csp:errors.append('Unsafe CSP keyword')
if not any(x.get('href')==asset_url(ROOT,'assets/app-shell.css') and x.get('rel')=='stylesheet' for x in a.css):errors.append('Self-hosted stylesheet missing')
if not any(x.get('href')==asset_url(ROOT,'assets/home-v5.css') and x.get('rel')=='stylesheet' for x in a.css):errors.append('Versioned home stylesheet missing')
if not any(x.get('href')=='site.webmanifest' for x in a.css):errors.append('PWA manifest missing')
if not any(x.get('href')=='assets/fotomag_logo_official.svg' and x.get('rel')=='icon' for x in a.css):errors.append('Official favicon missing')
if len(a.scripts)!=1+len(approved_scripts) or [tag['src'] for tag in a.scripts if 'src' in tag]!=approved_scripts:
    errors.append('Unexpected initial scripts or load order')
if asset_url(ROOT,'assets/direct-upload.js') not in js:errors.append('Lazy-loaded upload handler route missing')
if 'innerHTML' in js or 'eval(' in js or 'new Function(' in js or 'document.write(' in js:errors.append('Unsafe dynamic executable HTML')
if any(x in upload_js for x in ('innerHTML','eval(','new Function(','document.write(','localStorage','sessionStorage','document.cookie')):errors.append('Forbidden browser capability in upload script')
if any(x in preview_js for x in ('innerHTML','eval(','new Function(','document.write(','localStorage','sessionStorage','document.cookie','fetch(','XMLHttpRequest')):errors.append('Forbidden browser capability in preview script')
if any(x in js for x in ('XMLHttpRequest','localStorage','sessionStorage','fetch(')):errors.append('Unexpected data transfer/storage capability')
if '.app-tile.pressed' not in css or '.dock-btn.pressed' not in css or '.quick-bot.pressed' not in css:errors.append('Smartphone press animation missing')
if 'history.pushState' not in js or "'#direct':'personal'" not in js:errors.append('Old deep-link compatibility missing')
if '&amp;amp;' in html:errors.append('Double encoded email link')
if html.count('id="direct-upload-form"')!=1 or html.count('id="direct-upload-primary"')!=1:
    errors.append('Direct file submission form/button missing or duplicated')
if 'window.FotoMagDirectUpload' not in upload_js or 'XMLHttpRequest' not in upload_js:
    errors.append('Direct upload handler / progress missing')
if '"#send-files"' not in js and "'#send-files'" not in js:
    errors.append('Direct file page route missing')
api_meta=re.search(r'<meta content="([^"]*)" name="fotomag-upload-api"\s*/>',html)
if not api_meta:
    errors.append('Explicit API endpoint configuration missing')
elif api_meta.group(1):
    configured=urlsplit(api_meta.group(1))
    if (configured.scheme!='https' or not configured.netloc or configured.username
            or configured.password or configured.path not in ('','/')
            or configured.query or configured.fragment):
        errors.append('API endpoint must use HTTPS')
    api_origin=configured.scheme+'://'+configured.netloc
    directive=re.search(r'(?:^|;\s*)connect-src\s+([^;]+)',csp)
    sources=directive.group(1).split() if directive else []
    if set(sources) not in ({api_origin},{api_origin,"'self'"}):
        errors.append('CSP must allow ONLY the approved HTTPS API origin, optionally self')
    privacy=ROOT/'privacy.html'
    if any(x in html for x in ('Перед запуском услуги','До запуска публикуются')) or not privacy.is_file():
        errors.append('Legal operator/privacy information required before live API activation')
    if 'href="privacy.html"' not in html or 'href="privacy.html#consent"' not in html:
        errors.append('Client consent must link to the published privacy page')
    if privacy.is_file():
        policy=privacy.read_text(encoding='utf-8')
        if any(mark in policy for mark in ('[заполнить','[указать','[ФИО','PLACEHOLDER','TODO_PRIVACY')):
            errors.append('Privacy page still contains placeholders')
else:
    if "connect-src 'none'" not in csp or not re.search(r'<button[^>]*\bdisabled\b[^>]*id="upload-submit"[^>]*>', html):
        errors.append('API is not configured; browser upload must remain blocked')

manifest=json.loads((ROOT/'site.webmanifest').read_text(encoding='utf-8'))
if manifest.get('start_url')!='./' or manifest.get('scope')!='./':errors.append('Manifest scope unexpected')
for f in [HTML,CSS,JS,UPLOAD_JS]:
    t=f.read_text(encoding='utf-8')
    if re.search(r'ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{80,}|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA )?PRIVATE KEY-----',t):errors.append('Possible secret in '+f.name)
# A failed in-shop upload host must never replace the public home with a browser error.
if 'function openUploadOnLocalFotoMag' in js:
    if "location.assign('https://fotomag-izhevsk.dynv6.net:8443/#send-files')" in js:
        errors.append('Dead-end navigation to the LAN-only upload host is forbidden')
    if "window.open(destination.href, '_blank', 'noopener,noreferrer')" not in js or "new URL('https://fotomag-izhevsk.dynv6.net:8443/#send-files')" not in js:
        errors.append('Public homepage must preserve its tab when opening AGFA upload')

if errors:
    print('BLOCKED FotoMag Smartphone release:\n'+'\n'.join(' - '+e for e in errors))
    sys.exit(1)
print('PASS FotoMag Smartphone: service tiles, routes, safe upload feature flag, approved bots, CSP and assets.')

subprocess.run(['node', str(ROOT/'scripts/test_map_contacts.cjs')], check=True)
