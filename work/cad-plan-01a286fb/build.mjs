import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';
import fs from 'node:fs/promises';
const w=Workbook.create(), [s,h,i]=['年度建议','组别汇总','计划填报'].map(n=>w.worksheets.add(n));
const R=(s,a)=>s.getRange(a), v=(s,a,b)=>R(s,a).values=[[b]], c=n=>String.fromCharCode(65+n), navy='#16355D', blue='#215691', ink='#21384D';
function layout(s,widths,title,tip,headers,end,height){
 const col=c(widths.length-1), area=R(s,'A1:'+col+end);
 s.showGridLines=false;s.tabColor=s===i?'#DE9D2D':navy;
 area.format.font={name:'Arial',size:10,color:ink};area.format.verticalAlignment='center';
 widths.forEach((x,j)=>R(s,c(j)+'1').format.columnWidthPx=x);
 R(s,'A1').format.rowHeightPx=10;
 v(s,'A2',title); v(s,'A3',tip); R(s,'A2').format.font={name:'Arial',size:15,bold:true,color:navy};
 R(s,'A2').format.rowHeightPx=36; R(s,'A3').format.rowHeightPx=32;
 R(s,'A3').format.font={name:'Arial',size:10,color:blue,italic:true};
 R(s,'A2:'+col+'2').format.borders={bottom:{style:'thin',color:blue}};
 R(s,'A4:'+col+'4').values=[headers];
 const header=R(s,'A4:'+col+'4');header.format.fill=navy;header.format.font={name:'Arial',size:10,color:'#FFFFFF',bold:true};
 header.format.horizontalAlignment='center';header.format.rowHeightPx=38;header.format.wrapText=true;
 header.format.borders={insideVertical:{style:'thin',color:'#FFFFFF'}};
 const b=R(s,'A5:'+col+end); b.format.wrapText=true;b.format.rowHeightPx=height;
 for(let j=5;j<=end;j++) if(j%2===0) R(s,'A'+j+':'+col+j).format.fill='#EEF4FA';
 if(s!==h){s.freezePanes.freezeRows(4);s.freezePanes.freezeColumns(2)}
}
layout(s,[66,76,148,222,156,265,216,268],'浩辰 CAD 云平台  2027 年研发建议','P0 优先排期，P1 按依赖推进，P2 限量验证。目标值为建议，Q1 结合基线调整。此页不计入填报。',['编号','优先级','方向','现状与问题','建议参与方','2027 年交付范围','季度安排','建议验收标准'],12,108);
R(s,'A5:H12').values=[["A01","P0","看图王与 AI 会员","图片转 CAD 已商业化，需验证\n用户拿到结果后能否继续用图。","云平台前端\nAI\n交易","原图和 DWG 叠加校对，支持\n继续编辑或导出。任务失败后\n可重试并查看额度返还情况。","Q1 对齐任务、订单与权益\nQ2 上线校对\nQ3 验证复用\nQ4 核算成本。","提交后 24 小时内有效用图率\n提高 5 个百分点。跟踪付费复用\n和每次有效用图的成本。"],["A02","P0","CAD Cloud 首次用图","新用户需先选目录上传文件，\n再回到列表中开图。","云平台前端\n云原生\n云服务","选图后直接进入可操作画布。\n分别记录上传、解析和渲染耗时，\n保存失败后可恢复。","Q1 定基线\nQ2 小流量验证\nQ3 覆盖大图及海外\nQ4 按格式回归。","新用户选图后 30 分钟内首次保存\n成功率提高 5 个百分点。同档图纸\n开图耗时 P95 降低 20%。"],["A03","P0","CAD 365 企业协作","已有校审流程。多人协同需处理\n锁冲突、断线恢复和版本归属。","365 前端\n协同引擎\n服务端","先做同图分层协作和断线重入。\n将校审意见绑定到图纸版本，\n整改后可复核和追溯。","Q1 定锁和版本规则\nQ2 Web 试点\nQ3 接桌面与私有云\nQ4 评估推广。","2 家试点企业各完成 3 轮校审。\n提交至复核通过的中位时长降低\n20%。不得静默覆盖修改。"],["A04","P1","三维与企业 WebSDK","自研引擎要接入企业 WebSDK，\n已有客户仍依赖原有引擎。","三维引擎\nSDK\n测试","统一结构树、选中、属性、BOM\n与测量接口。用同一批样图比对\n双引擎，保留切换开关。","Q1 定样图\nQ2 双引擎比对\nQ3 客户试点\nQ4 按格式扩面。","按格式选取 100 份授权样图。\n关键尺寸与 BOM 校验全部通过后\n再切换。接入人日降低 30%。"],["A05","P1","会员、授权与海外","支付、会员和海外版同步迭代，\n需核对购买后各端权益。","交易服务\n前端\n国际化","统一商品与权益展示。校验币种、\n回调、跨端到账和退款。\n多语言资源发布可回滚。","Q1 梳理商品\nQ2 验证一条海外渠道\nQ3 按区域扩展\nQ4 复盘续费。","支付成功 5 分钟后仍未到账的\n订单占比降低 50%。按渠道跟踪\n退款和续费。"],["A06","P1","联运与企业接入","联运涉及多种结算模式，合作方\n需要联调和排错工具。","开放平台\n交易\n前端","打通授权、下单、发放和对账。\n提供接入样例、调用记录及失败\n原因查询。","Q1 确认合作方\nQ2 联调首单\nQ3 核验账单\nQ4 复用到第二家。","发放测试账号至首笔有效订单的\n中位工作日减少 30%。试点账差\n均可追溯。"],["A07","P1","观数云与自动化","各端已有埋点和测试标识，定位\n故障需要关联操作和服务结果。","数据\n自动化测试\n各业务组","先接入 A01 至 A03。按匿名请求\n标识追查失败环节，保留固定样图、\n预期结果和发布回归脚本。","Q1 与主项目同步接入\nQ2 建回归集\nQ3 扩至三维与交易\nQ4 清理无效告警。","核心失败样本中能定位到具体环节\n的比例达到 95%。每月抽查误报\n和漏报。"],["A08","P2","AI 辅助校审","试用企业常重复录入固定意见，\n需验证智能推荐的额外价值。","365 产品\nAI\n私有云","只推荐本企业批准的条款，显示\n来源和版本，由审图人确认。\n禁止跨企业检索。","Q1 收集样本\nQ2 上线检索对照\nQ3 验证推荐效果\nQ4 决定是否扩展。","与关键词检索相比，单条意见录入\n中位时长再降 20%，误引率不升。\n未达标则保留检索。"]];
R(s,'D1').format.columnWidthPx=248;
R(s,'F1').format.columnWidthPx=284;
R(s,'A5:B12').format.horizontalAlignment='center';R(s,'B5:B7').format.fill='#D6E8FE';
R(s,'C5:C12').format.font={name:'Arial',bold:true,size:10,color:navy};
layout(h,[175,98,98,98,98,98,98,105,118,117,118],'2027 年各组人力与排期','浅黄色为可改项。收集前先统一组名，收集后按各组可用人月检查余量。负值表示需调整范围或排期。',['组别（可改）','牵头项数','协作项数','待补人月行','Q1 人月','Q2 人月','Q3 人月','Q4 人月','全年需求人月','可用人月','剩余人月'],20,34);
const groups=['云平台前端','云服务','云原生引擎','桌面端','移动端','三维引擎','企业 SDK','AI 算法与应用','交易与授权','数据平台','自动化测试','运维与交付'];
R(h,'A5:A16').values=groups.map(x=>[x]);for(const a of ['A5:A20','J5:J20'])R(h,a).format.fill='#FFF2CD';
layout(i,[108,180,156,96,102,104,215,245,208,198,220,222,90,90,90,90,106,160,134],'2027 年研发计划填报','每个项目每组一行，共用编号且仅一组牵头。各组只填本组人月，无投入填 0。组名取自「组别汇总」。',['项目编号','项目名称','填报组别','角色','负责人','优先级','用户问题与依据','本组交付范围','指标基线与来源','目标与验收方法','依赖组与最晚交付日','季度里程碑','Q1 人月','Q2 人月','Q3 人月','Q4 人月','全年人月','人力检查','牵头检查'],104,56);
const t=i.tables.add('A4:S104',true,'GroupPlans');t.style='TableStyleLight1';t.showFilterButton=true;
R(i,'A5:P104').format.fill='#FFFAE9';R(i,'A5:P104').format.font={name:'Arial',size:10,color:'#184F8B'};
R(i,'A5:S104').format.borders={insideHorizontal:{style:'thin',color:'#D6E2EA'}};
R(i,'C5:C104').dataValidation={rule:{type:'list',formula1:"'组别汇总'!$A$5:$A$20"}};
for(let [col,values] of [['D',['牵头','协作']],['F',['P0','P1','P2']]]) R(i,col+'5:'+col+'104').dataValidation={rule:{type:'list',values}};
for(let [sh,range] of [[i,'M5:P104'],[h,'J5:J20']])sh.dataValidations.add({range,rule:{type:'decimal',operator:'greaterThanOrEqual',formula1:0}});
const arr=(n,f)=>Array.from({length:n},(_,j)=>f(j+5));
R(i,'Q5:S104').formulas=arr(100,n=>[
'=IF(OR(A'+n+'="",COUNT(M'+n+':P'+n+')<4,MIN(M'+n+':P'+n+')<0),"",SUM(M'+n+':P'+n+'))',
'=IF(COUNTA(A'+n+':P'+n+')=0,"",IF(A'+n+'="","缺编号",IF(C'+n+'="","缺组别",IF(COUNTIFS(\'组别汇总\'!$A$5:$A$20,C'+n+')<>1,"核对组名",IF(COUNTIFS($A$5:$A$104,A'+n+',$C$5:$C$104,C'+n+')>1,"组内重复",IF(ISNUMBER(Q'+n+'),"已估算","待补人月"))))))',
'=IF(A'+n+'="","",IF(D'+n+'="","缺角色",IF(COUNTIFS($A$5:$A$104,A'+n+',$D$5:$D$104,"牵头")=1,"唯一","核对牵头组")))']);
const ref=x=>"'计划填报'!$"+x+"$5:$"+x+"$104";
R(h,'B5:I20').formulas=arr(16,n=>{
const f=expr=>'=IF($A'+n+'="","",'+expr+')',group=ref('C')+',$A'+n;
return [...['牵头','协作'].map(z=>f('COUNTIFS('+group+','+ref('D')+',"'+z+'")')),f('COUNTIFS('+group+','+ref('R')+',"待补人月")'),...['M','N','O','P'].map(x=>f('IF(OR(COUNTIFS('+group+')=0,COUNTIFS('+group+','+ref('R')+',"已估算")<>COUNTIFS('+group+')),"",SUMIFS('+ref(x)+','+group+'))')), f('IF(COUNT(E'+n+':H'+n+')=4,SUM(E'+n+':H'+n+'),"")')]});
R(h,'K5:K20').formulas=arr(16,n=>['=IF(COUNT(I'+n+':J'+n+')=2,J'+n+'-I'+n+',"")']);
R(i,'M5:Q104').setNumberFormat('0.0#');R(h,'E5:K20').setNumberFormat('0.0#');
for(let [sheet,range,formula] of [[h,'K5:K20','AND(ISNUMBER(K5),K5<0)'],[h,'D5:D20','AND(ISNUMBER(D5),D5>0)'],[i,'R5:R104','AND(R5<>"",R5<>"已估算")'],[i,'S5:S104','AND(S5<>"",S5<>"唯一")']])R(sheet,range).conditionalFormats.addCustom('='+formula,{fill:'#FFE0D7',font:{color:'#A42F20',bold:true}});
for(let [n,msg] of [[22,'人月统计规则'],[23,'按填报组别汇总全部提案。未填报、缺少季度人月或同组同编号重复时，该组人月留空。可用人月应先扣除日常维护和应急预留。'],[24,'提交前检查「计划填报」末两列，并核对负责人、依赖日期、验收依据。若组名变更，请同步修改已填记录。'],[25,'建议编号 A01 至 A08 可沿用。新增项目另编唯一编号。跨组共用的埋点、测试等投入只登记一次。']]){v(h,'A'+n,msg);R(h,'A'+n).format.rowHeightPx=28;R(h,'A'+n).format.font={name:'Arial',size:10,bold:n===22,color:n===22?navy:ink}}

