#!/usr/bin/env python3
"""Collect European pro volleyball fixtures into docs/data/matches.json.

Standard library only. Every source is isolated: if one fails or suddenly
returns far fewer matches than last time, its previous matches are kept and the
failure is recorded in the output so the site can say the data is stale.
"""
import concurrent.futures as cf
import html
import io
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent.parent / "docs" / "data" / "matches.json"
UA = "euro-volleyball-schedule/1.0"
UTC = timezone.utc
NOW = datetime.now(UTC)
SEASON = NOW.year if NOW.month >= 7 else NOW.year - 1  # season start year

# Home-country time zones. CEV and the cup fixture lists use venue-local time.
TZ = {k: ZoneInfo(v) for k, v in {
    "ITA": "Europe/Rome", "POL": "Europe/Warsaw", "TUR": "Europe/Istanbul",
    "FRA": "Europe/Paris", "GER": "Europe/Berlin", "GRE": "Europe/Athens",
    "ROU": "Europe/Bucharest", "BUL": "Europe/Sofia", "CYP": "Asia/Nicosia",
    "FIN": "Europe/Helsinki", "EST": "Europe/Tallinn", "LAT": "Europe/Riga",
    "LTU": "Europe/Vilnius", "UKR": "Europe/Kyiv", "AZE": "Asia/Baku",
    "ISR": "Asia/Jerusalem", "POR": "Europe/Lisbon", "GBR": "Europe/London",
    "ENG": "Europe/London", "SCO": "Europe/London", "IRL": "Europe/Dublin",
    "ISL": "Atlantic/Reykjavik", "FAR": "Atlantic/Faroe", "GEO": "Asia/Tbilisi",
    "ARM": "Asia/Yerevan", "MDA": "Europe/Chisinau", "BLR": "Europe/Minsk",
    "RUS": "Europe/Moscow",
}.items()}
CET = ZoneInfo("Europe/Brussels")
CET_NATIONS = set("ESP BEL NED SUI AUT CZE SVK SLO CRO SRB BIH MNE MKD KOS ALB "
                  "HUN DEN NOR SWE LUX MLT AND SMR MON LIE".split())

VBTV = "https://tv.volleyballworld.com"
W = {
    "vbtv": ("VBTV", VBTV + "/schedule", "sub"),
    "dazn": ("DAZN", "https://www.dazn.com/", "sub"),
    "rai": ("Rai Sport", "https://www.raiplay.it/dirette/raisport", "free"),
    "evtv": ("EuroVolley TV", "https://www.eurovolley.tv/", "sub"),
    "polsat": ("Polsat Box Go", "https://polsatboxgo.pl/", "sub"),
    "tvf": ("TVF Voleybol TV", "https://www.youtube.com/@tvfvoleyboltv/streams", "free"),
    "trt": ("TRT Spor", "https://www.trtspor.com.tr/", "free"),
    "tabii": ("tabii", "https://www.tabii.com/", ""),
    "lnv": ("LNV TV", "https://www.lnvtv.com/", ""),
}


def watch(key, url=None, direct=False, note=""):
    name, home, cost = W[key]
    return {"name": name, "url": url or home, "direct": direct, "cost": cost, "note": note}


def get(url, data=None, opener=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA}, data=data)
    last = None
    for _ in range(2):
        try:
            with (opener.open if opener else urllib.request.urlopen)(req, timeout=40) as r:
                return r.read()
        except Exception as e:  # retried once, then surfaced
            last = e
    raise last


def text(url, **kw):
    return get(url, **kw).decode("utf-8", "replace")


def clean(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


def nation_tz(n):
    if n in TZ:
        return TZ[n]
    if n in CET_NATIONS:
        return CET
    raise ValueError("no time zone for nation %r" % n)


def match(src, comp, mid, day, clock, tz, home, away, **kw):
    """day: date, clock: 'HH:MM' or None when the time is not announced."""
    hh, mm = (int(x) for x in (clock or "12:00").split(":")[:2])
    start = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).astimezone(UTC)
    m = {"id": "%s-%s" % (comp, mid), "src": src, "comp": comp,
         "start": start.strftime("%Y-%m-%dT%H:%MZ"), "home": home, "away": away}
    if not clock:
        m["tbd"] = True
        m["day"] = day.isoformat()
    m.update({k: v for k, v in kw.items() if v})
    return m


# --- Italy, men -----------------------------------------------------------
IT_MONTH = {m: i + 1 for i, m in enumerate(
    "gen feb mar apr mag giu lug ago set ott nov dic".split())}


