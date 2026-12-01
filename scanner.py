import json, os, re, urllib.request, urllib.parse, urllib.error, datetime
from pathlib import Path
def load(name): return json.loads(Path(name).read_text())
def save(name,data): Path(name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def api(resource, **params):
    params['key']=os.environ['YOUTUBE_API_KEY']
    with urllib.request.urlopen('https://www.googleapis.com/youtube/v3/'+resource+'?'+urllib.parse.urlencode(params),timeout=30) as f: return json.load(f)
def main():
    sources=load('sources.json')
    if not sources: print('No approved sources configured'); return
    if not os.getenv('YOUTUBE_API_KEY'): raise SystemExit('Missing YOUTUBE_API_KEY')
    tracks=load('tracks.json'); review=load('review.json'); blocked=set(load('blacklist.json'))
    seen={t.get('id') for t in tracks+review}
    cutoff=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=7)
    for s in sources:
        if not s.get('approved'): continue
        try:
            params={'id':s['channel_id']} if s.get('channel_id') else {'forHandle':s['handle']}
            channels=api('channels',part='snippet,contentDetails',**params).get('items',[])
            if not channels: print('Unresolved source:',s['name']); continue
            ch=channels[0]
            print('Resolved:',s['name'],ch['snippet']['title'],ch['id'])
            result=api('playlistItems',part='snippet,contentDetails',playlistId=ch['contentDetails']['relatedPlaylists']['uploads'],maxResults=50)
        except urllib.error.HTTPError as e:
            if e.code in (401,403,429): raise SystemExit('API access or quota error: '+str(e.code))
            print('Source error:',s['name'],e.code); continue
        print('Uploads fetched:',len(result.get('items',[])))
        for item in result.get('items',[]):
            n=item['snippet']; vid=n['resourceId']['videoId']; url='https://www.youtube.com/watch?v='+vid
            if datetime.datetime.fromisoformat(item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']).replace('Z','+00:00')) < cutoff: continue
            if vid in seen or vid in blocked or url in blocked: continue
            title=n['title']; desc=n.get('description','')
            if re.search(r'\b(holiday sale|merch|interview|podcast|trailer|teaser|behind the scenes|shorts|reaction|announcement)\b',title,re.I): continue
            if ' - ' not in title and ' – ' not in title: continue
            artist, song=re.split(r' [-–] ',title,maxsplit=1)
            song=re.sub(r'\s*\|.*
            suspect=bool(re.search(r'\b(ai generated|ai music|suno|udio|ai cover|artificial intelligence)\b',title+' '+desc,re.I))
            t={'id':vid,'artist':artist.strip(),'title':song,'original_title':title,'url':url,'published':item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']),'categories':s.get('categories',[]),'source':ch['id'],'reason':'AI keyword' if suspect else 'Release and artist verification required'}
            review.append(t); seen.add(vid)
    save('review.json',review)
    print('Review queue:',len(review))
if __name__=='__main__': main()
,'',song)
            song=re.sub(r'\s*\[(Music Video|Official Video|Official Audio)\]','',song,flags=re.I).strip()
            if not artist.strip() or not song: continue
            suspect=bool(re.search(r'\b(ai generated|ai music|suno|udio|ai cover|artificial intelligence)\b',title+' '+desc,re.I))
            t={'id':vid,'artist':n.get('videoOwnerChannelTitle',s.get('name','')),'title':title,'url':url,'published':item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']),'categories':s.get('categories',[]),'source':ch['id'],'reason':'AI keyword' if suspect else 'Release and artist verification required'}
            review.append(t); seen.add(vid)
    save('review.json',review)
    print('Review queue:',len(review))
if __name__=='__main__': main()
