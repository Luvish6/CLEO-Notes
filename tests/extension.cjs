const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const os = require('node:os')
const path = require('node:path')
const {chromium} = require(process.env.LINK_NOTES_PLAYWRIGHT || 'playwright')
const base = process.env.LINK_NOTES_TEST_URL
const extensionPath = path.resolve(__dirname,'../extension')

async function main() {
  assert.equal(base,'http://127.0.0.1:8000')
  const profile = await fs.mkdtemp(path.join(os.tmpdir(),'cleo-extension-test-'))
  let context
  const boot = () => chromium.launchPersistentContext(profile,{
    executablePath:process.env.LINK_NOTES_BROWSER || undefined,
    args:['--enable-unsafe-extension-debugging',`--disable-extensions-except=${extensionPath}`,`--load-extension=${extensionPath}`],
    ignoreDefaultArgs:['--disable-extensions'],
    headless:true,
  })
  try {
    context = await boot()
    const page = context.pages()[0] || await context.newPage()
    const session = await context.newCDPSession(page)
    const cdp = context.browser() ? await context.browser().newBrowserCDPSession() : session
    const installed = await cdp.send('Extensions.loadUnpacked',{path:extensionPath})
    assert.match(installed.id,/^[a-p]{32}$/)
    const login = {email:'extension@example.test',password:'extension-test-password',name:'Extension tester'}
    assert.equal((await context.request.post(base+'/api/register',{data:login})).status(),201)
    assert.equal((await context.request.post(base+'/api/books',{data:{title:'Japan Trip'}})).status(),201)
    await page.goto(base+'/capture/')
    await page.waitForFunction(() => navigator.serviceWorker.controller)
    const source = await context.newPage()
    await source.goto(base+'/static/index.html')
    await source.evaluate(() => {
      const text = document.createElement('p')
      text.id = 'selection-fixture'
      text.textContent = 'A snippet queued by the Edge extension.'
      const password = document.createElement('input')
      password.id = 'private-fixture'
      password.type = 'password'
      password.value = 'browser-test-only'
      document.body.append(text,password)
    })
    const popup = await context.newPage()
    await popup.goto(`chrome-extension://${installed.id}/popup.html`)
    await popup.getByText('Ready to save to your capture queue.').waitFor({timeout:15000})
    await popup.getByLabel('Book',{exact:true}).selectOption({label:'Japan Trip'})
    await popup.evaluate(async url => {
      const tabs = await chrome.tabs.query({url})
      target = tabs.find(tab => tab.url === url)
      if (!target) throw new Error('Source test tab unavailable.')
    },base+'/static/index.html')
    await popup.getByRole('button',{name:'Use current page'}).click()
    assert.equal(await popup.getByLabel('Source URL',{exact:true}).inputValue(),base+'/static/index.html')
    await source.evaluate(() => document.getElementById('private-fixture').focus())
    await popup.getByRole('button',{name:'Use selected text'}).click()
    await popup.getByText(/outside editable fields/).waitFor()
    assert.equal(await popup.getByLabel('Notes',{exact:true}).inputValue(),'')
    await source.evaluate(() => {
      document.activeElement.blur()
      const range = document.createRange()
      range.selectNodeContents(document.getElementById('selection-fixture'))
      window.getSelection().removeAllRanges()
      window.getSelection().addRange(range)
    })
    await popup.getByRole('button',{name:'Use selected text'}).click()
    await popup.getByText('Selected text added. Review it before saving.').waitFor()
    assert.equal(await popup.getByLabel('Source URL',{exact:true}).inputValue(),base+'/static/index.html')
    assert.equal(await popup.getByLabel('Notes',{exact:true}).inputValue(),'A snippet queued by the Edge extension.')
    await context.setOffline(true)
    await popup.getByLabel('Type',{exact:true}).selectOption('note')
    await popup.getByLabel('Title',{exact:true}).fill('Extension restart note')
    await popup.getByLabel('Source URL',{exact:true}).fill('https://example.test/explicit-selection')
    await popup.getByLabel('Notes',{exact:true}).fill('A snippet queued by the Edge extension.')
    await popup.getByRole('button',{name:'Save capture'}).click()
    await popup.getByText('Saved to the local capture queue.').waitFor()
    await page.getByRole('listitem').filter({hasText:'Extension restart note'}).getByText('Pending',{exact:true}).waitFor()
    if(process.env.LINK_NOTES_SCREENSHOTS)await popup.screenshot({path:'data/extension-popup.png',clip:{x:0,y:0,width:350,height:620}})
    await context.request.post(base+'/api/logout')
    await popup.getByText(/Reconnect to the original account/).waitFor()
    assert.equal(await popup.getByLabel('Book',{exact:true}).isVisible(),false)
    assert.equal((await context.request.post(base+'/api/login',{data:login})).status(),200)
    await context.close()
    context = await boot()
    await context.setOffline(true)
    const restored = context.pages()[0] || await context.newPage()
    await restored.goto(base+'/capture/')
    const row = restored.getByRole('listitem').filter({hasText:'Extension restart note'})
    await row.getByText('Pending',{exact:true}).waitFor()
    await context.setOffline(false)
    await row.getByText('Synced',{exact:true}).waitFor()
    const library = await (await context.request.get(base+'/api/library')).json()
    const matches = library.items.filter(item => item.title === 'Extension restart note')
    assert.equal(matches.length,1)
    assert.equal(matches[0].book,library.books.find(book=>book.title==='Japan Trip').id)
    assert.equal(matches[0].source_url,'https://example.test/explicit-selection')
    console.log('Edge MV3 popup, editable-field exclusion, selection, book choice, offline queue, profile restart and sync passed.')
  } finally {
    if (context) await context.close()
    const resolved = path.resolve(profile)
    if (path.dirname(resolved) === path.resolve(os.tmpdir()) && path.basename(resolved).startsWith('cleo-extension-test-')) {
      await fs.rm(resolved,{recursive:true,force:true,maxRetries:4})
    }
  }
}
main().catch(error=>{console.error(error);process.exitCode=1})