def venue_name(s):
    s = re.sub(r"\b(D[aei]|Del|Della|Dei)\b", lambda m: m[0].lower(), clean(s).title())
    return re.sub(r"\((\w\w)\)", lambda m: m[0].upper(), s)


def parse_legavolley(page, comp, rnd):
    out = []
    for art in re.findall(r'<article class="match-card.*?</article>', page, re.S):
        mid = re.search(r'data-match-id="(\d+)"', art)[1]
        teams = re.findall(r'class="match-team[^"]*">\s*<span>(.*?)</span>(.*?)</div>', art, re.S)
        foot = re.search(r'class="match-foot">\s*<span>(.*?)</span>', art, re.S)
        d = re.search(r"(\d{1,2})\s+([a-z]{3})", clean(foot[1]).lower()) if foot else None
        if len(teams) != 2 or not d or d[2] not in IT_MONTH:
            continue
        mon = IT_MONTH[d[2]]
        t = re.search(r"ore\s+(\d{1,2}:\d{2})", clean(foot[1]))
        clock = t[1] if t and t[1] not in ("00:00", "0:00") else None
        sets = [re.findall(r"<(?:strong|span)>([\d-]+)</", x[1]) for x in teams]
        score = pts = None
        if all(s and s[0].isdigit() for s in sets) and sets[0][0] != sets[1][0]:
            score = "%s-%s" % (sets[0][0], sets[1][0])
            pts = ["%s-%s" % p for p in zip(sets[0][1:], sets[1][1:]) if p[0].isdigit()]
        venue = re.search(r"IMPIANTO:\s*([^<]*)", art)
        tv = set(re.findall(r'title="([^"]+)"><img class="lvsa-tv', art))
        w = [watch("vbtv", VBTV + "/competition-groups/L29NLdVw")]
        if "DAZN" in tv:
            w.append(watch("dazn", note="Italy"))
        if any("RAI" in x.upper() for x in tv):
            w.append(watch("rai", note="Italy"))
        out.append(match("legavolley", comp, mid, date(SEASON + (mon < 7), mon, int(d[1])),
                         clock, TZ["ITA"], clean(teams[0][0]), clean(teams[1][0]), round=rnd,
                         venue=venue_name(venue[1]) if venue else "", score=score, sets=pts, watch=w))
    return out


def italy_men():
    base = "https://www.legavolley.it/calendario/"
    first = text(base + "?stagione=%d&campionato=999" % SEASON)
    ids = {}
    for v, label in re.findall(r'<a href="[^"]*campionato=999&#038;giornata=(\d+)"[^>]*>(.*?)</a>', first, re.S):
        if v not in ids or len(clean(label)) < len(ids[v]):
            ids[v] = clean(label)
    rounds = sorted(set(re.findall(r"campionato=999&#038;giornata=(\d+)", first)), key=int)
    if not rounds:
        raise ValueError("no rounds found")
    with cf.ThreadPoolExecutor(3) as ex:  # keep load on the league site low
        pages = list(ex.map(lambda r: text(base + "?stagione=%d&campionato=999&giornata=%s" % (SEASON, r)), rounds))
    out = []
    for i, p in enumerate(pages):
        out += parse_legavolley(p, "ita-m", "Round %d" % (i + 1))
    return out


# --- Wikipedia fixture templates (women's Serie A1, CEV Cup, Challenge Cup) -
EN_MONTH = {m: i + 1 for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split())}


def split_template(body):
    """Split template arguments on | that are not inside [[ ]] or {{ }}."""
    parts, depth, cur, i = [], 0, "", 0
    while i < len(body):
        two = body[i:i + 2]
        if two in ("[[", "{{"):
            depth += 1; cur += two; i += 2
        elif two in ("]]", "}}"):
            depth -= 1; cur += two; i += 2
        elif body[i] == "|" and depth == 0:
            parts.append(cur); cur = ""; i += 1
        else:
            cur += body[i]; i += 1
    return parts + [cur]


def unwiki(s):
    s = re.sub(r"<!--.*?-->|<ref.*?(?:/>|</ref>)", "", s, flags=re.S)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    return clean(re.sub("'{2,}", "", s))


