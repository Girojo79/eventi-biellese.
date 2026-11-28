import datetime as dt
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# Se il primo modello non risponde, prova il successivo
MODELLI = ["gemini-3.8-flash", "gemini-flash-latest"]
GIORNI = 10
OGGI = dt.date.today()

PROMPT = """Oggi è {oggi}. Cerca sul web gli eventi pubblici (sagre, concerti, mostre, mercatini, spettacoli, feste, eventi per famiglie, escursioni organizzate) che si svolgono dal {da} al {a} nel Biellese e nell'Alto Piemonte (provincia di Biella, Valsesia e Vercellese, Novarese, Verbano-Cusio-Ossola). Dai priorità alle fonti ufficiali: Pro Loco, comuni, ATL, teatri, biblioteche.
Rispondi SOLO con un array JSON, senza testo prima o dopo e senza blocchi di codice. Ogni elemento ha questi campi: "titolo", "data" (formato AAAA-MM-GG, il primo giorno dell'evento che cade nel periodo), "luogo" (paese e luogo), "link" (indirizzo della pagina da cui hai preso l'informazione). Includi solo eventi di cui hai trovato la data con certezza: non inventare nulla. Massimo 40 eventi."""


def chiedi(modello, prompt, chiave_api):
    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modello
    corpo = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
    }).encode()
    richiesta = urllib.request.Request(
        url, data=corpo,
        headers={"Content-Type": "application/json", "x-goog-api-key": chiave_api},
    )
    with urllib.request.urlopen(richiesta, timeout=180) as risposta:
        dati = json.loads(risposta.read().decode())
    parti = dati["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parti)


def main():
    chiave_api = os.environ.get("GEMINI_API_KEY", "").strip()
    if not chiave_api:
        print("ATTENZIONE: chiave GEMINI_API_KEY non trovata")
        return

    prompt = PROMPT.format(
        oggi=OGGI.strftime("%d/%m/%Y"),
        da=OGGI.strftime("%d/%m/%Y"),
        a=(OGGI + dt.timedelta(days=GIORNI)).strftime("%d/%m/%Y"),
    )

    testo = None
    for modello in MODELLI:
        try:
            testo = chiedi(modello, prompt, chiave_api)
            print("Modello usato:", modello)
            break
        except urllib.error.HTTPError as errore:
            print("Errore", errore.code, "con", modello, "-", errore.read().decode()[:1500])
        except Exception as errore:
            print("Errore con", modello, errore)
    if not testo:
        print("Nessuna risposta dall'AI")
        return

    inizio, fine = testo.find("["), testo.rfind("]")
    try:
        elenco = json.loads(testo[inizio:fine + 1])
    except Exception:
        print("Risposta non leggibile:", testo[:400])
        return

    file_stato = Path("eventi.json")
    stato = json.loads(file_stato.read_text(encoding="utf-8")) if file_stato.exists() else {}

    aggiunti = 0
    for ev in elenco:
        titolo = str(ev.get("titolo", "")).strip()
        luogo = str(ev.get("luogo", "")).strip()
        link = str(ev.get("link", "")).strip()
        try:
            data = dt.date.fromisoformat(str(ev.get("data", "")).strip())
        except ValueError:
            continue
        if not titolo or data < OGGI or data > OGGI + dt.timedelta(days=GIORNI + 5):
            continue
        chiave_ev = "ai:" + hashlib.md5((titolo.lower() + data.isoformat()).encode()).hexdigest()
        if chiave_ev in stato:
            continue
        if not link.startswith("http"):
            link = "https://www.google.com/search?q=" + urllib.parse.quote(titolo + " " + luogo)
        stato[chiave_ev] = {
            "titolo": titolo + (" (" + luogo + ")" if luogo else ""),
            "data": data.isoformat(),
            "link": link,
            "fonte": "Ricerca AI",
            "visto": OGGI.isoformat(),
        }
        aggiunti += 1

    file_stato.write_text(json.dumps(stato, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Ricerca AI:", len(elenco), "eventi proposti,", aggiunti, "nuovi aggiunti")


main()
