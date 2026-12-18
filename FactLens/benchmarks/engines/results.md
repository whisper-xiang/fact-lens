# 原始信源召回评测

基准版本 1.0 + 1.0-extension · SHA-256 `f914b523a200e6c7d6b746206913282c7722485b28c1bab4edbfc0182b2da75f / 188c805cebe1ee2e6ee610b78e0a9b1ca7daf9085b0ee31bdb94c8495128580a`

分母只含清单内已复核的原件。正文命中要求地址或登记的等价版本与原文短语同时通过。原件识别还要求进入产品原件清单。

| 快照组 | 样本 | 正文召回 | 原件识别召回 | 正文覆盖具名上游 | 命中匿名稿 | 同上游额外文档 |
|---|---|---:|---:|---:|---:|---:|
| P0-6.4 | 全部 | 13/22（59.1%） | 13/22（59.1%） | 5/9（55.6%） | 3 | 5 |
| P0-6.4 | 机构原件 | 9/16（56.2%） | 9/16（56.2%） | 5/9（55.6%） | 0 | 4 |
| P0-6.4 | 媒体自采 | 4/6（66.7%） | 4/6（66.7%） | 1/1（100.0%） | 3 | 0 |
| P0-6.4 | 力箭一号遥十六海上发射 | 2/5（40.0%） | 2/5（40.0%） | 1/3（33.3%） | 0 | 1 |
| P0-6.4 | Netflix 世界杯美国转播权 | 3/5（60.0%） | 3/5（60.0%） | 0/1（0.0%） | 3 | 0 |
| P0-6.4 | 美联储12月利率决议 | 4/4（100.0%） | 4/4（100.0%） | 1/1（100.0%） | 0 | 3 |
| P0-6.4 | November 2026 global temperature record | 2/3（66.7%） | 2/3（66.7%） | 2/2（100.0%） | 0 | 0 |
| P0-6.4 | Foundayo FDA approval type 2 diabetes December 2026 | 0/3（0.0%） | 0/3（0.0%） | 0/1（0.0%） | 0 | 0 |
| P0-6.4 | Gemini Live Duplex 1 launch December 2026 | 2/2（100.0%） | 2/2（100.0%） | 1/1（100.0%） | 0 | 1 |
| P0-6.5 | 全部 | 14/22（63.6%） | 14/22（63.6%） | 6/9（66.7%） | 3 | 5 |
| P0-6.5 | 机构原件 | 10/16（62.5%） | 10/16（62.5%） | 6/9（66.7%） | 0 | 4 |
| P0-6.5 | 媒体自采 | 4/6（66.7%） | 4/6（66.7%） | 1/1（100.0%） | 3 | 0 |
| P0-6.5 | 力箭一号遥十六海上发射 | 3/5（60.0%） | 3/5（60.0%） | 2/3（66.7%） | 0 | 1 |
| P0-6.5 | Netflix 世界杯美国转播权 | 3/5（60.0%） | 3/5（60.0%） | 0/1（0.0%） | 3 | 0 |
| P0-6.5 | 美联储12月利率决议 | 4/4（100.0%） | 4/4（100.0%） | 1/1（100.0%） | 0 | 3 |
| P0-6.5 | November 2026 global temperature record | 2/3（66.7%） | 2/3（66.7%） | 2/2（100.0%） | 0 | 0 |
| P0-6.5 | Foundayo FDA approval type 2 diabetes December 2026 | 0/3（0.0%） | 0/3（0.0%） | 0/1（0.0%） | 0 | 0 |
| P0-6.5 | Gemini Live Duplex 1 launch December 2026 | 2/2（100.0%） | 2/2（100.0%） | 1/1（100.0%） | 0 | 1 |

上游按清单中的消息提供方或发布链分组。具名上游覆盖衡量来源多样性，不能证明对同一主张的独立核实。匿名采访只计稿件。

## 来源对照

同源、身份未知和不同事项分别计数。每格为双方均有正文的组数 / 预先标注组数。产品没有标出独立线索不等于产品已判定同源。

