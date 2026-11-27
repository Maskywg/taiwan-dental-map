"""門牌比對：把健保署地址對到各縣市政府公開的門牌座標。"""
import collections, csv, json, math, os, re, unicodedata, zipfile, glob
import xml.etree.ElementTree as ET

CN = '零一二三四五六七八九'


def cn(n):
    n = int(n)
    if n < 10:
        return CN[n]
    return ('' if n // 10 == 1 else CN[n // 10]) + '十' + (CN[n % 10] if n % 10 else '')


VARIANTS = str.maketrans({'臺': '台', '豊': '豐', '舘': '館', '峯': '峰', '衞': '衛', '鄕': '鄉', '巿': '市', '脚': '腳', '廸': '迪'})


def norm(s):
    s = unicodedata.normalize('NFKC', s or '').translate(VARIANTS)
    s = re.sub(r'\s', '', s)
    s = re.sub(r'(?<!\d)(\d{1,2})(?=段|街|路)', lambda m: cn(m[1]), s)
    s = re.sub(r'[―─‐－–—-]', '之', s)
    return re.sub(r'(\d+)號之(\d+)', r'\1之\2號', s)


DIGIT = {c: i for i, c in enumerate('零一二三四五六七八九')}
DIGIT.update({'○': 0, '〇': 0, 'O': 0})


def _cnum(t):
    if '百' in t or '十' in t:
        total = cur = 0
        for ch in t:
            if ch == '百':
                total += (cur or 1) * 100; cur = 0
            elif ch == '十':
                total += (cur or 1) * 10; cur = 0
            else:
                cur = DIGIT.get(ch, 0)
        return str(total + cur)
    return ''.join(str(DIGIT.get(ch, 0)) for ch in t)


def arabic_numbers(tail):
    """路名之後的中文數字門號改成阿拉伯數字。"""
    return re.sub(r'[零○〇一二三四五六七八九十百]+(?=號|巷|弄|之[零○〇一二三四五六七八九十百\d]+號)', lambda m: _cnum(m[0]), tail)


def house(s):
    m = re.search(r'(\d+(?:之\d+)?)(?:之\d+)*號', s)
    return m[1] if m else ''


def tm2ll(x, y, lon0=121):
    """TWD97 TM2 -> 經緯度。本島中央經線 121 度，澎湖、金門、連江為 119 度。"""
    a = 6378137.0; f = 1 / 298.257222101; k0 = .9999; e2 = f * (2 - f); ep = e2 / (1 - e2)
    mu = (y / k0) / (a * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p = mu + (3*e1/2 - 27*e1**3/32)*math.sin(2*mu) + (21*e1**2/16 - 55*e1**4/32)*math.sin(4*mu) + (151*e1**3/96)*math.sin(6*mu)
    C = ep*math.cos(p)**2; T = math.tan(p)**2; N = a/math.sqrt(1 - e2*math.sin(p)**2)
    R = a*(1 - e2)/(1 - e2*math.sin(p)**2)**1.5; D = (x - 250000)/(N*k0)
    lat = p - (N*math.tan(p)/R)*(D**2/2 - (5+3*T+10*C-4*C**2-9*ep)*D**4/24 + (61+90*T+298*C+45*T**2-252*ep-3*C**2)*D**6/720)
    lon = math.radians(lon0) + (D - (1+2*T+C)*D**3/6 + (5-2*C+28*T-3*C**2+8*ep+24*T**2)*D**5/120)/math.cos(p)
    return [round(math.degrees(lon), 6), round(math.degrees(lat), 6)]


def _encoding(path):
    head = open(path, 'rb').read(400000)
    head = head[:head.rfind(b'\n') + 1] or head
    try:
        head.decode('utf-8-sig'); return 'utf-8-sig'
    except UnicodeDecodeError:
        return 'cp950'


def _xlsx_rows(path):
    """只用標準函式庫讀 xlsx 第一張工作表。"""
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    z = zipfile.ZipFile(path)
    shared = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(ns + 'si'):
            shared.append(''.join(t.text or '' for t in si.iter(ns + 't')))
    sheet = sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet'))[0]
    for _, el in ET.iterparse(z.open(sheet)):
        if el.tag != ns + 'row':
            continue
        row = {}
        for c in el.findall(ns + 'c'):
            col = 0
            for ch in re.match(r'[A-Z]+', c.get('r'))[0]:
                col = col * 26 + ord(ch) - 64
            v = c.find(ns + 'v')
            if c.get('t') == 's' and v is not None:
                row[col] = shared[int(v.text)]
            elif c.get('t') == 'inlineStr':
                row[col] = ''.join(t.text or '' for t in c.iter(ns + 't'))
            else:
                row[col] = v.text if v is not None else ''
        yield [row.get(i, '') for i in range(1, max(row, default=0) + 1)]
        el.clear()


def _tables(folder):
    for path in sorted(glob.glob(folder + '/*')):
        if path.endswith('.csv'):
            with open(path, encoding=_encoding(path), errors='replace', newline='') as f:
                yield csv.reader(f)
        elif path.endswith('.xlsx'):
            yield _xlsx_rows(path)
        elif path.endswith('.json'):
            d = json.load(open(path, encoding='utf-8-sig'))
            keys = list(d[0])
            yield iter([keys] + [[x.get(k, '') for k in keys] for x in d])


HOUSE_RE = re.compile(r'^(?P<road>.*?)(?P<lane>(?:\d+|[^\d巷弄]{1,6})巷)?(?P<alley>\d+弄)?(?P<num>\d+(?:之\d+)*號.*)$')


def read_doorplates(folder):
    """產生 (行政區代碼, 路名＋地區, 巷, 弄, 號, x, y)。"""
    for rows in _tables(folder):
        header = [norm(str(h)).lstrip('﻿') for h in next(rows)]

        def col(*names):
            for i, h in enumerate(header):
                if any(re.search(n, h) for n in names):
                    return i
            return None

        c_dist = col(r'鄉鎮市區代碼', r'行政區域代碼', r'^areacode')
        c_full = col(r'^地址$')
        c_vill = col(r'^村里', r'^village')
        c_road = col(r'^街', r'^street', r'^路')
        c_area = col(r'^地區', r'^area$')
        c_lane = col(r'^巷', r'^lane')
        c_alley = col(r'^弄', r'^alley')
        c_num = col(r'^號', r'^number', r'housenumber')
        c_x = col(r'橫', r'^x_', r'coordinatex')
        c_y = col(r'縱', r'^y_', r'coordinatey')
        if c_x is None or c_y is None or (c_full is None and c_num is None):
            raise ValueError(f'欄位無法辨識 {folder}: {header}')
        for r in rows:
            try:
                x, y = float(r[c_x]), float(r[c_y])
            except (ValueError, IndexError):
                continue
            get = lambda i: norm(str(r[i])) if i is not None and i < len(r) else ''
            if c_full is not None:
                m = HOUSE_RE.match(get(c_full))
                if not m:
                    continue
                road, lane, alley, number = m['road'], m['lane'] or '', m['alley'] or '', house(m['num'])
            else:
                road, lane, alley = get(c_road) + get(c_area), get(c_lane), get(c_alley)
                number = get(c_num)
                if '號' in number:
                    number = house(number)
                else:                                   # 有些縣市的門號欄沒有「號」字
                    m = re.match(r'\d+(?:之\d+)?', number)
                    number = m[0] if m else ''
            if not road and not lane and get(c_vill):
                road = '@' + get(c_vill)
            if number and (road or lane):
                yield str(r[c_dist]) if c_dist is not None else '', road, lane, alley, number, x, y


def split_address(addr):
    s = norm(addr)
    county, rest = s[:3], s[3:]
    m = re.match(r'(.{1,3}?(?:區|鄉|鎮|市))', rest)
    if county in ('新竹市', '嘉義市'):
        m = re.match(r'((?:東區|西區|北區|香山區))', rest)
    return county, (m[1] if m else ''), rest[m.end():] if m else rest


class County:
    def __init__(self, folder, lon0=121):
        self.lon0 = lon0
        self.keys = collections.defaultdict(dict)      # (road,lane,alley) -> {num: [(dist, x, y)]}
        self.by_dist = collections.defaultdict(set)    # dist -> {road}
        n = 0
        for dist, road, lane, alley, number, x, y in read_doorplates(folder):
            if not (100000 < x < 400000 and 2400000 < y < 2900000):
                continue
            hits = self.keys[(road, lane, alley)].setdefault(number, [])
            if not any(h[0] == dist for h in hits):
                hits.append((dist, x, y))
            if len(road) >= 2 and not road.startswith('@'):
                self.by_dist[dist].add(road)
            n += 1
        self.rows = n
        self.codes = {}                                # 行政區名稱 -> 代碼
        self.all_roads = set().union(*self.by_dist.values()) if self.by_dist else set()

    def learn_codes(self, addresses):
        """行政區代碼對照表不另外下載：用比對得到的唯一門牌投票推得。"""
        votes = collections.defaultdict(collections.Counter)
        for a in addresses:
            _, town, rest = split_address(a)
            road, lane, alley, number = self._parse(rest, self.all_roads)
            if not number:
                continue
            hits = self.keys.get((road, lane, alley), {}).get(number, [])
            if len(hits) == 1:
                votes[town][hits[0][0]] += 1
        self.codes = {t: v.most_common(1)[0][0] for t, v in votes.items()}

    def _parse(self, rest, roads):
        found = [r for r in roads if r in rest]
        if found:
            road = max(found, key=len)
            tail = rest[rest.index(road) + len(road):]
        else:
            m = re.search(r'(?:[村里](?:\d+鄰)?)?([^\d村里鄰]{1,7}(?:路|街|大道)(?:[一二三四五六七八九十]段)?)', rest)
            if not m:
                return None, '', '', ''
            road, tail = m[1], rest[m.end():]
        tail = arabic_numbers(tail)
        m = re.match(r'(?P<lane>(?:\d+|[^\d號弄巷、,]{1,6})巷)?(?P<alley>\d+弄)?(?P<num>\d+(?:之\d+)?)?', tail)
        lane, alley, number = m['lane'] or '', m['alley'] or '', m['num'] or ''
        if number and not re.match(r'號|之|[、,.及~(・]|樓|$', tail[m.end():]):
            number = ''
        return road, lane, alley, number

    def _village(self, rest, code):
        """鄉下地址：用村里（加上聚落名）和門號比對。"""
        m = re.match(r'(?P<v>.{1,4}?[村里])(?:\d+鄰)?(?P<mid>[^\d]*?)(?P<num>\d+(?:之\d+)?|[零○〇一二三四五六七八九十百]+)(?:之(?P<sub>\d+))?號', rest)
        if not m:
            return None
        number = arabic_numbers(m['num'] + '號')[:-1] + (('之' + m['sub']) if m['sub'] else '')
        for road in ['@' + m['v']] + ([m['mid']] if len(m['mid']) >= 2 else []):
            pool = {}
            for k, hits in self.keys.get((road, '', ''), {}).items():
                same = [h for h in hits if code is None or h[0] == code]
                if same:
                    pool[k] = same[0][1:]
            for cand in (number, number.split('之')[0]):
                if cand in pool:
                    return tm2ll(*pool[cand], self.lon0), 0
            base = int(number.split('之')[0])
            near = [(abs(int(k.split('之')[0]) - base), k) for k in pool]
            if near and min(near)[0] <= 4:
                return tm2ll(*pool[min(near)[1]], self.lon0), 1
        return None

    def locate(self, addr):
        """回傳 (經緯度, 精度)。精度 0 門牌相符、1 鄰近門牌推估、2 只到道路一帶。"""
        _, town, rest = split_address(addr)
        code = self.codes.get(town)
        roads = self.by_dist.get(code) or self.all_roads
        road, lane, alley, number = self._parse(rest, roads)
        if road is None or not self._road_keys(road):
            hit = self._village(rest, code)
            if hit:
                return hit
            # 健保清冊常見寫法差異：漏寫「路」，或把「街」寫成「路」
            for alt in (re.sub(r'([^路街道])([一二三四五六七八九]段)', r'\1路\2', rest, 1),
                        re.sub(r'(寶興|忠順)路', r'\1街', rest)):
                if alt != rest:
                    r2, l2, a2, n2 = self._parse(alt, roads)
                    if r2 and self._road_keys(r2):
                        road, lane, alley, number = r2, l2, a2, n2
                        break
        if road is None:
            return None, 2

        def pick(hits):
            same = [h for h in hits if code is None or h[0] == code]
            return same[0] if same else None

        def table(key):
            out = {}
            for k, hits in self.keys.get(key, {}).items():
                h = pick(hits)
                if h:
                    out[k] = h[1:]
            return out

        def done(xy, x):
            return tm2ll(*xy, self.lon0), x

        pool = table((road, lane, alley))
        if number:
            for cand in (number, number.split('之')[0]):
                if cand in pool:
                    return done(pool[cand], 0)
            base = int(number.split('之')[0])
            for limit, parity in ((8, True), (20, False)):
                near = [(abs(int(k.split('之')[0]) - base), k) for k in pool
                        if not parity or int(k.split('之')[0]) % 2 == base % 2]
                if near and min(near)[0] <= limit:
                    return done(pool[min(near)[1]], 1)
        if alley:                                      # 弄查不到就退到巷
            p = table((road, lane, ''))
            if p:
                return done(self._middle(list(p.values())), 1)
        if lane:                                       # 巷查不到就用巷口門牌
            main = table((road, '', ''))
            n = re.match(r'(\d+)', lane)
            if n and main:
                near = min(main, key=lambda k: abs(int(k.split('之')[0]) - int(n[1])))
                if abs(int(near.split('之')[0]) - int(n[1])) <= 20:
                    return done(main[near], 1)
        pts = [xy for (r, _, _) in self._road_keys(road) for xy in table((r, _, _)).values()]
        return (done(self._middle(pts), 2)) if pts else (None, 2)

    def _road_keys(self, road):
        if not hasattr(self, '_roads'):
            self._roads = collections.defaultdict(list)
            for k in self.keys:
                self._roads[k[0]].append(k)
        return self._roads.get(road, [])

    @staticmethod
    def _middle(pts):
        """取最靠近中位數的實際門牌點。"""
        xs = sorted(p[0] for p in pts); ys = sorted(p[1] for p in pts)
        cx, cy = xs[len(xs) // 2], ys[len(ys) // 2]
        return min(pts, key=lambda p: (p[0] - cx)**2 + (p[1] - cy)**2)
