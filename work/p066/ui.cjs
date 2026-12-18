const {chromium}=require('/Users/yun/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')
const assert=require('node:assert/strict')
;(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
const base='http://127.0.0.1:8765/'
const page=await browser.newPage()
const jobs=await (await page.request.get(base+'api/v2/searches')).json()
const job=jobs.find(j=>j.stage==='多跳信源追踪')
let errors=[],item
page.on('pageerror',e=>errors.push(e.message))
await page.route('**/snapshots/*/facts*',route=>route.fulfill({json:item}))
for(item of require('./ui.json')){
 await page.goto('about:blank')
 await page.goto(base+'#search-'+job.id)
 await page.locator('.origins[open]').waitFor({timeout:4000})
 await page.getByText(/参与方补搜 ·/).first().click({timeout:3000})
 const a=item.origins.acquisition
 assert.equal(await page.getByText(/同站页面于/).count(),a.actor_attempts.filter(x=>x.reference).length)
 for (const x of a.actor_attempts) if(x.detail?.byline)assert.ok((await page.locator(".origins").innerText()).includes(x.detail.byline))
 assert.equal(await page.getByText(/切换原因/).count(),a.actors.filter(x=>x.fallback).length)
 assert.equal(await page.locator('.origins .retrieved').count(),a.retrieved.length+(a.reclassified?.length||0))
 assert.equal(await page.locator('.retrieved a[href=""]').count(),0)
 console.log(item.queries[0],a.actor_attempts.length)
}
assert.deepEqual(errors,[])
}finally{await browser.close()}
})()
