"""沒有門牌開放資料的縣市：開放街圖道路位置＋國土測繪中心「查詢工商設施」門牌點位推估。
用法：python3 fallback.py <輸出資料夾> <快取資料夾> <縣市代號...>
"""
import collections, json, math, os, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from match import norm, split_address, arabic_numbers

OUT, CACHE, CODES = sys.argv[1], sys.argv[2], sys.argv[3:]
UA = {'User-Agent': 'map-data-script/1.0'}
NAMES = {'keelung': '基隆市', 'nantou': '南投縣', 'yilan': '宜蘭縣', 'chiayi_city': '嘉義市', 'pingtung': '屏東縣'}
MAX_PER_TARGET = 14


def fetch(url, data=None, waits=(0, 15, 45, 90)):
    for w in waits:
        time.sleep(w)
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data, headers=UA), timeout=90))
        except Exception as e:
            err = e
    raise err


def load(path):
    return json.load(open(path)) if os.path.exists(path) else {}


os.makedirs(CACHE, exist_ok=True)
roads_file, nlsc_file = CACHE + '/roads.json', CACHE + '/nlsc.json'
roads, nlsc = load(roads_file), load(nlsc_file)


def town_roads(county, town):
    key = county + town
    if key not in roads:
        names = [county, county.replace('台', '臺')]
        q = (f'[out:json][timeout:80];area["name"~"^({"|".join(names)})$"]["boundary"="administrative"]->.c;'
             f'rel(area.c)["boundary"="administrative"]["name"="{town}"];map_to_area->.t;'
             'way(area.t)["highway"]["name"];out geom tags;')
        try:
            d = fetch('https://overpass-api.de/api/interpreter', urllib.parse.urlencode({'data': q}).encode(), (0, 20, 60, 120, 180))
        except Exception as e:
            print('道路查詢失敗', county, town, e, flush=True)
            return {}
        g = collections.defaultdict(list)
        for w in d['elements']:
            g[norm(w['tags']['name'])].append([[p['lon'], p['lat']] for p in w['geometry']])
        roads[key] = g
        json.dump(roads, open(roads_file, 'w'), ensure_ascii=False)
        print('道路', county, town, len(g), flush=True)
        time.sleep(5)
    return roads[key]


def metres(a, b):
    return math.hypot((a[0] - b[0]) * 101700, (a[1] - b[1]) * 110900)


def samples(lines, step=150):
    pts = []
    for ln in lines:
        for a, b in zip(ln, ln[1:]):
            n = max(1, int(metres(a, b) // 40))
            for i in range(n + 1):
                p = [a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]
                if all(metres(p, q) > step for q in pts):
                    pts.append(p)
    return pts


queries = [0]


def query(p):
    k = f'{p[0]:.4f}/{p[1]:.4f}'
    if k not in nlsc:
        try:
            d = fetch(f'https://api.nlsc.gov.tw/other/MarkBufferAnlys/bus/{k}/200', waits=(0, 5, 20))
        except Exception as e:
            print('門牌查詢失敗', k, e, flush=True)
            return []
        nlsc[k] = [{'addr': x.get('addr', ''), 'lon': x.get('lon'), 'lat': x.get('lat')} for x in d or []]
        queries[0] += 1
        if queries[0] % 40 == 0:
            json.dump(nlsc, open(nlsc_file, 'w'), ensure_ascii=False)
        time.sleep(.4)
    return nlsc[k]


ref = collections.defaultdict(dict)


def add(items, town, road):
    found = []
    for x in items:
        a = norm(x.get('addr') or '')
        if town not in a or road not in a:
            continue
        i = a.index(road)
        if i and a[i - 1] not in '鄉鎮市區村里鄰]':
            continue
        m = re.match(r'((?:\d+巷)?(?:\d+弄)?)(\d+(?:之\d+)?)號', a[i + len(road):])
        if m:
            ref[(town, road)].setdefault((m[1], m[2]), (x['lon'], x['lat']))
            found.append(((m[1], m[2]), (x['lon'], x['lat'])))
    return found


def number_of(key):
    return int(key[1].split('之')[0])


def best_match(got, lane, base):
    c = [(abs(number_of(k) - base) + (0 if number_of(k) % 2 == base % 2 else 1), k, v) for k, v in got.items() if k[0] == lane]
    return min(c) if c else None


def locate(county, addr):
    s = norm(addr)
    _, town, rest = split_address(addr)
    table = town_roads(county, town)
    found = [r for r in table if len(r) >= 2 and r in rest]
    if not found:
        return None, 2
    road = max(found, key=len)
    tail = arabic_numbers(rest[rest.index(road) + len(road):])
    m = re.match(r'((?:\d+巷)?(?:\d+弄)?)(\d+(?:之\d+)?)', tail)
    pts = samples(table[road])
    if not pts:
        return None, 2
    middle = ([round(v, 6) for v in pts[len(pts) // 2]], 2)
    if not m:
        return middle
    lane, number = m[1], m[2]
    base = int(number.split('之')[0])
    todo = list(range(len(pts)))
    asked = 0
    while todo and asked < MAX_PER_TARGET:
        got = ref[(town, road)]
        hit = best_match(got, lane, base) or best_match(got, '', int(lane.split('巷')[0]) if '巷' in lane else base)
        if hit and hit[0] <= 2 and hit[1][0] == lane:
            break
        if hit:                                   # 往目前最接近的門牌附近找
            i = min(todo, key=lambda j: metres(pts[j], hit[2]))
        else:                                     # 還沒有線索：沿路分散取樣
            i = todo[int(len(todo) * ((asked * 0.618) % 1))]
        todo.remove(i)
        add(query(pts[i]), town, road)
        asked += 1
    got = ref[(town, road)]
    r6 = lambda v: [round(v[0], 6), round(v[1], 6)]
    for cand in (number, number.split('之')[0]):
        if (lane, cand) in got:
            return r6(got[(lane, cand)]), 0
    hit = best_match(got, lane, base)
    if hit and hit[0] <= 12:
        return r6(hit[2]), 1
    if '巷' in lane:                              # 用巷口門牌
        h = best_match(got, '', int(lane.split('巷')[0]))
        if h and h[0] <= 12:
            return r6(h[2]), 1
    hit = best_match(got, lane, base)
    if hit and hit[0] <= 60:
        return r6(hit[2]), 2
    return middle


for code in CODES:
    path = f'{OUT}/{code}.json'
    data = json.load(open(path, encoding='utf-8'))
    stat = collections.Counter()
    items = data['clinics'] + data['hospitals']
    for n, c in enumerate(items, 1):
        c['p'], c['x'] = locate(NAMES[code], c['a'])
        stat['none' if not c['p'] else ('exact', 'near', 'road')[c['x']]] += 1
        if n % 20 == 0:
            print(code, n, '/', len(items), dict(stat), 'queries', queries[0], flush=True)
    data['estimated'] = True
    json.dump(data, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(nlsc, open(nlsc_file, 'w'), ensure_ascii=False)
    print('完成', code, len(items), dict(stat), 'queries', queries[0], flush=True)
