"""Publisher domains used for reading permission and region labels."""

MEDIA = {
    '英国': 'bbc.com bbc.co.uk theguardian.com ft.com independent.co.uk sky.com',
    '美国': 'apnews.com cnn.com npr.org nytimes.com cnbc.com abcnews.go.com washingtonpost.com theverge.com techcrunch.com espn.com space.com',
    '日本': 'nhk.or.jp nikkei.com kyodonews.net japantimes.co.jp',
    '法国': 'france24.com rfi.fr lemonde.fr',
    '德国': 'dw.com spiegel.de',
    '卡塔尔': 'aljazeera.com',
    '新加坡': 'channelnewsasia.com zaobao.com.sg',
    '印度': 'indiatimes.com thehindu.com indianexpress.com',
    '中国大陆': 'chinanews.com.cn chinanews.com china.com.cn news.cn xinhuanet.com people.com.cn cctv.com cnr.cn chinadaily.com.cn globaltimes.cn thepaper.cn jiemian.com nbd.com.cn sina.com.cn yicai.com stcn.com stdaily.com guancha.cn',
}
DOMAINS = {domain: region for region, group in MEDIA.items() for domain in group.split()}
