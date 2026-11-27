import datetime as dt
import hashlib
import html
import re
import time
import urllib.request
from pathlib import Path

# Province da tenere (sigle). Modificala se vuoi più o meno zone.
PROVINCE = {"BI", "VC", "NO", "VB"}

BASE = "https://abbonamentomusei.it/ricerca-mostre/"
PAGINE = 16
OGGI = dt.date.today()

RE_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})\s*-\s*(\d{2})\.(\d{2})\.(\d{4})")
RE_PROV = re.compile(r"\(([A-Z]{2})\)")
RE_LINK = re.compile(r'href="(https://abbonamentomusei\.it/mostra/[^"]+)"')
RE_TITOLO = re.compile(r"(?is)<h[23][^>]*>(.*?)</h[23]>")
RE_LUOGO = re.compile(
    r'(?is)<a[^>]+href="https://abbonamentomusei\.it/spazio_espositivo/[^"]*"[^>]*>(.*?)</a>'
)


def pulisci(testo):
    testo = re.sub(r"<[^>]+>", " ", testo or "")
    return re.sub(r"\s+", " ", html.unescape(testo)).strip()


def scarica(url):
    richiesta = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (eventi-biellese)"}
    )
    with urllib.request.urlopen(richiesta, timeout=20) as risposta:
        return risposta.read().decode("utf-8", errors="ignore")


def leggi_pagina(url):
    pagina = scarica(url)
    mostre = []
    for blocco in pagina.split("Leggi di più")[:-1]:
        link = RE_LINK.findall(blocco)
        titoli = RE_TITOLO.findall(blocco)
        date = RE_DATE.findall(blocco)
        prov = RE_PROV.findall(pulisci(blocco))
        luoghi = RE_LUOGO.findall(blocco)
        if not (link and titoli and date and prov):
            continue
        g1, m1, a1, g2, m2, a2 = (int(x) for x in date[-1])
        try:
            inizio, fine = dt.date(a1, m1, g1), dt.date(a2, m2, g2)
        except ValueError:
            continue
        mostre.append({
            "titolo": pulisci(titoli[-1]),
            "link": link[-1],
            "luogo": pulisci(luoghi[-1]) if luoghi else "",
            "provincia": prov[-1],
            "inizio": inizio,
            "fine": fine,
        })
    return mostre


def main():
    tutte = {}
    for n in range(1, PAGINE + 1):
        url = BASE if n == 1 else BASE + "index.php?paged=%d" % n
        try:
            trovate = leggi_pagina(url)
        except Exception as errore:
            print("Errore alla pagina", n, errore)
            break
        if not trovate:
            break
        for m in trovate:
            tutte[m["link"]] = m
        time.sleep(1)

    scelte = sorted(
        (m for m in tutte.values() if m["provincia"] in PROVINCE and m["fine"] >= OGGI),
        key=lambda m: (m["inizio"], m["titolo"]),
    )
    print("Mostre lette:", len(tutte), "- nelle province scelte:", len(scelte))
    if not tutte:
        print("ATTENZIONE: nessuna mostra letta, lascio i file com'erano")
        return

    ora = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    righe = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//eventi-biellese-mostre//IT",
             "X-WR-CALNAME:Mostre Piemonte"]
    for m in scelte:
        titolo = m["titolo"].replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
        luogo = m["luogo"].replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
        righe += [
            "BEGIN:VEVENT",
            "UID:" + hashlib.md5(m["link"].encode()).hexdigest() + "@eventi-biellese",
            "DTSTAMP:" + ora,
            "DTSTART;VALUE=DATE:" + m["inizio"].strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:" + (m["fine"] + dt.timedelta(days=1)).strftime("%Y%m%d"),
            "SUMMARY:" + titolo,
            "LOCATION:" + luogo + " (" + m["provincia"] + ")",
            "DESCRIPTION:" + m["link"],
            "URL:" + m["link"],
            "END:VEVENT",
        ]
    righe.append("END:VCALENDAR")
    Path("mostre.ics").write_text("\r\n".join(righe) + "\r\n", encoding="utf-8")

    voci = "".join(
        '<li>dal {} al {} - <a href="{}">{}</a> <small>({}, {})</small></li>'.format(
            m["inizio"].strftime("%d/%m/%Y"), m["fine"].strftime("%d/%m/%Y"),
            html.escape(m["link"]), html.escape(m["titolo"]),
            html.escape(m["luogo"]), m["provincia"])
        for m in scelte
    )
    pagina = (
        '<!doctype html><html lang="it"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Mostre</title>"
        "<style>body{font-family:sans-serif;max-width:700px;margin:2rem auto;padding:0 1rem;line-height:1.5}"
        "li{margin:.5rem 0}</style></head><body>"
        "<h1>Mostre in corso e in arrivo</h1>"
        "<p>Fonte: Abbonamento Musei. Aggiornato il " + OGGI.strftime("%d/%m/%Y") + "</p>"
        "<ul>" + voci + "</ul></body></html>"
    )
    Path("mostre.html").write_text(pagina, encoding="utf-8")


main()
