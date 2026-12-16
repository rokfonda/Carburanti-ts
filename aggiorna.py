import csv
import json
import urllib.request
from datetime import datetime

# ==========================================
# CONFIGURAZIONE SCONTO FVG - AREA 1 (NO IBRIDE)
# ==========================================
SCONTO_BENZINA = 0.29
SCONTO_DIESEL = 0.20

# Stazioni italiane selezionate (da anagrafica MIMIT)
TARGET_IT = [
    {"label": "TS - V.le Sanzio (Q8)", "match": ["RAFFAELLO SANZIO", "31"]},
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


def elabora_italia():
    url_anagrafica = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"
    url_prezzi = "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv"

    anagrafica_txt = scarica_testo(url_anagrafica).splitlines()[1:]
    impianti_trovati = {}

    reader_ana = csv.DictReader(anagrafica_txt, delimiter=";")
    for row in reader_ana:
        comune = (row.get("Comune") or "").upper()
        if comune != "TRIESTE":
            continue
        indirizzo = (row.get("Indirizzo") or "").upper()
        id_imp = row.get("idImpianto")
        for target in TARGET_IT:
            if all(k in indirizzo for k in target["match"]):
                impianti_trovati[id_imp] = {
                    "nome": target["label"],
                    "benzina": None,
                    "diesel": None,
                }

    prezzi_txt = scarica_testo(url_prezzi).splitlines()[1:]
    reader_prz = csv.DictReader(prezzi_txt, delimiter=";")
    for row in reader_prz:
        id_imp = row.get("idImpianto")
        if id_imp not in impianti_trovati:
            continue
        if row.get("isSelf") != "1":
            continue
        carb = (row.get("descCarburante") or "").lower()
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
        p_diesel = prices.get("diesel")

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


def main():
    tutte = elabora_italia() + elabora_slovenia()

    lista_benzina = sorted(
        [s for s in tutte if s.get("benzina") is not None],
        key=lambda x: x["benzina"]
    )
    lista_diesel = sorted(
        [s for s in tutte if s.get("diesel") is not None],
        key=lambda x: x["diesel"]
    )

    output = {
        "aggiornato_il": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "sconto_fvg": {"benzina": SCONTO_BENZINA, "diesel": SCONTO_DIESEL},
        "benzina": [
            {
                "nome": s["nome"],
                "prezzo": f"{s['benzina']:.3f}",
                "colore": "#00E676" if i == 0 else ("#FF5252" if i == len(lista_benzina) - 1 else "#FFFFFF")
            }
            for i, s in enumerate(lista_benzina)
        ],
        "diesel": [
            {
                "nome": s["nome"],
                "prezzo": f"{s['diesel']:.3f}",
                "colore": "#00E676" if i == 0 else ("#FF5252" if i == len(lista_diesel) - 1 else "#FFFFFF")
            }
            for i, s in enumerate(lista_diesel)
        ]
    }

    with open("prezzi.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
