"""Freddy SEO Webmaster Centre: bounded read-only public HTML audit.

No cookies, credentials, JavaScript execution, private IP access or automatic changes.
"""
import collections, datetime, hashlib, http.client, ipaddress, json, re, socket, ssl, threading, time, unicodedata
import urllib.parse as u
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree
AGENT='FreddySEO'
MAX_BODY=750_000
MAX_PAGES=100
MAX_REQUESTS=180
MAX_SECONDS=480
BLOCK_PATH=re.compile(r'(?i)(?:^|/)(?:wp-admin|wp-login(?:\.php)?|wp-json|xmlrpc\.php|admin|login|logout|log-out|signout|checkout|cart|my-account|account|unsubscribe|delete|remove|api|feed)(?:/|$)')
FILE_EXT=re.compile(r'\.(?:pdf|zip|gz|png|jpe?g|gif|webp|svg|ico|mp[34]|css|js|woff2?|xml|json|docx?|xlsx?|stl|3mf|exe|dmg|run)$',re.I)
class AuditError(Exception):pass
class Stopped(AuditError):pass

def normalize(raw,base=None,allow_xml=False):
    if not isinstance(raw,str) or not raw.strip() or len(raw)>1600 or re.search(r'[\x00-\x20\x7f\\]',raw.strip()):raise AuditError('Enter a valid public website URL.')
    raw=raw.strip()
    if base:raw=u.urljoin(base,raw)
    elif '://' not in raw:raw='https://'+raw
    try:
        p=u.urlsplit(raw)
        host=p.hostname
        if p.scheme not in ('http','https') or not host or p.username or p.password or p.port not in (None,80 if p.scheme=='http' else 443):raise ValueError()
        host=host.rstrip('.').encode('idna').decode('ascii').lower()
        if not re.fullmatch(r'[a-z0-9.-]+',host) or '.' not in host or host.endswith(('.local','.internal','.localhost')):raise ValueError()
        try:ipaddress.ip_address(host);raise AuditError('Only public domain names are allowed.')
        except ValueError:pass
        # Queries and potentially state-changing/private routes are deliberately excluded.
        if p.query:raise AuditError('URLs with query parameters are not audited.')
        path=p.path or '/'
        decoded=u.unquote(u.unquote(path))
        if re.search(r'[\x00-\x1f\x7f\\?;]',decoded) or BLOCK_PATH.search(decoded):raise AuditError('Account, admin and potentially changing routes are excluded.')
        if not allow_xml and FILE_EXT.search(decoded):raise AuditError('Choose an HTML page, not a downloadable file.')
        safe_path=u.quote(path,safe="/%:@!$&'()*+,;=-._~")
        return u.urlunsplit((p.scheme,host,safe_path,'',''))
    except (ValueError,UnicodeError):raise AuditError('Use a public HTTP or HTTPS domain, with no credentials or custom port.') from None

def same_site(a,b):
    return u.urlsplit(a).hostname.removeprefix('www.')==u.urlsplit(b).hostname.removeprefix('www.')
