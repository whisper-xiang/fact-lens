from pathlib import Path
p=Path('sourcehunt.py')
s=p.read_text().replace('import originalreview,','import article_extract,originalreview,')
s=s.replace('def parse(raw,kind,lead):','def parse(raw,kind,lead,detail=None):\n    if detail is None:detail={}')
s=s.replace("        stamp=visible_date(text,lead.get('url',''))","""        text,info=article_extract.extract(raw,lead.get('url',''),text)
        stamp=visible_date(text,lead.get('url',''))
        if info.date and (not stamp or len(stamp)==10):
            stamp=info.date
            detail['date_basis']=info.basis
        elif stamp:detail['date_basis']='正文发布标记'
        site=info.site
        detail.update(byline=info.byline,method=info.method,alternatives=info.links,references=info.references)""")
s=s[:s.index('        meta=re.search',s.index('def parse('))]+s[s.index("        fmt='HTML'",s.index('def parse(')):]
s=s.replace("    return text,title,stamp or date_of(text) or lead.get('published',''),fmt,site","""    if not stamp:
        stamp=date_of(text)
        if stamp:detail['date_basis']='正文日期线索'
        elif lead.get('published'):
            stamp=lead['published']
            detail['date_basis']='检索来源'
    detail.update(stamp=stamp,characters=len(text))
    detail.setdefault('method',fmt)
    return text,title,stamp,fmt,site""")
s=s.replace("""        text,title,stamp,fmt,site=parse(raw,kind,lead)
        if len(text)<180 or re.search('验证码|access denied|captcha',text[:400],re.I):return None,'正文不足'
        if not news.within(stamp,plan['window']):return None,'日期未知或超出范围'""","""    except jobs.Cancelled:raise
    except Exception as exc:return None,article_extract.failure(exc)
    try:
        public_news.target(url)
        if lead.get('same_host') and urlsplit(url).hostname!=lead['same_host']:return None,'跳转离开原站'
        if not raw:return None,'空响应'
        detail=lead.setdefault('detail',{})
        detail['resolved']=url
        text,title,stamp,fmt,site=parse(raw,kind,dict(lead,url=url),detail)
        if len(text)<180:return None,'PDF 无可读文本' if fmt=='PDF' else '正文不足'
        if not news.within(stamp,plan['window']):
            return None,'超出时间范围' if news.timestamp(stamp) else '发布日期不明'""")
s=s.replace("        d.update(host=news.source(d),format=fmt,round=2,discovered_from=lead['parent'])","""        d.update(host=news.source(d),format=fmt,round=2,discovered_from=lead['parent'],
                 author=detail.get('byline',''),date_basis=detail.get('date_basis',''),extraction_method=detail['method'])""")
s=s.replace("    except Exception:return None,'无法读取或解析'\n","""    except jobs.Cancelled:raise
    except PermissionError:return None,'访问受限'
    except Exception:return None,'PDF 解析失败' if raw.startswith(b'%PDF-') else '正文解析失败'
""").replace("        except Exception:return None,'无法读取或解析',lead['url'],[]","""        except jobs.Cancelled:raise
        except Exception as exc:return None,article_extract.failure(exc),lead['url'],[]""")
s=s.replace("                audit['attempts'].append(dict(lead,status=state,path=trail))","""                if 'detail' in lead:
                    lead['detail'].pop('references',None)
                    lead['detail'].pop('alternatives',None)
                audit['attempts'].append(dict(lead,status=state,path=trail))""")
