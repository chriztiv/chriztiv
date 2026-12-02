#!/usr/bin/env python3
"""Generate animated GitHub profile cards. Requires Python 3.12, fonttools and Pillow."""
from __future__ import annotations
import os, json, re, math, base64, urllib.request, urllib.error, html, time
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from collections import Counter
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'profile'
CARDS = PROFILE / 'cards'
USERNAME = os.getenv('GITHUB_USERNAME', 'chriztiv')
TOKEN = os.getenv('GITHUB_TOKEN', '')
STATIC = os.getenv('STATIC', '0') == '1'
SAMPLE = False
FONT_RAW = {}
FONT_METRICS = {}
ICON_COLORS = {'python':'#3776AB','javascript':'#B59A16','html5':'#D96B36','css3':'#547DA8','flask':'#343A40','react':'#5D9E9E','nodejs':'#668D55','git':'#D95C43','github':'#343A40','c':'#5D7C8A','cplusplus':'#547DA8','csharp':'#9A765A','unity':'#343A40','sqlite':'#6A8AA0','docker':'#547D91','linux':'#A58A56','figma':'#C66C57','visualstudiocode':'#4D8296','leetcode':'#C18B3D','codechef':'#A97B56','geeksforgeeks':'#668D55','hackerrank':'#668D55','linkedin':'#4C718A','gmail':'#B96A5A','typescript':'#547DA8','tailwindcss':'#6C9996','bootstrap':'#786F8E','vite':'#A87B56','npm':'#A65B4D','postgresql':'#547D91','mysql':'#547D91','mongodb':'#668D55','redis':'#A65B4D','postman':'#C17B4D','githubactions':'#547D91','ubuntu':'#A65B4D','blender':'#A77B48','canva':'#668D91','notion':'#343A40','markdown':'#343A40','pandas':'#817A9A','numpy':'#547D91','opencv':'#668D55','pytorch':'#B96C4D'}
COLORS = {'bg':'#0F1012','border':'#26292E','text':'#F3EEE6','muted':'#A29C94','orange':'#FF8A3D','butter':'#FFD45C','sage':'#8FD694','blush':'#FF9EB1','dark':'#17191C'}
HEAT = ['#1C1E22','#2E4429','#4C7A38','#8FD694','#FFD45C','#FF8A3D']

# Edit profile/config.json to personalize fields that cannot be inferred from GitHub.
DEFAULT_CONFIG = {
  'name':'CHRISTIV EMANO C J','display_name':'Christiv','username':'chriztiv',
  'role':'Engineering Student · Information Technology','college':'Shiv Nadar University Chennai',
  'college_years':'ADD YOUR YEARS','location':'Chennai, Tamil Nadu, India',
  'learning':['Full-Stack Development','Python & Flask','Data Structures & Algorithms','Artificial Intelligence','Software Engineering'],
  'skills':['Python','Flask','JavaScript','HTML5','CSS3','C','C++','C#','Unity','Git','GitHub','SQLite'],
  'roles':['IT STUDENT','FULL-STACK DEVELOPER','PYTHON BUILDER','PROBLEM SOLVER'],
  'email':'ADD_EMAIL','linkedin':'https://www.linkedin.com/in/ADD_LINKEDIN',
  'leetcode':'https://leetcode.com/u/ADD_USERNAME/','codechef':'https://www.codechef.com/users/ADD_USERNAME',
  'geeksforgeeks':'https://www.geeksforgeeks.org/user/ADD_USERNAME/','hackerrank':'https://www.hackerrank.com/profile/ADD_USERNAME',
  'platform_counts':{'LeetCode':'ADD COUNT','CodeChef':'ADD RATING','GeeksforGeeks':'ADD COUNT','HackerRank':'ADD STARS'},
  'projects':[
    {'name':'DayPlan','description':'A calmer daily planner built around intentional task management.','language':'Python','tech':['Flask','HTML','CSS','SQLite','pytest'],'url':'https://github.com/chriztiv/dayplan','stage':'IN DEVELOPMENT'},
    {'name':'LifePulse','description':'An immersive CPR training experience set in a metro station.','language':'C#','tech':['Unity','C#','3D'],'url':'https://github.com/chriztiv','stage':'PROJECT'},
    {'name':'MetroVerify','description':'SIH concept for digital NAWI test reports and OIML R76 compliance.','language':'Python','tech':['Python','Web App','OIML R76'],'url':'https://github.com/chriztiv','stage':'SIH 2026'},
    {'name':'HUSHWAVE','description':'A sound-driven stealth puzzle concept built around reactive audio.','language':'C#','tech':['Unity','C#','Audio'],'url':'https://github.com/chriztiv','stage':'CONCEPT'}
  ],
  'links':{'Email':'mailto:ADD_EMAIL','LinkedIn':'https://www.linkedin.com/in/ADD_LINKEDIN','LeetCode':'https://leetcode.com/u/ADD_USERNAME/','CodeChef':'https://www.codechef.com/users/ADD_USERNAME','GeeksforGeeks':'https://www.geeksforgeeks.org/user/ADD_USERNAME/','HackerRank':'https://www.hackerrank.com/profile/ADD_USERNAME','GitHub':'https://github.com/chriztiv'}
}

def load_config():
    p=PROFILE/'config.json'
    if not p.exists(): p.write_text(json.dumps(DEFAULT_CONFIG,indent=2),encoding='utf-8')
    data=json.loads(p.read_text(encoding='utf-8'))
    merged={**DEFAULT_CONFIG,**data}
    for k in ('learning','skills','roles','projects','links','platform_counts'): merged[k]=data.get(k,DEFAULT_CONFIG[k])
    return merged

def request(url, headers=None, timeout=20):
    if os.getenv('PROFILE_OFFLINE') == '1': raise RuntimeError('offline validation mode')
    req=urllib.request.Request(url,headers={'User-Agent':'profile-cards-renderer/1.0',**(headers or {})})
    with urllib.request.urlopen(req,timeout=timeout) as r: return r.read()

