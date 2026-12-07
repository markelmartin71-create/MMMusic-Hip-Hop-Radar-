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
    seen={t.get('id') for t in tracks}
    pending={t.get('id'):t for t in review}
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
        if not s.get('approved'): continue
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
            if ch['id'] not in trusted and norm(ch['snippet']['title']) != norm(s['name']) and not (s.get('channel_id') == ch['id'] and s.get('verification') == 'Verified official YouTube channel; individual release and genre review required'):
                print('Channel identity requires verification:',s['name'],ch['snippet']['title'],ch['id'])
                continue
            resolved.add(ch['id'])
            if re.search(r'cartoon|nursery rhymes|for kids',ch['snippet'].get('title','')+' '+ch['snippet'].get('description',''),re.I): continue
            print('Resolved:',s['name'],ch['snippet']['title'],ch['id'])
            result=api('playlistItems',part='snippet,contentDetails',playlistId=ch['contentDetails']['relatedPlaylists']['uploads'],maxResults=50)
        except urllib.error.HTTPError as e:
            if e.code in (401,403,429): raise SystemExit('API access or quota error: '+str(e.code))
            print('Source error:',s['name'],e.code); continue
        print('Uploads fetched:',len(result.get('items',[])))
        items=result.get('items',[])
        items=[x for x in items if datetime.datetime.fromisoformat(x.get('contentDetails',{}).get('videoPublishedAt',x['snippet']['publishedAt']).replace('Z','+00:00')) >= cutoff and x['snippet']['resourceId']['videoId'] not in seen]
        if not items: continue
        metadata=api('videos',part='snippet,contentDetails,status',id=','.join(x['snippet']['resourceId']['videoId'] for x in items)).get('items',[])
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
            rap_artist_sources={'djwich','rest','pauliegarand','viktorsheen','yzomandias','niktendo','kontrafakt','rytmus','ektor','separ','gleb','dms','h16','pilc','samey','fobiakid','psh','pragounion','smackone','eminemmusic','nas','kendricklamar','jcole','pushat','bustarhymes','thealchemist','stormzy','skepta','jme','ghetts','kano','ajtracey','headieone','diggad','centralcee','koolsavas','sido','bushido','capitalbra','apache207','luciano','samydeluxe','sch','ninho','jul','kaaris','iam','rocmarciano'}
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
                pending[vid]=t
            else:
                pending.pop(vid, None)
            seen.add(vid)
    # Bounded discovery beyond configured channels; candidates never auto-publish.
    queries=[('CZ / SK RAP','český rap official video'),('UK RAP','UK drill official music video'),('CZ / SK RAP','slovenský rap videoklip'),('US HIP HOP','hip hop official music video'),('DE RAP','deutschrap offizielles musikvideo'),('FR RAP','rap français clip officiel'),('CZ / SK RAP','český slovenský rap official audio'),('UK RAP','UK rap official audio'),('UNDERGROUND','boom bap official video'),('US HIP HOP','underground rap official audio')]
    # Scan all priority regions each run; bounded to ten search requests.
    for category, query in queries:
        try:
            found=api('search',part='snippet',type='video',videoCategoryId='10',q=query,publishedAfter=cutoff.isoformat().replace('+00:00','Z'),order='date',maxResults=50).get('items',[])
            ids=[x['id']['videoId'] for x in found if x['id']['videoId'] not in seen and x['id']['videoId'] not in blocked and x['id']['videoId'] not in pending]
            if ids:
                for v in api('videos',part='snippet,contentDetails,status',id=','.join(ids)).get('items',[]):
                    n=v['snippet']; vid=v['id']; status=v.get('status',{}); url='https://www.youtube.com/watch?v='+vid
                    if url in blocked or status.get('privacyStatus')!='public' or status.get('embeddable') is not True or status.get('madeForKids'): continue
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
                    pending[vid]={'id':vid,'artist':artist.strip(),'title':song.strip(),'original_title':title,'url':url,'published':n['publishedAt'],'categories':[category],'source':n['channelId'],'thumbnail':next((thumbs[k]['url'] for k in ('high','medium','default') if thumbs.get(k,{}).get('url')),''),'reason':'AI indicator; manual review required' if suspect else 'Discovery search; verify release date, genre and artist identity'}
            print('Discovery search:',query,'results:',len(found))
        except urllib.error.HTTPError as e:
            print('Discovery search unavailable:',e.code)
    # Recheck pending candidates against independent MusicBrainz release metadata.
    import unicodedata
    def identity(value):
        return ''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if c.isalnum())
    def clean_title(value):
        return re.sub(r'\s*[\[(](?:official (?:music )?(?:video|audio)|music video|visualizer|clip officiel|teledysk)[\])]\s*','',value,flags=re.I).strip()
    checked=0
    mb_unavailable=0
    for vid,t in list(pending.items()):
        if checked>=20 or mb_unavailable>=2: break
        if vid in blocked or t.get('url') in blocked or 'AI' in t.get('reason','') or track_key(t.get('artist',''),t.get('title','')) in keys: continue
        if datetime.datetime.fromisoformat(t['published'].replace('Z','+00:00'))<cutoff: continue
        if re.search(r'planète.?rap|#PR\+|freestyle|podcast|soundtrack|grand theft auto',t.get('original_title',''),re.I): continue
        artist=t.get('artist',''); song=clean_title(t.get('title',''))
        if not artist or not song: continue
        checked+=1
        try:
            query='recording:"'+song.replace('"','')+'" AND artist:"'+artist.replace('"','')+'"'
            req=urllib.request.Request('https://musicbrainz.org/ws/2/recording/?'+urllib.parse.urlencode({'query':query,'fmt':'json','limit':5}),headers={'User-Agent':'MMMusicRadar/1.0 (https://github.com/markelmartin71-create/MMMusic-Hip-Hop-Radar-)'})
            time.sleep(1.1)
            with urllib.request.urlopen(req,timeout=12) as f: matches=json.load(f).get('recordings',[])
            for m in matches:
                if identity(m.get('title',''))!=identity(song) or not any(identity(a.get('name',''))==identity(artist) for a in m.get('artist-credit',[])): continue
                date=m.get('first-release-date','')
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date) or not cutoff.date()<=datetime.date.fromisoformat(date)<=datetime.datetime.now(datetime.timezone.utc).date(): continue
                t['independent_release_date']=date
                t['musicbrainz_id']=m['id']
                t['reason']='Release identity/date independently matched; verify official channel, rap genre and AI origin'
                break
        except (OSError,ValueError,KeyError) as e:
            if getattr(e,'code',None) in (429,503): mb_unavailable+=1
            print('Independent release lookup unavailable:',type(e).__name__, 'HTTP status:',getattr(e,'code',None), 'reason:',getattr(e,'reason',str(e)))
    print('Independent release verification:',checked)
    # Independent Apple catalog fallback, with exact identity and release date.
    apple_checked=0
    approved_ids=trusted | {x['channel_id'] for x in sources if x.get('approved') and x.get('channel_id') and x.get('verification')=='Verified official YouTube channel; individual release and genre review required'}
    # Prioritize publishable official sources, then least recently checked.
    ordered=sorted(pending.items(),key=lambda item:(bool(item[1].get('apple_last_checked')),item[1].get('source') not in approved_ids,item[1].get('apple_last_checked','')))
    for vid,t in ordered:
        if apple_checked>=40: break
        if vid in blocked or t.get('url') in blocked or 'AI' in t.get('reason','') or track_key(t.get('artist',''),t.get('title','')) in keys: continue
        if re.search(r'planète.?rap|freestyle|podcast|soundtrack|grand theft auto|interview|teaser',t.get('original_title',''),re.I): continue
        artist=t.get('artist',''); song=clean_title(t.get('title',''))
        if not artist or not song: continue
        if re.search(r'\b(ai|suno|udio|type beat|fan made|unofficial|instrumental)\b',artist+' '+song,re.I): continue
        apple_checked+=1
        t['apple_last_checked']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        try:
            country={'CZ / SK RAP':'cz','UK RAP':'gb','FR RAP':'fr','DE RAP':'de'}.get(next(iter(t.get('categories',[])),''),'us')
            params={'term':artist+' '+song,'entity':'song','country':country,'limit':15}
            time.sleep(3)
            with urllib.request.urlopen('https://itunes.apple.com/search?'+urllib.parse.urlencode(params),timeout=15) as f: results=json.load(f).get('results',[])
            for m in results:
                if identity(m.get('trackName',''))!=identity(song) or identity(m.get('artistName',''))!=identity(artist): continue
                if not re.search(r'hip.hop|rap',m.get('primaryGenreName',''),re.I): continue
                date=datetime.datetime.fromisoformat(m['releaseDate'].replace('Z','+00:00'))
                if not cutoff<=date<=datetime.datetime.now(datetime.timezone.utc): continue
                t['independent_release_date']=date.date().isoformat()
                t['apple_track_id']=m['trackId']
                t['reason']='Apple catalog identity/date/genre matched; official channel and AI review required'
                # Publish only with independently matched release and configured official channel.
                approved_ids=trusted | {x['channel_id'] for x in sources if x.get('approved') and x.get('channel_id') and x.get('verification')=='Verified official YouTube channel; individual release and genre review required'}
                videos=api('videos',part='snippet,status,contentDetails',id=vid).get('items',[])
                if not videos: break
                v=videos[0]; n=v['snippet']; st=v.get('status',{})
                if n.get('channelId')!=t.get('source') or n.get('categoryId')!='10' or st.get('privacyStatus')!='public' or st.get('embeddable') is not True or st.get('containsSyntheticMedia') or st.get('madeForKids'): break
                evidence=n.get('title','')+' '+n.get('description','')
                if re.search(r'\b(ai|suno|udio|synthetic vocals|type beat|fan made|unofficial|remix|reaction|podcast|teaser)\b',evidence,re.I): break
                if not t.get('thumbnail') or track_key(artist,song) in keys: break
                if re.search(r'\b(sample pack|loop kit|beat pack|preview|snippet|trailer|interview|podcast|type beat)\b',n.get('title',''),re.I): break
                if t.get('source') not in approved_ids:
                    if not (re.search(r'Provided to YouTube by .+',n.get('description',''),re.I) and re.search(r'Auto-generated by YouTube',n.get('description',''),re.I)): break
                elif not re.search(r'official|oficiální|oficiálny|teledysk|clip officiel|provided to youtube by',evidence,re.I): break
                t['title']=song
                t['published']=date.isoformat()
                t['verification']='Official configured channel or distributor metadata and Apple catalog exact artist/title/date/rap genre; AI indicators screened'
                t.pop('reason',None)
                tracks.append(t); keys.add(track_key(artist,song)); seen.add(vid); pending.pop(vid,None); published+=1
                print('Published independently matched release:',artist,song)

                break
        except (OSError,ValueError,KeyError) as e:
            print('Apple catalog lookup unavailable:',getattr(e,'code',None),type(e).__name__)
    print('Apple catalog verification:',apple_checked,'eligible official queue:',sum(t.get('source') in approved_ids for t in pending.values()))

    save('tracks.json',tracks)
    review=[t for vid,t in pending.items() if vid not in {x.get('id') for x in tracks} and vid not in blocked and t.get('url') not in blocked and datetime.datetime.fromisoformat(t['published'].replace('Z','+00:00')).replace(tzinfo=datetime.timezone.utc) >= cutoff]
    save('review.json',review)
    print('Automatically published:',published)
    print('Review queue:',len(review))
if __name__=='__main__': main()
