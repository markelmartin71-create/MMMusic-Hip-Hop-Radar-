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
    seen={t.get('id') for t in tracks}
    pending={t.get('id'):t for t in review}
    cutoff=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=7)
    trusted={'UCtcmk_u_kqeibnHqxTSNitg','UCfDtYv8FeHwhhFz0rJl64qg','UC9y19X8K--txOUTlCVWHD2A','UCwxK6Ba2IzJXw8gW2ZPjHSw','UChl3h_bqcx_c15f7WOtSn-A','UCsdSVUYgClqB4zGU_yfQSAw','UCqTwKvjbTENZDGbz2si47ag','UCz7h6Eshwht37ryP7up2NmQ','UCeJIbOka3ZF8TSWT_-kHmSA'}
    resolved=set()
    published=0
    keys={(t.get('artist','').casefold(),t.get('title','').casefold()) for t in tracks}
    for s in sorted(sources,key=lambda s: 'CZ / SK RAP' not in s.get('categories',[])):
        if not s.get('approved'): continue
        try:
            params={'id':s['channel_id']} if s.get('channel_id') else {'forHandle':s['handle']}
            channels=api('channels',part='snippet,contentDetails',**params).get('items',[])
            if not channels: print('Unresolved source:',s['name']); continue
            ch=channels[0]
            if ch['id'] in resolved or ch['id']=='UCKS1HX4moHCcDBZnM9k4giw': continue
            resolved.add(ch['id'])
            if re.search(r'cartoon|nursery rhymes|for kids',ch['snippet'].get('title','')+' '+ch['snippet'].get('description',''),re.I): continue
            print('Resolved:',s['name'],ch['snippet']['title'],ch['id'])
            result=api('playlistItems',part='snippet,contentDetails',playlistId=ch['contentDetails']['relatedPlaylists']['uploads'],maxResults=50)
        except urllib.error.HTTPError as e:
            if e.code in (401,403,429): raise SystemExit('API access or quota error: '+str(e.code))
            print('Source error:',s['name'],e.code); continue
        print('Uploads fetched:',len(result.get('items',[])))
        items=result.get('items',[])
        if not items: continue
        metadata=api('videos',part='snippet,contentDetails,status',id=','.join(x['snippet']['resourceId']['videoId'] for x in items)).get('items',[])
        eligible=set()
        for v in metadata:
            if v['snippet'].get('categoryId')!='10' or v.get('status',{}).get('madeForKids'): continue
            duration=v['contentDetails']['duration']
            m=re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',duration)
            if not m: continue
            h,mi,sec=(int(x or 0) for x in m.groups())
            if h*3600+mi*60+sec<90: continue
            eligible.add(v['id'])
        video_meta={v['id']:v for v in metadata}
        for item in items:
            n=item['snippet']; vid=n['resourceId']['videoId']; url='https://www.youtube.com/watch?v='+vid
            if datetime.datetime.fromisoformat(item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']).replace('Z','+00:00')) < cutoff: continue
            if vid not in eligible: continue
            if vid in seen or vid in blocked or url in blocked: continue
            title=n['title']; desc=n.get('description','')
            if re.search(r'\b(holiday sale|site-wide sale|black friday|cartoon|for kids|episode|merch|interview|podcast|trailer|teaser|behind the scenes|shorts|reaction|announcement)\b',title,re.I): continue
            if ' - ' not in title and ' – ' not in title:
                full=video_meta[vid]['snippet'].get('description','')
                credit=re.search(r'^(.+?) · (.+)
            song=song.split('|',1)[0].strip()
            song=re.sub(r'\s*\[(Music Video|Official Video|Official Audio)\]','',song,flags=re.I).strip()
            if not artist.strip() or not song: continue
            suspect=bool(re.search(r'\b(ai[- ]generated|ai music|suno|udio|ai cover|artificial intelligence|synthetic vocals|ai vocals)\b',title+' '+desc,re.I))
            t={'id':vid,'artist':artist.strip(),'title':song,'original_title':title,'url':url,'published':item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']),'categories':s.get('categories',[]),'source':ch['id'],'reason':'AI keyword' if suspect else 'Release and artist verification required'}
            key=(t['artist'].casefold(),t['title'].casefold())
            official=bool(re.search(r'\b(official (music )?(video|audio)|music video|official audio|offizielles musikvideo|audio officiel|clip officiel|videoklip|off vd|visualizer)\b',title,re.I))
            desc_full=video_meta[vid]['snippet'].get('description','')
            distributed=bool(re.search(r'Provided to YouTube by .+',desc_full,re.I) and re.search(r'Auto-generated by YouTube',desc_full,re.I))
            suspect=suspect or bool(re.search(r'\b(ai[- ]generated|ai music|suno|udio|ai cover|synthetic vocals|ai vocals)\b',desc_full,re.I))
            official=official or distributed
            status=video_meta[vid].get('status',{})
            if ch['id'] in trusted and official and not suspect and not status.get('containsSyntheticMedia') and status.get('privacyStatus')=='public' and key not in keys:
                t.pop('reason',None)
                t['verification']='Trusted channel and metadata checks; AI origin not independently verified'
                tracks.append(t); keys.add(key); published+=1; pending.pop(vid,None)
            else:
                pending[vid]=t
            seen.add(vid)
    save('tracks.json',tracks)
    review=[t for vid,t in pending.items() if vid not in {x.get('id') for x in tracks} and vid not in blocked and t.get('url') not in blocked and datetime.datetime.fromisoformat(t['published'].replace('Z','+00:00')) >= cutoff]
    save('review.json',review)
    print('Automatically published:',published)
    print('Review queue:',len(review))
if __name__=='__main__': main()
,full,re.M)
                if not credit or not re.search(r'Provided to YouTube by .+',full,re.I) or not re.search(r'Auto-generated by YouTube',full,re.I): continue
                song, artist=credit.groups()
            else:
                artist, song=re.split(r' [-–] ',title,maxsplit=1)
            song=song.split('|',1)[0].strip()
            song=re.sub(r'\s*\[(Music Video|Official Video|Official Audio)\]','',song,flags=re.I).strip()
            if not artist.strip() or not song: continue
            suspect=bool(re.search(r'\b(ai[- ]generated|ai music|suno|udio|ai cover|artificial intelligence|synthetic vocals|ai vocals)\b',title+' '+desc,re.I))
            t={'id':vid,'artist':artist.strip(),'title':song,'original_title':title,'url':url,'published':item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']),'categories':s.get('categories',[]),'source':ch['id'],'reason':'AI keyword' if suspect else 'Release and artist verification required'}
            key=(t['artist'].casefold(),t['title'].casefold())
            official=bool(re.search(r'\b(official (music )?(video|audio)|music video|official audio|offizielles musikvideo|audio officiel|clip officiel|videoklip|off vd|visualizer)\b',title,re.I))
            desc_full=video_meta[vid]['snippet'].get('description','')
            distributed=bool(re.search(r'Provided to YouTube by .+',desc_full,re.I) and re.search(r'Auto-generated by YouTube',desc_full,re.I))
            suspect=suspect or bool(re.search(r'\b(ai[- ]generated|ai music|suno|udio|ai cover|synthetic vocals|ai vocals)\b',desc_full,re.I))
            official=official or distributed
            status=video_meta[vid].get('status',{})
            if ch['id'] in trusted and official and not suspect and not status.get('containsSyntheticMedia') and status.get('privacyStatus')=='public' and key not in keys:
                t.pop('reason',None)
                t['verification']='Trusted channel and metadata checks; AI origin not independently verified'
                tracks.append(t); keys.add(key); published+=1; pending.pop(vid,None)
            else:
                pending[vid]=t
            seen.add(vid)
    save('tracks.json',tracks)
    review=[t for vid,t in pending.items() if vid not in {x.get('id') for x in tracks} and vid not in blocked and t.get('url') not in blocked and datetime.datetime.fromisoformat(t['published'].replace('Z','+00:00')) >= cutoff]
    save('review.json',review)
    print('Automatically published:',published)
    print('Review queue:',len(review))
if __name__=='__main__': main()
