from pathlib import Path
p=Path('research.py')
s=p.read_text().replace('def review(x,notify=print):', '''def audit_text(text,evidence,docs):
    quotes=[s for i,s in evidence]
    # Bibliographic dates are only exempt inside the exact cited title.
    for i,_ in evidence:
        title=docs[i]['title']
        text=text.replace('《'+title+'》','')
    flags=numeric_flags(text,quotes)
    warning=comparison_warning(text)
    checks=depth.validate(text,quotes)
    reasons=[c['detail'] for c in checks if not c['ok']]
    if flags:reasons.append('引文缺少数字 '+'、'.join(flags))
    if warning:reasons.append(warning)
    return reasons,checks


def repair(para,docs,decision,why):
    body=para['body']
    errors,checks=audit_text(body,para['e'],docs)
    removed=[]
    if decision in ('排除','移入附录'):return decision,why,checks,removed
    if errors:
        # Never move a number across sources. Keep only self-contained checked sentences.
        parts=re.split(r'(?<=[。！？])',body)
        good=[]
        for part in parts:
            if not part:continue
            if audit_text(part,para['e'],docs)[0] or (removed and re.match('因此|所以|这|由此|上述|因而|据此|其|可见|相当于',part.strip())):
                removed.append(part)
            else:good.append(part)
        short=''.join(good).strip()
        why=' / '.join(errors)
        if not removed or len(short)<12 or decision=='未复核' or audit_text(short,para['e'],docs)[0]:
            return '待核对',why,checks,[]
        para.update(body=short,text=short)
        return '收窄','仅移除未通过检查的句子 · '+why,checks,removed
    if para['text'] not in body and audit_text(para['text'],para['e'],docs)[0]:
        para['text']=body
        why+=' · 以正文替换含未核实数字的摘要'
    return decision,why,checks,removed


def review(x,notify=print,prechecked=None):''')
s=s.replace('    checks={};notes=x[\'notes\']\n    if drafts:',"""    checks=prechecked or {};notes=x['notes']
    longform=bool(x.get('formatVersion'))
    if drafts and prechecked is None:""")
s=s.replace("if decision not in ('保留','收窄','排除')","if decision not in ('保留','收窄','排除','移入附录')")
s=s.replace("            original=para['text']", """            original=para['text']
            candidate=para['body']
            if decision=='移入附录':
                s['missing']=' '.join(filter(None,[s['missing'],candidate]))""")
a=s.index('            flags=numeric_flags(')
b=s.index('            if not keep:continue',a)
s=s[:a]+"""            decision,why,calculations,removed=repair(para,docs,decision,why)
            keep=decision not in ('排除','待核对','移入附录')
            audit.append(dict(calculations=calculations,removed=removed,beforeEdit=para.get('beforeEdit'),candidate=candidate,decision=decision,reason=why,original=original,question=s['index'],e=para['e'],
                              row=len(rows) if keep else None))
"""+s[b:]
s=s.replace("if paragraphs:chapters.append([question['question'],paragraphs])","if paragraphs:chapters.append([question.get('title') or question['question'],paragraphs])")
s=s.replace('if len(chapters)>1 and not all','if not longform and len(chapters)>1 and not all')
s=s.replace("    x.update(chapters=chapters", """    if longform and chapters:
        intro=any(r.get('part')=='intro' for r in rows)
        if not intro:notes.append('摘要未通过检查或未能生成')
        if intro and len(chapters)==len(sections) and '未复核' not in stats['decisions']:
            edition='豆包 · 专题研究'
        else:edition='部分报告 · 请核对缺失章节或审稿记录'
    x.update(chapters=chapters""")
p.write_text(s)
p=Path('jobs.py')
s=p.read_text().replace('import research','import report').replace("(x.get('questions') or [])[:4]","(x.get('questions') or [])[:report.MAX_CHAPTERS]").replace('def execute(uid,q,search):','def execute(uid,q,search,fixed=None):')
a=s.index('        x=research.gather')
b=s.index("        x['time']",a)
s=s[:a]+"""        x=report.run(q,search,notify,lambda item:remember(uid,item),fixed)
"""+s[b:]
s=s.replace('def submit(q,search):','def submit(q,search,fixed=None):\n    fixed=report.validate_outline(fixed)').replace('args=(uid,q,search)','args=(uid,q,search,fixed)')
p.write_text(s)
p=Path('app.py')
s=p.read_text().replace('import reader,ark,jobs,research','import reader,ark,jobs,report').replace('return research.review(research.compose(research.gather(q,search)))',"return report.run(q,search,fixed=b.get('outline'))")
s=s.replace("            if self.path=='/jobs':\n                q=data", "            if self.path in ('/jobs','/outline'):\n                q=data").replace("                return self.reply(jobs.submit(q,search))","""                if self.path=='/outline':
                    return self.reply(report.outline(q))
                return self.reply(jobs.submit(q,search,data.get('outline')))""")
p.write_text(s)
