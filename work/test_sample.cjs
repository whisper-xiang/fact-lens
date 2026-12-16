const {chromium}=require('/Users/yun/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')
const assert=require('node:assert')
;(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true})
try{
const page=await browser.newPage()
const errors=[];page.on('pageerror',e=>errors.push(e.message))
await page.goto(require('url').pathToFileURL(require('path').resolve('FactLens/docs/样稿/工农剪刀差.html')).href)
for(const width of [1440,390]){
await page.setViewportSize({width,height:900})
await page.reload()
assert(await page.locator('.src').count()===9)
assert(await page.locator('h2').count()===12)
assert(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth))
await page.locator('.cite').first().click()
assert(await page.locator('#r1.current').count()===1)
if(width===390)await page.locator('#back').click()
await page.locator('#price').fill('11')
assert((await page.locator('#diff').innerText()).includes('一样多'))
console.log(width,errors)
}
}finally{await browser.close()}
})()
