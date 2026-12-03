#!/usr/bin/env python3
"""Holt alle benannten Gipfel Europas aus OpenStreetMap (Overpass API)
und speichert sie in 1x1-Grad-Zellen unter peaks/<lat>_<lon>.json.
Format je Zelle: [[lat, lon, hoehe_m_oder_null, name], ...]
"""
import json, math, os, re, sys, time, urllib.parse, urllib.request

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
S, N, W, E, B = 34, 72, -12, 44, 4          # Europa, Bloecke zu 4 Grad
OUT = "peaks"
UA = "gipfelkompass-datenupdate (github.com/sebikoebke/gipfelkompass)"


def query(s, w, n, e):
    return ('[out:csv(::lat,::lon,name,ele;false;"\\t")][timeout:900][maxsize:1073741824];'
            f'node["natural"~"^(peak|volcano)$"]["name"]({s},{w},{n},{e});out;')


def fetch(q):
    data = urllib.parse.urlencode({"data": q}).encode()
    for attempt in range(8):
        url = ENDPOINTS[attempt % len(ENDPOINTS)]
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=1000) as r:
                text = r.read().decode("utf-8", "replace")
            first = text.split("\n", 1)[0]
            if text and not re.match(r"^-?\d", first):
                raise RuntimeError("unerwartete Antwort: " + first[:120])
            return text
        except Exception as ex:
            print(f"  Versuch {attempt + 1} an {url} fehlgeschlagen: {ex}", flush=True)
            time.sleep(min(60, 10 * (attempt + 1)))
    return None


def parse_ele(v):
    if not v:
        return None
    m = re.match(r"\s*(-?\d+(?:[.,]\d+)?)", v)
    if not m:
        return None
    s = m.group(1)
    if "," in s:
        a, b = s.split(",")
        s = a + b if len(b) == 3 else a + "." + b
    elif "." in s:
        a, b = s.split(".")
        if len(b) == 3 and 0 < abs(int(a)) < 10:
            s = a + b
    x = float(s)
    if "ft" in v.lower():
        x *= 0.3048
    return int(round(x)) if -500 < x < 9000 else None


def write_index():
    index = {}
    for fn in sorted(os.listdir(OUT)):
        if fn.endswith(".json") and fn != "index.json":
            with open(os.path.join(OUT, fn), encoding="utf-8") as f:
                index[fn[:-5]] = len(json.load(f))
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, separators=(",", ":"))
    return index


def main():
    os.makedirs(OUT, exist_ok=True)
    failed, start = 0, time.time()
    budget = float(os.environ.get("ZEITBUDGET_MIN", "270")) * 60
    blocks = [(s, w) for s in range(S, N, B) for w in range(W, E, B)]
    # zuerst die Alpen und ihr Umland, dann nach aussen
    blocks.sort(key=lambda b: (b[0] + B / 2 - 46.5) ** 2 + ((b[1] + B / 2 - 9) * 0.7) ** 2)
    for s, w in blocks:
        if time.time() - start > budget:
            print("Zeitbudget erreicht - Rest beim naechsten Lauf", flush=True)
            break
        if True:
            n, e = s + B, w + B
            print(f"Block {s}..{n} N, {w}..{e} E", flush=True)
            text = fetch(query(s, w, n, e))
            if text is None:
                failed += 1
                print("  -> uebersprungen (alte Daten bleiben)", flush=True)
                continue
            cells, seen = {}, set()
            for line in text.splitlines():
                p = line.split("\t")
                if len(p) < 3:
                    continue
                try:
                    lat, lon = float(p[0]), float(p[1])
                except ValueError:
                    continue
                name = p[2].strip()
                if not name:
                    continue
                k = (name, round(lat, 3), round(lon, 3))
                if k in seen:
                    continue
                seen.add(k)
                ele = parse_ele(p[3] if len(p) > 3 else "")
                key = f"{math.floor(lat)}_{math.floor(lon)}"
                cells.setdefault(key, []).append([round(lat, 5), round(lon, 5), ele, name])
            for la in range(s, n):
                for lo in range(w, e):
                    key = f"{la}_{lo}"
                    path = os.path.join(OUT, key + ".json")
                    if key in cells:
                        with open(path, "w", encoding="utf-8") as f:
                            json.dump(cells[key], f, ensure_ascii=False, separators=(",", ":"))
                    elif os.path.exists(path):
                        os.remove(path)
            print(f"  {sum(len(v) for v in cells.values())} Gipfel", flush=True)
            write_index()
            time.sleep(5)
    index = write_index()
    print(f"Fertig: {len(index)} Zellen, {sum(index.values())} Gipfel, {failed} Bloecke fehlgeschlagen")
    if not index:
        sys.exit(1)


if __name__ == "__main__":
    main()
