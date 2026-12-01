import json, os, re, urllib.request, urllib.parse, datetime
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
        if not s.get('approved') or not s.get('channel_id'): continue
        result=api('search',part='snippet',channelId=s['channel_id'],type='video',order='date',publishedAfter=cutoff.isoformat().replace('+00:00','Z'),maxResults=25)
        for item in result.get('items',[]):
            vid=item['id']['videoId']; n=item['snippet']; url='https://www.youtube.com/watch?v='+vid
            if vid in seen or vid in blocked or url in blocked: continue
            title=n['title']; desc=n.get('description','')
            suspect=bool(re.search(r'\b(ai generated|ai music|suno|udio|ai cover|artificial intelligence)\b',title+' '+desc,re.I))
            t={'id':vid,'artist':n['channelTitle'],'title':title,'url':url,'published':n['publishedAt'],'categories':s.get('categories',[]),'source':s['channel_id'],'reason':'AI keyword' if suspect else 'Release and artist verification required'}
            review.append(t); seen.add(vid)
    save('review.json',review)
if __name__=='__main__': main()
