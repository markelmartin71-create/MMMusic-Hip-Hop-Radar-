import json, os, re, urllib.request, urllib.parse, urllib.error
from pathlib import Path
p=Path("tracks.json")
raw=json.loads(p.read_text())
rows=raw['videos'] if isinstance(raw,dict) else raw
bp=Path('blacklist.json')
blocked=set(json.loads(bp.read_text()) if bp.exists() else [])
blocked.update(["EbNM7m3BFtc","PYWw77yHOCA","8h6RGUt12Wk","UCV1GTOyI1cKtPVbmDKFJCYw","SkcU4GGxCNw","UC92krST3pnNcllloV-ztDqA","LNVjFVliX5I","UC4CwkWV-OOiO0zxaeR5cvRw","FS6qERjG1K8","UCyIMPFuovh4iLqBYzbIksMw","MNymWTOiLUY","VvQu3gfikn8","UCy-UUN1zLpsWI7bbcEPlykg","7tlYZFgkYzY","UCzbAii29VCEddNveHklcuTA"])
blocked.update(['3gnfT8X1siU','5tx1Q21aPzg','C52q6_w4mSQ','_jf-HpEAlWA'])
blocked.update(['UCfM0aXgamOwA8_Zye022etw','UCr6__9qdZFA2DSZEkZVzvTQ','Sb7M2FvnXps','gGGmgPvbDGQ','Q5X1o9ox3-w','iA2sCbp_mNM'])
pattern=re.compile(r'\b(?:ai|a[.]i[.]?|artificial intelligence|künstlich(?:e|er|en|es) intelligenz|KI[- ]Unterstützung|KI[- ]generiert|umělá inteligence|umělé inteligence|umelá inteligencia|intelligence artificielle|généré par IA|штучн(?:ий|ого) інтелект|ai[- ]generated|ai music|ai cover|ai remix|ai vocals|synthetic vocals|generated (?:with|by) (?:ai|suno|udio)|suno ai|udio ai)\b',re.I)
key=os.environ['YOUTUBE_API_KEY']
meta={}
ids=list(dict.fromkeys(x['id'] for x in rows if re.fullmatch(r'[A-Za-z0-9_-]{11}',str(x.get('id','')))))
for i in range(0,len(ids),50):
    url='https://www.googleapis.com/youtube/v3/videos?'+urllib.parse.urlencode({'part':'snippet,status','id':','.join(ids[i:i+50])})
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'X-Goog-Api-Key':key}),timeout=30) as response:
            meta.update({v['id']:v for v in json.load(response)['items']})
    except (urllib.error.URLError, TimeoutError) as exc:
        print('Metadata temporarily unavailable:', type(exc).__name__)
        break
blocked_names = {'afrosouls01', 'alexosbp', 'noiraofficialmk', 'afrosouls', 'noiraofficial'}
def normalized_name(value):
    return re.sub(r'[^a-z0-9]', '', str(value).lower())
keep=[]
for x in rows:
    vid=x.get('id')
    v=meta.get(vid,{})
    s=v.get('snippet',{})
    channel=s.get('channelId',x.get('channelId',x.get('source')))
    fields=[x.get(k,'') for k in ('title','original_title','description','artist','channel','dj')]
    fields.extend(s.get(k,'') for k in ('title','description','channelTitle','tags'))
    if not v and ('spotify' in str(x.get('url','')).lower() or str(x.get('platform','')).lower() == 'spotify'):
        keep.append(x)
        continue
    if any(normalized_name(value) in blocked_names for value in (s.get('channelTitle'), x.get('channel'), x.get('channelTitle'), x.get('source'), x.get('channelHandle'), x.get('artist'), x.get('uploader'))) or vid in blocked or channel in blocked or any(x.get(k) in blocked for k in ('channelId','source') if isinstance(x.get(k),str)) or x.get('containsSyntheticMedia') is True or v.get('status',{}).get('containsSyntheticMedia') is True or pattern.search(' '.join(map(str,fields))):
        if vid: blocked.add(vid)
    elif re.search(r'\b(?:dj\s*set|live\s*set|mega\s*mix|megamix|continuous mix|non[- ]?stop mix|dj mix|full set|live mix|festival set|deep house|tech house|house remix|techno remix|edm remix|podcast|sample pack|type beat)\b', str(s.get('title',x.get('title',''))), re.I):
        if vid: blocked.add(vid)
    elif not v:
        keep.append(x)
    elif v.get('status',{}).get('privacyStatus') != 'public':
        continue
    else:
        keep.append(x)
if isinstance(raw,dict):
    raw['videos']=keep
else:
    raw=keep
p.write_text(json.dumps(raw,ensure_ascii=False,indent=2)+'\n')
bp.write_text(json.dumps(sorted(blocked),indent=2)+'\n')
print('AI audit removed:',len(rows)-len(keep),'API metadata returned:',len(meta),'of',len(ids))