def wiki(title, src, comp, watches, tz=None):
    q = urllib.parse.urlencode({"title": title, "action": "raw"})
    seen = {}
    raw = text("https://en.wikipedia.org/w/index.php?" + q)
    page = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
    out, head = [], ""
    for line in raw.splitlines():
        h = re.match(r"^(?:=+\s*(.*?)\s*=+|;\s*(.*))$", line.strip())
        if h:
            t = unwiki(h[1] or h[2])
            head = t if not re.match(r"(First|Second) leg", t) else (head.split(" · ")[0] + " · " + t)
            continue
        m = re.search(r"\{\{Vb res 51\|(.*)\}\}", line)
        if not m:
            continue
        named, pos = {}, []
        for a in split_template(m[1]):
            k = re.match(r"^\s*(\w+)\s*=(.*)$", a, re.S)
            if k:
                named[k[1]] = unwiki(k[2])
            else:
                pos.append(unwiki(a))
        d = re.match(r"(\d{1,2})\s+([A-Za-z]{3})", pos[0]) if len(pos) >= 5 else None
        if not d or not pos[2] or not pos[4] or "TBD" in pos[2] + pos[4]:
            continue
        mon = EN_MONTH[d[2].lower()]
        clock = pos[1] if re.match(r"^\d{1,2}:\d{2}$", pos[1]) else None
        s = re.match(r"^(\d)\D(\d)$", pos[3])
        score = "%s-%s" % s.groups() if s and s[1] != s[2] else None
        pts = [re.sub(r"\D", "-", p) for p in pos[5:10] if re.match(r"^\d+\D\d+$", p)] if score else None
        zone = tz or nation_tz(named.get("nat1", ""))
        slug = re.sub(r"\W+", "-", norm(pos[2] + " " + pos[4]) + " " + head.lower()).strip("-")
        seen[slug] = seen.get(slug, 0) + 1
        if seen[slug] > 1:  # some cup ties play both legs at one venue
            slug += "-%d" % seen[slug]
        out.append(match(src, comp, slug, date(SEASON + (mon < 7), mon, int(d[1])), clock, zone,
                         pos[2], pos[4], round=head, score=score, sets=pts, watch=watches, page=page,
                         homeNat=named.get("nat1"), awayNat=named.get("nat2")))
    return out


def season_label():
    return "%d–%02d" % (SEASON, (SEASON + 1) % 100)


def italy_women():
    return wiki(season_label() + " Italian Women's Volleyball League", "wiki-ita-w", "ita-w",
                [watch("dazn", note="Italy")], TZ["ITA"])


def cup(title, src, comp):
    return lambda: wiki(season_label() + " " + title, src, comp, [watch("evtv")])


# --- Poland ---------------------------------------------------------------
def poland(host, comp):
    def run():
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
        text("https://www.%s/games.html" % host, opener=op)  # first visit only sets cookies
        page = text("https://www.%s/games.html" % host, opener=op)
        out = []
        for sec in re.findall(r"<section[^>]*data-game-id.*?</section>", page, re.S):
            when = re.search(r"(\d{2})\.(\d{2})\.(\d{4})(?:,\s*(\d{2}:\d{2}))?", sec)
            teams = [clean(t) for t in re.findall(r'game-team (?:left|right)[^>]*>(.*?)</div>', sec, re.S)]
            mid = re.search(r'data-game-id="(\d+)"', sec)
            if not when or len(teams) != 2 or not all(teams):
                continue
            sc = [clean(x) for x in re.findall(r'data-synced-games-content="setsTeam[AB]"[^>]*>(.*?)</span>', sec, re.S)]
            score = "-".join(sc) if len(sc) == 2 and all(x.isdigit() for x in sc) and "3" in sc else None
            tv = re.search(r'class="game-tv">\s*<img[^>]*title="([^"]+)"', sec)
            chan = re.sub(r"^TV\s+", "", html.unescape(tv[1])) if tv else ""
            w = [watch("polsat", note=("Poland, " + chan) if chan else "Poland")]
            if comp == "pol-m":
                w.insert(0, watch("vbtv", VBTV + "/competition-groups/chxiPbn5"))
            stage = re.search(r'class="game-stage">(.*?)</span>', sec, re.S)
            stage = clean(stage[1]) if stage else ""
            day = date(int(when[3]), int(when[2]), int(when[1]))
            clock = when[4] if when[4] not in (None, "00:00") else None
            out.append(match("pls-" + comp, comp, mid[1], day, clock, TZ["POL"], teams[0], teams[1],
                             round={"Faza Zasadnicza": "Regular season"}.get(stage, stage), score=score,
                             watch=w, page="https://www.%s/games/action/show/id/%s.html" % (host, mid[1])))
        return out
    return run


