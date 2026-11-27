import html
import json
import re
import hashlib
import datetime as dt
from pathlib import Path

import feedparser

PAROLE = [
    "sagra", "concerto", "mostra", "festa", "fiera", "mercatino", "mercatini",
    "spettacolo", "teatro", "rassegna", "festival", "inaugurazione",
    "castagnata", "presepe", "laboratorio", "visita guidata", "camminata",
    "escursione", "proiezione", "conferenza", "presentazione", "torneo",
    "raduno", "evento", "eventi",
]
MESI = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5,
    "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10,
    "novembre": 11, "dicembre": 12,
}
RE_DATA = re.compile(
    r"\b(\d{1,2})\s*(?:°|º)?\s+(" + "|".join(MESI) + r")\b", re.IGNORECASE
)
OGGI = dt.date.today()


def pulisci(testo):
    testo = re.sub(r"<[^>]+>", " ", testo or "")
    return re.sub(r"\s+", " ", html.unescape(testo)).strip()


def trova_data(testo):
    for m in RE_DATA.finditer(testo):
        giorno, mese = int(m.group(1)), MESI[m.group(2).lower()]
        for anno in (OGGI.year, OGGI.year + 1):
            try:
                d = dt.date(anno, mese, giorno)
            except ValueError:
                break
            if d >= OGGI - dt.timedelta(days=20):
                if d >= OGGI:
                    return d
                break
    return None


def main():
    righe = Path("feeds.txt").read_text(encoding="utf-8").splitlines()
    feeds = [r.strip() for r in righe if r.strip() and not r.startswith("#")]

    file_stato = Path("eventi.json")
    stato = json.loads(file_stato.read_text(encoding="utf-8")) if file_stato.exists() else {}

    for url in feeds:
        try:
            d = feedparser.parse(url)
        except Exception as errore:
            print("Errore su", url, errore)
            continue
        if not d.entries:
            print("ATTENZIONE: nessun articolo da", url)
            continue
        fonte = d.feed.get("title", url)
        for e in d.entries:
            link = e.get("link", "")
            if not link or link in stato:
                continue
            testo = pulisci(e.get("title", "") + " . " + e.get("summary", ""))
            if not any(p in testo.lower() for p in PAROLE):
                continue
            data = trova_data(testo)
            stato[link] = {
                "titolo": pulisci(e.get("title", "")),
                "data": data.isoformat() if data else None,
                "link": link,
                "fonte": fonte,
                "visto": OGGI.isoformat(),
            }

    # Pulizia: via gli eventi passati e le segnalazioni vecchie
    for link in list(stato):
        ev = stato[link]
        if ev["data"]:
            if dt.date.fromisoformat(ev["data"]) < OGGI - dt.timedelta(days=7):
                del stato[link]
        elif dt.date.fromisoformat(ev["visto"]) < OGGI - dt.timedelta(days=14):
            del stato[link]

    file_stato.write_text(json.dumps(stato, ensure_ascii=False, indent=1), encoding="utf-8")

    con_data = sorted(
        (e for e in stato.values() if e["data"] and dt.date.fromisoformat(e["data"]) >= OGGI),
        key=lambda e: e["data"],
    )
    senza_data = [e for e in stato.values() if not e["data"]]

    # Calendario (.ics)
    ora = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    righe_ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//eventi-biellese//IT",
                 "X-WR-CALNAME:Eventi Biellese"]
    for e in con_data:
        giorno = dt.date.fromisoformat(e["data"])
        titolo = e["titolo"].replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
        righe_ics += [
            "BEGIN:VEVENT",
            "UID:" + hashlib.md5(e["link"].encode()).hexdigest() + "@eventi-biellese",
            "DTSTAMP:" + ora,
            "DTSTART;VALUE=DATE:" + giorno.strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:" + (giorno + dt.timedelta(days=1)).strftime("%Y%m%d"),
            "SUMMARY:" + titolo,
            "DESCRIPTION:" + e["link"] + " (fonte: " + e["fonte"] + ")",
            "URL:" + e["link"],
            "END:VEVENT",
        ]
    righe_ics.append("END:VCALENDAR")
    Path("eventi.ics").write_text("\r\n".join(righe_ics) + "\r\n", encoding="utf-8")

    # Pagina web
    def voce(e, con_giorno):
        giorno = ""
        if con_giorno:
            giorno = dt.date.fromisoformat(e["data"]).strftime("%d/%m/%Y") + " - "
        return '<li>{}<a href="{}">{}</a> <small>({})</small></li>'.format(
            giorno, html.escape(e["link"]), html.escape(e["titolo"]), html.escape(e["fonte"]))

    pagina = (
        '<!doctype html><html lang="it"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Eventi Biellese</title>"
        "<style>body{font-family:sans-serif;max-width:700px;margin:2rem auto;padding:0 1rem;line-height:1.5}"
        "li{margin:.5rem 0}</style></head><body>"
        "<h1>Eventi nel Biellese</h1>"
        "<p>Aggiornato il " + OGGI.strftime("%d/%m/%Y") + "</p>"
        "<h2>Prossimi eventi</h2><ul>" + "".join(voce(e, True) for e in con_data) + "</ul>"
        "<h2>Da controllare (data non trovata)</h2><ul>"
        + "".join(voce(e, False) for e in senza_data) + "</ul></body></html>"
    )
    Path("index.html").write_text(pagina, encoding="utf-8")
    print("Fatto:", len(con_data), "eventi con data,", len(senza_data), "da controllare")


main()
