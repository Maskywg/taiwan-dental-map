"""把各縣市結果合併成分區資料檔，並併入花蓮版整理過的醫院與巡迴照護資訊。
用法：python3 package.py <各縣市輸出資料夾> <花蓮 extra.json> <OSM 醫院 JSON> <網站資料夾>
"""
import json, os, re, sys, unicodedata

SRC, EXTRA, OSM, SITE = sys.argv[1:5]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import COUNTIES, UPDATED  # noqa: E402

extra = json.load(open(EXTRA, encoding='utf-8'))
digits = lambda t: re.sub(r'\D', '', t or '')
clean = lambda s: re.sub(r'\s|財團法人|醫療|附設民眾診療服務處|（.*?）|\(.*?\)', '', unicodedata.normalize('NFKC', s).replace('臺', '台'))

osm = []
if os.path.exists(OSM):
    for e in json.load(open(OSM, encoding='utf-8'))['elements']:
        name = e.get('tags', {}).get('name')
        c = e.get('center', e)
        if name and 'lon' in c:
            osm.append((clean(name), [round(c['lon'], 6), round(c['lat'], 6)]))


def osm_point(name):
    key = clean(name)
    hits = [p for n, p in osm if n == key]
    return hits[0] if len(hits) == 1 else None


# 馬祖衛生所沒有門牌開放資料，位置取自開放街圖同一衛生所（2026-11-27 查詢）
STATION_POINTS = {
    '連江縣北竿鄉衛生所': [119.999454, 26.226114],
    '連江縣莒光鄉東莒衛生所': [119.973045, 25.961118],
    '連江縣東引鄉衛生所': [120.49086, 26.367274],
}

# 自費牙醫診所：依提供資料收錄（只放名稱、地址、電話）
SUPPLEMENT = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'supplement.json'), encoding='utf-8'))

regions = {}
for code, county, region, _ in COUNTIES:
    d = json.load(open(f'{SRC}/{code}.json', encoding='utf-8'))
    for h in d['hospitals']:
        h.pop('h', None)                       # 健保署的看診時段是全院時段，不代表牙科
        if not h['p'] or h['x'] == 2:          # 門牌對不到的醫院，改用開放街圖的同名院所位置
            p = osm_point(h['n'])
            if p:
                h['p'], h['x'], h['osm'] = p, 0, True
    if code == 'hualien':
        seen = set()
        for old in extra['hospitals']:
            match = [h for h in d['hospitals'] if digits(h['t']) == digits(old['t'])]
            note = old['note']
            if match:
                if note:
                    match[0]['note'] = note
                seen.add(old['n'])
        for old in extra['hospitals']:
            if old['n'] in seen:
                continue
            d['hospitals'].append({'n': old['n'], 'a': old['a'], 't': old['t'], 'd': old['d'], 'm': '', 'level': '分院',
                                   'p': old['p'], 'x': 0, 'osm': True, 'note': old['note'],
                                   'src': '醫院官網可見牙科' if old['ok'] else '花蓮縣衛生局幼兒塗氟院所名單（2026 年 2 月）列名'})
    for st in d.get('stations', []):
        st.pop('h', None)                       # 衛生所的看診時段是全所時段，不代表牙科
        if st['n'] in STATION_POINTS:
            st['p'], st['x'], st['osm'] = STATION_POINTS[st['n']], 0, True
    listed = {digits(c['t']) for c in d['clinics']}
    for s in SUPPLEMENT:
        if s['county'] == county and digits(s['t']) not in listed:     # 日後進入健保名單就不重複收錄
            d['clinics'].append({'n': s['n'], 'a': s['a'], 't': s['t'], 'd': s['d'], 'h': '', 'm': '', 'p': s['p'], 'x': s['x'], 'u': 1})
    d['clinics'].sort(key=lambda c: (c['d'], c['n']))
    entry = {'code': code, 'county': county, 'estimated': bool(d.get('estimated')), 'clinics': d['clinics'], 'hospitals': d['hospitals']}
    if 'stations' in d:
        entry['stations'] = d['stations']
    regions.setdefault(region, []).append(entry)

os.makedirs(SITE + '/data', exist_ok=True)
summary = []
for region, counties in regions.items():
    json.dump({'updated': UPDATED, 'counties': counties}, open(f'{SITE}/data/{region}.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    for c in counties:
        items = c['clinics'] + c['hospitals']
        pts = [x['p'] for x in c['clinics'] if x['p']] or [x['p'] for x in c['hospitals'] if x['p']]
        mid = [sorted(p[i] for p in pts)[len(pts) // 2] for i in (0, 1)] if pts else None
        summary.append({'code': c['code'], 'county': c['county'], 'region': region, 'clinics': len(c['clinics']), 'hospitals': len(c['hospitals']),
                        'center': mid, 'estimated': c['estimated'],
                        'precision': [sum(1 for x in items if x['p'] and x['x'] == k) for k in (0, 1, 2)] + [sum(1 for x in items if not x['p'])]})
json.dump({'updated': UPDATED, 'counties': summary}, open(SITE + '/data/index.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'updated': extra['updated'], 'care': extra['care']}, open(SITE + '/data/care.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

total = [sum(s['precision'][i] for s in summary) for i in range(4)]
print('診所（含補充收錄）', sum(s['clinics'] for s in summary), '醫院', sum(s['hospitals'] for s in summary), '精度[相符,推估,道路,未定位]', total)
for s in summary:
    print(f"{s['county']} {s['clinics']}+{s['hospitals']} {s['precision']}{' 推估縣市' if s['estimated'] else ''}")