# --- Turkey ---------------------------------------------------------------
TR_KEEP = {"TVF", "THY", "SK", "İBB"}
TR_FIX = {"MEDICANA": "Medicana", "DAIKIN": "Daikin", "BLD.": "Bld.", "VAKIFBANK": "VakıfBank"}


def tr_title(s):
    def word(w):
        if w in TR_FIX:
            return TR_FIX[w]
        if w.strip(".()") in TR_KEEP:
            return w
        low = w.replace("I", "ı").replace("İ", "i").lower()
        return {"i": "İ", "ı": "I"}.get(low[:1], low[:1].upper()) + low[1:]
    return " ".join(word(w) for w in s.split())


def turkey():
    home = text("https://tvf.org.tr/")
    links = re.findall(r'href="([^"]*genel_fikstur[^"]*\.xlsx)"', home)
    if not links:
        raise ValueError("fixture spreadsheet link not found")
    z = zipfile.ZipFile(io.BytesIO(get(urllib.parse.urljoin("https://tvf.org.tr/", links[0]))))
    q = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    ss = ["".join(t.text or "" for t in si.iter(q + "t"))
          for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    out = []
    for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(q + "row"):
        r = {}
        for c in row:
            v = c.find(q + "v")
            if v is not None:
                r[re.sub(r"\d", "", c.get("r"))] = ss[int(v.text)] if c.get("t") == "s" else v.text
        comp = {"VSL": "tur-w", "SGEL": "tur-m"}.get(r.get("J"))
        if not comp or not r.get("F") or not r.get("G") or not re.match(r"^\d+(\.\d+)?$", r.get("A", "")):
            continue
        day = date(1899, 12, 30) + timedelta(days=int(float(r["A"])))
        clock = None
        if r.get("E"):
            try:
                mins = round((float(r["E"]) % 1) * 1440)
                clock = "%02d:%02d" % divmod(mins, 60) if mins else None
            except ValueError:
                pass
        tv, w = r.get("B", ""), []
        if "TVF" in tv:
            w.append(watch("tvf", note="YouTube"))
        if "TRT" in tv:
            w.append(watch("trt", note=re.search(r"TRT[^-]*", tv)[0].strip() + ", Turkey"))
        if "tabii" in tv.lower():
            w.append(watch("tabii"))
        s = re.match(r"^(\d)-(\d)$", r.get("H", ""))
        rnd = "Round " + r["O"] if r.get("O", "").isdigit() else r.get("L", "")
        out.append(match("tvf", comp, r.get("P") or norm(r["F"] + r["G"] + r["A"]), day, clock, TZ["TUR"],
                         tr_title(r["F"]), tr_title(r["G"]), round=rnd, score=s and s[0],
                         venue=", ".join(tr_title(r[k]) for k in ("D", "C") if r.get(k)), watch=w))
    return out


# --- France ---------------------------------------------------------------
# Calendar abbreviations, checked against the league's per-club feeds.
FR = {"T.V.B.": "Tours VB", "CVB 52": "Chaumont VB 52", "PRVB": "Plessis-Robinson",
      "MHSC Volley": "Montpellier HSC", "PARIS VOLLEY": "Paris Volley", "RAVB": "Royan Atlantique",
      "TLM": "Tourcoing Lille Métropole", "Alterna SPVB": "Alterna Poitiers", "St-Nazaire": "Saint-Nazaire",
      "BMV": "Bordeaux Mérignac", "TFOC": "Terville-Florange", "VLC": "Volero Le Cannet",
      "LPSC": "Levallois Paris Saint-Cloud", "VMA": "Volley Mulhouse Alsace", "VNVB": "Vandœuvre Nancy",
      "Evreux": "Évreux", "St-Dié": "Saint-Dié"}


def france(code, comp):
    def run():
        root = ET.fromstring(get("https://www.lnv.fr/xml/calendrier-%s.xml" % code))
        out = []
        for m in root.iter("Match"):
            g = lambda t: (m.findtext(t) or "").strip()
            if not re.match(r"\d{2}-\d{2}-\d{4}$", g("Date")) or not g("EquipeDomicile") or not g("EquipeExterieur"):
                continue
            d, mo, y = map(int, g("Date").split("-"))
            clock = g("Heure")[:5]
            played = "3" in g("Score").split("-")
            pts = [g("Set%d" % i) for i in range(1, 6) if g("Set%d" % i) not in ("", "0-0")]
            out.append(match("lnv-" + code, comp, g("CodeMatch"), date(y, mo, d),
                             clock if clock not in ("", "00:00") else None, TZ["FRA"],
                             FR.get(g("EquipeDomicile"), g("EquipeDomicile")),
                             FR.get(g("EquipeExterieur"), g("EquipeExterieur")),
                             round=re.sub(r"Journée 0?", "Round ", g("Journee")),
                             score=g("Score") if played else None, sets=pts if played else None,
                             watch=[watch("lnv")]))
        return out
    return run


# --- CEV Champions League -------------------------------------------------
def cev(gender, comp):
    def run():
        page = html.unescape(text("https://championsleague.cev.eu/en/%s/" % gender))
        tabs = sorted(set(re.findall(r"GetResultList\?tabKey=([\w-]+)&nodeId=(\d+)", page)))
        if not tabs:
            raise ValueError("results API not found")
        out = {}
        for tab, node in tabs:
            data = json.loads(get("https://championsleague.cev.eu/umbraco/api/CompetitionApi/GetResultList?"
                                  "tabKey=%s&nodeId=%s&culture=en-US&componentIdent=1" % (tab, node)))
            for pool in data["Pools"]:
                for m in pool["Results"]:
                    h, a = m["HomeTeam"], m["AwayTeam"]
                    if not h or not a or not h.get("Name") or not a.get("Name") or not h.get("NationId"):
                        continue
                    t = datetime.fromisoformat(m["MatchDateTime"])
                    if t.year < SEASON or "Bye" in (h["Name"], a["Name"]):
                        continue  # placeholder rows for teams that advance without playing
                    done = m["IsComplete"]
                    pts = ["%d-%d" % (m["Set%d_Home" % i] or 0, m["Set%d_Guest" % i] or 0) for i in range(1, 6)]
                    s = m.get("StreamUrl") or ""
                    direct = s.startswith("https://www.eurovolley.tv/")
                    out[m["MatchId"]] = match(
                        "cev-" + gender, comp, m["MatchId"], t.date(),
                        t.strftime("%H:%M") if (t.hour or t.minute) else None, nation_tz(h["NationId"]),
                        h["Name"], a["Name"], round=pool["Name"], venue=m.get("Stadium"),
                        homeNat=h["NationId"], awayNat=a.get("NationId"),
                        score="%s-%s" % (h["Score"], a["Score"]) if done else None,
                        sets=[p for p in pts if p != "0-0"] if done else None,
                        watch=[watch("evtv", s if direct else None, direct)], page=m.get("MatchCentreUrl"))
        return list(out.values())
    return run


# --- VBTV: exact per-match links -------------------------------------------
def norm(s):
    s = s.replace("ı", "i").replace("İ", "I").replace("ł", "l").replace("Ł", "L").replace("ø", "o")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


GENERIC = set("volley volleyball pallavolo spor kulubu belediye belediyesi belediyespor bld club team "
              "the hotels group istanbul ankara mobilya".split())


def tokens(s):
    t = {w for w in norm(s).split() if len(w) > 2}
    return (t - GENERIC) or t


def vbtv_events():
    page = html.unescape(text(VBTV + "/schedule"))
    ev = {}
    for m in re.finditer(r'"title":"([^"]+)","startDate":(\d+),"endDate":\d+', page):
        link = re.search(r'"_webLink":"(/upcoming/\w+|/[a-z-]+/\w+)"', page[m.end():m.end() + 900])
        teams = m[1].split(" | ")[0].split(" - ")
        if link and len(teams) == 2:
            ev[link[1]] = (datetime.fromtimestamp(int(m[2]) / 1000, UTC), teams[0], teams[1], m[1])
    return ev


def add_vbtv(matches, events):
    hit, by_comp = 0, {}
    for link, (start, h, a, title) in events.items():
        best = None
        for m in matches:
            if not m["comp"].startswith(("ita", "pol", "tur")):
                continue
            gap = abs((datetime.strptime(m["start"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC) - start).total_seconds())
            limit = 36 * 3600 if m.get("tbd") else 3 * 3600
            if gap <= limit and tokens(h) & tokens(m["home"]) and tokens(a) & tokens(m["away"]):
                if best is None or gap < best[0]:
                    best = (gap, m)
        if best:
            m = best[1]
            m["watch"] = [watch("vbtv", VBTV + link, True)] + [w for w in m["watch"] if w["name"] != "VBTV"]
            hit += 1
            if best[0]:
                print("  time differs from VBTV by %d min: %s" % (best[0] / 60, title))
        elif re.search(r"Coppa Italia|Supercoppa|Del Monte", title):
            matches.append({"id": "ita-cup-m-" + link.rsplit("/", 1)[1], "src": "vbtv", "comp": "ita-cup-m",
                            "start": start.strftime("%Y-%m-%dT%H:%MZ"), "home": h, "away": a,
                            "round": title.split(" | ")[1].replace("Del Monte ", "").replace("QFs", "Quarterfinal"),
                            "watch": [watch("vbtv", VBTV + link, True)]})
            hit += 1
    return hit


SOURCES = {
    "legavolley": italy_men, "wiki-ita-w": italy_women,
    "pls-pol-m": poland("tauronliga.pl", "pol-m"), "pls-pol-w": poland("tauronligakobiet.pl", "pol-w"),
    "tvf": turkey, "lnv-LAM": france("LAM", "fra-m"), "lnv-LAF": france("LAF", "fra-w"),
    "cev-men": cev("men", "cl-m"), "cev-women": cev("women", "cl-w"),
    "wiki-cup-m": cup("CEV Cup", "wiki-cup-m", "cup-m"),
    "wiki-cup-w": cup("Women's CEV Cup", "wiki-cup-w", "cup-w"),
    "wiki-ch-m": cup("CEV Challenge Cup", "wiki-ch-m", "ch-m"),
    "wiki-ch-w": cup("CEV Women's Challenge Cup", "wiki-ch-w", "ch-w"),
}


def main():
    old = json.loads(OUT.read_text()) if OUT.exists() else {"season": SEASON, "matches": [], "sources": {}}
    if old.get("season") != SEASON:
        old = {"matches": [], "sources": {}}
    prev = {}
    for m in old["matches"]:
        prev.setdefault(m["src"], []).append(m)
    stamp = NOW.strftime("%Y-%m-%dT%H:%MZ")
    matches, status, failed = [], {}, 0

    def run(item):
        try:
            return item[0], item[1](), None
        except Exception as e:
            return item[0], [], "%s: %s" % (type(e).__name__, e)

    with cf.ThreadPoolExecutor(8) as ex:
        vb = ex.submit(run, ("vbtv", vbtv_events))
        results = list(ex.map(run, SOURCES.items()))
    for name, got, err in results:
        kept = prev.get(name, [])
        if not err and len(got) < max(1, 0.7 * len(kept)):
            err = "only %d matches, had %d" % (len(got), len(kept))
        if err:
            failed += 1
            status[name] = {"ok": False, "updated": old["sources"].get(name, {}).get("updated"), "error": err}
            matches += kept
        else:
            status[name] = {"ok": True, "updated": stamp}
            matches += got
        print("%-11s %4d %s" % (name, len(got), "FAILED " + err if err else "ok"))
    _, events, err = vb.result()
    # Cup ties exist only in VBTV's rolling window, so remember earlier ones.
    known = {m["id"]: m for m in prev.get("vbtv", [])}
    if not err and not events:
        err = "no events"
    if not err:
        print("vbtv        %d of %d listings linked" % (add_vbtv(matches, events), len(events)))
    else:
        failed += 1
        print("vbtv        FAILED", err)
    status["vbtv"] = {"ok": not err, "updated": old["sources"].get("vbtv", {}).get("updated") if err else stamp}
    if err:
        status["vbtv"]["error"] = err
    now_ids = {m["id"] for m in matches}
    matches += [m for i, m in known.items() if i not in now_ids]
    # Keep exact links once found: they become the replay link after the match.
    links = {m["id"]: [w for w in m.get("watch", []) if w["direct"]] for m in old["matches"]}
    for m in matches:
        have = {w["name"] for w in m.get("watch", []) if w["direct"]}
        for w in links.get(m["id"], []):
            if w["name"] not in have:
                m["watch"] = [w] + [x for x in m.get("watch", []) if x["name"] != w["name"]]
    uniq = {}
    for m in matches:
        uniq[m["id"]] = m
    if len(uniq) != len(matches):
        print("dropped %d duplicate ids" % (len(matches) - len(uniq)))
    matches = sorted(uniq.values(), key=lambda m: (m["start"], m["id"]))
    if not matches:
        sys.exit("no matches collected")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"season": SEASON, "generated": stamp, "sources": status, "matches": matches},
                              ensure_ascii=False, separators=(",", ":")))
    tmp.replace(OUT)
    print("wrote %d matches, %d source(s) failed" % (len(matches), failed))
    if failed > len(SOURCES) / 2:
        sys.exit("most sources failed")


if __name__ == "__main__":
    main()
