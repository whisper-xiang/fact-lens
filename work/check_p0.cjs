const {chromium}=require('/Users/yun/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')
const assert=require('node:assert')
;(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:true})
 try{
 const page=await b.newPage({viewport:{width:1450,height:920}});page.setDefaultTimeout(5000)
 const errors=[];page.on('pageerror',e=>errors.push(e.message))
 await page.goto('http://127.0.0.1:8765/?v=8#run-'+process.argv[2])
 const click=async t=>page.locator('.tabs button').filter({hasText:t}).first().click()
 await page.locator('article p .ref').first().click()
 assert(await page.locator('.excerpt').count()===1)
 await page.locator('.excerpt .context summary').first().click()
 assert(await page.locator('.excerpt .context mark').first().isVisible())
 console.log("warnings",await page.locator(".care").allTextContents())
 await click('阅读范围')
 await page.locator('button[data-filter="direct"]').click()
 console.log("coverage",await page.locator(".record").count())
 const direct=await page.locator('details.record:visible').count()
 assert(direct>0);console.log('direct',direct)
 await page.locator('details.record:visible summary').first().click()
 assert(await page.locator('details.record[open] a.origin').count()>0)
 await page.locator('button[data-filter="cited"]').click()
 console.log('cited',await page.locator('details.record:visible').count())
 await click('研究问题')
 console.log('questions',await page.locator('.study').count())
 await page.locator('.study button').first().click()
 await click('证据对照');await click('审稿记录')
 console.log('audits',await page.locator('details').count())
 await click('研究报告')
 await page.setViewportSize({width:390,height:844})
 await page.locator('article p .ref').first().click()
 assert(await page.locator('#citation').isVisible())
 await page.locator('#citation button').first().click()
 console.log('width',await page.evaluate(()=>document.documentElement.scrollWidth),errors)
 assert(!errors.length)
 await page.evaluate(()=>{
  const t=cur.docs[0].text.slice(0,12)
  cur.facts=[{claim:'测试',value:'',unit:'',sources:[{doc:0,quote:t,offset:0}]}]
  cur.traces=[{level:1,parent:0,children:[1],label:t,offset:0,errors:[]}]
  cur.rows[0].part='intro';cur.rows.at(-1).part='ending'
  cur.review[0].calculations=[{ok:false,detail:'复算测试'}]
  draw()
 })
 assert(await page.locator('article').getByText('核心发现',{exact:true}).count()===1)
 for(const t of ['原子事实','原作追踪','审稿记录']){
  await click(t)
  await page.locator('#out > details').last().locator('summary').first().click()
  if(t!=='审稿记录')assert(await page.locator('#out mark').count()>0)
 }
 assert(!errors.length,errors.join())
 console.log('P0 UI passed')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exit(1)})
