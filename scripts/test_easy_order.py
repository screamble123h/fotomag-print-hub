"""EASY ORDER acceptance. Neutral browser sessions; no real messages or orders."""
from pathlib import Path
import argparse,json,re,tempfile
from playwright.sync_api import sync_playwright,expect
from test_smart_order_431 import Audit,ROOT,PUBLIC,LAN,SMART,WIDTHS,neutral_png,PDF
from test_smart_order_432 import existing_browser

def state(p):return Audit.state(p)
def click(p,action):Audit.click(p,action)
def select(p,key,value):
    q=p.locator(f'[data-set="{key}"][data-value="{value}"]')
    q.click();expect(q).to_have_attribute('aria-pressed','true')
def layout(p):
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    expect(p.locator('#pro-footer')).to_be_visible()
def enter(p,origin):
    p.goto(origin,wait_until='domcontentloaded')
    p.locator('#quick-online-order').click()
    p.wait_for_function('() => Boolean(window.FMProState)')
    expect(p.locator('#pro-heading')).to_have_text('Быстрый заказ')
    expect(p.locator('#pro-footer [data-action="send"]')).to_have_text('Выбрать способ отправки')
    assert p.url==origin+'assets/smart-order/index.html#easy'
    assert state(p)['actualFiles']==0 and not state(p)['cart']
    expect(p.locator('[data-service]')).to_have_count(2)
    expect(p.locator('#pro-files')).to_have_count(0)
    layout(p)
