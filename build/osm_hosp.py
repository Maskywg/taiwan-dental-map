import json, sys, time, urllib.request, urllib.parse
q = '[out:json][timeout:90];(nwr["amenity"="hospital"]["name"](21.8,118.1,26.4,122.1););out center tags;'
for w in (0, 20, 60, 120, 180):
    time.sleep(w)
    try:
        r = urllib.request.urlopen(urllib.request.Request('https://overpass-api.de/api/interpreter', data=urllib.parse.urlencode({'data': q}).encode(), headers={'User-Agent': 'map-data-script/1.0'}), timeout=120)
        d = json.load(r)
        json.dump(d, open(sys.argv[1], 'w'), ensure_ascii=False)
        print('醫院', len(d['elements']))
        break
    except Exception as e:
        print('retry', e)
