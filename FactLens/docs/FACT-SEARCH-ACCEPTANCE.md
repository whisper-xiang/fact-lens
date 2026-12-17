# FactLens · 三主题联网验收

使用同一条查询流程，检索中文和英文，时间范围 14 天，每项最多 9 次模型请求。验收运行在独立 SQLite 库，未注入文章网址、预期答案或专题目录。以下仅为搜索返回的候选主张，数字为本轮程序读数。

## 2026-12-17 验收结论

**端到端流程通过，内容质量部分通过。** 最后一轮三项共返回 81 条渠道记录，读到 18 份正文，提取 23 条候选主张。对每条主张读取对应快照的证据接口，逐一检查正文按起止偏移截取后与引文完全相同，23 处均通过。这项检查不能证明主张为真、完整或相互独立。

| 主题 | 读到的正文语言 | 可识别的境外发布机构 | 人工抽查 |
| --- | --- | ---: | --- |
| 航天 | 中文 2、英文 4 | 0 | 能追到发射方和国家航天局。发射成功被多次表述，英文稿不能直接算作外国媒体独立报道 |
| 体育传媒 | 中文 2、英文 4、土耳其语 1 | 2 | 有竞标消息、当事方回应和原转播方声明。个别主张省略消息来源，不宜据此认定已官宣。可对照[美联社报道](https://apnews.com/article/a6b8a97a87f50a16f09a32ae26b90735) |
| 货币政策 | 中文 1、英文 4 | 2 | 提取到了调整方向和幅度，但未完整呈现目标区间，最终主张未直接引用[美联储公告](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm)。机构分析需与官方措辞分开 |

三项均遇到 GDELT 限流。机构所在地未知时不计入境外。查询语言与实际页面语言可能不同。多次重复报道、匿名来源归因、观点分类和原始公告覆盖仍需复核。没有测得全网召回率，也未完成 E05 要求的跨时点大样本评测。

## 如何复查

- 使用 POST `/api/v2/searches` 创建任务，经 Worker 执行后读取快照和证据。下方标题链接指向本机保存的最终快照，其他机器需用相同主题重搜。重新联网会产生新费用，结果随时间变化。
- 最终轮记录 19 次模型请求，输入 126716、输出 17352 tokens。含调试轮共 45 次，输入 352432、输出 45261 tokens。联网工具子查询次数另计，具体费用以服务商账单为准。
- 离线回归 `FACTLENS_OFFLINE=1 .venv/bin/python -m unittest discover` 通过 120 项。前端在 web 目录运行 `npm run build` 通过。Chrome 逐个检查三个结果页，点击首条证据、打开来源列表，检查 390 像素视口下的来源列表无横向溢出，切换事件时筛选状态重置。

## [力箭一号遥十六海上发射](http://127.0.0.1:8765/#search-a962ac3d640f4201a431236388620d80)

检索词 · 力箭一号遥十六海上发射 / Kinetica-1 Y16 sea launch

检索渠道返回 28 条，读到正文 6 份，候选主张 7 条，逐字定位 7 处，模型请求 6 次，输入 41022、输出 4555 tokens。用时 92.0 秒。

GDELT限流，不能据此判断没有境外报道

- 2026年12月16日11时21分，力箭一号遥十六火箭在山东日照附近海域发射，一箭双星任务圆满成功 [www.cas-space.com](https://www.cas-space.com/article/641.html)

- 此次发射是力箭一号首次低倾角轨道发射、第二次成功海上机动发射 [www.cas-space.com](https://www.cas-space.com/article/641.html)

- 央广网报道，力箭一号遥十六火箭在山东日照附近海域一箭双星发射圆满成功 [cnr.cn](https://www.cnr.cn/jrpd/mxdj/20261216/t20261216_527905944.shtml)

- 2026年12月16日11时21分，太原卫星发射中心在山东日照附近海域使用力箭一号遥十六运载火箭实施发射 [www.cnsa.gov.cn](https://www.cnsa.gov.cn/n6758823/n6758838/c10827696/content.html)

- 力箭一号遥十六本次海上发射任务将两颗卫星送入预定轨道，任务圆满成功 [www.cnsa.gov.cn](https://www.cnsa.gov.cn/n6758823/n6758838/c10827696/content.html)

- 本次力箭一号遥十六海上发射任务是力箭一号运载火箭的第18次飞行 [www.cnsa.gov.cn](https://www.cnsa.gov.cn/n6758823/n6758838/c10827696/content.html)

- 中科宇航宣布力箭一号遥十六运载火箭于山东日照附近海域发射成功 [globaltimes.cn](https://www.globaltimes.cn/page/202612/1376351.shtml)

实际联网子查询记录

力箭一号遥十六海上发射、力箭一号遥十六 发射时间、力箭一号遥十六 海上 发射 报道、力箭一号遥十六 海上发射 央视新闻、力箭一号遥十六 日照 发射、力箭一号遥十六 中科宇航、Kinetica-1 Y16 sea launch、Lijian-1 Y16 sea launch December 2026、力箭一号遥十六 海上发射 2026年12月、Kinetica-1 Y16 sea launch Xinhua December 2026、CAS Space announces Kinetica 1 Y16 success Rizhao sea launch、力箭一号遥十六 海上发射 新华社 2026年12月、力箭一号遥十六 海上发射 央视新闻 2026年12月、Kinetica-1 Y16 Rizhao sea launch SpaceNews December 2026、China Mobile-03 Taijing-6 launch December 16 2026

## [Netflix 世界杯美国转播权](http://127.0.0.1:8765/#search-fe08d6bb721247e7a46faa3b8f420b3b)

检索词 · Netflix 世界杯美国转播权 / Netflix FIFA World Cup US broadcasting rights

检索渠道返回 19 条，读到正文 7 份，候选主张 11 条，逐字定位 11 处，模型请求 7 次，输入 31274、输出 6588 tokens。用时 149.9 秒。

GDELT限流，不能据此判断没有境外报道

- 知悉竞标情况的匿名人士称，奈飞击败福克斯等赢得2030、2034年男足世界杯美国媒体转播权 [sina.com.cn](https://finance.sina.com.cn/stock/usstock/c/2026-12-12/doc-inkcvccc6106412.shtml)

- 奈飞与国际足联就相关转播权竞标事宜拒绝置评 [sina.com.cn](https://finance.sina.com.cn/stock/usstock/c/2026-12-12/doc-inkcvccc6106412.shtml)

- 美国媒体报道称奈飞拿下未来两届男足世界杯在美国的独家转播权 [news.cri.cn](https://news.cri.cn/2026-12-13/ca4a6246-87d5-4805-b394-1c3d10cbae83.html)

- 《纽约邮报》报道称奈飞该男足世界杯转播合约金额超过37.5亿美元 [news.cri.cn](https://news.cri.cn/2026-12-13/ca4a6246-87d5-4805-b394-1c3d10cbae83.html)

- 国际足联暂未回应相关置评请求，奈飞拒绝就此事发表评论 [news.cri.cn](https://news.cri.cn/2026-12-13/ca4a6246-87d5-4805-b394-1c3d10cbae83.html)

- FIFA拒绝对相关转播协议报道置评，Netflix也未回应置评请求 [www.aa.com.tr](https://www.aa.com.tr/en/americas/netflix-reportedly-secures-exclusive-us-broadcasting-rights-to-2030-2034-fifa-world-cups/4156429)

- Fox确认已失去自2014年持有的世界杯转播权，警告该决定可能威胁美国足球持续发展 [www.aa.com.tr](https://www.aa.com.tr/en/americas/netflix-reportedly-secures-exclusive-us-broadcasting-rights-to-2030-2034-fifa-world-cups/4156429)

- Netflix击败Fox，获得2030及2034年男足世界杯美国转播权 [www.forbes.com.au](https://www.forbes.com.au/news/investing/netflix-outbids-fox-us-world-cup-rights-2030-2034/)

- FOX Sports发布声明称，已获FIFA通知其未保留男足FIFA世界杯转播权 [www.themirror.com](https://www.themirror.com/sport/soccer/netflix-world-cup-streaming-tv-2133518)

- Netflix已持有2027、2031女足世界杯的美国转播权 [www.complex.com](https://www.complex.com/sports/a/markelibert/netflix-world-cup-streaming-rights)

- 福克斯体育批评相关决定，称其威胁足球在美国不断增长的人气 [www.complex.com](https://www.complex.com/sports/a/markelibert/netflix-world-cup-streaming-rights)

实际联网子查询记录

Netflix 世界杯美国转播权 2026年12月、Netflix 获得世界杯美国转播权 2026年12月、Netflix FIFA World Cup US broadcasting rights December 2026、Netflix 2030 2034世界杯美国转播权 2026年12月11日、Netflix 世界杯美国转播权 官方声明 2026年12月、FIFA Netflix World Cup US rights announcement December 2026、Netflix FIFA World Cup US broadcasting rights 2026 December、Netflix World Cup 2026 US rights deal announcement December 2026、FIFA World Cup 2026 US broadcasting rights Netflix official announcement、Netflix FIFA World Cup US rights New York Post December 10 2026、FIFA statement Netflix World Cup US rights December 2026、Netflix official statement World Cup US broadcasting rights December 2026

## [美联储12月利率决议](http://127.0.0.1:8765/#search-0a2627c92d6c4b47834aaf338604644c)

检索词 · 美联储12月利率决议 / Federal Reserve December interest rate decision

检索渠道返回 34 条，读到正文 5 份，候选主张 5 条，逐字定位 5 处，模型请求 6 次，输入 54420、输出 6209 tokens。用时 132.0 秒。

GDELT限流，不能据此判断没有境外报道

- 12月9日，美联储主席凯文·沃什在华盛顿出席记者招待会 [people.com.cn](https://world.people.com.cn/n1/2026/1210/c1002-40848952.html)

- 12月9日，美联储结束两天货币政策会议 [people.com.cn](https://world.people.com.cn/n1/2026/1210/c1002-40848952.html)

- 美联储宣布FOMC官员一致同意上调联邦基金利率目标区间25个基点 [people.com.cn](https://world.people.com.cn/n1/2026/1210/c1002-40848952.html)

- FOMC声明未就未来进一步紧缩的时机或幅度给出明确指引 [am.jpmorgan.com](https://am.jpmorgan.com/de/en/asset-management/institutional/insights/portfolio-insights/fixed-income/fixed-income-perspectives/fomc-statement-december-2026/)

- 美联储主席沃什连续第三次未在经济预测摘要中提交点阵图及经济预测 [am.jpmorgan.com](https://am.jpmorgan.com/de/en/asset-management/institutional/insights/portfolio-insights/fixed-income/fixed-income-perspectives/fomc-statement-december-2026/)

实际联网子查询记录

2026年12月 美联储12月利率决议 发布时间、美联储2026年12月利率决议 公布结果 报道时间、美联储12月利率决议 2026 公告、2026年12月 美联储利率决议 中文报道、2026年12月9日 美联储加息 新闻、美联储12月议息会议 2026 决议公布 中文媒体、Federal Reserve December 2026 interest rate decision、FOMC December 2026 rate decision release time、Federal Reserve December 2026 FOMC statement、Reuters December 2026 Fed rate decision December 9、AP Fed December 2026 rate decision 2 p.m. EST、Wall Street Journal FOMC December 2026 rate hike、Fed raises rates quarter point December 9 2026 Reuters、Fed December 9 2026 rate decision AP News、FOMC December 2026 rate hike market reaction、Federal Reserve December 2026 interest rate decision official release
