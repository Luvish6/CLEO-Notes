const assert = require('node:assert/strict')
const { chromium } = require(process.env.LINK_NOTES_PLAYWRIGHT || 'playwright')
const base = process.env.LINK_NOTES_TEST_URL || 'http://127.0.0.1:8766'

async function workflow(browser, path, suffix) {
  const page = await browser.newPage({viewport:{width:1440,height:1000}})
  try {
    page.setDefaultTimeout(8000)
    const errors = []
    page.on('pageerror', error => { errors.push(error.message); console.error(error.message) })
    await page.goto(base+path)
    await page.getByRole('button',{name:'Explore demo library'}).click()
    await page.getByRole('heading',{name:'Welcome, Alex.'}).waitFor()
    if(suffix==='preview'&&page.url().endsWith('/preview/'))await page.locator('[data-ui=react-shelf]').waitFor()
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false)
    if (process.env.LINK_NOTES_SCREENSHOTS) await page.screenshot({path:'data/dashboard-'+suffix+'.png',fullPage:true})
    await page.getByRole('button',{name:'+ New book',exact:true}).last().click()
    await page.getByLabel('Title').fill('Field Notes')
    await page.getByLabel('Book icon').selectOption('study')
    await page.getByRole('button',{name:'Create book'}).click()
    await page.getByRole('heading',{name:'Field Notes',exact:true}).waitFor()
    await page.getByRole('button',{name:'+ Add item'}).click()
    await page.getByRole('button',{name:'Note',exact:true}).click()
    await page.getByRole('dialog').getByLabel('Title').fill('Trail planning')
    await page.getByRole('dialog').getByLabel('Note',{exact:true}).fill('Bring water for the trail. Check the weather. Prepare your bag by 2027-01-05.')
    await page.getByRole('button',{name:'Save item'}).click()
    await page.getByRole('button',{name:'Trail planning'}).waitFor()
    await page.getByRole('searchbox').fill('unmatched phrase')
    await page.getByText('No saved items match these filters.').waitFor()
    await page.getByRole('searchbox').fill('weather')
    await page.getByRole('button',{name:'Trail planning'}).waitFor()
    await page.getByRole('searchbox').fill('hiking')
    await page.getByText('No saved items match these filters.').waitFor()
    await page.getByRole('button',{name:'Search by meaning'}).click()
    await page.getByRole('button',{name:'Trail planning'}).waitFor()
    const exported = page.waitForEvent('download')
    await page.getByRole('button',{name:'Export Markdown'}).click()
    assert.equal((await exported).suggestedFilename(),'link-notes-book.md')
    await page.getByRole('button',{name:'Ask this book'}).click()
    await page.getByLabel('Question').fill('What should I bring for the trail?')
    await page.getByRole('button',{name:'Find sources'}).click()
    await page.getByRole('button',{name:'Trail planning'}).waitFor()
    await page.getByRole('button',{name:'Trail planning'}).click()
    await page.getByRole('dialog').getByRole('heading',{name:'Trail planning'}).waitFor()
    await page.getByRole('button',{name:'Item insights'}).click()
    await page.getByText(/Extractive analysis/).waitFor()
    await page.getByRole('button',{name:/Prepare your bag/}).click()
    assert.equal(await page.getByLabel('Due date').inputValue(),'2027-01-05')
    await page.getByRole('button',{name:'Create task'}).click()
    await page.getByRole('dialog').waitFor({state:'hidden'})
    if(suffix==='preview'){
      await page.goto(base+'/')
      await page.getByRole('heading',{name:'Welcome, Alex.'}).waitFor()
      await page.getByRole('button',{name:'Field Notes',exact:true}).first().waitFor()
      await page.goto(base+path)
      await page.getByRole('heading',{name:'Welcome, Alex.'}).waitFor()
    }
    await page.setViewportSize({width:390,height:844})
    await page.getByRole('button',{name:'Toggle navigation'}).click()
    await page.getByRole('button',{name:'Home',exact:false}).click()
    await page.getByRole('heading',{name:'Welcome, Alex.'}).waitFor()
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false)
    if (process.env.LINK_NOTES_SCREENSHOTS) await page.screenshot({path:'data/mobile-'+suffix+'.png',fullPage:true})
    assert.deepEqual(errors,[])
    console.log(suffix+': desktop and mobile browser workflows passed.')
  } finally {
    await page.close()
  }
}

async function main(){
  const browser = await chromium.launch({executablePath:process.env.LINK_NOTES_BROWSER || undefined})
  try{
    await workflow(browser,'/','local')
    if(process.env.LINK_NOTES_TEST_PREVIEW==='1')await workflow(browser,'/preview/','preview')
  }finally{
    await browser.close()
  }
}
main().catch(error=>{console.error(error);process.exitCode=1})