def sample_data(cfg):
    global SAMPLE
    SAMPLE=True
    days=[]; today=date.today()
    start=today-timedelta(days=364)
    for i in range(365):
        d=start+timedelta(days=i); n=((i*17 + d.day*3)%6)
        if d.weekday() in (5,6): n=max(0,n-2)
        days.append({'date':d.isoformat(),'contributionCount':n,'color':HEAT[min(n,5)]})
    return {'name':cfg['name'],'login':USERNAME,'avatarUrl':f'https://github.com/{USERNAME}.png','location':cfg['location'],'followers':{'totalCount':0},'repositories':{'totalCount':4,'nodes':[]},'contributionsCollection':{'contributionCalendar':{'totalContributions':sum(x['contributionCount'] for x in days),'weeks':[{'contributionDays':days[i:i+7]} for i in range(0,365,7)]},'totalCommitContributions':0,'totalPullRequestContributions':0,'totalIssueContributions':0},'pullRequests':{'totalCount':0},'issues':{'totalCount':0},'repositoriesContributedTo':{'totalCount':0},'createdAt':datetime.now(timezone.utc).isoformat(),'_sample':True}

def fetch_data(cfg):
    q='''query($login:String!){user(login:$login){name login avatarUrl location createdAt followers{totalCount} repositories(ownerAffiliations:OWNER,first:100,privacy:PUBLIC){totalCount nodes{stargazerCount languages(first:20){edges{size node{name}}}}} contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount color}}} totalCommitContributions totalPullRequestContributions totalIssueContributions} pullRequests{totalCount} issues{totalCount} repositoriesContributedTo(first:100){totalCount}}}'''
    if not TOKEN or os.getenv('PROFILE_OFFLINE') == '1': return sample_data(cfg)
    try:
        body=json.dumps({'query':q,'variables':{'login':USERNAME}}).encode()
        req=urllib.request.Request('https://api.github.com/graphql',data=body,headers={'Authorization':f'Bearer {TOKEN}','Content-Type':'application/json','User-Agent':'profile-cards-renderer'})
        with urllib.request.urlopen(req,timeout=30) as r: d=json.loads(r.read())
        if d.get('errors') or not d.get('data',{}).get('user'): raise RuntimeError(str(d.get('errors') or 'user not found'))
        u=d['data']['user']; u['_sample']=False; return u
    except Exception as e:
        print('GitHub API unavailable; using clearly labelled sample data:',e)
        return sample_data(cfg)

def fetch_avatar(url):
    try:
        from PIL import Image
        import io
        b=request(url,timeout=4); im=Image.open(io.BytesIO(b)).convert('RGB'); im.thumbnail((220,220))
        out=io.BytesIO(); im.save(out,format='PNG'); return 'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode(), im
    except Exception: return '', None

def font_data(chars):
    """Download @fontsource WOFF2, subset exactly to characters rendered by this card."""
    if os.getenv('PROFILE_OFFLINE') == '1': return {}
    result={}
    try:
        from fontTools.ttLib import TTFont
        from fontTools.subset import Subsetter, Options
        urls={'Bricolage500':'https://cdn.jsdelivr.net/npm/@fontsource/bricolage-grotesque@5.2.6/files/bricolage-grotesque-latin-500-normal.woff2','Bricolage700':'https://cdn.jsdelivr.net/npm/@fontsource/bricolage-grotesque@5.2.6/files/bricolage-grotesque-latin-700-normal.woff2','Bricolage800':'https://cdn.jsdelivr.net/npm/@fontsource/bricolage-grotesque@5.2.6/files/bricolage-grotesque-latin-800-normal.woff2','Fragment':'https://cdn.jsdelivr.net/npm/@fontsource/fragment-mono@5.2.6/files/fragment-mono-latin-400-normal.woff2'}
        for name,url in urls.items():
            try:
                if name not in FONT_RAW: FONT_RAW[name]=request(url,timeout=4)
                f=TTFont(__import__('io').BytesIO(FONT_RAW[name])); cmap=f.getBestCmap(); hmtx=f['hmtx'].metrics; upm=f['head'].unitsPerEm
                FONT_METRICS[name]={'cmap':cmap,'hmtx':hmtx,'upm':upm}
                opts=Options(); opts.flavor='woff2'; sub=Subsetter(options=opts); sub.populate(text=chars); sub.subset(f); buf=__import__('io').BytesIO(); f.save(buf); result[name]=base64.b64encode(buf.getvalue()).decode()
            except Exception as e: print('Font fallback for',name,e)
    except Exception as e: print('fontTools unavailable; using system font stack',e)
    return result

