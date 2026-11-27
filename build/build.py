"""全台牙醫診所與牙科醫院資料整理。
用法：python3 build.py <資料夾 dp> <健保署診所 CSV> <輸出資料夾> [縣市代號...]
dp 底下每個縣市一個子資料夾（放該縣市政府公開的門牌座標檔），另有 hosp_*（健保署醫院名單）。
"""
import collections, csv, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from match import County, split_address, norm

TODAY = '20261127'
UPDATED = '2026-11-27'
# 代號, 縣市, 分區, 中央經線
COUNTIES = [
    ('keelung', '基隆市', 'north', 121), ('taipei', '台北市', 'north', 121), ('newtaipei', '新北市', 'north', 121),
    ('taoyuan', '桃園市', 'north', 121), ('hsinchu_city', '新竹市', 'north', 121), ('hsinchu_county', '新竹縣', 'north', 121),
    ('miaoli', '苗栗縣', 'north', 121),
    ('taichung', '台中市', 'central', 121), ('changhua', '彰化縣', 'central', 121), ('nantou', '南投縣', 'central', 121),
    ('yunlin', '雲林縣', 'central', 121),
    ('chiayi_city', '嘉義市', 'south', 121), ('chiayi_county', '嘉義縣', 'south', 121), ('tainan', '台南市', 'south', 121),
    ('kaohsiung', '高雄市', 'south', 121), ('pingtung', '屏東縣', 'south', 121),
    ('yilan', '宜蘭縣', 'east', 121), ('hualien', '花蓮縣', 'east', 121), ('taitung', '台東縣', 'east', 121),
    ('penghu', '澎湖縣', 'islands', 119), ('kinmen', '金門縣', 'islands', 119), ('lienchiang', '連江縣', 'islands', 119),
]
OLD_NAMES = {'桃園縣': '桃園市'}
# 沒有牙醫診所的縣市：另列健保登錄診療科別含牙科的衛生所
STATION_COUNTIES = {'連江縣'}


def county_of(addr):
    c = norm(addr)[:3]
    return OLD_NAMES.get(c, c)


def active(r):
    end = r['終止合約或歇業日期'].strip()
    return not end or end > TODAY


def hours_bits(text):
    hs = set(h for h in text.split('、') if h)
    return ''.join('1' if f'星期{d}{t}看診' in hs else '0' for t in ('上午', '下午', '晚上') for d in '一二三四五六日') if hs else ''


def record(r):
    _, town, _ = split_address(r['地址'])
    return {'n': r['醫事機構名稱'], 'a': r['地址'], 't': r['電話'], 'd': town.replace('台東市', '台東市'),
            'h': hours_bits(r['固定看診時段']), 'm': r['備註'].strip().strip('-')}


def load_nhi(path, keep):
    out, seen = collections.defaultdict(list), set()
    for r in csv.DictReader(open(path, encoding='utf-8-sig')):
        if r['醫事機構代碼'] in seen or not active(r) or not keep(r):
            continue
        seen.add(r['醫事機構代碼'])
        out[county_of(r['地址'])].append(r)
    return out


def main():
    dp, clinic_csv, out = sys.argv[1:4]
    only = sys.argv[4:]
    os.makedirs(out, exist_ok=True)
    clinics = load_nhi(clinic_csv, lambda r: '牙' in r['醫事機構種類'])
    hospitals = collections.defaultdict(list)
    for kind in ('center', 'region', 'district'):
        for c, rows in load_nhi(f'{dp}/hosp_{kind}/1.csv', lambda r: '牙' in r['診療科別']).items():
            for r in rows:
                hospitals[c].append((kind, r))
    stations = load_nhi(clinic_csv, lambda r: '衛生所' in r['醫事機構名稱'] and '牙' in r['診療科別'])
    for code, name, region, lon0 in COUNTIES:
        if only and code not in only:
            continue
        cl, hp = clinics.get(name, []), hospitals.get(name, [])
        folder = f'{dp}/{code}'
        has = os.path.isdir(folder) and any(not f.endswith('.part') and os.path.getsize(f'{folder}/{f}') for f in os.listdir(folder))
        index, t0 = None, time.time()
        if has and (cl or hp):
            index = County(folder, lon0)
            index.learn_codes([r['地址'] for r in cl] + [r['地址'] for _, r in hp])
        stat = collections.Counter()

        def place(item, addr):
            p, x = index.locate(addr) if index else (None, 2)
            item['p'], item['x'] = p, x
            stat['none' if not p else ('exact', 'near', 'road')[x]] += 1
            return item

        data = {'county': name, 'region': region, 'updated': UPDATED,
                'clinics': sorted((place(record(r), r['地址']) for r in cl), key=lambda c: (c['d'], c['n'])),
                'hospitals': sorted((place(dict(record(r), level={'center': '醫學中心', 'region': '區域醫院', 'district': '地區醫院'}[k]), r['地址']) for k, r in hp),
                                    key=lambda c: (c['d'], c['n']))}
        if name in STATION_COUNTIES:
            data['stations'] = sorted((place(record(r), r['地址']) for r in stations.get(name, [])), key=lambda c: c['n'])
        json.dump(data, open(f'{out}/{code}.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print(f'{name} 診所 {len(cl)} 醫院 {len(hp)} 門牌 {index.rows if index else 0} {dict(stat)} {time.time()-t0:.0f}s', flush=True)


if __name__ == "__main__":
    main()
