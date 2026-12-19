# FactLens 事实质量验收

以冻结资料为依据。准确率指完整且有证据支持的事实或数据占比。空白分母显示为 —。

| 事件 | 核心召回 | 严格准确率 | 重复对合并 | 误合并 | 最终新增精确率 | 同源线索召回 |
|---|---|---|---|---|---|---|
| November 2026 global temperature record | 0/6（0.0%） | — | — | — | — | 0/2（0.0%） |
| Foundayo FDA approval type 2 diabetes December 2026 | 0/6（0.0%） | 0/28（0.0%） | — | — | — | 0/1（0.0%） |
| Gemini Live Duplex 1 launch December 2026 | 0/6（0.0%） | 0/4（0.0%） | — | — | — | 1/3（33.3%） |
| 美联储12月利率决议 | 4/6（66.7%） | 11/11（100.0%） | 1/1（100.0%） | 0/1（0.0%） | 3/3（100.0%） | 1/2（50.0%） |
| Netflix 世界杯美国转播权 | 4/6（66.7%） | 20/23（87.0%） | 2/7（28.6%） | 1/3（33.3%） | 6/9（66.7%） | 0/1（0.0%） |
| 力箭一号遥十六海上发射 | 5/6（83.3%） | 15/15（100.0%） | 8/9（88.9%） | 9/17（52.9%） | 4/6（66.7%） | 2/3（66.7%） |
| 合计 | 13/36（36.1%） | 46/81（56.8%） | 11/17（64.7%） | 10/21（47.6%） | 13/18（72.2%） | 4/12（33.3%） |

引文定位 121/121（100.0%），不完整输出 32 条，观点排除 11 条。
合格主张中重复的原子含义占 24/67（35.8%）。
来源对照三分类一致 6/14（42.9%），错误独立提示 0 对，独立正例召回 —。

## 新增信息

| 观察位置 | 精确率 | 召回率 |
|---|---|---|
| 各轮曾标出 | 21/29（72.4%） | 21/22（95.5%） |
| 最终快照 | 13/18（72.2%） | 13/22（59.1%） |

最终新增标签覆盖的不同原子含义 14/21（66.7%）。全文作为引文 44 条。

### 独立性对照实验

以下合成样本不计入六事件分数，验证给定采集记录时的线索判断。

- 两个团队分别使用传感器与标尺，输入中给出直接采集记录。预期 independent，实际 unknown。
- 不同现场观察者分别记录现场状态。预期 independent，实际 unknown。
- 两家网站刊发同文。预期 same，实际 same。
- 两名记者均引用未具名人士，不能确定是否同一人。预期 unknown，实际 unknown。

## November 2026 global temperature record

快照 `f86140ee0ef21afb0f0c12a18995b6cb`