const sample=(n,g,d,q)=>{R(i,'A'+n+':D'+n).values=[['T01','验证',g,d]];R(i,'M'+n+':P'+n).values=[q]};
sample(5,groups[0],'牵头',[1,0,2,0.5]);sample(104,groups[1],'协作',[1,2,null,0]);v(h,'J5',3);
w.recalculate();
console.log('test',R(h,'A5:K6').values,R(i,'Q104:S104').values);
sample(50,groups[0],'牵头',[1,1,1,1]);w.recalculate();
console.log('duplicate',R(i,'R50:S50').values,R(h,'I5').values);
for(let a of ['A5:P5','A104:P104','A50:P50'])R(i,a).clear({applyTo:'contents'});R(h,'J5').clear({applyTo:'contents'});
w.recalculate();
console.log((await w.inspect({kind:'table',range:'组别汇总!A4:K6',include:'values,formulas',tableMaxRows:3,tableMaxCols:11,maxChars:550})).ndjson);
console.log((await w.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!',options:{useRegex:true,maxResults:5},summary:'errors'})).ndjson);
for(let [sh,range,k] of [[s,'A1:H12','topics'],[h,'A1:K25','sum'],[i,'A1:H7','plan'],[i,'I4:S6','plan2']]){
let p=await w.render({sheetName:sh.name,range,scale:0.85,format:'png'});await fs.writeFile(k+'.png',new Uint8Array(await p.arrayBuffer()))}
await (await SpreadsheetFile.exportXlsx(w)).save('../../outputs/01a286fb-29ef-7e60-b19d-2e3cbbe2392d/浩辰CAD云平台2027年研发计划征集表.xlsx');

