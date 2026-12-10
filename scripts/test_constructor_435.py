"""Owner-approved Online Order constructor. All HTTP is intercepted; no orders."""
from pathlib import Path
import argparse,json,shutil,tempfile
from playwright.sync_api import sync_playwright,expect
from test_smart_order_431 import Audit,ROOT,PUBLIC,LAN,SMART,WIDTHS,neutral_png,PDF
from test_smart_order_432 import existing_browser

def state(p):return Audit.state(p)
def click(p,action):Audit.click(p,action)
def select(p,key,value):
    q=p.locator(f'[data-set="{key}"][data-value="{value}"]')
    q.click()
    expect(q).to_have_attribute('aria-pressed','true')
def layout(p):
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    expect(p.locator('#pro-footer')).to_be_visible()
def entry(p,origin):
    p.goto(origin,wait_until='domcontentloaded')
    expect(p.locator('#bot-primary-cta strong')).to_have_text('Автоматическая отправка')
    expect(p.locator('#quick-personal strong')).to_have_text('Ручная отправка')
    p.locator('#quick-online-order').click()
    p.wait_for_function('() => Boolean(window.FMProState)')
    assert p.url==origin+'assets/smart-order/index.html#easy'
    expect(p.locator('#pro-heading')).to_have_text('Быстрый заказ')
    click(p,'easyAll')
    cards=p.locator('[data-service]')
    expect(cards).to_have_count(8)
    assert cards.evaluate_all('els=>els.slice(0,2).map(e=>e.dataset.service)')==['photos','documents']
    a,b=[cards.nth(i).bounding_box() for i in (0,1)]
    assert a and b and abs(a['y']-b['y'])<2 and a['x']<b['x']
    layout(p)
def add(p,name='FM_TEST_NE_PRINT_435.png',buffer=None,mime='image/png'):
    Audit.add_file(p,name,buffer if buffer is not None else neutral_png(32,48),mime)
