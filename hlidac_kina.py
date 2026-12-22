#!/usr/bin/env python3
"""Hlídač vstupenek: Cinema City Praha Flora -> zpráva na Telegram.

Použití:
  python hlidac_kina.py --filmy    vypíše filmy v programu
  python hlidac_kina.py --chatid   zjistí vaše chat ID
  python hlidac_kina.py --test     pošle zkušební zprávu na Telegram
  python hlidac_kina.py            hlídá (ukončení Ctrl+C)
"""
import json
import os
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

# ===== NASTAVENÍ =====
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
FILM = "dun"            # část názvu filmu (na velikosti a diakritice nezáleží)
SAL = "imax"                 # např. "imax"; prázdné = všechny sály
DATUMY = ["2027-01-02", "2027-01-03"]   # prázdné [] = všechny dny
INTERVAL_MINUT = 3
DNI_DOPREDU = 120
# =====================

KINO = "1052"
API = "https://www.cinemacity.cz/cz/data-api-service/v1/quickbook/10101"
WEB = "https://www.cinemacity.cz/cinemas/flora/1052"
STAV = Path(__file__).with_name("hlidac_stav.json")


def stahni(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def normalizuj(text):
    rozlozene = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in rozlozene if not unicodedata.combining(c))


def dny():
    if DATUMY and "--filmy" not in sys.argv:
        return DATUMY
    do = date.today() + timedelta(days=DNI_DOPREDU)
    return stahni(f"{API}/dates/in-cinema/{KINO}/until/{do}?attr=&lang=cs_CZ")["body"]["dates"]


def program(den):
    body = stahni(f"{API}/film-events/in-cinema/{KINO}/at-date/{den}?attr=&lang=cs_CZ")["body"]
    filmy = {f["id"]: f["name"] for f in body["films"]}
    return filmy, body["events"]


def posli(text):
    data = urllib.parse.urlencode({"chat_id": TELEGRAM_CHAT_ID, "text": text}).encode()
    stahni(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", data)


def volne_projekce():
    nalezene = {}
    for den in dny():
        filmy, projekce = program(den)
        for p in projekce:
            nazev = filmy.get(p["filmId"], "")
            sal = p.get("auditorium") or p.get("auditoriumTinyName") or ""
            if normalizuj(FILM) not in normalizuj(nazev):
                continue
            if normalizuj(SAL) not in normalizuj(sal) or p.get("soldOut"):
                continue
            kdy = p["eventDateTime"][:16].replace("T", " ")
            odkaz = p.get("bookingLink") or WEB
            nalezene[str(p["id"])] = f"{nazev}\n{kdy}, {sal}\n{odkaz}"
        time.sleep(0.5)
    return nalezene


def zkontroluj():
    hlasene = set(json.loads(STAV.read_text())) if STAV.exists() else set()
    volne = volne_projekce()
    nove = [text for id_, text in volne.items() if id_ not in hlasene]
    for i in range(0, len(nove), 10):
        posli("Volné vstupenky!\n\n" + "\n\n".join(nove[i:i + 10]))
    # Vyprodané projekce ze stavu vypadnou, takže po uvolnění přijde nová zpráva.
    STAV.write_text(json.dumps(sorted(volne)))
    print(time.strftime("%H:%M:%S"), f"volných: {len(volne)}, nových: {len(nove)}")


def main():
    if "--filmy" in sys.argv:
        nazvy = set()
        for den in dny():
            nazvy.update(program(den)[0].values())
            time.sleep(0.5)
        print("\n".join(sorted(nazvy)))
    elif "--chatid" in sys.argv:
        zpravy = stahni(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates")["result"]
        ids = {m["message"]["chat"]["id"] for m in zpravy if "message" in m}
        print(*ids if ids else ["Nic. Napište svému botovi zprávu a spusťte to znovu."])
    elif "--test" in sys.argv:
        posli("Test: hlídač vstupenek funguje.")
        print("Odesláno.")
    elif "--jednou" in sys.argv:
        zkontroluj()
    else:
        while True:
            try:
                zkontroluj()
            except Exception as e:  # výpadek sítě apod. nesmí hlídač ukončit
                print(time.strftime("%H:%M:%S"), "chyba:", e)
            time.sleep(INTERVAL_MINUT * 60)


if __name__ == "__main__":
    main()
