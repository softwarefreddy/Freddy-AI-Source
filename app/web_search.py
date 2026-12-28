"""Explicit external search/track handoff. No arbitrary URLs or shell commands."""
import os
import re
import sys
import urllib.parse
import webbrowser

def exact_track_url(raw):
    if not isinstance(raw,str):return None
    try:u=urllib.parse.urlsplit(raw)
    except ValueError:return None
    if u.scheme!='https' or u.username or u.password or u.netloc!=u.hostname:return None
    video=''
    if u.hostname in ('www.youtube.com','youtube.com','music.youtube.com','m.youtube.com') and u.path=='/watch':
        video=urllib.parse.parse_qs(u.query).get('v',[''])[0]
    elif u.hostname=='youtu.be':video=u.path.lstrip('/')
    if re.fullmatch(r'[A-Za-z0-9_-]{11}',video):return 'https://www.youtube.com/watch?v='+video
    if u.hostname=='open.spotify.com' and re.fullmatch(r'/track/[A-Za-z0-9]{22}/?',u.path):
        return 'https://open.spotify.com'+u.path.rstrip('/')
    return None

def search_url(provider, query):
    if provider not in ("google", "youtube","ytmusic","spotify","amazon","track") or not isinstance(query,str) or not query.strip() or len(query)>500 or re.search(r"[\x00-\x1f\x7f]", query):
        raise ValueError("Invalid search provider or query.")
    query=query.strip()
    if provider=='track':
        found=exact_track_url(query)
        if not found:raise ValueError('Only exact YouTube and Spotify track links are allowed.')
        return found
    if provider=='amazon':return 'https://music.amazon.ca/search'
    if provider=='spotify':return 'https://open.spotify.com/search/'+urllib.parse.quote(query,safe='')
    base,key={'google':('https://www.google.com/search','q'),'youtube':('https://www.youtube.com/results','search_query'),'ytmusic':('https://music.youtube.com/search','q')}[provider]
    return base+"?"+urllib.parse.urlencode({key:query})

def open_web_search(provider, query):
    url=search_url(provider,query)
    # Exact Spotify links are documented to open the app when installed.
    # Windows registered URI offers a direct route for known track IDs.
    if provider=='track' and url.startswith('https://open.spotify.com/track/') and sys.platform=='win32':
        try:
            os.startfile('spotify:track:'+url.rsplit('/',1)[-1])
            return True
        except OSError:pass
    if sys.platform=='win32':
        try:
            os.startfile(url)
            return True
        except OSError:pass
    return bool(webbrowser.open(url,new=2))