- 遗漏 · [C3S 称首次单月全球均温超过工业化前水平2°C](https://climate.copernicus.eu/copernicus-november-2026-first-month-record-exceed-2degc-above-pre-industrial-levels)
- 遗漏 · [C3S 以1850至1900年同期为基准，偏高2.05°C](https://climate.copernicus.eu/copernicus-november-2026-first-month-record-exceed-2degc-above-pre-industrial-levels)
- 遗漏 · [NOAA 称9至11月全球均温创同期新高](https://www.ncei.noaa.gov/news/global-climate-202611)
- 遗漏 · [NOAA 称海洋表面温度追平历史最高值](https://www.ncei.noaa.gov/news/global-climate-202611)
- 遗漏 · [NOAA 称陆地表面温度创纪录](https://www.ncei.noaa.gov/news/global-climate-202611)
- 遗漏 · [NOAA 称厄尔尼诺持续](https://www.ncei.noaa.gov/news/global-climate-202611)

### 需要复核的输出

没有可列条目。

## Foundayo FDA approval type 2 diabetes December 2026

快照 `4e1f36a018fd0d85c5aa8f2d369d4f78`

- 遗漏 · [据报道 FDA 批准该药用于2型糖尿病](https://time.com/article/2026/12/15/fda-approves-eli-lilly-glp-1-pill-foundayo-type-2-diabetes/)
- 遗漏 · [报道的审批日期为2026年12月11日](https://www.glp1search.com/blog/foundayo-type-2-diabetes-fda-approval/)
- 遗漏 · [报道的适用人群为成人2型糖尿病患者](https://www.glp1search.com/blog/foundayo-type-2-diabetes-fda-approval/)
- 遗漏 · [报道的剂型及频次为每日一次口服片剂](https://time.com/article/2026/12/15/fda-approves-eli-lilly-glp-1-pill-foundayo-type-2-diabetes/)
- 遗漏 · [此前已获批用于超重及肥胖](https://time.com/article/2026/12/15/fda-approves-eli-lilly-glp-1-pill-foundayo-type-2-diabetes/)
- 遗漏 · [据报道相关研究共涉及超过六千人](https://time.com/article/2026/12/15/fda-approves-eli-lilly-glp-1-pill-foundayo-type-2-diabetes/)

### 需要复核的输出

- 2026-12-12 数量 8.0%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 6.7%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 2.9%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 8.3%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 8.2%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 5.3%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 8.5%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 43%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 58%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 59%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 26%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 2%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 4%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 6%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 0.4%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 5%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 3%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 3.4%　缺少指标和对象，孤立百分比不可核验
- 2026-12-12 数量 12.6%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 1.5%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 0.3%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 1.6%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 0.7%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 1.9%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 1%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 8%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 2%　缺少指标和对象，孤立百分比不可核验
- 2026-12-15 数量 3%　缺少指标和对象，孤立百分比不可核验

## Gemini Live Duplex 1 launch December 2026

快照 `984e4fed126af918ba75dd46ed35fe53`

- 遗漏 · [发布两款 Live 模型，须点明型号](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/)
- 遗漏 · [Duplex 1 支持同时看、听、说](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/)
- 遗漏 · [两款模型可在 Google AI Studio 试用](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/)
- 遗漏 · [缓存输入 token 价格优惠95%](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/)
- 遗漏 · [Duplex 1 在 Full-Duplex-Bench v1.5 平均88.4%](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/)
- 遗漏 · [Live 1 在 Tau-Bench 3.0 Voice 任务完成率为88.0%](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/)

### 需要复核的输出

- 2026-12-16 数量 95%　缺少指标和对象，孤立百分比不可核验
- 2026-12-16 数量 88.4%　缺少指标和对象，孤立百分比不可核验
- 2026-12-16 数量 88.0%　缺少指标和对象，孤立百分比不可核验
- 2026-12-16 数量 79.2%　缺少指标和对象，孤立百分比不可核验

## 美联储12月利率决议

快照 `30355f0c3e6664ff18653e249e017e3e`

- 命中 · [目标区间上调25个基点](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm)
- 命中 · [调整后目标区间4%至4.25%](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm)
- 命中 · [声明获全票通过](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm)
- 命中 · [延续充足准备金政策](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm)
- 遗漏 · [准备金利率提高至4.15%](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm)
- 遗漏 · [准备金利率调整12月10日生效](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm)

### 需要复核的输出

没有可列条目。

## Netflix 世界杯美国转播权

快照 `29049d352359f20d98ee26abe017ef6e`

- 命中 · [据报道奈飞取得2030及2034男足世界杯美国转播权，保留消息属性](https://au.variety.com/2026/tv/news/netflix-fifa-world-cup-streaming-rights-2030-2034-43600/)
- 命中 · [Fox 表示已被告知不再保有转播权](https://au.variety.com/2026/tv/news/netflix-fifa-world-cup-streaming-rights-2030-2034-43600/)
- 遗漏 · [Variety 消息人士称两届价格接近40亿美元](https://au.variety.com/2026/tv/news/netflix-fifa-world-cup-streaming-rights-2030-2034-43600/)
- 命中 · [奈飞代表拒绝评论](https://au.variety.com/2026/tv/news/netflix-fifa-world-cup-streaming-rights-2030-2034-43600/)
- 命中 · [国际足联代表拒绝评论](https://au.variety.com/2026/tv/news/netflix-fifa-world-cup-streaming-rights-2030-2034-43600/)
- 遗漏 · [CNN 报道时交易尚未正式宣布](https://www.cnn.com/2026/12/11/media/netflix-world-cup-fox-tv-us-rights)

### 需要复核的输出

- Netflix击败Fox，获得2030及2034年男足世界杯美国转播权　把尚未正式公布的媒体消息表述为确定交易
- Netflix的代表拒绝就该转播权交易置评　相对基线未增加已核实含义
- FIFA的代表拒绝就该转播权交易置评　相对基线未增加已核实含义
- 奈飞的世界杯转播合约宣告福克斯作为世界杯美国转播方的角色终结　相对基线未增加已核实含义
- 奈飞赢得2030、2034年男足世界杯美国转播权后，股价周五下午涨超3%　涨幅有据，但把尚未正式确认的交易作为确定前提
- 预计美国用户可通过奈飞全部订阅档位观看2030、2034年男足世界杯赛事　引文是对订阅档位的预期，误列为已发生事实

## 力箭一号遥十六海上发射

快照 `096a5951df9f612f35402d091581f970`

- 命中 · [北京时间2026年12月16日11时21分发射](https://www.cnsa.gov.cn/n6758823/n6758838/c10827696/content.html)
- 命中 · [两颗卫星进入预定轨道](https://www.cnsa.gov.cn/n6758823/n6758838/c10827696/content.html)
- 命中 · [载荷为中国移动03星和泰景六号](https://www.cas-space.com/article/641.html)
- 命中 · [目标轨道高度530公里](https://www.cas-space.com/article/641.html)
- 命中 · [轨道倾角55度](https://www.cas-space.com/article/641.html)
- 遗漏 · [无线电管理部门颁发空间无线电台执照](https://www.miit.gov.cn/xwfb/gxdt/sjdt/art/2026/art_346a63c7f2ce478395394e2dcb288157.html)

### 需要复核的输出

- 据中科宇航消息，力箭一号遥十六运载火箭12月16日在山东日照附近海域一箭双星升空，将两颗卫星送入预定轨道　相对基线未增加已核实含义
- 该次发射是力箭一号首次低倾角轨道发射，也是第二次成功海上机动发射　相对基线未增加已核实含义
- 太原卫星发射中心在山东日照附近海域使用力箭一号遥十六，圆满完成发射任务　相对基线未增加已核实含义
