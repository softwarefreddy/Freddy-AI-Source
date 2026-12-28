"""Optional read-only YouTube Data API song lookup; no browser scraping or media downloads."""
import html, json, re, unicodedata, urllib.parse, urllib.request, urllib.error
KEY_RE=re.compile(r'[A-Za-z0-9_-]{20,120}\Z')
ID_RE=re.compile(r'[A-Za-z0-9_-]{11}\Z')
URL='https://youtube.googleapis.com/youtube/v3/search'
class LookupError(Exception):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise LookupError('YouTube redirected the API request. Search results are available instead.')

def normalize(s):
    s=unicodedata.normalize('NFKD',html.unescape(str(s)).casefold())
    return ' '.join(re.findall(r'[^\W_]+',''.join(c for c in s if not unicodedata.combining(c))))
def tokens(s):return set(normalize(s).split())

def select_match(query,items):
    q=normalize(query); parts=re.split(r'\s+by\s+',q,maxsplit=1)
    title=parts[0]; artist=parts[1] if len(parts)==2 else ''
    title_tokens=tokens(title);artist_tokens=tokens(artist)
    special={'cover','karaoke','reaction','tutorial','instrumental','remix','live','nightcore','sped','slowed','parody'}
    scored=[]
    for index,item in enumerate(items):
        t=normalize(item['title']); c=normalize(item['channel'])
        if not title_tokens or not title_tokens.issubset(tokens(t)):continue
        if artist_tokens and not artist_tokens.issubset(tokens(t+' '+c)):continue
        if (tokens(t)&special)-tokens(q):continue
        official=('official audio' in t or 'official music video' in t or c.endswith(' topic') or (artist and c==artist))
        score=(5 if official else 0)+(4 if title==t else 0)+(2 if artist else 0)
        scored.append((score,-index,item,official))
    if not scored:return None
    scored.sort(key=lambda x:(x[0],x[1]),reverse=True);best=scored[0]
    if artist:return best[2] if best[0]>=2 else None
    # Without the artist, repeated titles are genuinely ambiguous. A single distinct
    # matching channel with an official/Topic result may be opened automatically.
    channels={normalize(x[2]['channel']).removesuffix(' topic') for x in scored}
    return best[2] if len(channels)==1 and (best[3] or best[0]>=4) else None

def lookup(query,key,opener=None):
    if not isinstance(query,str) or not query.strip() or len(query)>250 or re.search(r'[\x00-\x1f\x7f]',query):
        raise LookupError('Enter a song title of 1–250 characters.')
    if not isinstance(key,str) or not KEY_RE.fullmatch(key):raise LookupError('Configure a YouTube Data API key first.')
    params={'part':'snippet','type':'video','videoCategoryId':'10','maxResults':'5','order':'relevance','regionCode':'CA','q':query.strip(),'fields':'items(id/videoId,snippet(title,channelTitle))'}
    req=urllib.request.Request(URL+'?'+urllib.parse.urlencode(params),headers={'X-Goog-Api-Key':key,'Accept':'application/json'})
    try:
        with (opener or urllib.request.build_opener(NoRedirect())).open(req,timeout=8) as response:
            raw=response.read(300_001)
        if len(raw)>300_000:raise LookupError('Unexpected response size.')
        payload=json.loads(raw)
    except urllib.error.HTTPError as e:
        if e.code in (400,401,403):raise LookupError('YouTube rejected the API key or the daily search quota was reached.') from None
        if e.code==429:raise LookupError('YouTube search quota or rate limit reached.') from None
        raise LookupError('YouTube lookup is temporarily unavailable.') from None
    except (OSError,ValueError,TypeError):raise LookupError('YouTube lookup unavailable; use regular search.') from None
    if not isinstance(payload,dict) or not isinstance(payload.get('items'),list):raise LookupError('Unexpected YouTube response.')
    clean=[]
    for row in payload['items'][:5]:
        if not isinstance(row,dict):continue
        vid=(row.get('id') or {}).get('videoId') if isinstance(row.get('id'),dict) else None
        data=row.get('snippet')
        if not isinstance(vid,str) or not ID_RE.fullmatch(vid) or not isinstance(data,dict):continue
        title,channel=data.get('title'),data.get('channelTitle')
        if not isinstance(title,str) or not isinstance(channel,str):continue
        clean.append({'title':html.unescape(title)[:250],'channel':html.unescape(channel)[:150],'url':'https://www.youtube.com/watch?v='+vid})
    return {'match':select_match(query,clean),'candidates':clean}