def snap(p,out,name):
    p.evaluate('() => document.fonts.ready')
    p.screenshot(path=str(out/(name+'.jpg')),type='jpeg',quality=72,full_page=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path)
    parser.add_argument('--browser-executable',type=Path)
    args=parser.parse_args()
    out=(args.output or Path(tempfile.mkdtemp(prefix='fm435-'))).resolve()
    assert not out.is_relative_to(ROOT)
    out.mkdir(parents=True,exist_ok=True)
    report={'status':'INCOMPLETE','checks':[]}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=existing_browser(pw,args.browser_executable),headless=True)
        a=Audit(browser,ROOT,out)
        try:
            for width in WIDTHS:
                with a.session(width) as (_,p):
                    entry(p,PUBLIC)
                    if width==390:snap(p,out,'01_online_order')
                    p.locator('[data-service="photos"]').click()
                    assert state(p)['cfg']['format']=='10x15'
                    assert state(p)['cfg']['paper']=='Глянцевая'
                    assert state(p)['cfg']['method']=='Струйная'
                    assert state(p)['cfg']['copies']==1
                    add(p)
                    click(p,'params');layout(p)
                    expect(p.locator('[data-set="format"]')).to_have_count(3)
                    expect(p.locator('[data-set="paper"]')).to_have_count(2)
                    expect(p.locator('[data-set="method"]')).to_have_count(2)
                    expect(p.locator('details.fm-ph summary')).to_be_visible()
                    q=p.locator('.qty').filter(has=p.locator('[data-config="copies"]'))
                    q.locator('[data-value="1"]').click()
                    expect(p.locator('[data-config="copies"]')).to_have_value('2')
                    assert state(p)['cfg']['copies']==2
                    expect(p.locator('#pro-quote-slot')).to_contain_text('70')
                    q.locator('[data-value="-1"]').click()
                    assert state(p)['cfg']['copies']==1
                    select(p,'method','Сублимационная')
                    expect(p.locator('#pro-quote-slot')).to_contain_text('55')
                    select(p,'format','15x21')
                    expect(p.locator('#pro-quote-slot')).to_contain_text('Цену уточним')
                    expect(p.locator('.notice').filter(has_text='Размер и цену сублимации')).to_be_visible()
                    select(p,'format','10x15')
                    select(p,'method','Струйная')
                    if width==390:snap(p,out,'02_photo_parameters')
                    click(p,'saveRow')
                    assert state(p)['total']['known']==35
                    click(p,'new')
                    p.locator('[data-service="documents"]').click()
                    add(p,'FM_TEST_NE_PRINT_435.pdf',PDF,'application/pdf')
                    click(p,'params');layout(p)
                    select(p,'docFormat','A3');select(p,'color','Цветная');select(p,'sides','Двусторонняя');select(p,'scale','100%')
                    p.locator('[data-config="pages"]').fill('1,3-5')
                    p.locator('[data-config="copies"]').fill('2')
                    p.locator('[data-config="copies"]').press('Tab')
                    expect(p.locator('#pro-quote-slot')).to_contain_text('8 печ. сторон')
                    expect(p.locator('#pro-quote-slot')).to_contain_text('4 лист.')
                    expect(p.locator('#pro-quote-slot')).to_contain_text('Цену уточним')
                    if width==390:snap(p,out,'03_document_parameters')
                    click(p,'saveRow')
                    c=state(p)
                    assert len(c['cart'])==2 and c['total']['known']==35 and c['total']['unknown']
                    if width==390:
                        click(p,'review')
                        expect(p.locator('#pro-order-text')).to_have_value(__import__('re').compile('А3|A3'))
                        text=p.locator('#pro-order-text').input_value()
                        for t in ('A3','Цветная','Двусторонняя','8 печ. сторон','4 лист.'):
                            assert t in text,t
                        snap(p,out,'04_review')
                        click(p,'send')
                        assert p.locator('[data-route="direct"]').count()==0
                        expect(p.locator('.channel-links a')).to_have_count(5)
                        p.locator('[data-route="bot"]').click()
                        expect(p.locator('.channel-links a')).to_have_count(3)
                        assert p.locator('#pro-order-text').input_value()==text
                report['checks'].append({'width':width,'status':'PASS'})
                print('PASS width',width,flush=True)
            with a.session(390) as (_,p):
                entry(p,LAN)
                p.locator('[data-service="photos"]').click()
                add(p,'FM_TEST_NE_PRINT_435_1.png',neutral_png(32,48,(1,2,3)))
                add(p,'FM_TEST_NE_PRINT_435_2.png',neutral_png(32,48,(3,2,1)))
                click(p,'params')
                p.locator('[data-config="individual"]').check()
                p.locator('[data-file-copies="0"]').fill('1')
                q=p.locator('.qty').filter(has=p.locator('[data-file-copies="0"]'))
                q.locator('[data-value="1"]').click()
                expect(p.locator('[data-file-copies="0"]')).to_have_value('2')
                p.locator('[data-file-copies="1"]').fill('4')
                click(p,'saveRow')
                assert state(p)['cart'][0]['fileCopies']==[2,4]
                assert state(p)['total']['known']==210
                report['checks'].append({'id':'lan-entry-individual-copies','status':'PASS'})
                print('PASS LAN and individual quantities',flush=True)
            assert not a.blocked,a.blocked
            assert not a.errors,a.errors
            assert all(x['method'] in ('GET','HEAD') for x in a.requests)
            report.update(status='PASS',requests=len(a.requests),blocked=len(a.blocked),errors=a.errors)
        except Exception as e:
            report.update(status='FAIL',error=str(e)[:800],errors=a.errors)
            raise
        finally:
            (out/'CONSTRUCTOR435.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            browser.close()
    print('PASS constructor 435',flush=True)
if __name__=='__main__':main()