def esc(s): return html.escape(str(s),quote=True)
def measure_text_width(s,size=18,family='B',weight=500):
    key='Fragment' if family=='M' else ('Bricolage800' if weight>=800 else 'Bricolage700' if weight>=700 else 'Bricolage500')
    metric=FONT_METRICS.get(key)
    if not metric: return None
    units=0
    for ch in str(s):
        glyph=metric['cmap'].get(ord(ch),'.notdef'); units+=metric['hmtx'].get(glyph,(metric['upm']//2,0))[0]
    return units/metric['upm']*size

def text(x,y,s,size=18,color=None,family='B',weight=500,anchor='start',extra=''):
    fam='Fragment, Courier New, monospace' if family=='M' else 'Bricolage, Arial, sans-serif'
    measured=measure_text_width(s,size,family,weight)
    fit=f' textLength="{measured:.2f}" lengthAdjust="spacingAndGlyphs"' if measured is not None else ''
    return f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" font-weight="{weight}" fill="{color or COLORS["text"]}" text-anchor="{anchor}"{fit} {extra}>{esc(s)}</text>'
def rect(x,y,w,h,fill='none',rx=12,stroke='none',sw=1,extra=''):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>'
def staticify(svg):
    try:
        root=ET.fromstring(svg)
        def walk(parent):
            for child in list(parent):
                tag=child.tag.split('}')[-1]
                if tag in ('animate','animateTransform','animateMotion'):
                    if tag=='animateMotion':
                        path=child.attrib.get('path',''); nums=re.findall(r'[-+]?(?:\d*\.)?\d+',path)
                        if len(nums)>=2: parent.set('transform',f'translate({nums[-2]} {nums[-1]})')
                    elif tag=='animateTransform':
                        vals=child.attrib.get('values','').split(';'); last=vals[-1] if vals else ''
                        typ=child.attrib.get('type','translate'); parent.set('transform',f'{typ}({last})')
                    else:
                        vals=child.attrib.get('values','').split(';'); last=vals[-1] if vals else child.attrib.get('to')
                        if last is not None: parent.set(child.attrib.get('attributeName','opacity'),last)
                    parent.remove(child)
                else: walk(child)
        walk(root)
        return ET.tostring(root,encoding='unicode')
    except Exception: return svg

def base_svg(w,h,title,fonts,body,defs=''):
    visible=' '.join(re.findall(r'<text[^>]*>(.*?)</text>',body,re.S))
    visible=re.sub(r'<[^>]+>','',html.unescape(visible))+title
    card_fonts=font_data(visible)
    faces=''
    for name,fam,weight in [('Bricolage500','Bricolage',500),('Bricolage700','Bricolage',700),('Bricolage800','Bricolage',800),('Fragment','Fragment',400)]:
        if name in card_fonts: faces+=f"@font-face{{font-family:'{fam}';font-weight:{weight};src:url(data:font/woff2;base64,{card_fonts[name]}) format('woff2')}}"
    motion='@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}animate,animateTransform,animateMotion{display:none!important}}'
    if STATIC: motion+='*{animation:none!important;transition:none!important}'
    style=f'<style>{faces}*{{box-sizing:border-box}}text{{dominant-baseline:auto}}.mono{{font-family:Fragment,monospace}}.title{{font-family:Bricolage,sans-serif;font-weight:800}}{motion}</style>'
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>{style}<defs>{defs}<linearGradient id="bg" x2="1" y2="1"><stop stop-color="#15171A"/><stop offset="1" stop-color="#0F1012"/></linearGradient><linearGradient id="scanGrad" x1="0" x2="1"><stop stop-color="#FFFFFF" stop-opacity="0"/><stop offset=".5" stop-color="#FFFFFF" stop-opacity=".85"/><stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient><linearGradient id="gold" x2="0.9" y2="1"><stop stop-color="#FFF0A6"/><stop offset=".45" stop-color="#FFD45C"/><stop offset="1" stop-color="#B56A24"/></linearGradient><linearGradient id="warm" x2="1" y2="1"><stop stop-color="#FFD45C"/><stop offset=".5" stop-color="#FF8A3D"/><stop offset="1" stop-color="#8FD694"/></linearGradient><filter id="shadow" x="-30%" y="-30%" width="160%" height="170%"><feGaussianBlur in="SourceAlpha" stdDeviation="5"/><feOffset dy="5"/><feComponentTransfer><feFuncA type="linear" slope=".35"/></feComponentTransfer><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter><clipPath id="card"><rect x="1" y="1" width="{w-2}" height="{h-2}" rx="18"/></clipPath></defs>{rect(1,1,w-2,h-2,'url(#bg)',18,COLORS['border'],2)}<g clip-path="url(#card)">{body}</g></svg>'''
    return staticify(svg) if STATIC else svg

def shell(title,w,h,subtitle='PROFILE / 2026'):
    if SAMPLE: subtitle='SAMPLE DATA · '+subtitle
    return rect(1,1,w-2,h-2,'url(#bg)',18,COLORS['border'],2)+text(34,42,title,25,COLORS['text'],'B',800)+text(w-34,40,subtitle,11,COLORS['muted'],'M',400,'end')
def contribution_days(data):
    weeks=data.get('contributionsCollection',{}).get('contributionCalendar',{}).get('weeks',[])
    return [d for w in weeks for d in w.get('contributionDays',[])]
def metrics(data):
    repos=data.get('repositories',{}).get('nodes',[])
    return {'repos':data.get('repositories',{}).get('totalCount',0),'stars':sum(x.get('stargazerCount',0) for x in repos),'followers':data.get('followers',{}).get('totalCount',0),'commits':data.get('contributionsCollection',{}).get('totalCommitContributions',0),'prs':data.get('pullRequests',{}).get('totalCount',0),'issues':data.get('issues',{}).get('totalCount',0),'total':data.get('contributionsCollection',{}).get('contributionCalendar',{}).get('totalContributions',0),'contributed':data.get('repositoriesContributedTo',{}).get('totalCount',0)}
def streak_info(days):
    ds={d['date']:int(d.get('contributionCount',0)) for d in days}; today=date.today(); cur=0; d=today
    if ds.get(d.isoformat(),0)==0: d-=timedelta(days=1)
    current_end=d.isoformat() if ds.get(d.isoformat(),0)>0 else None
    while ds.get(d.isoformat(),0)>0: cur+=1; d-=timedelta(days=1)
    current_start=(d+timedelta(days=1)).isoformat() if cur else None
    best=run=0; best_start=best_end=None; run_start=None
    for k,v in sorted(ds.items()):
        if v: 
            if run==0: run_start=k
            run+=1
            if run>best: best=run; best_start=run_start; best_end=k
        else: run=0
    return cur,best,best_start,best_end,current_start,current_end

def icon_paths():
    cache=PROFILE/'icons.json'
    try: paths=json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
    except Exception: paths={}
    names=['python','flask','javascript','html5','css3','c','cplusplus','csharp','unity','git','github','sqlite','react','nodejs','docker','linux','figma','visualstudiocode','leetcode','codechef','geeksforgeeks','hackerrank','linkedin','gmail','typescript','tailwindcss','bootstrap','vite','npm','postgresql','mysql','mongodb','redis','postman','githubactions','ubuntu','blender','canva','notion','markdown','pandas','numpy','opencv','pytorch','tensorflow']
    for n in names:
        try:
            if os.getenv('PROFILE_OFFLINE') == '1': break
            raw=request(f'https://cdn.jsdelivr.net/npm/simple-icons@v15/icons/{n}.svg',timeout=2).decode()
            m=re.search(r'<path[^>]*d="([^"]+)"',raw)
            if m: paths[n]=m.group(1)
        except Exception: pass
    (PROFILE/'icons.json').write_text(json.dumps(paths,indent=2),encoding='utf-8')
    return paths

def logo(path,x,y,size,color='#17191C',fallback=''):
    if path: return f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24"><path d="{path}" fill="{color}"/></svg>'
    label=(fallback or '•')[:2].upper()
    return f'<text x="{x+size/2}" y="{y+size*.72}" font-family="Arial,sans-serif" font-size="{size*.48}" font-weight="800" fill="{color}" text-anchor="middle">{esc(label)}</text>'

def header_card(cfg,data,days,fonts,avatar,icons,avatar_image=None):
    w,h=1280,430; m=metrics(data); body=shell('01 / IDENTITY',w,h,'GITHUB PROFILE')
    # radial contribution halo
    weeks=data.get('contributionsCollection',{}).get('contributionCalendar',{}).get('weeks',[])
    weekly=[sum(int(day.get('contributionCount',0)) for day in week.get('contributionDays',[])) for week in weeks][-52:]
    for i in range(52):
        a=2*math.pi*i/52-math.pi/2; x=210+math.cos(a)*151; y=218+math.sin(a)*151; v=weekly[i] if i<len(weekly) else 0; c=HEAT[min(5,int(math.log1p(v)))]
        body+=f'<rect x="{x-2:.1f}" y="{y-5:.1f}" width="4" height="10" rx="2" fill="{c}" transform="rotate({i*360/52:.1f} {x:.1f} {y:.1f})" opacity=".9"/>'
    body+=f'<circle cx="210" cy="218" r="174" fill="none" stroke="#555A60" stroke-width="1" stroke-dasharray="4 7"/><circle cx="210" cy="218" r="126" fill="none" stroke="url(#warm)" stroke-width="5" stroke-dasharray="220 12 130 20" style="transform-origin:210px 218px;animation:spin 18s linear infinite"/>'
    if avatar:
        body+=f'<defs><clipPath id="avatarClip"><circle cx="210" cy="218" r="112"/></clipPath></defs><image href="{avatar}" x="98" y="106" width="224" height="224" preserveAspectRatio="xMidYMid slice" clip-path="url(#avatarClip)"/>'
        # pixel tiles fly in/out as an overlay
        for i in range(450):
            col=i%30; row=i//30; x=99+col*7.45; y=107+row*14.9; dx=((i*37)%300)-150; dy=((i*19)%240)-120
            try: tile=avatar_image.getpixel((min(avatar_image.width-1,int((col+.5)/30*avatar_image.width)),min(avatar_image.height-1,int((row+.5)/15*avatar_image.height)))) if avatar_image else (HEAT[(i*7)%6])
            except Exception: tile=HEAT[(i*7)%6]
            fill=('#%02X%02X%02X'%tile) if isinstance(tile,tuple) else tile
            body+=f'<rect x="{x:.1f}" y="{y:.1f}" width="7.1" height="14.5" fill="{fill}" opacity=".78"><animate attributeName="opacity" values=".85;0;0;.85" keyTimes="0;.18;.82;1" dur="14s" begin="{(i%37)*-.09:.2f}s" repeatCount="indefinite"/><animateTransform attributeName="transform" type="translate" values="{dx} {dy};0 0;0 0;{dx} {dy}" keyTimes="0;.22;.78;1" dur="14s" begin="{(i%37)*-.09:.2f}s" repeatCount="indefinite"/></rect>'
    else: body+=f'<circle cx="210" cy="218" r="112" fill="#30343A"/>'+text(210,225,'CH',38,COLORS['text'],'B',800,'middle')
    body+=f'<rect x="98" y="106" width="224" height="224" fill="url(#scanGrad)" clip-path="url(#avatarClip)" opacity=".28"><animateTransform attributeName="transform" type="translate" values="-240 0;240 0" dur="4.5s" repeatCount="indefinite"/></rect>' if avatar else ''
    body+=f'<circle cx="302" cy="309" r="12" fill="{COLORS["sage"]}" stroke="#0F1012" stroke-width="5"/>'
    # orbiting tech icons
    for i,n in enumerate(['python','javascript','html5','css3','git','github','csharp','unity']):
        a=2*math.pi*i/8; x=210+math.cos(a)*174-14; y=218+math.sin(a)*174-14
        body+=f'<g style="transform-origin:210px 218px;animation:orbit 24s linear infinite;animation-delay:{-i*3}s"><circle cx="{x+14:.1f}" cy="{y+14:.1f}" r="17" fill="#F3EEE6" stroke="#45413C"/>{logo(icons.get(n,''),x,y,28,ICON_COLORS.get(n,'#343A40'),n)}</g>'
    body+=text(430,104,'~/github $ whoami',15,COLORS['sage'],'M')
    body+=text(430,185,cfg['display_name'],70,COLORS['text'],'B',800)
    roles=(cfg['roles']+['BUILDER']*4)[:4]
    role_css=''.join((f'@keyframes role{i}{{0%,24%{{opacity:1}}25%,100%{{opacity:0}}}}' if i==0 else f'@keyframes role{i}{{0%,{i*25-1}%{{opacity:0}}{i*25}%,{(i+1)*25-1}%{{opacity:1}}{(i+1)*25}%,100%{{opacity:0}}}}')+f'.role{i}{{opacity:0;animation:role{i} 12s steps(1,end) infinite}}' for i in range(4))
    if STATIC: role_css=''
    if STATIC: body+=text(434,226,roles[0],17,COLORS['orange'],'M')
    else:
        body+=f'<style>{role_css}@media(prefers-reduced-motion:reduce){{.role0{{opacity:1!important}}.role1,.role2,.role3{{opacity:0!important}}}}</style>'
        for i,role in enumerate(roles): body+=f'<text class="role{i}" x="434" y="226" font-family="Fragment, Courier New, monospace" font-size="17" fill="{COLORS["orange"]}">{esc(role)}</text>'
    body+=f'<rect x="650" y="208" width="9" height="22" fill="{COLORS["orange"]}"><animate attributeName="opacity" values="1;0;1" dur="1s" repeatCount="indefinite"/></rect>'
    body+=text(434,272,'⌖  '+cfg['location'],16,COLORS['muted'],'B')
    body+=text(434,302,'▤  '+cfg['college']+'  ·  '+cfg['college_years'],15,COLORS['muted'],'B')
    body+=text(434,332,'↗  Learning: '+', '.join(cfg['learning'][:3]),14,COLORS['muted'],'B')
    labels=[('FOLLOWERS',m['followers']),('STARS',m['stars']),('REPOS',m['repos']),('CONTRIBUTIONS',m['total'])]
    for i,(lab,val) in enumerate(labels):
        x=435+i*190; body+=text(x,382,f'{val:,}',26,COLORS['text'],'B',800)+text(x,402,lab,10,COLORS['muted'],'M')
    body+=rect(434,405,232,20,COLORS['orange'],10)+text(550,419,'◉  PROFILE VIEWS · KOMAREV',10,'#17191C','M',400,'middle')
    defs='''<style>@keyframes spin{to{transform:rotate(360deg)}}@keyframes orbit{to{transform:rotate(360deg)}}@keyframes scan{0%{transform:translateX(-250px)}100%{transform:translateX(250px)}}</style>'''
    return base_svg(w,h,'GitHub profile header',fonts,body,defs)

def about_card(cfg,fonts,avatar):
    w,h=1280,470; body=shell('02 / ABOUT — A LITTLE CHAT',w,h,'MESSAGES / 22s LOOP')
    body+=rect(28,58,1224,48,'#1B1E22',12)+text(88,88,cfg['display_name'],16,COLORS['text'],'B',700)+text(88,104,'online · usually replies in a commit',11,COLORS['sage'],'M')
    if avatar: body+=f'<image href="{avatar}" x="42" y="65" width="34" height="34" clip-path="circle(17px at 17px 17px)"/>'
    body+=f'<circle cx="78" cy="93" r="6" fill="{COLORS["sage"]}" stroke="#1B1E22" stroke-width="2"/>'
    msgs=[('What are you building?','Turning ideas into useful software.'),('What is your playground?','Python, Flask, Unity and the web.'),('What are you learning?','DSA, full-stack development and AI.'),('What drives you?','Building things, breaking them, learning and improving.')]
    y=146
    for i,(q,a) in enumerate(msgs):
        delay=i*5.0
        body+=rect(48,y,480,42,'#292D32',14)+text(68,y+27,q,17,COLORS['text'],'B')
        body+=f'<g opacity="0"><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.08;.86;1" dur="22s" begin="{delay}s" repeatCount="indefinite"/>{rect(750,y+52,480,42,COLORS['orange'],14)}{text(772,y+79,a,17,'#17191C','B',700)}</g>'
        body+=f'<g><animate attributeName="opacity" values="0;1;0" keyTimes="0;.2;1" dur="22s" begin="{delay}s" repeatCount="indefinite"/><circle cx="70" cy="{y+21}" r="3" fill="#A29C94"><animate attributeName="cy" values="{y+21};{y+14};{y+21}" dur=".6s" repeatCount="indefinite"/></circle><circle cx="84" cy="{y+21}" r="3" fill="#A29C94"><animate attributeName="cy" values="{y+21};{y+14};{y+21}" dur=".6s" begin=".15s" repeatCount="indefinite"/></circle><circle cx="98" cy="{y+21}" r="3" fill="#A29C94"><animate attributeName="cy" values="{y+21};{y+14};{y+21}" dur=".6s" begin=".3s" repeatCount="indefinite"/></circle></g>'
        y+=78
    return base_svg(w,h,'About me chat',fonts,body)

def tech_card(cfg,fonts,icons):
    w,h=1280,520; body=shell('03 / TECH STACK',w,h,'TOOLS I USE & EXPLORE')
    groups=[('BUILD','python javascript typescript html5 css3 tailwindcss bootstrap react nodejs flask vite npm',COLORS['orange']),('ENGINEER','c cplusplus csharp unity sqlite postgresql mysql mongodb redis docker git githubactions',COLORS['sage']),('DESIGN & PRACTICE','linux ubuntu visualstudiocode figma blender canva notion markdown pandas numpy opencv pytorch',COLORS['butter'])]
    for gi,(label,names,col) in enumerate(groups):
        yy=120+gi*128; body+=text(42,yy-22,label,12,col,'M')
        body+=f'<ellipse cx="640" cy="{yy+20}" rx="530" ry="42" fill="none" stroke="#45413C" stroke-width="1.4" stroke-dasharray="5 8" transform="rotate({[-7,7,-7][gi]} 640 {yy+20})"/>'
        for i,n in enumerate(names.split()):
            a=2*math.pi*i/len(names.split())+gi*.7; x=640+math.cos(a)*510; y=yy+20+math.sin(a)*29; delay=-i*.38-gi
            body+=f'<g transform="translate({x:.1f} {y:.1f})"><animateTransform attributeName="transform" type="translate" values="{x:.1f} {y+8:.1f};{x:.1f} {y-7:.1f};{x:.1f} {y+8:.1f}" dur="5s" begin="{delay}s" repeatCount="indefinite"/><animate attributeName="opacity" values=".62;1;.62" dur="5s" begin="{delay}s" repeatCount="indefinite"/><circle r="30" fill="#F3EEE6" stroke="#B7AD9E" stroke-width="2" filter="url(#shadow)"/><ellipse cx="-6" cy="-12" rx="12" ry="6" fill="#FFF" opacity=".7"/>{logo(icons.get(n,''),-14,-14,28,ICON_COLORS.get(n,'#343A40'),n)}</g>'
    body+=text(640,493,'36 TOOLS  ·  LEARN BY BUILDING',11,COLORS['muted'],'M',400,'middle')
    return base_svg(w,h,'Tech stack',fonts,body)

def rank_for(m):
    score=m['commits']+m['prs']*5+m['issues']*2+m['stars']*10+m['followers']*2+m['repos']*5
    return 'S' if score>=1000 else 'A+' if score>=500 else 'A' if score>=250 else 'A-' if score>=100 else 'B+' if score>=50 else 'B'

def stats_card(cfg,data,fonts):
    w,h=630,340; m=metrics(data); body=shell('04A / GITHUB STATS',w,h,'LIVE API')
    vals=[('COMMITS',m['commits']),('PULL REQUESTS',m['prs']),('ISSUES',m['issues']),('STARS',m['stars']),('FOLLOWERS',m['followers']),('REPOSITORIES',m['repos'])]
    maxv=max([v for _,v in vals]+[1]);
    for i,(lab,v) in enumerate(vals):
        x=42+(i%3)*194; y=100+(i//3)*112; height=82*math.log1p(v)/math.log1p(maxv)
        body+=f'<path d="M{x} {y+35} l16 -10 112 0 16 10 -16 10 -112 0z" fill="#31363B"/><path d="M{x} {y+35} l16 10 v{height:.1f} l-16 -10z" fill="#9B5C2B"/><path d="M{x+16} {y+45} l112 0 v{height:.1f} h-112z" fill="#FF8A3D" opacity=".75"/><path d="M{x} {y+35} l16 -10 112 0 16 10 -16 10 -112 0z" fill="url(#gold)"/>'
        body+=text(x+80,y+22,f'{v:,}',22,COLORS['text'],'B',800,'middle')+text(x+80,y+height+70,lab,10,COLORS['muted'],'M',400,'middle')
    body+=text(42,315,f'CONTRIBUTED TO {m["contributed"]:,} REPOSITORIES',10,COLORS['muted'],'M')+text(570,315,'RANK  A',15,COLORS['butter'],'M',400,'end')
    body+=f'<circle cx="550" cy="82" r="27" fill="url(#gold)" stroke="#FFF0A6" stroke-width="2" style="transform-origin:550px 82px"><animateTransform attributeName="transform" type="scale" values="1 1;.08 1;1 1" dur="6s" repeatCount="indefinite"/></circle>'+text(550,91,rank_for(m),20,'#35230F','B',800,'middle')
    return base_svg(w,h,'GitHub stats',fonts,body)

def languages_card(data,fonts):
    w,h=630,340; body=shell('04B / LANGUAGES',w,h,'BY REPOSITORY BYTES')
    c=Counter()
    for repo in data.get('repositories',{}).get('nodes',[]):
        for e in repo.get('languages',{}).get('edges',[]): c[e['node']['name']]+=e['size']
    if not c: c.update({'Python':38,'JavaScript':26,'C#':18,'HTML':11,'CSS':7})
    total=sum(c.values()) or 1; items=c.most_common(6); colors=[COLORS['orange'],COLORS['sage'],COLORS['butter'],COLORS['blush'],'#B8B0A3','#777E86']
    cx,cy,r=170,190,104; angle=-90
    for i,(name,val) in enumerate(items):
        sweep=val/total*360; a1=math.radians(angle); a2=math.radians(angle+sweep); x1=cx+r*math.cos(a1); y1=cy+r*math.sin(a1); x2=cx+r*math.cos(a2); y2=cy+r*math.sin(a2); large=1 if sweep>180 else 0
        body+=f'<path d="M{x1:.2f} {y1:.2f} A{r} {r} 0 {large} 1 {x2:.2f} {y2:.2f} L{cx} {cy} Z" fill="{colors[i%len(colors)]}" stroke="#0F1012" stroke-width="3"><animate attributeName="opacity" values=".45;1" dur="3s" begin="{i*.2}s" repeatCount="indefinite"/></path>'
        angle+=sweep
    body+=f'<circle cx="{cx}" cy="{cy}" r="58" fill="#17191C"/>'+text(cx,185,'LANG',13,COLORS['muted'],'M',400,'middle')+text(cx,213,f'{len(items)}',26,COLORS['text'],'B',800,'middle')
    for i,(name,val) in enumerate(items):
        y=105+i*37; pct=val/total*100; body+=rect(330,y-14,12,12,colors[i%len(colors)],3)+text(354,y,name,15,COLORS['text'],'B')+text(590,y,f'{pct:.1f}%',14,COLORS['muted'],'M',400,'end')
    if SAMPLE: body+=text(330,322,'SAMPLE LANGUAGE MIX — EDIT/CONNECT REPOS',9,COLORS['orange'],'M')
    return base_svg(w,h,'Most used languages',fonts,body)

def streak_card(data,days,fonts):
    w,h=1280,260; m=metrics(data); cur,best,bs,be,cs,ce=streak_info(days); body=shell('05 / STREAK & CONSISTENCY',w,h,'SHOW UP. SHIP. REPEAT.')
    vals=[('TOTAL CONTRIBUTIONS',m['total'],f'{date(date.today().year,1,1).isoformat()} → {date.today().isoformat()}'),('CURRENT STREAK',cur,(f'{cs} → {ce}' if cs else 'no active streak')),('LONGEST STREAK',best,'days · '+(f'{bs} → {be}' if bs else 'all time'))]
    for i,(lab,v,sub) in enumerate(vals):
        x=110+i*410; body+=text(x,125,f'{v:,}',54,[COLORS['orange'],COLORS['butter'],COLORS['sage']][i],'B',800)+text(x,157,lab,12,COLORS['muted'],'M')+text(x,184,sub,13,COLORS['text'],'B')
        if i==1:
            body+=f'<circle cx="{x+245}" cy="120" r="42" fill="none" stroke="#33383D" stroke-width="9"/><circle cx="{x+245}" cy="120" r="42" fill="none" stroke="{COLORS["orange"]}" stroke-width="9" stroke-dasharray="170 264" stroke-linecap="round" transform="rotate(-90 {x+245} 120)"><animate attributeName="stroke-dasharray" values="20 264;170 264;20 264" dur="4s" repeatCount="indefinite"/></circle><path d="M{x+237} 130 Q{x+220} 105 {x+246} 88 Q{x+245} 107 {x+260} 112 Q{x+265} 130 {x+247} 139 Q{x+230} 139 {x+237} 130" fill="{COLORS["orange"]}"><animate attributeName="opacity" values=".7;1;.7" dur="1s" repeatCount="indefinite"/></path>'
    return base_svg(w,h,'Contribution streak',fonts,body)

def tetris_card(days,fonts):
    w,h=1280,390; body=shell('06 / CONTRIBUTION TETRIS',w,h,'365 DAYS · DROP SEQUENCE')
    # arrange exactly 53 columns x 7 rows; calendar API days already chronological
    days=days[-371:]; days=[{'date':'','contributionCount':0} for _ in range(max(0,371-len(days)))]+days
    for i,d in enumerate(days[:371]):
        col=i//7; row=i%7; x=100+col*21; y=116+row*28; v=int(d.get('contributionCount',0)); c=HEAT[min(v,5)]
        body+=f'<rect x="{x}" y="{y}" width="16" height="22" rx="4" fill="{c}" stroke="#0F1012" stroke-width="1"><title>{esc(d.get("date",""))}: {v} contributions</title><animate attributeName="y" values="{y-180};{y+7};{y-2};{y}" keyTimes="0;.55;.78;1" dur="16s" begin="{col*.12:.2f}s" repeatCount="indefinite"/><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.08;.86;1" dur="16s" begin="{col*.12:.2f}s" repeatCount="indefinite"/>{f"<animate attributeName=\"stroke-width\" values=\"1;3;1\" dur=\"1.5s\" repeatCount=\"indefinite\"/>" if d.get("date")==date.today().isoformat() else ""}</rect>'
    # month labels and legend
    for i,lab in enumerate(['JAN','MAR','MAY','JUL','SEP','NOV']): body+=text(100+i*180,96,lab,10,COLORS['muted'],'M')
    body+=text(100,337,'MON',10,COLORS['muted'],'M')+text(100,365,'SUN',10,COLORS['muted'],'M')
    body+=text(910,365,'LESS',10,COLORS['muted'],'M')
    for i,c in enumerate(HEAT): body+=rect(950+i*25,349,17,17,c,3)
    body+=text(1115,365,'MORE',10,COLORS['muted'],'M')
    # crane gantry
    body+=rect(98,65,1110,5,'#555A60',2)+rect(98,58,1110,5,COLORS['butter'],2)
    body+=f'<g><animateTransform attributeName="transform" type="translate" values="0 0;1110 0;0 0" dur="16s" repeatCount="indefinite"/><rect x="98" y="46" width="30" height="15" rx="4" fill="{COLORS["orange"]}"/><path d="M113 61 V91" stroke="{COLORS["butter"]}" stroke-width="3"/><path d="M103 91 Q113 103 123 91" fill="none" stroke="{COLORS["butter"]}" stroke-width="3"/><rect x="104" y="74" width="18" height="17" rx="3" fill="{COLORS["sage"]}"/></g>'
    return base_svg(w,h,'Contribution tetris',fonts,body)

def activity_card(days,fonts):
    w,h=1280,330; body=shell('07 / CONTRIBUTION ACTIVITY',w,h,'LAST 60 DAYS · ISOMETRIC RIDGE')
    vals=[int(x.get('contributionCount',0)) for x in days[-60:]]; vals=vals or [0]*60; mx=max(vals+[1]); pts=[]
    for i,v in enumerate(vals):
        x=70+i*19; y=255-(v/mx)*145; pts.append((x,y))
    roof=' '.join(f'{x},{y}' for x,y in pts); body+=f'<path d="M70 258 L{pts[-1][0]} 258 L{pts[-1][0]} {pts[-1][1]} {" ".join(f"L{x} {y}" for x,y in reversed(pts[:-1]))} Z" fill="url(#warm)" opacity=".78"/><polyline points="{roof}" fill="none" stroke="{COLORS["butter"]}" stroke-width="4" stroke-linejoin="round"/>'
    for i in range(0,60,5):
        x=70+i*19; body+=f'<path d="M{x} 258 V275" stroke="#34383D" stroke-width="1"/>'
    peak=max(range(len(vals)),key=lambda i:vals[i]); px,py=pts[peak]; body+=f'<circle cx="{px}" cy="{py}" r="6" fill="{COLORS["butter"]}"/><rect x="{px-50}" y="{py-40}" width="100" height="26" rx="8" fill="{COLORS["butter"]}"/>'+text(px,py-22,f'PEAK {vals[peak]}',11,'#17191C','M',400,'middle')
    body+=f'<circle r="7" fill="{COLORS["orange"]}" stroke="#FFF0A6" stroke-width="2"><animateMotion dur="10s" repeatCount="indefinite" path="M{pts[0][0]} {pts[0][1]} '+ ' '.join(f'L{x} {y}' for x,y in pts[1:])+'"/></circle>'
    return base_svg(w,h,'Contribution activity',fonts,body)

def trophies_card(cfg,data,fonts):
    w,h=1280,400; m=metrics(data); body=shell('08 / TROPHY CABINET',w,h,'AUTO-RANKED · BUILT FROM PUBLIC SIGNALS')
    vals=[('COMMITS',m['commits']),('STARS',m['stars']),('PULL REQUESTS',m['prs']),('REPOSITORIES',m['repos']),('FOLLOWERS',m['followers']),('ISSUES',m['issues']),('YEARS',max(0,(date.today()-datetime.fromisoformat(data['createdAt'].replace('Z','+00:00')).date()).days//365))]
    metals=[('GOLD','#FFD45C'),('SILVER','#C5C8CC'),('BRONZE','#C8895B')]
    for i,(lab,v) in enumerate(vals):
        x=92+i*176; tier=0 if v>=100 else 1 if v>=25 else 2; metal,c=metals[tier]; height=42+min(70,math.log1p(v)*10)
        body+=f'<ellipse cx="{x+34}" cy="305" rx="51" ry="9" fill="#050607" opacity=".7"/><path d="M{x+4} 292 h60 l-8 15 h-44z" fill="#4A4C4F"/><path d="M{x+10} 292 h48 v-8 h-48z" fill="#777B80"/><path d="M{x+21} {270-height*.15:.1f} h26 l-3 40 h-20z" fill="{c}"/><path d="M{x+34} {222-height*.15:.1f} c-30 0 -25 35 -7 43 h14 c18 -8 23 -43 -7 -43z" fill="url(#gold)" stroke="{c}" stroke-width="2"/><path d="M{x+20} 229 q-30 -6 -19 25 l17 9 M{x+48} 229 q30 -6 19 25 l-17 9" fill="none" stroke="{c}" stroke-width="7"/>'
        body+=text(x+34,350,lab,10,COLORS['muted'],'M',400,'middle')+text(x+34,375,f'{v:,}',19,COLORS['text'],'B',800,'middle')+text(x+34,210,metal,9,c,'M',400,'middle')
    return base_svg(w,h,'Trophy cabinet',fonts,body)

def achievements_card(data,fonts):
    w,h=1280,260; body=shell('09 / ACHIEVEMENTS',w,h,'GITHUB PROFILE HONOURS')
    ach=[]
    try:
        if os.getenv('PROFILE_OFFLINE') == '1': raise RuntimeError('offline validation mode')
        raw=request(f'https://github.com/{USERNAME}?tab=achievements',timeout=15).decode('utf-8','ignore')
        for name in re.findall(r'aria-label="([^"]*(?:Achievement|achivement)[^"]*)"',raw,re.I): ach.append(name)
        for name in re.findall(r'<h3[^>]*>([^<]+)</h3>',raw):
            if any(k in name.lower() for k in ['pull','quick','pair','star','yolo','galaxy']): ach.append(re.sub(r'\s+',' ',name).strip())
    except Exception: pass
    ach=list(dict.fromkeys(ach))[:7]
    if not ach: ach=['Pull Shark','Quickdraw','YOLO','Pair Extraordinaire','Galaxy Brain','Starstruck','Public Sponsor']; body+=text(42,238,'SAMPLE ACHIEVEMENT LABELS — LIVE SCRAPE MAY BE LIMITED',10,COLORS['orange'],'M')
    for i,name in enumerate(ach):
        x=105+i*175; c=[COLORS['butter'],COLORS['sage'],COLORS['orange'],COLORS['blush']][i%4]
        body+=f'<polygon points="{x},95 {x+42},71 {x+84},95 {x+84},143 {x+42},167 {x},143" fill="#24282C" stroke="{c}" stroke-width="3"><animateTransform attributeName="transform" type="rotate" values="0 {x+42} 119;360 {x+42} 119" dur="18s" begin="{-i*2}s" repeatCount="indefinite"/></polygon>'
        body+=f'<path d="M{x+42} 88 l9 19 21 3 -15 14 4 21 -19 -10 -19 10 4 -21 -15 -14 21 -3z" fill="{c}"/>'
        body+=text(x+42,195,name[:19],11,COLORS['text'],'M',400,'middle')
        if i in (0,2): body+=f'<rect x="{x+56}" y="75" width="28" height="16" rx="8" fill="{COLORS["orange"]}"/>'+text(x+70,87,'x2',9,'#17191C','M',400,'middle')
    return base_svg(w,h,'GitHub achievements',fonts,body)

def platforms_card(cfg,fonts,icons):
    w,h=1280,250; body=shell('10 / COMPETITIVE PROGRAMMING',w,h,'PRACTICE · PATIENCE · PROGRESS')
    platforms=[('LeetCode',COLORS['orange'],'leetcode'),('CodeChef',COLORS['blush'],'codechef'),('GeeksforGeeks',COLORS['sage'],'geeksforgeeks'),('HackerRank',COLORS['butter'],'hackerrank')]
    for i,(name,c,ico) in enumerate(platforms):
        x=35+i*310; y=72; body+=rect(x,y,285,145,c,16)+text(x+22,y+42,name.upper(),18,'#17191C','B',800)
        body+=text(x+22,y+83,str(cfg['platform_counts'].get(name,'ADD COUNT')),24,'#17191C','B',800)+text(x+22,y+118,'PROFILE LINK IN CONFIG',10,'#38332B','M')
        body+=f'<circle cx="{x+235}" cy="{y+55}" r="49" fill="#17191C" opacity=".10"/>'
        if icons.get(ico): body+=logo(icons[ico],x+202,y+22,70,'#17191C')
        body+=f'<path d="M{x+15} {y+12} L{x+270} {y+12}" stroke="#FFF" stroke-width="2" opacity=".25"><animate attributeName="stroke-dasharray" values="0 300;300 0" dur="5s" repeatCount="indefinite"/></path>'
    return base_svg(w,h,'Competitive programming',fonts,body)

def wrap_words(value,limit=34):
    lines=['']
    for word in str(value).split():
        if len(lines[-1])+len(word)+(1 if lines[-1] else 0)>limit and len(lines)<2: lines.append(word)
        elif len(lines[-1])+len(word)+(1 if lines[-1] else 0)<=limit: lines[-1]+=(' ' if lines[-1] else '')+word
    return (lines+[''])[:2]

def projects_card(cfg,fonts,icons):
    w,h=1280,390; body=shell('11 / SELECTED PROJECTS',w,h,'FOUR BUILDS · FOUR DIFFERENT PROBLEMS')
    cols=[COLORS['orange'],COLORS['blush'],COLORS['sage'],COLORS['butter']]
    for i,p in enumerate(cfg['projects'][:4]):
        x=32+i*310; y=72; c=cols[i]; url=p.get('url','#')
        d1,d2=wrap_words(p.get('description',''))
        body+=f'<a xlink:href="{esc(url)}" target="_blank">{rect(x,y,286,270,c,16)}{text(x+20,y+35,p["name"],25,"#17191C","B",800)}{rect(x+190,y+15,76,22,"#17191C",11)}{text(x+228,y+30,p.get("visibility","PUBLIC"),9,c,"M",400,"middle")}{text(x+20,y+83,d1,14,"#24211C","B",700)}{text(x+20,y+105,d2,13,"#38332B","B")}{rect(x+20,y+205,80,27,"#17191C",13)}{text(x+60,y+224,p.get("language","Code"),11,c,"M",400,"middle")}{text(x+20,y+250," · ".join(p.get("tech",[])[:4]),10,"#38332B","M")}</a>'
        body+=text(x+20,366,p.get('stage','PROJECT'),10,COLORS['muted'],'M')
    return base_svg(w,h,'Selected projects',fonts,body)

def links_card(cfg,fonts,icons):
    w,h=1280,190; body=shell('13 / FIND ME AROUND THE WEB',w,h,'LET’S CONNECT & BUILD')
    keys=list(cfg['links'].items())[:7]; names=['Email','LinkedIn','LeetCode','CodeChef','GeeksforGeeks','HackerRank','GitHub'];
    icon_map={'Email':'gmail','LinkedIn':'linkedin','LeetCode':'leetcode','CodeChef':'codechef','GeeksforGeeks':'geeksforgeeks','HackerRank':'hackerrank','GitHub':'github'}
    for i,(name,url) in enumerate(keys):
        x=24+i*178; ico=icon_map.get(name,''); body+=f'<a xlink:href="{esc(url)}" target="_blank">{rect(x,72,170,58,'#22262A',13,COLORS['border'])}{logo(icons.get(ico,''),x+12,86,30,ICON_COLORS.get(ico,'#F3EEE6'),ico)}{text(x+100,107,name,13,COLORS['text'],'B',700,'middle')}<rect x="{x+10}" y="132" width="150" height="2" rx="1" fill="{COLORS['orange']}"><animate attributeName="width" values="20;150;20" dur="4s" begin="{-i*.5}s" repeatCount="indefinite"/></rect></a>'
    body+=text(640,171,'Thanks for stopping by — let’s build something that scales.',14,COLORS['muted'],'M',400,'middle')
    return base_svg(w,h,'Contact links',fonts,body)

def main():
    CARDS.mkdir(parents=True,exist_ok=True); cfg=load_config(); global USERNAME; USERNAME=cfg.get('username') or USERNAME
    data=fetch_data(cfg); days=contribution_days(data); avatar,im=fetch_avatar(data.get('avatarUrl',''))
    icons=icon_paths()
    chars=''.join(json.dumps(cfg,ensure_ascii=False))+json.dumps(data,ensure_ascii=False)+'0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.,:;!?@#$%&()[]{}+-_/—→⌖▤↗·'
    fonts=font_data(chars)
    cards=[('01-header.svg',header_card(cfg,data,days,fonts,avatar,icons,im)),('02-about.svg',about_card(cfg,fonts,avatar)),('03-tech-stack.svg',tech_card(cfg,fonts,icons)),('04-github-stats.svg',stats_card(cfg,data,fonts)),('05-languages.svg',languages_card(data,fonts)),('06-streak.svg',streak_card(data,days,fonts)),('07-contribution-tetris.svg',tetris_card(days,fonts)),('08-activity.svg',activity_card(days,fonts)),('09-trophies.svg',trophies_card(cfg,data,fonts)),('10-achievements.svg',achievements_card(data,fonts)),('11-coding-platforms.svg',platforms_card(cfg,fonts,icons)),('12-projects.svg',projects_card(cfg,fonts,icons)),('13-links.svg',links_card(cfg,fonts,icons))]
    for name,svg in cards: (CARDS/name).write_text(svg,encoding='utf-8')
    print(f'Generated {len(cards)} animated SVG cards in {CARDS}; sample_data={SAMPLE}; static={STATIC}')
if __name__=='__main__': main()