def snapshot(p,out,name):
    p.screenshot(path=str(out/(name+'.jpg')),type='jpeg',quality=68,full_page=True)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--browser-executable',type=Path)
    args=parser.parse_args();out=args.output.resolve()
    assert not out.is_relative_to(ROOT);out.mkdir(parents=True,exist_ok=True)
    report={'status':'INCOMPLETE','checks':[]}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=existing_browser(pw,args.browser_executable),headless=True)
        a=Audit(browser,ROOT,out)
        try:
            for width in WIDTHS:
                with a.session(width) as (ctx,p):
                    enter(p,PUBLIC)
                    c=state(p)['cfg']
                    assert (c['format'],c['paper'],c['method'],c['copies'])==('10x15','Глянцевая','Струйная',1)
                    expect(p.locator('#pro-quote-slot')).to_contain_text('35 ₽/шт.')
                    expect(p.locator('[data-set="framing"]')).to_have_count(0)
                    if width==390:
                        report['height_photo']=p.evaluate('document.documentElement.scrollHeight')
                        snapshot(p,out,'01_easy_photo')
                    select(p,'paper','Матовая');select(p,'method','Сублимационная')
                    p.locator('[data-config="copies"]').fill('2')
                    p.locator('[data-config="copies"]').press('Tab')
                    click(p,'extra');select(p,'framing','По формату с обрезкой')
                    click(p,'extra')
                    click(p,'send');layout(p)
                    expect(p.locator('#pro-heading')).to_have_text('Выберите способ')
                    expect(p.locator('[data-route="direct"]')).to_be_visible()
                    expect(p.locator('[data-route="bot"]')).to_have_attribute('aria-pressed','true')
                    expect(p.locator('#pro-main')).to_contain_text('Матовая')
                    assert state(p)['actualFiles']==0
                    if width==390:snapshot(p,out,'02_delivery')
                    p.locator('[data-route="bot"]').click()
                    expect(p.locator('.channel-links a')).to_have_count(3)
                    assert p.locator('#pro-footer').evaluate("(e) => getComputedStyle(e).position") == 'static'
                    for link in p.locator('.channel-links a').all():
                        link.scroll_into_view_if_needed()
                        assert link.evaluate("""e => {const r=e.getBoundingClientRect();const x=r.x+r.width/2,y=r.y+r.height/2;return e.contains(document.elementFromPoint(x,y))}""")
                    assert p.locator('.panel .fine').evaluate("(e) => getComputedStyle(e).color") != 'rgb(204, 204, 204)'
                    text=p.locator('#pro-order-text').input_value()
                    for value in ('10×15','Матовая','Сублимационная','2 экз.','55 ₽/шт.','Файлы'):
                        assert value in text,value
                    assert '0 ₽' not in text
                    click(p,'back')
                    expect(p.locator('#pro-heading')).to_have_text('Быстрый заказ')
                    assert state(p)['cfg']['copies']==2 and state(p)['cfg']['framing']=='По формату с обрезкой'
                    p.reload(wait_until='domcontentloaded')
                    p.wait_for_function('() => Boolean(window.FMProState)')
                    expect(p.locator('#pro-heading')).to_have_text('Быстрый заказ')
                    assert state(p)['cfg']['copies']==2
                    p.locator('[data-service="documents"]').click()
                    expect(p.locator('[data-set="sides"]')).to_have_count(0)
                    if width==390:
                        report['height_doc']=p.evaluate('document.documentElement.scrollHeight')
                        snapshot(p,out,'03_easy_documents')
                    select(p,'docFormat','A3');select(p,'color','Цветная');click(p,'extra')
                    select(p,'sides','Двусторонняя');select(p,'scale','100%')
                    p.locator('[data-config="pages"]').fill('1,3-5')
                    p.locator('[data-config="lam"]').fill('1')
                    p.locator('[data-config="lam"]').press('Tab')
                    click(p,'send')
                    assert p.locator('[data-route="direct"]').count()==0
                    text=p.locator('#pro-order-text').input_value()
                    for value in ('A3','Цветная','Двусторонняя','100%','1,3-5','Ламинация 1'):
                        assert value in text,value
                    if width==390:snapshot(p,out,'04_manual_advanced_doc')
                report['checks'].append({'width':width,'status':'PASS'})
                print('PASS width',width,flush=True)
            # Real old receiver UI, but all requests intercepted; no order sent.
            with a.session(390) as (ctx,p):
                enter(p,PUBLIC)
                select(p,'paper','Матовая');p.locator('[data-config="copies"]').fill('3')
                click(p,'send')
                p.locator('[data-route="direct"]').click()
                with p.expect_popup() as opened:click(p,'transfer')
                t=opened.value
                expect(t.locator('#receive-accept')).to_be_enabled()
                expect(t.locator('#receive-fields')).to_contain_text('Выберите в форме')
                expect(t.locator('#receive-summary')).to_contain_text('Заказ ещё не отправлен')
                assert t.evaluate("sessionStorage.getItem('fotomag.order.v1')") is None
                snapshot(t,out,'05_confirm')
                t.locator('#receive-accept').click()
                expect(t.locator('#print-photos-copies')).to_have_value('3')
                expect(t.locator('#print-photos-paper')).to_have_value('matte')
                expect(t.locator('#upload-consent')).not_to_be_checked()
                before=t.evaluate("JSON.parse(sessionStorage.getItem('fotomag.smart.plan.43'))")
                assert before['n']==0 and before['printOptions']['copies']==3
                # Check that arbitrary settings are not allowed merely because
                # the file count was deferred. The real form validates files.
                proof=t.evaluate("""() => {
                    const S=FotoMagOrderSession, f=S.read();
                    return {ok1:S.checkSmart(f,1),ok3:S.checkSmart(f,3),
                    zero:S.checkSmart(f,0),tooMany:S.checkSmart(f,11),
                    tamper:S.checkSmart({...f,printOptions:{...f.printOptions,copies:4}},3)};
                }""")
                assert proof['ok1']==proof['ok3']=='' and proof['zero'] and proof['tooMany'] and proof['tamper']
                t.locator('#upload-files').set_input_files([
                    {'name':'FM_TEST_NE_PRINT_1.png','mimeType':'image/png','buffer':neutral_png(32,48)},
                    {'name':'FM_TEST_NE_PRINT_2.png','mimeType':'image/png','buffer':neutral_png(32,48,(5,6,7))}
                ])
                expect(t.locator('#upload-file-list').locator('.upload-file-state')).to_have_count(2)
                expect(t.locator('#print-photos-copies')).to_have_value('3')
                expect(t.locator('#upload-consent')).not_to_be_checked()
                snapshot(t,out,'06_files_selected_once')
                report['checks'].append({'id':'deferred-file-count-preserves-parameters-consent','status':'PASS'})
                print('PASS direct route settings, file count deferred, consent retained',flush=True)
            # Deliberate 502 in the isolated store route. The public page
            # remains usable, with no second order and the same parameters.
            with a.session(390) as (ctx,p):
                enter(p,PUBLIC)
                select(p,'paper','Матовая')
                p.locator('[data-config="copies"]').fill('3')
                click(p,'send')
                before=p.locator('#pro-order-text').input_value()
                p.locator('[data-route="direct"]').click()
                ctx.route(LAN+'assets/smart-order/receive.html*',lambda route: route.fulfill(status=502,body='FM_TEST_502'))
                with p.expect_popup() as opened:
                    click(p,'transfer')
                expect(p.locator('#pro-main')).to_contain_text('Не открылась AGFA?')
                opened.value.close()
                expect(p.locator('[data-action="transfer"]')).to_be_disabled()
                p.locator('[data-route="bot"]').click()
                expect(p.locator('#pro-order-text')).to_have_value(before)
                assert state(p)['cfg']['copies']==3
                assert state(p)['actualFiles']==0
                report['checks'].append({'id':'agfa-502-fallback-no-loss','status':'PASS'})
                print('PASS AGFA outage fallback preserves order',flush=True)
            # Local entry and existing advanced workflow: switch without losing choices.
            with a.session(390) as (_,p):
                enter(p,LAN)
                select(p,'format','15x21');select(p,'paper','Матовая')
                click(p,'easyPro')
                expect(p.locator('#pro-files')).to_be_visible()
                assert state(p)['cfg']['format']=='15x21'
                a.add_file(p,'FM_TEST_NE_PRINT_EASY.png',neutral_png(32,48),'image/png')
                click(p,'params')
                expect(p.locator('[data-config="individual"]')).to_be_visible()
                assert state(p)['cfg']['paper']=='Матовая'
                click(p,'saveRow')
                assert len(state(p)['cart'])==1
                report['checks'].append({'id':'advanced-mode-preserves-settings-and-cart','status':'PASS'})
                print('PASS advanced mode',flush=True)
            # Old draft must not be overwritten merely by opening new quick link.
            with a.session(390) as (_,p):
                p.goto(PUBLIC+'assets/smart-order/index.html')
                p.wait_for_function('() => Boolean(window.FMProState)')
                p.locator('[data-service="photos"]').click()
                a.add_file(p,'FM_TEST_NE_PRINT_OLD.png',neutral_png(32,48),'image/png')
                click(p,'params');click(p,'saveRow')
                before=p.evaluate("sessionStorage.getItem('fotomag.smart.pro.42')")
                p.goto(PUBLIC+'assets/smart-order/index.html#easy')
                p.reload(wait_until='domcontentloaded')
                p.wait_for_function('() => Boolean(window.FMProState)')
                assert len(state(p)['cart'])==1 and state(p)['step']==3
                assert p.evaluate("sessionStorage.getItem('fotomag.smart.pro.42')")==before
                report['checks'].append({'id':'old-cart-not-overwritten','status':'PASS'})
                print('PASS old cart protection',flush=True)
            assert not a.blocked,a.blocked
            assert not a.errors,a.errors
            assert all(x['method'] in ('GET','HEAD') for x in a.requests)
            report.update(status='PASS',requests=len(a.requests),errors=a.errors,blocked=len(a.blocked))
        except Exception as e:
            report.update(status='FAIL',error=str(e)[:1000],errors=a.errors)
            raise
        finally:
            (out/'EASY_ORDER.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            browser.close()
    print('PASS EASY ORDER',flush=True)
if __name__=='__main__':main()
