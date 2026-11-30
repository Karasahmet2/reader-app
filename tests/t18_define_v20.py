"""Update 20: Define tabs (Wiktionary left, Merriam-Webster right), Back to the word you came from
(with its ticks kept), and Find uses on a saved word: one chip per form."""
import asyncio, sys, os, json
from urllib.parse import unquote
from playwright.async_api import async_playwright
S = sys.argv[1]; B = 'http://localhost:8765/'; SH = f'{S}/shots'; D = f'{S}/fixtures/1984'

SETUP = """import('./js/db.js').then(async d => {
  const tag = (await d.getAllTags()).find(t => t.builtin === 'vocab' && t.seriesId === 1);
  const paras = await d.getText(1);
  const w = await d.putWord({ word: 'glass', forms: ['glasses'], meanings: [{ pos: 'noun', text: 'a hard clear material', src: 'pack' }], keys: ['glass'], mine: '' });
  const so = paras[0].indexOf('glass');
  await d.putNote({ seriesId: 1, chapterId: 1, sp: 0, so, ep: 0, eo: so + 5, quote: 'glass', text: '', tagIds: [tag.id], wordId: w.id, createdAt: 1, updatedAt: 1 });
})"""

def wiki(route):
    word = unquote(route.request.url.rstrip('/').split('/')[-1].split('?')[0])
    body = {'word': word, 'entries': [{'language': {'code': 'en'}, 'partOfSpeech': 'noun',
        'senses': [{'definition': f'first meaning of {word}'}, {'definition': f'second meaning of {word}'}],
        'forms': [{'word': word + 'y', 'tags': ['x']}, {'word': word + 'ier', 'tags': ['y']}]}]}
    return route.fulfill(status=200, content_type='application/json', body=json.dumps(body))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get('CHROME') or None, args=['--no-sandbox'])
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, reduced_motion='reduce')
        page = await ctx.new_page(); errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.on('console', lambda m: m.type == 'error' and 'Failed to load' not in m.text and errs.append(m.text))
        ev = page.evaluate
        await ctx.route('https://freedictionaryapi.com/**', wiki)
        await ctx.route('https://www.dictionaryapi.com/**', lambda r: r.fulfill(status=404, body='{}'))
        await ctx.route('https://api.dictionaryapi.dev/**', lambda r: r.fulfill(status=404, body='{}'))

        await page.goto(B + '#/import'); await page.wait_for_selector('.drop-card')
        await page.set_input_files('#file-input', [f'{D}/1984 ch1.txt'])
        await page.wait_for_selector('.review .group'); await page.click('[data-review="import"]'); await page.wait_for_timeout(1500)
        await page.goto(B + '#/'); await page.reload(); await page.wait_for_timeout(800)
        await ev(SETUP)
        await ev("localStorage.setItem('reader-define-tab', 'wiki')")
        await page.goto(B + '#/read/1'); await page.wait_for_selector('#text p[data-p]'); await page.wait_for_timeout(500)
        await ev("""() => { const p=document.querySelector('#text p[data-p="0"]'); const w=document.createTreeWalker(p,NodeFilter.SHOW_TEXT); let n; while((n=w.nextNode())){ const i=n.data.indexOf('glass'); if(i>=0){ const r=document.createRange(); r.setStart(n,i); r.setEnd(n,i+5); const s=getSelection(); s.removeAllRanges(); s.addRange(r); return true; } } }""")
        await page.wait_for_timeout(300); await page.click('[data-sel="define"]')
        await page.wait_for_selector('.def-form', timeout=20000)

        # 1 Wiktionary is the left tab, Merriam-Webster the right
        tabs = await ev("[...document.querySelectorAll('.def-tabs [data-tab]')].map(b => b.dataset.tab)")
        print('1 tabs left to right:', tabs); assert tabs[:2] == ['wiki', 'mw'], tabs

        # 2 tick a meaning, go on to a form, then back: the word and its tick come back
        await page.click('.def-sense[data-pick]'); await page.wait_for_timeout(150)
        assert await page.locator('.def-sense.is-picked').count() == 1
        assert await page.locator('.def-back').count() == 0
        await page.click('.def-form-look[data-def-word="glassy"]')
        await page.wait_for_selector('.def-head h2:text-is("glassy")', timeout=8000)
        back = (await page.inner_text('.def-back')).strip(); print('2 on glassy, button:', back)
        assert back == 'Back to glass'
        assert await page.locator('.def-sense.is-picked').count() == 0
        await page.screenshot(path=f'{SH}/v20-define-back.png')
        await page.click('.def-form-look[data-def-word="glassyy"]')   # one step further
        await page.wait_for_selector('.def-head h2:text-is("glassyy")', timeout=8000)
        assert (await page.inner_text('.def-back')).strip() == 'Back to glassy'
        await page.click('.def-back'); await page.wait_for_selector('.def-head h2:text-is("glassy")')
        await page.click('.def-back'); await page.wait_for_selector('.def-head h2:text-is("glass")')
        picked = await page.locator('.def-sense.is-picked').count()
        print('  back on glass, ticked meanings kept:', picked, '| back button left:', await page.locator('.def-back').count())
        assert picked == 1 and await page.locator('.def-back').count() == 0

        # 3 Find uses on a saved word: All forms, or one form
        await page.click('[data-def="find"]'); await page.wait_for_selector('.find-forms', timeout=8000)
        chips = await ev("[...document.querySelectorAll('.find-forms [data-form-pick]')].map(b => b.textContent.trim())")
        print('3 form chips:', chips); assert chips == ['All forms', 'glass', 'glasses'], chips
        await page.wait_for_selector('.find-hit')
        await page.click('[data-form-pick="glasses"]'); await page.wait_for_timeout(600)
        on = await page.inner_text('.find-forms .is-on'); val = await page.input_value('#find-term')
        none = await page.inner_text('.find-results'); print('  picked:', on, '| box:', val, '|', none.strip()[:60])
        assert on == 'glasses' and val == 'glasses' and 'No uses' in none
        await page.click('[data-form-pick="glass"]'); await page.wait_for_selector('.find-hit')
        await page.click('[data-form-pick=""]'); await page.wait_for_selector('.find-hit')
        assert await page.inner_text('.find-forms .is-on') == 'All forms'
        await page.screenshot(path=f'{SH}/v20-find-forms.png')
        print('errors:', errs); assert not errs
        await b.close()

asyncio.run(main())
