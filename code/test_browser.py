from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1400,'height':900})
    errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    page.goto('http://127.0.0.1:8765')
    page.wait_for_selector('h1',timeout=20000)
    assert page.locator('table tr').count()==31
    page.locator('td button').first.click()
    page.wait_for_selector('text=Delivery evidence')
    page.locator('nav button').nth(2).click()
    page.get_by_text('Why this budget?').click()
    assert page.locator('.answer').inner_text()
    page.locator('nav button').nth(3).click()
    page.locator('input').press('Home')
    page.wait_for_function("document.querySelectorAll('.card b')[1].innerText === '$0'")
    assert page.locator('.card b').nth(1).inner_text()=='$0'
    for i in (4,5,0,1,2,3):
        page.set_viewport_size({'width':390,'height':844})
        page.locator('nav button').nth(i).click()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),i
    assert not errors,errors
    browser.close()
    print('All six views, mobile width, campaign drilldown, chat and zero budget passed')
