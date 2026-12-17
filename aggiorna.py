import csv
import json
import os
import urllib.request
from datetime import datetime


def aggiungi_tendenza(nuovi_dati, percorso_json="prezzi.json"):
    vecchi_prezzi = {"benzina": {}, "diesel": {}}
    if os.path.exists(percorso_json):
        try:
            with open(percorso_json, "r", encoding="utf-8") as f:
                vecchio = json.load(f)
                for carb in ["benzina", "diesel"]:
                    for item in vecchio.get(carb, []):
                        vecchi_prezzi[carb][item["nome"]] = float(item["prezzo"])
        except Exception:
            pass

    for carb in ["benzina", "diesel"]:
        for item in nuovi_dati.get(carb, []):
            nome = item["nome"]
            attuale = float(item["prezzo"])
            if nome in vecchi_prezzi[carb]:
                item["diff"] = round(attuale - vecchi_prezzi[carb][nome], 3)
            else:
                item["diff"] = 0.0

    return nuovi_dati


# ==========================================
# CONFIGURAZIONE SCONTO FVG - AREA 1 (NO IBRIDE)
# ==========================================
SCONTO_BENZINA = 0.29
SCONTO_DIESEL = 0.20

# Stazioni italiane selezionate (da anagrafica MIMIT)
TARGET_IT = [
    {"label": "TS - V.le Sanzio (Q8)", "match": ["SANZIO", "31"]},
    {"label": "TS - Villa Opicina (Esso)", "match": ["VILLA OPICINA"]},
]

# Stazioni di Sežana (su goriva.si)
TARGET_SLO = [
    {"label": "SLO - Petrol Sežana", "match": ["PETROL", "SEŽANA"]},
    {"label": "SLO - MOL (ex OMV) Sežana", "match": ["MOL", "SEŽANA"]},
    {"label": "SLO - Shell Sežana", "match": ["SHELL", "SEZANA"]},
]


def scarica_testo(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def rileva_separatore(riga_intestazione):
    return "|" if "|" in riga_intestazione else ";"


def elabora_italia():
    url_anagrafica = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"
    url_prezzi = "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv"

    righe_ana = scarica_testo(url_anagrafica).splitlines()[1:]
    if not righe_ana:
        return []
    sep_ana = rileva_separatore(righe_ana[0])
    impianti_trovati = {}

    reader_ana = csv.DictReader(righe_ana, delimiter=sep_ana)
    for row in reader_ana:
        comune = (row.get("Comune") or "").strip().upper()
        if comune != "TRIESTE":
            continue
        indirizzo = (row.get("Indirizzo") or "").upper()
        id_imp = (row.get("idImpianto") or "").strip()
        for target in TARGET_IT:
            if all(k in indirizzo for k in target["match"]):
                impianti_trovati[id_imp] = {
                    "nome": target["label"],
                    "benzina": None,
                    "diesel": None,
                }

    righe_prz = scarica_testo(url_prezzi).splitlines()[1:]
    if not righe_prz:
        return list(impianti_trovati.values())
    sep_prz = rileva_separatore(righe_prz[0])
    reader_prz = csv.DictReader(righe_prz, delimiter=sep_prz)

    for row in reader_prz:
        id_imp = (row.get("idImpianto") or "").strip()
        if id_imp not in impianti_trovati:
            continue
        if (row.get("isSelf") or "").strip() != "1":
            continue
        carb = (row.get("descCarburante") or "").strip().lower()
        try:
            prezzo_base = float(row.get("prezzo"))
        except (ValueError, TypeError):
            continue

        if carb == "benzina":
            impianti_trovati[id_imp]["benzina"] = round(prezzo_base - SCONTO_BENZINA, 3)
        elif carb in ["gasolio", "diesel"]:
            impianti_trovati[id_imp]["diesel"] = round(prezzo_base - SCONTO_DIESEL, 3)

    return list(impianti_trovati.values())


def elabora_slovenia():
    url_slo = "https://goriva.si/api/v1/search/?position=45.709,13.873&radius=5000"
    data = json.loads(scarica_testo(url_slo))
    results = data.get("results", [])

    stazioni_slo = []
    gia_aggiunte = set()

    for st in results:
        nome_raw = (st.get("name") or "").upper()
        prices = st.get("prices") or {}
        p_95 = prices.get("95")
        p_diesel = prices.get("dizel") if prices.get("dizel") is not None else prices.get("diesel")

        for target in TARGET_SLO:
            if target["label"] in gia_aggiunte:
                continue
            if all(k in nome_raw for k in target["match"]):
                stazioni_slo.append({
                    "nome": target["label"],
                    "benzina": round(float(p_95), 3) if p_95 is not None else None,
                    "diesel": round(float(p_diesel), 3) if p_diesel is not None else None,
                })
                gia_aggiunte.add(target["label"])

    return stazioni_slo


def formatta_classifica(lista, chiave):
    validi = sorted(
        [s for s in lista if s.get(chiave) is not None],
        key=lambda x: x[chiave]
    )
    if not validi:
        return []

    min_p = validi[0][chiave]
    max_p = validi[-1][chiave]

    risultato = []
    for s in validi:
        val = s[chiave]
        if val == min_p:
            colore = "#00E676"  # Verde (più basso)
        elif val == max_p and max_p != min_p:
            colore = "#FF5252"  # Rosso (più alto)
        else:
            colore = "#FFFFFF"  # Bianco (intermedio)
        risultato.append({
            "nome": s["nome"],
            "prezzo": f"{val:.3f}",
            "colore": colore,
        })
    return risultato


def main():
    tutte = elabora_italia() + elabora_slovenia()

    output = {
        "aggiornato_il": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "sconto_fvg": {"benzina": SCONTO_BENZINA, "diesel": SCONTO_DIESEL},
        "benzina": formatta_classifica(tutte, "benzina"),
        "diesel": formatta_classifica(tutte, "diesel"),
    }

    output = aggiungi_tendenza(output, "prezzi.json")
    with open("prezzi.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