i=s.index('    with ThreadPoolExecutor(4) as pool:',s.index('def actor_pages'))
j=s.index('    return found,log',i)
part=s[i:j]
part=part.replace('        for lead,(d,state) in zip(leads,pool.map(lambda l:inspect_link(l,plan,issuers,reader or get),leads)):',"""        pending=leads
        seen={key(l['url']) for l in leads}|{key(x.get('read_url') or x['url']) for x in old}
        references={}
        for round_no in range(2):
            queue=[]
            for lead,(d,state) in zip(pending,pool.map(lambda l:inspect_link(l,plan,issuers,reader or get),pending)):
                detail=lead.get('detail',{})
                links=detail.pop('alternatives',[])
                refs=detail.pop('references',[])
                if d and detail.get('date_basis') not in ('正文日期线索','检索来源',None):
                    for ref in refs:
                        references.setdefault(key(ref),dict(url=d['url'],date=d['published']))
                if not round_no and not d:
                    retry=state in ('连接或读取超时','网络连接失败','域名解析失败','空响应') or state.startswith('服务器错误')
                    if retry:
                        queue.append((1,dict(lead,detail={},kind='暂时失败重试',parent=lead['url'])))
                    if state in ('正文不足','发布日期不明','正文匹配不足'):
                        for link,label in links[:2]:
                            try:public_news.target(link)
                            except ValueError:continue
                            if key(link) in seen:continue
                            seen.add(key(link))
                            host=urlsplit(detail['resolved']).hostname
                            queue.append((0,dict(lead,url=link,kind=label,detail={},parent=detail['resolved'],same_host=host)))""")
pos=part.index('            prior=old')
part=part[:pos]+''.join('    '+line for line in part[pos:].splitlines(True))
part+="""            pending=[l for _,l in sorted(queue,key=lambda entry:entry[0])[:4]]
            if not pending:break
        for record in log:
            ref=references.get(key(record['url']))
            if record['status']=='发布日期不明' and ref:
                record['reference']=ref
"""
s=s[:i]+part+s[j:]
p.write_text(s)
p=Path('fulltext.py')
s=p.read_text().replace('import html','import article_extract\nimport html')
s=s.replace("        txt=pdf_lines((page.extract_text() or '').strip()[:12000])","""        try:original=(page.extract_text() or '').strip()[:12000]
        except Exception:original=''
        if len(original)<60 or pdf_noise(original):
            try:
                alt=(page.extract_text(extraction_mode='layout') or '').strip()[:12000]
                if not pdf_noise(alt) and (pdf_noise(original) or len(alt)>len(original)):original=alt
            except Exception:pass
        txt=pdf_lines(original)""")
s=s.replace("        return raw,r.geturl(),r.headers.get_content_type()","""        import public_news
        return public_news.unpack(raw,12000000),r.geturl(),r.headers.get_content_type()""")
s=s.replace("                text,extra=article(raw)","""                text,extra=article(raw)
                text,info=article_extract.extract(raw,link,text)
                if info.byline:d['article_author']=info.byline
                if info.site:d['article_site']=info.site
                if info.date:d.update(article_time=info.date,date_basis=info.basis)
                if len(text)<220 and not extra and info.links:
                    candidate=info.links[0][0]
                    if candidate not in choices and (reader or permitted(candidate)):choices.insert(0,candidate)""")
s=s.replace("                if stamp:d['article_time']=stamp[1]","                if stamp and not info.date:d['article_time']=stamp[1]")
s=s.replace("    for _ in range(3):","    tried=set()\n    for _ in range(3):").replace("        target=choices.pop(0)","        target=choices.pop(0)\n        if target in tried:continue\n        tried.add(target)")
p.write_text(s)
p=Path('news.py')
p.write_text(p.read_text().replace("        if d.get('article_site'):","        if d.get('article_author'):item['author']=d['article_author']\n        if d.get('date_basis'):item['date_basis']=d['date_basis']\n        if d.get('article_site'):"))
p=Path('public_news.py')
s=p.read_text().replace("        code,headers,raw=fetch(host,address,path,3000000)","        code,headers,raw=fetch(host,address,path,12000000 if path.split('?')[0].lower().endswith('.pdf') else 3000000)")
s=s.replace("        if code!=200:raise PermissionError()","        if code!=200:\n            from urllib.error import HTTPError\n            raise HTTPError(link,code,'HTTP',headers,None)")
p.write_text(s)