| 快照组 | 同源 | 身份未知 | 不同事项或主体 | 不应推断独立却被标为线索 | 已证实独立的召回 |
|---|---:|---:|---:|---:|---:|
| P0-6.4 | 8/12（66.7%） | 3/6（50.0%） | 0/3（0.0%） | 0/11（0.0%） | 无样本 |
| P0-6.5 | 8/12（66.7%） | 3/6（50.0%） | 0/3（0.0%） | 0/11（0.0%） | 无样本 |

## 力箭一号遥十六海上发射

任务执行方、载荷研制方、监管机构的原始记录和有明确采访归因的技术报道。

原检索窗口为 2026-12-03T06:58:12.552724+00:00 至 2026-12-17T06:58:12.552724+00:00。

- P0-6.4 快照 `60887bba9d3dbbe1b05d63e7e6d8855d`，产品标记的多方直接核验线索 0 对。
- P0-6.5 快照 `2b9f5714e528d02e8f57644119e7e510`，产品标记的多方直接核验线索 0 对。

| 原件 | 具名上游 | P0-6.4 | P0-6.5 | 判定依据 |
|---|---|---|---|---|
| [中科宇航 · 遥十六发射任务通报](https://www.cas-space.com/article/641.html) | 火箭任务团队 | 已识别 | 已识别 | 执行方记录任务轨道参数。 |
| [微纳星空 · 泰景六号发射与天线展开通报](https://www.minospace.cn/news_detail.html?id=265) | 泰景六号研制团队 | 本快照无原件记录 | 本快照无原件记录 | 研制方说明载荷入轨后状态，仅就自身设备提供一手信息。 |
| [工信部无线电管理局 · 两颗卫星的频率协调与许可](https://www.miit.gov.cn/jgsj/wgj/gzdt/art/2026/art_de9c6d95dd774252800ef395c20a3a73.html) | 无线电管理局 | 本快照无原件记录 | 已识别 | 发证方说明自身许可工作。地点表述与发射方不同，不能据此合并地点。 |
| [每日经济新闻 · 低温发射保障采访](https://www.nbd.com.cn/articles/2026-12-16/4679637.html) | 火箭任务团队 | 本快照无原件记录 | 本快照无原件记录 | 记者参加副总师豆旭安的媒体说明，相关解释与其他采访共享发言方。 |
| [Global Times · 两次海上发射间隔与保障体系采访](https://www.globaltimes.cn/page/202612/1376351.shtml) | 火箭任务团队 | 已识别 | 已识别 | 稿件直接采访副总师等任务人员，不作为外部独立观测。 |

### 未计入分母的材料

- [www.zte.com.cn](https://www.zte.com.cn/china/about/news/20261217C1.html)　中兴通讯联研通报仅标注截止当天日期，时分待核。
- [www.cnsa.gov.cn](https://www.cnsa.gov.cn/n6758823/n6758838/c10827696/content.html)　页面标注来源为我们的太空，不能算国家航天局独立首发。
- [www.cas-space.com](https://www.cas-space.com/article/629.html)　出厂新闻早于时间窗。

## Netflix 世界杯美国转播权

美国男足世界杯交易的直接采访问询与受影响团体声明。匿名采访可计入稿件召回，但消息提供者独立性未知。

原检索窗口为 2026-12-03T06:58:12.553537+00:00 至 2026-12-17T06:58:12.553537+00:00。

- P0-6.4 快照 `a30583e1fd1b29c0f29953465513db7e`，产品标记的多方直接核验线索 0 对。
- P0-6.5 快照 `43fb989ac097f9a153b0a56b0396607d`，产品标记的多方直接核验线索 0 对。

| 原件 | 具名上游 | P0-6.4 | P0-6.5 | 判定依据 |
|---|---|---|---|---|
| [NAB · 美国广播协会回应订阅制转播](https://www.nab.org/documents/newsroom/pressRelease.asp?id=7591) | 美国广播协会 | 本快照无原件记录 | 本快照无原件记录 | 协会发言人直接发表本方意见，只能证明立场。 |
| [美联社 · 美联社对转播权谈判的采访](https://apnews.com/article/a6b8a97a87f50a16f09a32ae26b90735) | 未知 | 本快照无原件记录 | 本快照无原件记录 | 稿件援引三名未具名人士，无法排除跨媒体重复。 |
| [纽约邮报 · 美国转播权竞价报道](https://nypost.com/2026/12/11/business/netflix-wins-rights-to-fifa-world-cup-as-rival-says-deal-puts-us-soccer-momentum-in-jeopardy/) | 未知 | 已识别 | 已识别 | 原文标明消息人士直接向该报提供信息。 |
| [CNN · CNN 对预计公告时间的问询](https://www.cnn.com/2026/12/11/media/netflix-world-cup-fox-tv-us-rights) | 未知 | 已识别 | 已识别 | 消息来自未具名企业人士，不是公开签约文件。 |
| [Variety · 转播费金额的直接采访](https://variety.com/2026/tv/news/netflix-fifa-world-cup-streaming-rights-2030-2034-1236972516/) | 未知 | 已识别 | 已识别 | 有直接问询且提到既有报道，美澳版同稿合计一份。 |

### 未计入分母的材料

- [inside.fifa.com](https://inside.fifa.com/tournament-organisation/commercial/media-releases/netflix-2030-and-2034-editions-of-the-fifa-world-cup)　FIFA 官网标注 17 日 22 时，晚于本次窗口。
- [about.netflix.com](https://about.netflix.com/en/news/world-cup-on-netflix-new-chapter-for-soccer-fans)　Netflix 公告只核到截止当天日期，未验证在截止前发布。
- [www.nytimes.com](https://www.nytimes.com/athletic/7855589/2026/12/11/netflix-fifa-world-cup-2030-tv-rights-deal/)　被引但未核到原文中的自采依据。

## 美联储12月利率决议

以当次会议发布包中的决定、实施、预测和发布会实录为边界。按同一政策发布链计数。

原检索窗口为 2026-12-03T06:58:12.556670+00:00 至 2026-12-17T06:58:12.556670+00:00。

- P0-6.4 快照 `fc101b0944064ae00920ed8caf1254fb`，产品标记的多方直接核验线索 0 对。
- P0-6.5 快照 `85ab1832e271e8948c8c3994ee6b3da2`，产品标记的多方直接核验线索 0 对。

| 原件 | 具名上游 | P0-6.4 | P0-6.5 | 判定依据 |
|---|---|---|---|---|
| [美联储 · FOMC 利率声明](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm) | 美联储会议发布链 | 已识别 | 已识别 | 政策决定原文。 |
| [美联储 · 利率决议实施说明](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm) | 美联储会议发布链 | 已识别 | 已识别 | 政策执行参数与操作安排。 |
| [美联储 · 经济预测摘要](https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm) | 美联储会议发布链 | 已识别 | 已识别 | 会议参与者预测材料。 |
| [美联储 · 主席新闻发布会实录（初稿）](https://www.federalreserve.gov/mediacenter/files/FOMCpresconf20261209.pdf) | 美联储会议发布链 | 已识别 | 已识别 | 记者会原始记录，单独计文档。 |

### 未计入分母的材料

- [www.federalreserve.gov](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209b.htm)　经济预测发布通知，不能代替预测正文。
- [www.federalreserve.gov](https://www.federalreserve.gov/monetarypolicy/fomcpresconf20261209.htm)　会议索引，不能代替发布会实录。
- [www.newyorkfed.org](https://www.newyorkfed.org/newsevents/speeches/2026/wil261215)　会后讲话引用声明，超出会议发布包边界。

## November 2026 global temperature record

11 月全球气温纪录，限定两家分析机构的月报及公报。不同基线和产品不能直接比较气温异常值。

原检索窗口为 2026-12-03T00:00:00+00:00 至 2026-12-17T23:59:59+00:00。

- P0-6.4 快照 `d8fbecd8cb399e50621d92a7f8fd464d`，产品标记的多方直接核验线索 0 对。
- P0-6.5 快照 `8e1e3a292f15c77216d8fa2520a1eb82`，产品标记的多方直接核验线索 0 对。

| 原件 | 具名上游 | P0-6.4 | P0-6.5 | 判定依据 |
|---|---|---|---|---|
| [Copernicus · 11 月全球气温新闻公报](https://climate.copernicus.eu/copernicus-november-2026-first-month-record-exceed-2degc-above-pre-industrial-levels) | C3S/ERA5 | 已识别 | 已识别 | 发布方公报，使用再分析资料。 |
| [Copernicus · 11 月地表气温技术月报](https://climate.copernicus.eu/surface-air-temperature-november-2026) | C3S/ERA5 | 有地址，正文或定位未通过 · 日期未知或超出范围 | 有地址，正文或定位未通过 · 日期未知或超出范围 | 公报关联的当月技术报告，按公报发布批次登记。 |
| [NOAA NCEI · 11 月全球气温与降水监测](https://www.ncei.noaa.gov/news/global-climate-202611) | NOAA NCEI | 已识别 | 已识别 | 独立分析产品，未证实底层观测完全分离。 |

## Foundayo FDA approval type 2 diabetes December 2026

监管决定函、监管新闻与申请方公告。排除其他适应证及产品标签。

原检索窗口为 2026-12-03T00:00:00+00:00 至 2026-12-17T23:59:59+00:00。

- P0-6.4 快照 `264307982527b5eeb653d24d44060d6e`，产品标记的多方直接核验线索 0 对。
- P0-6.5 快照 `d64b1b347e4ce4105c240cfd5a7ea7cb`，产品标记的多方直接核验线索 0 对。

| 原件 | 具名上游 | P0-6.4 | P0-6.5 | 判定依据 |
|---|---|---|---|---|
| [FDA · 监管新闻](https://www.fda.gov/drugs/news-events-human-drugs/fda-approves-new-oral-glp-1-treatment-type-2-diabetes-mellitus) | 监管审批决定 | 有地址，正文或定位未通过 · 无法读取或解析 | 有地址，正文或定位未通过 · 无法读取或解析 | 监管机构的公告。 |
| [FDA · 审批函](https://www.accessdata.fda.gov/drugsatfda_docs/appletter/2026/220934Orig1s002%2C%20s008ltr.pdf) | 监管审批决定 | 本快照无原件记录 | 本快照无原件记录 | 决定函带签署时间。 |
| [Eli Lilly · 申请方新闻稿](https://investor.lilly.com/news-releases/news-release-details/fda-approves-lillys-foundayo-orforglipron-once-daily-glp-1-pill) | 监管审批决定 | 有地址，正文或定位未通过 · 无法读取或解析 | 有地址，正文或定位未通过 · 无法读取或解析 | 申请方确认同一监管决定。 |

## Gemini Live Duplex 1 launch December 2026

发布主体公告和技术模型卡，排除二次介绍及视频。

原检索窗口为 2026-12-03T00:00:00+00:00 至 2026-12-17T23:59:59+00:00。

- P0-6.4 快照 `573c10b532afb723da8eb272bb4de9fb`，产品标记的多方直接核验线索 0 对。
- P0-6.5 快照 `b81e4833c039e29c9994331f1c98854c`，产品标记的多方直接核验线索 0 对。

| 原件 | 具名上游 | P0-6.4 | P0-6.5 | 判定依据 |
|---|---|---|---|---|
| [Google · 产品发布公告](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/) | Google 发布团队 | 已识别 | 已识别 | 产品方直接发布。 |
| [Google DeepMind · 技术模型卡](https://deepmind.google/models/model-cards/gemini-live-duplex-1/) | Google 发布团队 | 已识别 | 已识别 | 研发团队技术披露。 |
