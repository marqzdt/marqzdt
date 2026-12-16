#!/usr/bin/env python3
"""Render GitHub contribution counts as an isometric city (standard library only)."""
import argparse
import datetime as dt
import json
import math
import os
import random
import urllib.request
from pathlib import Path

QUERY = '''query($login:String!, $from:DateTime!, $to:DateTime!) { user(login:$login) { contributionsCollection(from:$from,to:$to) { contributionCalendar { weeks { contributionDays { date contributionCount } } } } } }'''


def fetch(login, year, token):
    if not token:
        raise RuntimeError('Set GITHUB_TOKEN to a GitHub token before requesting real contributions.')
    request = urllib.request.Request(
        'https://api.github.com/graphql',
        data=json.dumps({
            'query': QUERY,
            'variables': {
                'login': login,
                'from': f'{year}-01-01T00:00:00Z',
                'to': f'{year}-12-31T23:59:59Z',
            },
        }).encode(),
        headers={
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
            'User-Agent': 'contribution-city',
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    if data.get('errors'):
        raise RuntimeError(str(data['errors']))
    user = data['data']['user']
    if user is None:
        raise RuntimeError(f'GitHub user not found: {login}')
    return {
        day['date']: day['contributionCount']
        for week in user['contributionsCollection']['contributionCalendar']['weeks']
        for day in week['contributionDays']
        if day['date'].startswith(str(year))
    }


def demo(year):
    rnd = random.Random(2026)
    date = dt.date(year, 1, 1)
    out = {}
    while date.year == year:
        value = 0 if rnd.random() < 0.47 else int(rnd.expovariate(0.2)) + 1
        out[date.isoformat()] = min(value, 27)
        date += dt.timedelta(days=1)
    return out


def _lerp(a, b, t):
    return a + (b - a) * t


def _lerp_rgb(c1, c2, t):
    return (
        int(round(_lerp(c1[0], c2[0], t))),
        int(round(_lerp(c1[1], c2[1], t))),
        int(round(_lerp(c1[2], c2[2], t))),
    )


def _rgb(c):
    return f'rgb({c[0]},{c[1]},{c[2]})'


def _ramp(stops, t):
    t = max(0.0, min(1.0, t))
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t <= t1:
            local = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return _lerp_rgb(c0, c1, local)
    return stops[-1][1]


# High-contrast jewel-toned architectural palette (no muddy desaturated midpoints):
# Teal -> Electric Cyan -> Vivid Violet -> Sunset Coral -> Radiant Gold.
# Every tier maintains strong 3-face value separation: Top (brightest) > Front-left (lit) > Side-right (deep shadow).
TOP_RAMP = [
    (0.00, (94, 234, 212)),   # luminous mint-teal
    (0.26, (56, 189, 248)),   # electric sky cyan
    (0.52, (167, 139, 250)),  # luminous lavender-violet
    (0.76, (251, 146, 60)),   # vivid sunset amber
    (1.00, (254, 240, 138)),  # radiant pale gold
]
FRONT_RAMP = [
    (0.00, (13, 148, 136)),   # rich teal
    (0.26, (2, 132, 199)),    # vivid cerulean
    (0.52, (124, 58, 237)),   # electric violet
    (0.76, (234, 88, 12)),    # vibrant burnt orange
    (1.00, (245, 158, 11)),   # luminous gold-amber
]
SIDE_RAMP = [
    (0.00, (11, 70, 74)),     # deep teal shadow
    (0.26, (7, 62, 108)),     # deep cobalt shadow
    (0.52, (59, 24, 126)),    # deep indigo shadow
    (0.76, (124, 42, 14)),    # deep terracotta shadow
    (1.00, (146, 64, 14)),    # rich bronze shadow
]


def render(values, year):
    first = dt.date(year, 1, 1)
    last = dt.date(year, 12, 31)
    start = first - dt.timedelta(days=(first.weekday() + 1) % 7)
    records = []
    day = first
    while day <= last:
        key = day.isoformat()
        if key in values:
            delta = (day - start).days
            records.append((delta // 7, delta % 7, day, int(values[key])))
        day += dt.timedelta(days=1)

    maximum = max((v for _, _, _, v in records), default=0)
    max_week = max((w for w, _, _, _ in records), default=52)
    max_weekday = 6

    # Three-quarter architectural camera:
    # 25 deg yaw spreads the 53-week skyline panoramically across the frame while
    # 29 deg pitch keeps all 7 weekday rows, streets, and skyscrapers crisp and legible.
    yaw = math.radians(25.0)
    pitch = math.radians(29.0)
    cell = 16.8

    ux, uy = math.cos(yaw) * cell, math.sin(yaw) * math.sin(pitch) * cell
    vx, vy = -math.sin(yaw) * cell, math.cos(yaw) * math.sin(pitch) * cell
    zy = -math.cos(pitch)

    max_height = 152.0

    def building_height(value):
        if value <= 0 or maximum <= 0:
            return 3.0
        return 10.0 + ((value / maximum) ** 0.78) * (max_height - 10.0)

    def project_raw(u, v, z=0.0):
        return (u * ux + v * vx, u * uy + v * vy + z * zy)

    # Compute tight bounding box from the plinth + actual building tops for balanced framing.
    corners = [
        project_raw(-0.85, -0.85, 0),
        project_raw(max_week + 0.85, -0.85, 0),
        project_raw(-0.85, max_weekday + 0.85, 0),
        project_raw(max_week + 0.85, max_weekday + 0.85, 0),
        project_raw(max_week + 0.85, max_weekday + 0.85, -14),  # plinth bottom
    ]
    min_x = min(p[0] for p in corners)
    max_x = max(p[0] for p in corners)
    min_y = min(p[1] for p in corners)
    max_y = max(p[1] for p in corners)

    roof_tops = [project_raw(w, wd, building_height(val) + 10.0)[1] for w, wd, _, val in records]
    top_y = min([min_y - 36.0] + roof_tops)

    pad_x, pad_top, pad_bottom = 48.0, 52.0, 48.0
    width = int(math.ceil((max_x - min_x) + pad_x * 2))
    height = int(math.ceil((max_y - top_y) + pad_top + pad_bottom))
    ox = pad_x - min_x
    oy = pad_top - top_y

    def proj(u, v, z=0.0):
        x, y = project_raw(u, v, z)
        return (ox + x, oy + y)

    def pts_str(points):
        return ' '.join(f'{x:.1f},{y:.1f}' for x, y in points)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',
        f'<title id="title">Contribution city {year}</title>',
        f'<desc id="description">Each building represents one day. Heights reflect daily contribution count (peak: {maximum}).</desc>',
        '<defs>',
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#050811"/>'
        '<stop offset="55%" stop-color="#0b1326"/>'
        '<stop offset="100%" stop-color="#111d36"/>'
        '</linearGradient>',
        '<radialGradient id="glow" cx="64%" cy="58%" r="56%">'
        '<stop offset="0%" stop-color="#254d8f" stop-opacity="0.46"/>'
        '<stop offset="52%" stop-color="#132b57" stop-opacity="0.20"/>'
        '<stop offset="100%" stop-color="#050811" stop-opacity="0"/>'
        '</radialGradient>',
        '<linearGradient id="plinth-top" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#101a2e"/>'
        '<stop offset="100%" stop-color="#0b1322"/>'
        '</linearGradient>',
        '<filter id="beacon-blur" x="-120%" y="-120%" width="340%" height="340%">'
        '<feGaussianBlur stdDeviation="2.2"/>'
        '</filter>',
        '<style>'
        '@keyframes plinthIn{0%{opacity:0;transform:translateY(16px)}100%{opacity:1;transform:translateY(0)}}'
        '@keyframes lotIn{0%{opacity:0}100%{opacity:1}}'
        '@keyframes bldIn{0%{opacity:0;transform:translateY(28px)}100%{opacity:1;transform:translateY(0)}}'
        '@keyframes tallIn{0%{opacity:0;transform:translateY(46px)}100%{opacity:1;transform:translateY(0)}}'
        '@keyframes glowIn{0%{opacity:0}100%{opacity:1}}'
        '@keyframes glowPulse{0%,100%{opacity:0.75}50%{opacity:1}}'
        '@keyframes winPulse{0%,100%{opacity:0.92}35%{opacity:0.92}45%{opacity:0.14}62%{opacity:0.12}74%{opacity:0.94}}'
        '@keyframes winWake{0%,100%{opacity:0.18}48%{opacity:0.18}58%{opacity:0.92}78%{opacity:0.88}88%{opacity:0.18}}'
        '@keyframes beaconPulse{0%,100%{opacity:0.22}45%{opacity:1}60%{opacity:0.92}}'
        '@keyframes crownShimmer{0%,100%{opacity:0.15}50%{opacity:0.55}}'
        '@keyframes starDriftA{0%,100%{opacity:0.22;transform:translate(0px,0px)}30%{opacity:0.88;transform:translate(6px,-2.5px)}65%{opacity:0.42;transform:translate(10px,1.5px)}85%{opacity:0.82;transform:translate(4px,2px)}}'
        '@keyframes starDriftB{0%,100%{opacity:0.18;transform:translate(0px,0px)}35%{opacity:0.85;transform:translate(-7px,-3px)}70%{opacity:0.35;transform:translate(-11px,2px)}88%{opacity:0.78;transform:translate(-4px,1px)}}'
        '@keyframes starDriftC{0%,100%{opacity:0.25;transform:translate(0px,0px)}40%{opacity:0.92;transform:translate(5px,3px)}72%{opacity:0.30;transform:translate(-4px,4.5px)}90%{opacity:0.75;transform:translate(-2px,1.5px)}}'
        '@keyframes hudIn{0%{opacity:0;transform:translateY(4px)}100%{opacity:0.78;transform:translateY(0)}}'
        '@keyframes hudGlowA{0%,100%{opacity:0.78;fill:#94a3b8}22%{opacity:0.96;fill:#e2e8f0}36%{opacity:0.24;fill:#64748b}40%{opacity:0.88;fill:#cbd5e1}43%{opacity:0.28;fill:#64748b}55%{opacity:0.82;fill:#94a3b8}78%{opacity:0.32;fill:#64748b}}'
        '@keyframes hudGlowB{0%,100%{opacity:0.74;fill:#94a3b8}18%{opacity:0.22;fill:#64748b}32%{opacity:0.95;fill:#e2e8f0}58%{opacity:0.80;fill:#94a3b8}64%{opacity:0.25;fill:#64748b}67%{opacity:0.92;fill:#e2e8f0}84%{opacity:0.38;fill:#64748b}}'
        '@keyframes hudGlowC{0%,100%{opacity:0.80;fill:#94a3b8}28%{opacity:0.30;fill:#64748b}46%{opacity:0.96;fill:#e2e8f0}50%{opacity:0.26;fill:#64748b}54%{opacity:0.92;fill:#e2e8f0}76%{opacity:0.22;fill:#64748b}}'
        '.plinth{opacity:0;animation:plinthIn .75s cubic-bezier(.22,1,.36,1) .05s forwards}'
        '.sky-glow{opacity:0;animation:glowIn 1.1s ease-out .1s forwards,glowPulse 8s ease-in-out 1.2s infinite}'
        '.lot{opacity:0;animation:lotIn .45s ease-out forwards}'
        '.b{opacity:0;animation:bldIn .72s cubic-bezier(.22,1,.36,1) forwards}'
        '.b-tall{opacity:0;animation:tallIn .88s cubic-bezier(.22,1,.36,1) forwards}'
        '.w-live{animation-name:winPulse;animation-timing-function:ease-in-out;animation-iteration-count:infinite}'
        '.w-wake{animation-name:winWake;animation-timing-function:ease-in-out;animation-iteration-count:infinite}'
        '.beacon{animation-name:beaconPulse;animation-timing-function:ease-in-out;animation-iteration-count:infinite}'
        '.crown-glow{animation-name:crownShimmer;animation-duration:4.8s;animation-timing-function:ease-in-out;animation-iteration-count:infinite}'
        '.star-a{opacity:0;animation-name:starDriftA;animation-timing-function:ease-in-out;animation-iteration-count:infinite}'
        '.star-b{opacity:0;animation-name:starDriftB;animation-timing-function:ease-in-out;animation-iteration-count:infinite}'
        '.star-c{opacity:0;animation-name:starDriftC;animation-timing-function:ease-in-out;animation-iteration-count:infinite}'
        '.hud{font-family:"Barlow Condensed","DIN Condensed","Arial Narrow","Inter",system-ui,-apple-system,sans-serif;'
        'font-size:18px;font-weight:500;letter-spacing:0.08em;fill:#94a3b8;opacity:0}'
        '.hud-a{animation:hudIn .85s ease-out .2s forwards,hudGlowA 8.3s ease-in-out 1.6s infinite}'
        '.hud-b{animation:hudIn .85s ease-out .3s forwards,hudGlowB 10.7s ease-in-out 2.4s infinite}'
        '.hud-c{animation:hudIn .85s ease-out .4s forwards,hudGlowC 7.9s ease-in-out 1.9s infinite}'
        '@media (prefers-reduced-motion:reduce){'
        '.plinth,.sky-glow,.lot,.b,.b-tall,.w-live,.w-wake,.beacon,.crown-glow,.star-a,.star-b,.star-c,.hud{animation:none!important;opacity:1!important;transform:none!important}'
        '.hud{opacity:0.74!important}'
        '}'
        '</style>',
        '</defs>',
        f'<rect width="{width}" height="{height}" rx="18" fill="url(#sky)"/>',
        f'<rect class="sky-glow" width="{width}" height="{height}" rx="18" fill="url(#glow)"/>',
    ]

    # Slowly drifting, softly twinkling twilight stars across the upper sky
    star_rng = random.Random(year * 97 + 13)
    star_classes = ('star-a', 'star-b', 'star-c')
    for idx in range(28):
        sx = star_rng.uniform(28.0, width - 28.0)
        sy = star_rng.uniform(46.0, height * 0.50)
        sr = star_rng.uniform(0.75, 1.55)
        sd = star_rng.uniform(13.0, 22.0)
        sdel = star_rng.uniform(0.4, 7.5)
        sc = '#f1f5f9' if star_rng.random() > 0.35 else '#93c5fd'
        scls = star_classes[idx % 3]
        out.append(
            f'<circle class="{scls}" cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.2f}" fill="{sc}" '
            f'style="animation-duration:{sd:.1f}s;animation-delay:{sdel:.1f}s"/>'
        )

    # Ground plinth (architectural diorama slab beneath the 53x7 city block).
    pu0, pu1 = -0.75, max_week + 0.75
    pv0, pv1 = -0.75, max_weekday + 0.75
    plinth_h = 11.0
    p_back = proj(pu0, pv0, 0)
    p_right = proj(pu1, pv0, 0)
    p_front = proj(pu1, pv1, 0)
    p_left = proj(pu0, pv1, 0)
    p_right_b = proj(pu1, pv0, -plinth_h)
    p_front_b = proj(pu1, pv1, -plinth_h)
    p_left_b = proj(pu0, pv1, -plinth_h)

    # Subtle ambient drop shadow beneath the slab + plinth faces (animated intro)
    s_off = 9.0
    shadow_pts = [(p[0], p[1] + s_off) for p in (p_back, p_right_b, p_front_b, p_left_b)]
    out.append('<g class="plinth">')
    out.append(f'<polygon points="{pts_str(shadow_pts)}" fill="#02040a" opacity="0.58"/>')
    out.append(f'<polygon points="{pts_str([p_left, p_front, p_front_b, p_left_b])}" fill="#0c1526"/>')
    out.append(f'<polygon points="{pts_str([p_front, p_right, p_right_b, p_front_b])}" fill="#070d19"/>')
    out.append(f'<polygon points="{pts_str([p_back, p_right, p_front, p_left])}" fill="url(#plinth-top)" stroke="#243757" stroke-width="1"/>')
    out.append('</g>')

    # Draw back to front by exact camera depth so every building occludes accurately.
    sin_y, cos_y = math.sin(yaw), math.cos(yaw)
    ordered = sorted(records, key=lambda r: (r[0] * sin_y + r[1] * cos_y, r[0]))

    half = 0.41  # leaves crisp architectural streets between lots

    for week, weekday, date, value in ordered:
        u0, u1 = week - half, week + half
        v0, v1 = weekday - half, weekday + half

        if value == 0:
            h = building_height(0)
            top_c = '#1f2f4d'
            front_c = '#121d33'
            side_c = '#0a1222'
            edge_c = '#2e4670'
        else:
            t_raw = value / maximum if maximum else 0.0
            t_c = t_raw ** 0.72
            h = building_height(value)
            top_rgb = _ramp(TOP_RAMP, t_c)
            front_rgb = _ramp(FRONT_RAMP, t_c)
            side_rgb = _ramp(SIDE_RAMP, t_c)
            top_c = _rgb(top_rgb)
            front_c = _rgb(front_rgb)
            side_c = _rgb(side_rgb)
            edge_rgb = _lerp_rgb(top_rgb, (255, 255, 255), 0.38)
            edge_c = _rgb(edge_rgb)

        # Base and roof vertices
        b_left = proj(u0, v1, 0)
        b_front = proj(u1, v1, 0)
        b_right = proj(u1, v0, 0)

        t_back = proj(u0, v0, h)
        t_right = proj(u1, v0, h)
        t_front = proj(u1, v1, h)
        t_left = proj(u0, v1, h)

        front_face = [t_left, t_front, b_front, b_left]   # wide face along week (u)
        side_face = [t_front, t_right, b_right, b_front]  # shaded face along weekday (v)
        top_face = [t_back, t_right, t_front, t_left]

        if value == 0:
            lot_delay = 0.14 + week * 0.011 + weekday * 0.015
            out.append(f'<g class="lot" style="animation-delay:{lot_delay:.2f}s"><title>{date.isoformat()}: 0 contributions</title>')
        else:
            b_cls = 'b-tall' if h >= 55.0 else 'b'
            b_delay = 0.28 + week * 0.019 + weekday * 0.028
            out.append(f'<g class="{b_cls}" style="animation-delay:{b_delay:.2f}s"><title>{date.isoformat()}: {value} contribution{"s" if value != 1 else ""}</title>')
        out.append(f'<polygon points="{pts_str(front_face)}" fill="{front_c}"/>')
        out.append(f'<polygon points="{pts_str(side_face)}" fill="{side_c}"/>')
        out.append(f'<polygon points="{pts_str(top_face)}" fill="{top_c}" stroke="{edge_c}" stroke-width="0.6" stroke-linejoin="round"/>')

        if value > 0:
            # Architectural facade windows aligned exactly to each wall's 3D basis vectors.
            floors = max(1, int((h - 4.0) // 7.5))
            seed = date.toordinal()
            win_h = 2.6
            warm_building = t_c >= 0.48
            lit_front = '#fffbeb' if warm_building else '#e0f2fe'
            lit_side = '#fde047' if warm_building else '#7dd3fc'

            for floor in range(floors):
                z0 = 3.8 + floor * 7.5
                z1 = z0 + win_h
                if z1 + 1.8 >= h:
                    continue

                # Wide front-left facade (along u): 2 crisp window columns
                for idx, (fu0, fu1) in enumerate(((0.16, 0.42), (0.58, 0.84))):
                    wu0 = u0 + (u1 - u0) * fu0
                    wu1 = u0 + (u1 - u0) * fu1
                    h_val = seed * 17 + floor * 13 + idx * 19
                    is_lit = (h_val % 7) < 3
                    w_pts = [proj(wu0, v1, z1), proj(wu1, v1, z1), proj(wu1, v1, z0), proj(wu0, v1, z0)]
                    if is_lit and (h_val % 5 < 3):
                        wd = 3.8 + (h_val % 7) * 0.85
                        wdel = 1.4 + (h_val % 11) * 0.42
                        out.append(
                            f'<polygon class="w-live" points="{pts_str(w_pts)}" fill="{lit_front}" '
                            f'style="animation-duration:{wd:.2f}s;animation-delay:{wdel:.2f}s"/>'
                        )
                    elif (not is_lit) and (h_val % 7 == 4):
                        wd = 5.0 + (h_val % 6) * 0.9
                        wdel = 2.0 + (h_val % 9) * 0.55
                        out.append(
                            f'<polygon class="w-wake" points="{pts_str(w_pts)}" fill="{lit_front}" '
                            f'style="animation-duration:{wd:.2f}s;animation-delay:{wdel:.2f}s"/>'
                        )
                    else:
                        w_color = lit_front if is_lit else '#071120'
                        w_op = '0.88' if is_lit else '0.42'
                        out.append(f'<polygon points="{pts_str(w_pts)}" fill="{w_color}" opacity="{w_op}"/>')

                # Shaded side-right facade (along v): 1 glowing window column
                wv0 = v1 - (v1 - v0) * 0.24
                wv1 = v1 - (v1 - v0) * 0.76
                s_val = seed * 23 + floor * 11 + 5
                is_lit = (s_val % 5) < 2
                w_pts = [proj(u1, wv0, z1), proj(u1, wv1, z1), proj(u1, wv1, z0), proj(u1, wv0, z0)]
                if is_lit and (s_val % 3 < 2):
                    wd = 4.2 + (s_val % 6) * 0.95
                    wdel = 1.6 + (s_val % 9) * 0.5
                    out.append(
                        f'<polygon class="w-live" points="{pts_str(w_pts)}" fill="{lit_side}" '
                        f'style="animation-duration:{wd:.2f}s;animation-delay:{wdel:.2f}s"/>'
                    )
                else:
                    w_color = lit_side if is_lit else '#030712'
                    w_op = '0.90' if is_lit else '0.45'
                    out.append(f'<polygon points="{pts_str(w_pts)}" fill="{w_color}" opacity="{w_op}"/>')

            # Extruded 3D rooftop penthouse / crown + pulsing aviation beacon for tall skyscrapers
            if h >= 38.0:
                ph = 4.2
                cu0, cu1 = week - half * 0.48, week + half * 0.48
                cv0, cv1 = weekday - half * 0.48, weekday + half * 0.48
                cb_l = proj(cu0, cv1, h)
                cb_f = proj(cu1, cv1, h)
                cb_r = proj(cu1, cv0, h)
                ct_b = proj(cu0, cv0, h + ph)
                ct_r = proj(cu1, cv0, h + ph)
                ct_f = proj(cu1, cv1, h + ph)
                ct_l = proj(cu0, cv1, h + ph)
                cap_top = _rgb(_lerp_rgb(top_rgb, (255, 255, 255), 0.42))
                out.append(f'<polygon points="{pts_str([ct_l, ct_f, cb_f, cb_l])}" fill="{front_c}"/>')
                out.append(f'<polygon points="{pts_str([ct_f, ct_r, cb_r, cb_f])}" fill="{side_c}"/>')
                out.append(f'<polygon points="{pts_str([ct_b, ct_r, ct_f, ct_l])}" fill="{cap_top}"/>')
                # Subtle crown shimmer on peak landmarks
                if t_c >= 0.72:
                    cdel = 1.8 + (seed % 7) * 0.45
                    out.append(
                        f'<polygon class="crown-glow" points="{pts_str(top_face)}" fill="#ffffff" '
                        f'style="animation-delay:{cdel:.2f}s"/>'
                    )
                # Pulsing rooftop beacon light
                bx, by = proj(week, weekday, h + ph + 1.4)
                beacon_c = '#fef08a' if warm_building else '#7dd3fc'
                bd = 2.6 + (seed % 5) * 0.45
                bdel = 1.5 + (seed % 9) * 0.35
                out.append(
                    f'<g class="beacon" style="animation-duration:{bd:.2f}s;animation-delay:{bdel:.2f}s">'
                    f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="3.4" fill="{beacon_c}" opacity="0.55" filter="url(#beacon-blur)"/>'
                    f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="1.25" fill="#ffffff"/>'
                    f'</g>'
                )

        out.append('</g>')

    # Editorial corner & center frame labels with asynchronous glowing/dimming loop
    mx = 30.0
    cx = width / 2.0
    top_label_y = 38.0
    bot_label_y = height - 22.0
    labels = [
        (mx, top_label_y, 'start', 'MQZ', 'hud-a', '0.20s', '8.3s', '1.6s'),
        (cx, top_label_y, 'middle', str(year), 'hud-b', '0.30s', '10.7s', '2.4s'),
        (width - mx, top_label_y, 'end', 'ACTIVITY CITY', 'hud-c', '0.40s', '7.9s', '1.9s'),
        (mx, bot_label_y, 'start', 'CODE', 'hud-b', '0.28s', '9.4s', '3.1s'),
        (cx, bot_label_y, 'middle', 'VIBRATION', 'hud-c', '0.38s', '11.8s', '1.5s'),
        (width - mx, bot_label_y, 'end', 'DT', 'hud-a', '0.48s', '7.4s', '2.8s'),
    ]
    for lx, ly, anchor, text, hcls, h_in, h_loop, h_ldel in labels:
        out.append(
            f'<text class="hud {hcls}" x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" '
            f'style="animation-delay:{h_in},{h_ldel};animation-duration:0.85s,{h_loop}">{text}</text>'
        )

    out.append('</svg>')
    return ''.join(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--user', default='marqzdt')
    p.add_argument('--year', type=int, default=dt.datetime.now(dt.timezone.utc).year)
    p.add_argument('--output', default='contribution-city.svg')
    p.add_argument('--demo', action='store_true')
    args = p.parse_args()
    values = demo(args.year) if args.demo else fetch(args.user, args.year, os.environ.get('GITHUB_TOKEN'))
    Path(args.output).write_text(render(values, args.year), encoding='utf-8')
    print(f'Wrote {args.output}; {len(values)} days; peak {max(values.values(), default=0)}')


if __name__ == '__main__':
    main()