def public_ips(host,port):
    try:rows=socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
    except OSError:raise AuditError('DNS lookup failed.') from None
    ips=[]
    for row in rows:
        ip=ipaddress.ip_address(row[4][0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or (getattr(ip,'ipv4_mapped',None) and not ip.ipv4_mapped.is_global):raise AuditError('Private or reserved network addresses are not allowed.')
        if str(ip) not in ips:ips.append(str(ip))
    if not ips:raise AuditError('No public DNS address.')
    return ips

def origin(url):
    p=u.urlsplit(url);return p.scheme+'://'+p.netloc

class Fetcher:
    def __init__(self,root,stop):
        self.root=root;self.stop=stop;self.deadline=time.monotonic()+MAX_SECONDS;self.count=0;self.last=0
    def check(self):
        if self.stop.is_set():raise Stopped('Audit stopped.')
        if time.monotonic()>self.deadline or self.count>=MAX_REQUESTS:raise Stopped('Audit time/request limit reached.')
    def one(self,url,delay=1):
        self.check()
        if not same_site(self.root,url):raise AuditError('External redirect or link skipped.')
        wait=max(0,self.last+delay-time.monotonic())
        if self.stop.wait(wait):raise Stopped('Audit stopped.')
        self.check();p=u.urlsplit(url);port=443 if p.scheme=='https' else 80
        ips=public_ips(p.hostname,port)
        # Pin the resolved, validated public IP while retaining the original Host and TLS SNI.
        # This avoids DNS-rebinding and skips environment HTTP proxies.
        ip=ips[0]
        conn=http.client.HTTPSConnection(p.hostname,port,timeout=6,context=ssl.create_default_context()) if port==443 else http.client.HTTPConnection(p.hostname,port,timeout=6)
        conn._create_connection=lambda address,timeout=6,source_address=None:socket.create_connection((ip,port),timeout=timeout,source_address=source_address)
        started=time.monotonic();self.count+=1
        try:
            conn.request('GET',p.path or '/',headers={'User-Agent':'FreddySEO/1.0 (read-only website audit)','Accept':'text/html,application/xhtml+xml,text/plain,application/xml,text/xml;q=0.8','Accept-Encoding':'identity','Connection':'close'})
            r=conn.getresponse();headers={k.lower():v for k,v in r.getheaders()};ms=int((time.monotonic()-started)*1000)
            body=b'';truncated=False
            if r.status not in (301,302,303,307,308) and 200<=r.status<300 and (not headers.get('content-type') or any(x in headers.get('content-type','').lower() for x in ('html','xml','text/plain'))):
                # Read only bounded text. Do not follow downloads.
                while len(body)<=MAX_BODY:
                    self.check();chunk=r.read(min(32768,MAX_BODY+1-len(body)))
                    if not chunk:break
                    body+=chunk
                truncated=len(body)>MAX_BODY;body=body[:MAX_BODY]
                if headers.get('content-encoding','identity').lower() not in ('','identity'):raise AuditError('Compressed response not supported by this bounded audit.')
            return {'url':url,'status':r.status,'headers':headers,'body':body,'ms':ms,'truncated':truncated}
        except (OSError,http.client.HTTPException,ValueError):raise AuditError('HTTP/TLS connection failed or timed out.') from None
        finally:conn.close();self.last=time.monotonic()
    def get(self,url,allowed=None,delay=1,allow_xml=False):
        redirects=[]
        for _ in range(4):
            if allowed and not allowed(url):raise AuditError('Blocked by robots.txt or crawl policy.')
            item=self.one(url,delay)
            if item['status'] not in (301,302,303,307,308):
                item['redirects']=redirects;return item
            loc=item['headers'].get('location','')
            if not loc:raise AuditError('Redirect has no destination.')
            target=normalize(loc,url,allow_xml=allow_xml)
            if not same_site(self.root,target):raise AuditError('Redirect leaves the audited website.')
            if u.urlsplit(url).scheme=='https' and u.urlsplit(target).scheme!='https':raise AuditError('HTTPS redirect downgrades to HTTP.')
            redirects.append(url);url=target
        raise AuditError('Too many redirects.')

def decode(item):
    ct=item['headers'].get('content-type','')
    m=re.search(r'charset=([\w-]+)',ct,re.I)
    encoding=m[1] if m else 'utf-8'
    try:return item['body'].decode(encoding,errors='replace')
    except LookupError:return item['body'].decode('utf-8',errors='replace')

class Robots:
    def __init__(self,fetch):
        self.fetch=fetch;self.cache={};self.sitemaps=[]
    def rules(self,url):
        root=origin(url)
        if root in self.cache:return self.cache[root]
        r=self.fetch.get(root+'/robots.txt',allow_xml=True)
        if r['status'] in (404,410):
            rule=([],1,'not found')
        elif r['status']==200 and not r['truncated']:
            groups=[];agents=[];rules=[];delay=1;saw_rule=False
            for line in decode(r).splitlines()[:10000]:
                line=line.split('#',1)[0].strip()
                if ':' not in line:continue
                key,val=(x.strip() for x in line.split(':',1));key=key.lower()
                if key=='sitemap':
                    try:
                        sm=normalize(val,allow_xml=True)
                        if same_site(url,sm) and sm not in self.sitemaps:self.sitemaps.append(sm)
                    except AuditError:pass
                    continue
                if key=='user-agent':
                    if saw_rule:
                        groups.append((agents,rules,delay));agents=[];rules=[];delay=1;saw_rule=False
                    agents.append(val.lower())
                elif agents and key in ('disallow','allow','crawl-delay'):
                    saw_rule=True
                    if key=='crawl-delay':
                        try:delay=max(delay,float(val))
                        except ValueError:pass
                    elif val:
                        # Conservative disallow-only policy; never crawl when a rule matches.
                        if key=='disallow' and len(val)<=500:rules.append(val)
            if agents:groups.append((agents,rules,delay))
            match=[g for g in groups if any(a!='*' and a and a in AGENT.lower() for a in g[0])] or [g for g in groups if '*' in g[0]]
            rule=([pat for g in match for pat in g[1]],max([g[2] for g in match],default=1),'available')
        else:raise AuditError('Robots.txt unavailable or blocked; crawler stopped.')
        if rule[1]>5:raise AuditError('Site requests a crawl delay over five seconds; audit stopped.')
        self.cache[root]=rule;return rule
    def allowed(self,url):
        rules,delay,_=self.rules(url);path=u.urlsplit(url).path
        for pattern in rules:
            end=pattern.endswith('$')
            if end:pattern=pattern[:-1]
            expr='^'+re.escape(pattern).replace(r'\*','.*')+('$' if end else '')
            if re.search(expr,path) or re.search(expr,u.unquote(path)):return False
        if delay>1:
            self.fetch.last=max(self.fetch.last,time.monotonic()+delay-1)
        return True

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.title=[];self.in_title=False;self.h1=[];self.heading=None;self.meta={};self.canon=[];self.links=[];self.images=0;self.missing_alt=0;self.empty_alt=0;self.lang='';self.ld=[];self.ld_current=None;self.hreflang=0;self.mixed=0;self.skip=0;self.words=0
        self.headings=[];self.heading_level=None;self.body_text=[];self.main_text=[];self.in_main=0;self.in_body=False;self.in_head=False;self.title_count=0;self.img_dims=0;self.hreflangs=[];self.link_count=0;self.schema_micro=0;self.anchor_empty=0;self.anchor=None;self.anchor_img=False
    def handle_starttag(self,tag,attrs):
        a={k:(v or '') for k,v in attrs}
        if tag=='html':self.lang=a.get('lang','')[:50]
        if tag=='head':self.in_head=True
        if tag=='body':self.in_body=True
        if tag in ('main','article'):self.in_main+=1
        if tag=='title':self.in_title=True;self.title_count+=1
        if re.fullmatch(r'h[1-6]',tag):self.heading=[];self.heading_level=int(tag[1])
        if 'itemscope' in a:self.schema_micro+=1
        if tag=='meta':
            key=a.get('name',a.get('property','')).lower()
            if key and key not in self.meta:self.meta[key]=a.get('content','')[:1000]
        if tag=='link':
            rel=a.get('rel','').lower().split()
            if 'canonical' in rel:self.canon.append(a.get('href','')[:1600])
            if a.get('hreflang'):
                self.hreflang+=1
                if len(self.hreflangs)<50:self.hreflangs.append((a['hreflang'][:50],a.get('href','')[:1600]))
        if tag=='a' and a.get('href'):
            self.link_count+=1
            if len(self.links)<500:self.links.append(a['href'][:1600])
            self.anchor=[] if not a.get('aria-label') else [a['aria-label']];self.anchor_img=False
        if tag=='img':
            self.images+=1
            if not a.get('width') or not a.get('height'):self.img_dims+=1
            if self.anchor is not None and a.get('alt','').strip():self.anchor_img=True
            if 'alt' not in a:self.missing_alt+=1
            elif not a['alt'].strip():self.empty_alt+=1
        if tag in ('script','style','noscript'):self.skip+=1
        if tag=='script' and a.get('type','').lower()=='application/ld+json':self.ld_current=[]
        if tag in ('img','script','iframe','audio','video','source') and a.get('src','').startswith('http://'):self.mixed+=1
        if tag=='link' and 'stylesheet' in a.get('rel','') and a.get('href','').startswith('http://'):self.mixed+=1
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if tag=='head':self.in_head=False
        if tag=='body':self.in_body=False
        if tag in ('main','article'):self.in_main=max(0,self.in_main-1)
        if re.fullmatch(r'h[1-6]',tag) and self.heading is not None:
            h=' '.join(' '.join(self.heading).split())[:300]
            if len(self.headings)<100:self.headings.append((self.heading_level,h))
            if self.heading_level==1:self.h1.append(h)
            self.heading=None;self.heading_level=None
        if tag=='a' and self.anchor is not None:
            if not ''.join(self.anchor).strip() and not self.anchor_img:self.anchor_empty+=1
            self.anchor=None
        if tag in ('script','style','noscript'):self.skip=max(0,self.skip-1)
        if tag=='script' and self.ld_current is not None:self.ld.append(''.join(self.ld_current));self.ld_current=None
    def handle_data(self,data):
        if self.in_title:self.title.append(data[:1000])
        if self.heading is not None:self.heading.append(data[:300])
        if self.ld_current is not None and len(self.ld_current)<100:self.ld_current.append(data[:50000])
        if not self.skip and not self.in_title and not self.in_head:
            self.words+=len(re.findall(r'\b\w+\b',data))
            if self.in_body and len(self.body_text)<12000:self.body_text.append(data)
            if self.in_main and len(self.main_text)<12000:self.main_text.append(data)
            if self.anchor is not None and len(self.anchor)<100:self.anchor.append(data)
def words(s):return re.findall(r"[^\W_]+",unicodedata.normalize('NFKC',s).casefold(),re.UNICODE)
def phrase_count(haystack,needle):
    phrase=' '.join(words(needle))
    if not phrase:return 0
    return len(re.findall(r'(?<!\w)'+re.escape(phrase)+r'(?!\w)',haystack))
def parse_keywords(raw):
    if not isinstance(raw,str) or len(raw)>2500:raise AuditError('Enter up to 20 keywords or phrases.')
    found=[]
    for line in re.split(r'[,\n;]+',raw):
        text=' '.join(line.split())[:100]
        if words(text) and ' '.join(words(text)) not in {' '.join(words(x)) for x in found}:found.append(text)
    if len(found)>20:raise AuditError('Enter at most 20 unique phrases.')
    return found
STOPWORDS=set('the and for with from that this your you our are have not can will all one out more about home page click read get use has was been into also who when where what how there here privacy terms contact copyright rights reserved menu search account sign log cart shop skip content'.split())
def phrases(tokens):
    count=collections.Counter()
    for i in range(len(tokens)-1):
        a,b=tokens[i:i+2]
        if len(a)>2 and len(b)>2 and a not in STOPWORDS and b not in STOPWORDS and not (a.isdigit() or b.isdigit()):count[a+' '+b]+=1
    return count.most_common(18)
def audit_page(item,root,keywords=()):
    url=item['url'];headers=item['headers'];status=item['status'];issues=[]
    result={'url':url,'status':status,'ms':item['ms'],'bytes':len(item['body']),'redirects':item.get('redirects',[]),'issues':issues}
    def issue(level,name,fix):issues.append({'level':level,'check':name,'fix':fix})
    if status!=200:
        issue('high','HTTP '+str(status),'Confirm the URL, fix broken links or review access restrictions.');return result,[]
    if 'html' not in headers.get('content-type','').lower():
        issue('info','Not HTML','This auditor analyses HTML only.');return result,[]
    if item['truncated']:issue('medium','HTML sample truncated','Review full HTML separately; audit reads up to 750 KB.')
    p=PageParser();p.feed(decode(item));title=' '.join(' '.join(p.title).split())[:300];desc=p.meta.get('description','').strip()
    canon=p.canon[0] if p.canon else '';robots=(p.meta.get('robots','')+' '+p.meta.get('googlebot','')+' '+headers.get('x-robots-tag','')).strip()
    valid_ld=0;schema=set()
    def schema_types(value,depth=0):
        if depth>12:return
        if isinstance(value,list):
            for x in value[:100]:schema_types(x,depth+1)
        elif isinstance(value,dict):
            types=value.get('@type',[])
            if isinstance(types,str):types=[types]
            if isinstance(types,list):
                for t in types[:20]:
                    if isinstance(t,str):schema.add(t[:80])
            for x in list(value.values())[:100]:
                if isinstance(x,(dict,list)):schema_types(x,depth+1)
    for raw in p.ld[:30]:
        try:
            value=json.loads(raw)
            if isinstance(value,(dict,list)):valid_ld+=1;schema_types(value)
        except (ValueError,TypeError):pass
    internal=set();external=0
    for link in p.links:
        if link.startswith(('#','mailto:','tel:','javascript:','data:')):continue
        try:
            n=normalize(link,url)
            if same_site(root,n):internal.add(n)
            else:external+=1
        except AuditError:pass
    if not title:issue('high','Missing title','Add a unique, descriptive HTML title.')
    elif len(title)>70:issue('info','Long title','Review readability and concise title wording; no fixed Google character limit.')
    if not desc:issue('medium','Missing meta description','Write an accurate, compelling description for this page.')
    elif len(desc)>180:issue('info','Long description','Review concise snippet wording; Google may rewrite snippets.')
    if not p.h1:issue('medium','Missing H1','Use a meaningful main heading.')
    elif len(p.h1)>1:issue('info','Multiple H1 headings','Review heading hierarchy for readability.')
    if not canon:issue('info','No canonical tag','Consider self-referencing canonical where appropriate, especially duplicates.')
    elif len(p.canon)>1:issue('high','Multiple canonicals','Use one unambiguous canonical URL.')
    else:
        try:
            if normalize(canon,url)!=normalize(url):issue('info','Canonical differs','Confirm the intended canonical target.')
        except AuditError:issue('medium','Canonical needs review','Check canonical validity and target.')
    if re.search(r'(?<![\w-])(?:noindex|none)(?![\w-])',robots.lower()):issue('high','Noindex directive','Confirm this page is intentionally excluded; do not remove indiscriminately.')
    if not p.meta.get('viewport'):issue('medium','No viewport declaration','Review responsive mobile layout.')
    if not p.lang:issue('info','Missing HTML language','Declare the correct page language.')
    if p.missing_alt:issue('medium',f'{p.missing_alt} images missing alt attribute','Add meaningful text to informative images; decorative images may intentionally use empty alt.')
    if p.mixed and url.startswith('https:'):issue('high','HTTP assets on HTTPS page','Use HTTPS for external assets to avoid mixed-content errors.')
    if not valid_ld:issue('info','No valid JSON-LD found','Consider relevant structured data; not required for every page.')
    if len(p.ld)>valid_ld:issue('medium','Invalid or unparsed JSON-LD','Check JSON syntax and eligibility with Google Rich Results Test.')
    if not p.meta.get('og:title'):issue('info','No Open Graph title','Add social-sharing metadata where useful.')
    if not url.startswith('https:'):issue('high','HTTP page','Use HTTPS with a valid certificate and correct redirects.')
    if item['ms']>1800:issue('info','Slow initial response','Investigate server caching and response time. This is not a Core Web Vitals measurement.')
    if p.title_count>1:issue('medium','Multiple title elements','Keep one descriptive title element in the head.')
    if any(b[0]>a[0]+1 for a,b in zip(p.headings,p.headings[1:])):issue('info','Heading level skipped','Review semantic heading hierarchy for accessibility; not a ranking requirement.')
    if p.img_dims:issue('info',f'{p.img_dims} images lack explicit width or height','Review aspect-ratio or dimensions to reduce layout shifts; CSS may already reserve space.')
    if p.anchor_empty:issue('medium',f'{p.anchor_empty} links lack visible text or an image label','Check accessible link names; add descriptive anchor text or labels.')
    if p.link_count>500:issue('info','Internal link sample limited','Only the first 500 links on this page are considered.')
    if p.meta.get('og:title') and not p.meta.get('og:image'):issue('info','Open Graph image missing','Set an appropriate share preview image if needed.')
    if p.hreflang and any(not lang.strip() or not href.strip() for lang,href in p.hreflangs):issue('medium','Incomplete hreflang','Review alternate language declarations.')
    text=' '.join(p.main_text) if p.main_text else ' '.join(p.body_text)
    tokens=words(text)[:100000];normalized=' '.join(tokens)
    # Saved evidence is derived only; no raw HTML or text snapshots.
    fingerprint=hashlib.sha256(normalized.encode()).hexdigest() if len(tokens)>=50 and not item['truncated'] else None
    fields={'title':' '.join(words(title)),'description':' '.join(words(desc)),'headings':' '.join(words(' '.join(h for _,h in p.headings))),
            'url':' '.join(words(u.unquote(u.urlsplit(url).path))),'body':normalized}
    coverage=[{'keyword':k,**{name:phrase_count(v,k) for name,v in fields.items()}} for k in keywords]
    directives=re.findall(r'[a-z][a-z-]+',robots.casefold())
    canonical_target=None
    if canon:
        try:canonical_target=normalize(canon,url)
        except AuditError:pass
    result.update({'headings':[{'level':n,'text':h} for n,h in p.headings[:25]],'schema_types':sorted(schema)[:30],
        'content_fingerprint':fingerprint,'content_words':len(tokens),'content_scope':'main/article' if p.main_text else 'body',
        'keyword_coverage':coverage,'observed_phrases':phrases(tokens), 'link_sample':len(p.links),'canonical_target':canonical_target,
        'indexability':'noindex' if 'noindex' in directives or 'none' in directives else 'canonical elsewhere' if canonical_target and canonical_target!=url else 'potentially indexable',
        'cache_control':headers.get('cache-control','')[:180],'image_dimensions_missing':p.img_dims,'schema_microdata':p.schema_micro,
        'headers':{'x_robots_tag':headers.get('x-robots-tag','')[:500],'content_type':headers.get('content-type','')[:150]}})
    result.update({'title':title,'description':desc[:500],'h1':p.h1[:5],'canonical':canon,'robots':robots[:500],'lang':p.lang,'viewport':bool(p.meta.get('viewport')),'word_sample':p.words,'images':p.images,'missing_alt':p.missing_alt,'empty_alt':p.empty_alt,'jsonld_valid':valid_ld,'hreflang':p.hreflang,'internal_links':len(internal),'external_links_sample':external})
    return result,sorted(internal)

def sitemap_probe(fetch,robots,url,deep=False):
    targets=collections.deque(robots.sitemaps[:5] or [origin(url)+'/sitemap.xml'])
    target=targets[0];seen=set();urls=[];urlset=set();files=[];result={'url':target,'declared':bool(robots.sitemaps),'count':None}
    while targets and len(seen)<(8 if deep else 1):
        target=targets.popleft()
        if target in seen:continue
        seen.add(target)
        try:
            r=fetch.get(target,allow_xml=True,allowed=robots.allowed)
            row={'url':r['url'],'status':r['status'],'count':None}
            if not files:result.update(row)
            files.append(row)
            if r['status'] in (401,403,429,503) or r['headers'].get('cf-mitigated')=='challenge':
                result['restricted']=True;break
            if r['status']!=200 or r['truncated']:row['note']='Sitemap unavailable or exceeds the sample limit.';continue
            if b'<!DOCTYPE' in r['body'].upper() or b'<!ENTITY' in r['body'].upper():row['note']='Unsafe XML declarations; skipped.';continue
            try:tree=ElementTree.fromstring(r['body'])
            except (ElementTree.ParseError,ValueError):row['note']='Not a valid XML sitemap.';continue
            kind=tree.tag.split('}')[-1];row['kind']=kind
            locations=[e.text.strip() for parent in tree if parent.tag.split('}')[-1] in ('url','sitemap') for e in parent if e.tag.split('}')[-1]=='loc' and e.text]
            row['count']=len(locations)
            if len(files)==1:result.update(row)
            for loc in locations[:5000]:
                try:n=normalize(loc,allow_xml=kind=='sitemapindex')
                except AuditError:continue
                if not same_site(url,n):continue
                if kind=='sitemapindex':
                    if deep and n not in seen and n not in targets and len(targets)<30:targets.append(n)
                elif kind=='urlset' and n not in urlset and len(urls)<2000:urlset.add(n);urls.append(n)
        except Stopped:raise
        except AuditError as e:
            if not files:result['note']=str(e)
            files.append({'url':target,'note':str(e)})
    result.update({'files':files,'discovered_urls':len(urls),'sample_urls':urls[:2000],'bounded':bool(targets) or len(urls)>=2000})
    return result

def summarize(pages,graph,sitemap,keywords):
    def add(row,level,check,fix):row['issues'].append({'level':level,'check':check,'fix':fix})
    by_url={p['url']:p for p in pages}
    aliases={a:p for p in pages for a in p.get('redirects',[])}
    inbound=collections.defaultdict(set)
    for source,links in graph.items():
        for link in links:inbound[link].add(source)
    sitemap_urls=set((sitemap or {}).get('sample_urls',[]))
    for row in pages:
        url=row['url'];row['incoming_sample']=len(inbound[url]);row['in_sitemap_sample']=url in sitemap_urls if sitemap_urls else None
        broken=[];redirected=[]
        for link in graph.get(url,[]):
            dest=by_url.get(link) or aliases.get(link)
            if dest and dest.get('status') in (404,410):broken.append(link)
            if link in aliases:redirected.append(link)
        row['broken_links']=broken[:30];row['redirect_links']=redirected[:30]
        if broken:add(row,'high',f'{len(broken)} internal links return 404/410','Update or remove links: '+', '.join(broken[:5]))
        if redirected:add(row,'medium',f'{len(redirected)} internal links redirect','Link directly to the final URL when appropriate: '+', '.join(redirected[:5]))
        canon=row.get('canonical_target')
        if canon:
            dest=by_url.get(canon) or aliases.get(canon)
            if dest and dest.get('status') in (404,410):add(row,'high','Canonical target returns 404/410','Select a reachable canonical target: '+canon)
            elif dest and dest.get('indexability')=='noindex' and canon!=url:add(row,'high','Canonical target has noindex','Review conflicting canonical/noindex directives: '+canon)
        if row.get('in_sitemap_sample') and row.get('indexability') in ('noindex','canonical elsewhere'):add(row,'medium','Sitemap URL is not self-indexable','Review whether this URL belongs in the sitemap.')
        if row.get('in_sitemap_sample') and row.get('status') in (404,410):add(row,'high','Broken URL in sampled sitemap','Remove obsolete entries or restore the correct page.')
        if row.get('title') and row.get('in_sitemap_sample') and not inbound[url] and url!=pages[0]['url']:add(row,'info','No incoming links in audited sample','Check internal discoverability; this is not proof the page is orphaned.')
    fingerprints=collections.defaultdict(list)
    for p in pages:
        if p.get('content_fingerprint'):fingerprints[p['content_fingerprint']].append(p)
    for group in fingerprints.values():
        if len(group)>1:
            for p in group:add(p,'medium','Exact matching sampled content', 'Compare with '+', '.join(x['url'] for x in group if x is not p)[:500]+'; consolidate or clarify distinct pages if appropriate.')
    groups={}
    for p in pages:
        for i in p['issues']:
            key=(i['level'],i['check'])
            group=groups.setdefault(key,{'level':key[0],'check':key[1],'count':0,'examples':[]})
            group['count']+=1
            if len(group['examples'])<3:group['examples'].append(p['url'])
    priorities=sorted(groups.values(),key=lambda x:({'high':0,'medium':1,'info':2}.get(x['level'],3),-x['count'],x['check']))
    keyword_map=[]
    for k in keywords:
        ranked=[]
        for p in pages:
            for c in p.get('keyword_coverage',[]):
                if c['keyword']==k and any(c.get(f) for f in ('title','description','headings','url','body')):
                    fit=sum(bool(c[f])*w for f,w in [('title',3),('headings',2),('description',1),('url',1),('body',1)])
                    ranked.append({'url':p['url'],'fit':fit,**{f:c[f] for f in ('title','description','headings','url','body')}})
        ranked.sort(key=lambda x:-x['fit'])
        keyword_map.append({'keyword':k,'matched_pages':len(ranked),'pages':ranked[:8]})
    counts=collections.Counter()
    for p in pages:
        for ph,n in p.get('observed_phrases',[]):counts[ph]+=n
    return {'priorities':priorities[:100],'keywords':keyword_map,'observed_phrases':counts.most_common(50),'checked_pages':sum(p.get('status') is not None for p in pages),'html_pages':sum('title' in p for p in pages)}

class Studio:
    def __init__(self,data):
        self.data=Path(data);self.lock=threading.RLock();self.stop=threading.Event();self.job={'state':'idle'}
        try:
            j=json.loads((self.data/'seo-last-report.json').read_text());self.job=j if isinstance(j,dict) and j.get('state') in ('complete','stopped','error') else self.job
        except (OSError,ValueError):pass
    def action(self,action,b):
        with self.lock:
            if action=='status':return json.loads(json.dumps(self.job))
            if action=='stop':self.stop.set();return {'ok':True}
            if action=='clear':
                if self.job.get('state')=='running':raise AuditError('Stop the audit first.')
                (self.data/'seo-last-report.json').unlink(missing_ok=True);self.job={'state':'idle'};return self.job
            if action!='start':raise AuditError('Unknown SEO action.')
            if self.job.get('state')=='running':raise AuditError('An audit is already running.')
            url=normalize(b.get('url'));limit=b.get('limit',1)
            if type(limit) is not int or not 1<=limit<=MAX_PAGES:raise AuditError('Choose 1–100 pages.')
            keywords=parse_keywords(b.get('keywords',''))
            deep=b.get('sitemap',False) is True
            previous=self.job if self.job.get('root')==url else None
            if b.get('confirm') is not True:raise AuditError('Confirm the bounded public website audit.')
            self.stop=threading.Event();self.job={'state':'running','root':url,'limit':limit,'pages':[],'notes':[],'keywords':keywords,'deep_sitemap':deep,'started':datetime.datetime.now(datetime.timezone.utc).isoformat(),'message':'Checking robots.txt…'}
            threading.Thread(target=self.run,args=(url,limit,keywords,deep,previous),daemon=True).start();return json.loads(json.dumps(self.job))
    def run(self,url,limit,keywords=(),deep=False,previous=None):
        fetch=Fetcher(url,self.stop);robots=Robots(fetch);seen=set();queue=collections.deque([url]);seed=collections.deque();pages=[];notes=[];state='complete';sitemap=None;graph={}
        queued={url}
        try:
            while (queue or seed) and len(pages)<limit:
                fetch.check();target=(seed if seed and (not queue or len(pages)%2==0) else queue).popleft()
                if target in seen:continue
                seen.add(target)
                with self.lock:self.job['message']='Checking '+target
                try:
                    item=fetch.get(target,allowed=robots.allowed)
                    seen.add(item['url'])
                    existing=next((p for p in pages if p['url']==item['url']),None)
                    if existing:
                        existing['redirects']=list(dict.fromkeys(existing.get('redirects',[])+item.get('redirects',[])))
                        continue
                    if item['headers'].get('cf-mitigated')=='challenge':
                        row={'url':item['url'],'status':item['status'],'issues':[{'level':'info','check':'Challenge page, not audited','fix':'Site requested a challenge; use an authorised manual check.'}]};links=[]
                    else:row,links=audit_page(item,url,keywords)
                    graph[row['url']]=links
                    pages.append(row)
                    if item['status'] in (429,503,401,403) or item['headers'].get('cf-mitigated')=='challenge':
                        notes.append('Site requested access/rate restriction; stopped without bypassing.');state='stopped';break
                    if len(pages)==1 and limit>1:
                        sitemap=sitemap_probe(fetch,robots,item['url'],deep)
                        if deep:
                            for link in sitemap.get('sample_urls',[]):
                                if link not in seen and link not in queued:
                                    seed.append(link);queued.add(link)
                        if sitemap.get('restricted') or sitemap.get('status') in (429,503,401,403):
                            notes.append('Sitemap request restricted; stopped to respect the site.');state='stopped';break
                    for link in links:
                        if link not in seen and link not in queued and len(queue)<1500:queue.append(link);queued.add(link)
                except Stopped:raise
                except AuditError as e:
                    pages.append({'url':target,'status':None,'issues':[{'level':'info','check':'Not audited','fix':str(e)}]})
                    if len(pages)==1:notes.append(str(e));state='stopped';break
                with self.lock:self.job['pages']=json.loads(json.dumps(pages));self.job['message']=f'{len(pages)} page(s) audited'
            if len(pages)==1 and state=='complete' and sitemap is None:
                sitemap=sitemap_probe(fetch,robots,pages[0]['url'],deep)
                if sitemap.get('restricted'):
                    state='stopped';notes.append('Sitemap request restricted; stopped to respect the site.')
            if state=='complete' and (queue or seed) and len(pages)>=limit:notes.append('Requested crawl limit reached; other discovered URLs were not all checked.')
        except Stopped as e:notes.append(str(e));state='stopped'
        except Exception:notes.append('Unexpected local audit error.');state='error'
        for key,label in [('title','Duplicate title within audited sample'),('description','Duplicate meta description within audited sample')]:
            counts=collections.Counter(p.get(key,'').strip().lower() for p in pages if p.get(key))
            for row in pages:
                if row.get(key) and counts[row[key].strip().lower()]>1:row['issues'].append({'level':'medium','check':label,'fix':'Review whether the pages serve distinct search intent; differentiate metadata where appropriate.'})
        extra=summarize(pages,graph,sitemap,keywords)
        # Compare identical checked URLs only, so changed crawl scope cannot fake improvement.
        if previous and previous.get('state')=='complete':
            before={p['url']:p for p in previous.get('pages',[]) if p.get('status') is not None}
            comparable=[p for p in pages if p['url'] in before and p.get('status') is not None]
            if comparable:
                def counts(rows):return sum(i['level']=='high' for p in rows for i in p.get('issues',[]))
                extra['comparison']={'matched_urls':len(comparable),'previous_high':counts(before[p['url']] for p in comparable),'current_high':counts(comparable),'previous_date':previous.get('finished')}
        if sitemap:sitemap.pop('sample_urls',None)
        with self.lock:
            self.job.update({**extra,'state':state,'pages':pages,'notes':notes,'sitemap':sitemap,'robots':{k:r[2] for k,r in robots.cache.items()},'requests':fetch.count,'finished':datetime.datetime.now(datetime.timezone.utc).isoformat(),'message':'Audit '+state})
            # Keep only a single report; do not save fetched HTML or private credentials.
            try:
                import tempfile,os
                self.data.mkdir(parents=True,exist_ok=True)
                fd,name=tempfile.mkstemp(prefix='seo-report-',dir=self.data)
                with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(self.job,f,ensure_ascii=False)
                os.replace(name,self.data/'seo-last-report.json')
            except OSError:pass
