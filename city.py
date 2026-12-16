#!/usr/bin/env python3
"""Render GitHub contribution counts as an isometric city (standard library only)."""
import argparse, datetime as dt, json, math, os, random, sys, urllib.request
from pathlib import Path

QUERY='''query($login:String!, $from:DateTime!, $to:DateTime!) { user(login:$login) { contributionsCollection(from:$from,to:$to) { contributionCalendar { weeks { contributionDays { date contributionCount } } } } } }'''

def fetch(login, year, token):
    if not token: raise RuntimeError('Set GITHUB_TOKEN to a GitHub token before requesting real contributions.')
    request=urllib.request.Request('https://api.github.com/graphql',data=json.dumps({'query':QUERY,'variables':{'login':login,'from':f'{year}-01-01T00:00:00Z','to':f'{year}-12-31T23:59:59Z'}}).encode(),headers={'Authorization':f'Bearer {token}','Content-Type':'application/json','User-Agent':'contribution-city'})
    with urllib.request.urlopen(request, timeout=30) as response: data=json.load(response)
    if data.get('errors'): raise RuntimeError(str(data['errors']))
    user=data['data']['user']
    if user is None: raise RuntimeError(f'GitHub user not found: {login}')
    return {day['date']:day['contributionCount'] for week in user['contributionsCollection']['contributionCalendar']['weeks'] for day in week['contributionDays'] if day['date'].startswith(str(year))}

def demo(year):
    rnd=random.Random(2026); date=dt.date(year,1,1); out={}
    while date.year==year:
        value=0 if rnd.random()<.47 else int(rnd.expovariate(.2))+1
        out[date.isoformat()]=min(value,27); date+=dt.timedelta(days=1)
    return out

def render(values, year):
    first=dt.date(year,1,1); last=dt.date(year,12,31)
    start=first-dt.timedelta(days=(first.weekday()+1)%7)
    records=[]; day=first
    while day<=last:
        key=day.isoformat()
        if key in values:
            delta=(day-start).days; records.append((delta//7,delta%7,day,int(values[key])))
        day+=dt.timedelta(days=1)
    maximum=max((v for _,_,_,v in records),default=0)
    # Standard isometric projection: camera at 45 degrees to the grid.
    dx,dy=14.0,7.0; ox,oy=152,135; width,height=970,580
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',f'<title id="title">Contribution city {year}</title>',f'<desc id="description">Each building represents one day. Heights are proportional to that year’s highest daily contribution count, {maximum}.</desc>','<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#0c1420"/><stop offset="1" stop-color="#111d29"/></linearGradient></defs>',f'<rect width="{width}" height="{height}" rx="18" fill="url(#sky)"/>']
    def point(x,y): return f'{x:.1f},{y:.1f}'
    # Draw back to front so each building correctly occludes buildings behind it.
    for week,weekday,date,value in sorted(records,key=lambda r:(r[0]+r[1],r[0])):
        x=ox+(week-weekday)*dx; y=oy+(week+weekday)*dy
        h=3+(value/maximum*105 if maximum else 0)
        # Width below one grid cell leaves thin streets.
        a,b=dx*.82,dy*.82
        top=[(x,y-h-b),(x+a,y-h),(x,y-h+b),(x-a,y-h)]
        left=[(x-a,y-h),(x,y-h+b),(x,y+b),(x-a,y)]
        right=[(x,y-h+b),(x+a,y-h),(x+a,y),(x,y+b)]
        if value==0: colors=('#30576c','#213e53','#182b41')
        else:
            t=value/maximum
            colors=(f'rgb(255,{int(120+92*t)},{int(36+40*t)})',f'rgb({int(178+65*t)},{int(52+65*t)},{int(13+16*t)})',f'rgb({int(21+9*t)},{int(100+65*t)},{int(174+66*t)})')
        out.append(f'<g><title>{date.isoformat()}: {value} contribution{"s" if value!=1 else ""}</title>')
        for pts,color in ((left,colors[1]),(right,colors[2]),(top,colors[0])): out.append('<polygon points="'+ ' '.join(point(*p) for p in pts)+'" fill="'+color+'"/>')
        # Facade windows are positioned inside each visible parallelogram.
        # Their geometry is decorative; the building's height alone encodes count.
        if value:
            floors = max(1, int((h-2) // 7))
            seed = date.toordinal()
            for floor in range(floors):
                z = 3.3 + floor * 7
                if z + 2.5 >= h: continue
                for col in (0.24, 0.57):
                    for side in (-1, 1):
                        px = x + side*a*col
                        py = y - z + b*(1-col)
                        light = ((seed*17 + floor*13 + int(col*100)*7 + side) % 7) < 3
                        color = '#8debff' if light else '#163f67'
                        opacity = '.85' if light else '.65'
                        # Short diagonal windows follow the perspective of the wall.
                        out.append(f'<path d="M {px-1.25:.1f} {py-side*.65:.1f} l 2.5 {side*1.25:.1f} v -2.5 l -2.5 {-side*1.25:.1f} Z" fill="{color}" opacity="{opacity}"/>')
            # Roof setback: a small inset cap suggests a mechanical penthouse.
            if h >= 25:
                cap = [(x,y-h-b*.42),(x+a*.42,y-h),(x,y-h+b*.42),(x-a*.42,y-h)]
                out.append('<polygon points="'+' '.join(point(*p) for p in cap)+'" fill="#fff0a8" opacity=".45"/>')
        out.append('</g>')
    out.append('</svg>'); return ''.join(out)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--user',default='marqzdt'); p.add_argument('--year',type=int,default=dt.datetime.now(dt.timezone.utc).year); p.add_argument('--output',default='contribution-city.svg'); p.add_argument('--demo',action='store_true'); args=p.parse_args()
    values=demo(args.year) if args.demo else fetch(args.user,args.year,os.environ.get('GITHUB_TOKEN'))
    Path(args.output).write_text(render(values,args.year),encoding='utf-8')
    print(f'Wrote {args.output}; {len(values)} days; peak {max(values.values(),default=0)}')
if __name__=='__main__': main()
