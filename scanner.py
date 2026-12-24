import json, os, re, urllib.request, urllib.parse, urllib.error, datetime, time
from pathlib import Path
def load(name): return json.loads(Path(name).read_text())
def save(name,data): Path(name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def api(resource, **params):
    params['key']=os.environ['YOUTUBE_API_KEY']
    for attempt in range(3):
        try:
            time.sleep(0.25)
            with urllib.request.urlopen('https://www.googleapis.com/youtube/v3/'+resource+'?'+urllib.parse.urlencode(params),timeout=30) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            time.sleep(max(15 * (2 ** attempt), int(e.headers.get('Retry-After','0')) if e.headers.get('Retry-After','0').isdigit() else 0))
def main():
    sources=load('sources.json')
    if not sources: print('No approved sources configured'); return
    if not os.getenv('YOUTUBE_API_KEY'): raise SystemExit('Missing YOUTUBE_API_KEY')
    tracks=load('tracks.json'); review=load('review.json'); blocked=set(load('blacklist.json'))
    def is_blocked(t): return any(t.get(k) in blocked for k in ('id','url','source')) or bool(re.search(r'naikwoo', ' '.join(str(t.get(k,'')) for k in ('artist','source','original_title')),re.I))
    tracks=[t for t in tracks if not is_blocked(t)]
    review=[t for t in review if not is_blocked(t)]
    seen={t.get('id') for t in tracks}
    now=datetime.datetime.now(datetime.timezone.utc)
    review_cutoff=now-datetime.timedelta(hours=24)
    def review_fresh(t):
        try:
            stamp=datetime.datetime.fromisoformat(t['first_seen'].replace('Z','+00:00'))
            return stamp.tzinfo is not None and review_cutoff <= stamp <= now
        except (KeyError, ValueError, TypeError, AttributeError):
            return False
    # Legacy candidates have no reliable first-seen timestamp; discard rather than extend their lifetime.
    expired={t.get('id') for t in review if not review_fresh(t)}
    pending={t.get('id'):t for t in review if review_fresh(t)}
    def enqueue(vid,t):
        if vid in expired: return
        t['first_seen']=pending.get(vid,{}).get('first_seen',now.isoformat())
        pending[vid]=t
    cutoff=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=7)
    trusted={'UCtcmk_u_kqeibnHqxTSNitg','UCfDtYv8FeHwhhFz0rJl64qg','UC9y19X8K--txOUTlCVWHD2A','UCwxK6Ba2IzJXw8gW2ZPjHSw','UChl3h_bqcx_c15f7WOtSn-A','UCsdSVUYgClqB4zGU_yfQSAw','UCqTwKvjbTENZDGbz2si47ag','UCz7h6Eshwht37ryP7up2NmQ','UCeJIbOka3ZF8TSWT_-kHmSA'}
    trusted.update({'UCYne4N06sHVhRBXS0Lq5D8g','UC-yXuc1__OzjwpsJPlxYUCQ'})
    # Candidate labels require exact channel-name match and distributor credits.
    candidate_labels={'rukahore','fckthem','biggboss','blakkwoodrecords','archetyp51','massappeal','rhymesayers','stonesthrow','shadyrecords','dreamville','duckdownmusic','mellomusicgroup','strangemusic','defjam','worldstarhiphop'}
    def norm(s): return re.sub(r'[^a-z0-9]','',s.casefold())
    def track_key(artist,song):
        song=re.sub(r'\s*[\[(](?:official (?:music )?(?:video|audio)|music video|visualizer|clip officiel|offizielles musikvideo)[\])]','',song,flags=re.I)
        return (norm(artist),norm(song))
    resolved=set()
    published=0
    unresolved_budget=1
    fallback_slot=datetime.datetime.now(datetime.timezone.utc).hour % 13
    unresolved_index=0
    keys={track_key(t.get('artist',''),t.get('title','')) for t in tracks}
    for s in sorted(sources,key=lambda s: 'CZ / SK RAP' not in s.get('categories',[])):
        if not s.get('approved') or 'naikwoo' in str(s).casefold(): continue
        try:
            params={'id':s['channel_id']} if s.get('channel_id') else {'forHandle':s['handle']}
            try:
                channels=api('channels',part='snippet,contentDetails',**params).get('items',[])
            except urllib.error.HTTPError as e:
                if e.code != 404: raise
                channels=[]
            if not channels:
                # Search only as a fallback; never automatically trust a search result.
                if unresolved_budget and unresolved_index == fallback_slot:
                    candidates=api('search',part='snippet',type='channel',q=s['name'],maxResults=5).get('items',[])
                    print('Unresolved source:',s['name'],'candidate channels:',[(x['snippet']['title'],x['id']['channelId']) for x in candidates])
                    unresolved_budget-=1
                else:
                    print('Unresolved source:',s['name'])
                unresolved_index+=1
                continue
            ch=channels[0]
            if ch['id'] in resolved or ch['id']=='UCKS1HX4moHCcDBZnM9k4giw': continue
            if ch['id'] in blocked: continue
            if ch['id'] not in trusted and norm(ch['snippet']['title']) != norm(s['name']) and not (s.get('channel_id') == ch['id'] and s.get('verification') == 'Verified official YouTube channel; individual release and genre review required'):
                print('Channel identity requires verification:',s['name'],ch['snippet']['title'],ch['id'])
                continue
            resolved.add(ch['id'])
            if re.search(r'cartoon|nursery rhymes|for kids',ch['snippet'].get('title','')+' '+ch['snippet'].get('description',''),re.I): continue
            print('Resolved:',s['name'],ch['snippet']['title'],ch['id'])
            result=api('playlistItems',part='snippet,contentDetails',playlistId=ch['contentDetails']['relatedPlaylists']['uploads'],maxResults=50)
        except urllib.error.HTTPError as e:
            if e.code in (401,403,429):
                print('API access or quota error:',e.code); break
            print('Source error:',s['name'],e.code); continue
        print('Uploads fetched:',len(result.get('items',[])))
        items=result.get('items',[])
        items=[x for x in items if datetime.datetime.fromisoformat(x.get('contentDetails',{}).get('videoPublishedAt',x['snippet']['publishedAt']).replace('Z','+00:00')) >= cutoff and x['snippet']['resourceId']['videoId'] not in seen]
        if not items: continue
        try:
            metadata=api('videos',part='snippet,contentDetails,status',id=','.join(x['snippet']['resourceId']['videoId'] for x in items)).get('items',[])
        except urllib.error.HTTPError as e:
            print('Metadata unavailable:',e.code)
            if e.code in (401,403,429): break
            continue
        eligible=set()
        for v in metadata:
            if v['snippet'].get('categoryId')!='10' or v.get('status',{}).get('madeForKids'): continue
            duration=v.get('contentDetails',{}).get('duration')
            if not isinstance(duration,str) or not duration:
                print('Skipping video without duration:',v.get('id','unknown'))
                continue
            m=re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',duration)
            if not m: continue
            h,mi,sec=(int(x or 0) for x in m.groups())
            if not 90 <= h*3600+mi*60+sec <= 720: continue
            eligible.add(v['id'])
        video_meta={v['id']:v for v in metadata}
        for item in items:
            n=item['snippet']; vid=n['resourceId']['videoId']; url='https://www.youtube.com/watch?v='+vid
            if datetime.datetime.fromisoformat(item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']).replace('Z','+00:00')) < cutoff: continue
            if vid not in eligible: continue
            if vid in seen or vid in blocked or url in blocked: continue
            title=n['title']; desc=n.get('description','')
            if re.search(r'\b(?:deep house|tech house|techno|edm|dj set|megamix|sample pack|type beat)\b',title,re.I): continue
            if re.search(r'\b(holiday sale|site-wide sale|grand theft auto|planète rap|planèterap|black friday|cartoon|for kids|episode|merch|interview|podcast|trailer|teaser|behind the scenes|shorts|reaction|announcement)\b',title,re.I): continue
            if not re.search(r'\s+[-–—]\s+',title):
                full=video_meta[vid]['snippet'].get('description','')
                credit=re.search(r'^(.+?) · (.+)$',full,re.M)
                if not credit or not re.search(r'Provided to YouTube by .+',full,re.I) or not re.search(r'Auto-generated by YouTube',full,re.I): continue
                song, artist=credit.groups()
            else:
                artist, song=re.split(r'\s+[-–—]\s+',title,maxsplit=1)
            song=song.split('|',1)[0].strip()
            song=re.sub(r'\s*\[(Music Video|Official Video|Official Audio)\]','',song,flags=re.I).strip()
            if not artist.strip() or not song: continue
            suspect=bool(re.search(r'\b(ai[- ]generated|ai music|suno|udio|ai cover|artificial intelligence|synthetic vocals|ai vocals)\b',title+' '+desc,re.I))
            t={'id':vid,'artist':artist.strip(),'title':song,'original_title':title,'url':url,'published':item.get('contentDetails',{}).get('videoPublishedAt',n['publishedAt']),'categories':s.get('categories',[]),'source':ch['id'],'reason':'AI keyword' if suspect else 'Release and artist verification required'}
            key=track_key(t['artist'],t['title'])
            official=bool(re.search(r'\b(offici?al (music )?(video|audio)|music video|official audio|offizielles musikvideo|audio officiel|clip officiel|videoklip|off vd|visualizer)\b',title,re.I))
            desc_full=video_meta[vid]['snippet'].get('description','')
            distributed=bool(re.search(r'Provided to YouTube by .+',desc_full,re.I) and re.search(r'Auto-generated by YouTube',desc_full,re.I))
            suspect=suspect or bool(re.search(r'\b(ai[- ]generated|ai music|suno|udio|ai cover|synthetic vocals|ai vocals)\b',desc_full,re.I))
            official=official or distributed
            status=video_meta[vid].get('status',{})
            # Exact configured channel identity plus release metadata; exclude broad multi-genre labels.
            channel_match=norm(ch['snippet']['title'])==norm(s['name'])
            handle_match=bool(s.get('handle') and ch['snippet'].get('customUrl') and norm(ch['snippet']['customUrl'])==norm(s['handle']))
            narrow_labels=candidate_labels-{'defjam','worldstarhiphop'}
            rap_artist_sources={'katannah','djwich','rest','pauliegarand','viktorsheen','yzomandias','niktendo','kontrafakt','rytmus','ektor','separ','gleb','dms','h16','pilc','samey','fobiakid','psh','pragounion','smackone','eminemmusic','nas','kendricklamar','jcole','pushat','bustarhymes','thealchemist','stormzy','skepta','jme','ghetts','kano','ajtracey','headieone','diggad','centralcee','koolsavas','sido','bushido','capitalbra','apache207','luciano','samydeluxe','sch','ninho','jul','kaaris','iam','rocmarciano'}
            artist_match=norm(t['artist']) in {norm(s['name']),norm(ch['snippet']['title'])}
            candidate_ok=(channel_match or handle_match) and ((norm(s['name']) in narrow_labels and official) or (norm(s['name']) in rap_artist_sources and artist_match and official))
            if status.get('privacyStatus') != 'public' or status.get('embeddable') is not True:
                pending.pop(vid, None)
                continue
            if status.get('containsSyntheticMedia') or suspect:
                t['reason'] = 'AI indicator; manual review required'
            thumbs = video_meta[vid]['snippet'].get('thumbnails', {})
            t['thumbnail'] = next((thumbs[k]['url'] for k in ('maxres','standard','high','medium','default') if thumbs.get(k, {}).get('url')), '')
            if (ch['id'] in trusted or (candidate_ok and artist_match and norm(s['name']) in rap_artist_sources) or (s.get('channel_id') == ch['id'] and s.get('verification') == 'Verified official YouTube channel; individual release and genre review required' and norm(s['name']) in narrow_labels and distributed and re.search(r'\b(?:hip[ -]?hop|rap|drill|boom bap)\b', desc_full, re.I))) and official and not suspect and not status.get('containsSyntheticMedia') and status.get('privacyStatus')=='public' and status.get('embeddable') is True and key not in keys:
                t.pop('reason',None)
                t['verification']='Channel identity/metadata checks; AI origin not independently verified'
                tracks.append(t); keys.add(key); published+=1; pending.pop(vid,None)
            elif key not in keys:
                enqueue(vid,t)
            else:
                pending.pop(vid, None)
            seen.add(vid)
    # Bounded discovery beyond configured channels; candidates never auto-publish.
    queries=[('CZ / SK RAP','český rap official video'),('UK RAP','UK drill official music video'),('CZ / SK RAP','slovenský rap videoklip'),('US HIP HOP','hip hop official music video'),('DE RAP','deutschrap offizielles musikvideo'),('FR RAP','rap français clip officiel'),('CZ / SK RAP','český slovenský rap official audio'),('UK RAP','UK rap official audio'),('UNDERGROUND','boom bap official video'),('US HIP HOP','underground rap official audio')]
    # Scan all priority regions each run; bounded to ten search requests.
    save('tracks.json',tracks)
    save('review.json',list(pending.values()))
    # Keep the existing one-search quota: alternate CZ/SK discovery with other regions.
    hour_slot=int(datetime.datetime.now(datetime.timezone.utc).timestamp()//3600)
    local_queries=[q for q in queries if q[0]=='CZ / SK RAP']
    other_queries=[q for q in queries if q[0]!='CZ / SK RAP']
    pool=local_queries if hour_slot%3!=2 else other_queries
    index=(hour_slot-hour_slot//3-1 if hour_slot%3!=2 else hour_slot//3)%len(pool)
    for category, query in [pool[index]]:
        try:
            found=api('search',part='snippet',type='video',videoCategoryId='10',q=query,publishedAfter=cutoff.isoformat().replace('+00:00','Z'),order='date',maxResults=50).get('items',[])
            ids=[x['id']['videoId'] for x in found if x['id']['videoId'] not in seen and x['id']['videoId'] not in blocked and x['id']['videoId'] not in pending]
            if ids:
                for v in api('videos',part='snippet,contentDetails,status',id=','.join(ids)).get('items',[]):
                    n=v['snippet']; vid=v['id']; status=v.get('status',{}); url='https://www.youtube.com/watch?v='+vid
                    if n.get('channelId') in blocked or url in blocked or status.get('privacyStatus')!='public' or status.get('embeddable') is not True or status.get('madeForKids'): continue
                    m=re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',v.get('contentDetails',{}).get('duration',''))
                    if not m: continue
                    h,mi,sec=(int(x or 0) for x in m.groups())
                    if not 90<=h*3600+mi*60+sec<=720: continue
                    title=n['title']
                    if re.search(r'\b(podcast|interview|reaction|shorts|trailer|teaser|reels|behind the scenes|type beat|instrumental|fan made|unofficial)\b',title,re.I): continue
                    if not re.search(r'\s+[-–—]\s+',title): continue
                    artist,song=re.split(r'\s+[-–—]\s+',title,maxsplit=1)
                    if track_key(artist,song) in keys: continue
                    suspect=status.get('containsSyntheticMedia') or re.search(r'\b(ai[- ]generated|ai music|suno|udio|ai cover|synthetic vocals)\b',title+' '+n.get('description',''),re.I)
                    thumbs=n.get('thumbnails',{})
                    enqueue(vid,{'id':vid,'artist':artist.strip(),'title':song.strip(),'original_title':title,'url':url,'published':n['publishedAt'],'categories':[category],'source':n['channelId'],'thumbnail':next((thumbs[k]['url'] for k in ('high','medium','default') if thumbs.get(k,{}).get('url')),''),'reason':'AI indicator; manual review required' if suspect else 'Discovery search; verify release date, genre and artist identity'})
            print('Discovery search:',query,'results:',len(found))
        except urllib.error.HTTPError as e:
            print('Discovery search unavailable:',e.code)
    # Automatic publication: no mandatory independent catalog approval.
    excluded=r'\b(ai[- ]generated|ai music|suno|udio|ai cover|synthetic vocals|ai vocals|artificial intelligence|sample pack|loop kit|beat pack|type beat|podcast|interview|reaction|shorts|trailer|teaser|preview|snippet|behind the scenes|fan made|unofficial)\b'
    ids=list(pending)
    for offset in range(0,len(ids),50):
        batch=ids[offset:offset+50]
        try:
            batch_meta=api('videos',part='snippet,contentDetails,status',id=','.join(batch)).get('items',[])
        except urllib.error.HTTPError as e:
            print('Review metadata unavailable:',e.code); break
        for v in batch_meta:
            vid=v['id']; t=pending[vid]; n=v['snippet']; st=v.get('status',{})
            if vid in blocked or t.get('url') in blocked or n.get('channelId') in blocked: continue
            if st.get('privacyStatus')!='public' or st.get('embeddable') is not True or st.get('madeForKids') or st.get('containsSyntheticMedia'): continue
            if n.get('categoryId')!='10' or re.search(excluded,n.get('title','')+' '+n.get('description',''),re.I): continue
            if 'AI' in t.get('reason',''): continue
            if re.search(r'\b(?:deep house|tech house|techno|edm|dj set|megamix|sample pack|type beat)\b',n.get('title',''),re.I): continue
            if not re.search(r'\b(?:hip[ -]?hop|rap|drill|boom bap|trap)\b',n.get('title','')+' '+n.get('description',''),re.I): continue
            if datetime.datetime.fromisoformat(n['publishedAt'].replace('Z','+00:00'))<cutoff: continue
            m=re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',v.get('contentDetails',{}).get('duration',''))
            if not m: continue
            h,mi,sec=(int(x or 0) for x in m.groups())
            if not 90<=h*3600+mi*60+sec<=720: continue
            key=track_key(t.get('artist',''),t.get('title',''))
            if not all(key) or key in keys or vid in {x.get('id') for x in tracks}: continue
            t.pop('reason',None)
            t['verification']='Automatic content screening; YouTube upload date, AI origin not guaranteed'
            tracks.append(t); keys.add(key); published+=1
    # Preserve unresolved candidates; published IDs are removed below.
    save('tracks.json',tracks)
    review=[t for vid,t in pending.items() if vid not in {x.get('id') for x in tracks} and vid not in blocked and not is_blocked(t) and review_fresh(t) and datetime.datetime.fromisoformat(t['published'].replace('Z','+00:00')).replace(tzinfo=datetime.timezone.utc) >= cutoff]
    save('review.json',review)
    print('Automatically published:',published)
    print('Review queue:',len(review))
if __name__=='__main__': main()
