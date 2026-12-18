"""Read public article URLs returned by discovery. No credentials, proxies, or private networks."""
import gzip,io,http.client,ipaddress,re,socket,ssl
from urllib.parse import urlsplit,urljoin,quote
from urllib.robotparser import RobotFileParser
import factlens.fetch.fulltext as fulltext

def target(link):
    if not isinstance(link,str) or not re.fullmatch(r'https?://[a-zA-Z0-9.-]+/[^\s\\]*',link):raise ValueError()
    parts=urlsplit(link)
    host=parts.hostname or ''
    if not re.fullmatch(r'(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,63}',host):raise ValueError()
    return host,quote(parts.path,safe='/%-._~!$&()*+,;=:@')+('?' + quote(parts.query,safe='&=%:+,/?') if parts.query else '')

def public_address(host):
    addresses=[ipaddress.ip_address(r[4][0]) for r in socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM)]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):raise ValueError()
    return str(addresses[0])

def unpack(raw,limit):
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError('size')
    return raw

def fetch(host,address,path,limit):
    connection=http.client.HTTPSConnection(host,timeout=7,context=ssl.create_default_context())
    # Connect to the checked address while keeping the original TLS name and Host header.
    connection._create_connection=lambda unused,timeout,*args:socket.create_connection((address,443),timeout)
    try:
        connection.request('GET',path,headers={'User-Agent':'FactLens/1.0 (local news research)','Accept-Encoding':'identity'})
        response=connection.getresponse()
        content=response.read(limit+1)
        if len(content)>limit:raise ValueError()
        return response.status,response.headers,unpack(content,limit)
    finally:connection.close()

def read(link):
    for _ in range(3):
        host,path=target(link)
        address=public_address(host)
        code,_,body=fetch(host,address,'/robots.txt',512000)
        if code==200:
            rules=RobotFileParser()
            rules.parse(body.decode('utf-8','ignore').splitlines())
            if not rules.can_fetch('FactLens','https://'+host+path):raise PermissionError()
        elif code not in (404,410):raise PermissionError()
        code,headers,raw=fetch(host,address,path,12000000 if path.split('?')[0].lower().endswith('.pdf') else 3000000)
        if code in (301,302,303,307,308):
            link=urljoin('https://'+host+path,headers['Location'])
            continue
        if code!=200:
            from urllib.error import HTTPError
            raise HTTPError(link,code,'HTTP',headers,None)
        kind=headers.get_content_type()
        if kind=='application/pdf' and raw.startswith(b'%PDF-'):return raw,'https://'+host+path,kind
        if kind in ('text/csv','text/tab-separated-values') and b'\x00' not in raw:return raw,'https://'+host+path,kind
        if kind!='text/html':raise PermissionError()
        if re.search(rb'(?i)"isAccessibleForFree"\s*:\s*"?false',raw):raise PermissionError()
        return raw,'https://'+host+path,'text/html'
    raise ValueError()
