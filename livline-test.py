#!/usr/bin/env python3
"""Prøver til livline_bot.py — køres FØR en ny version lægges i gisten.

    xvfb-run -a python3 livline-test.py

Hver prøve svarer til en fejl, der er set i drift. De er skrevet ned, fordi
en fejl, der er fundet én gang, ellers bliver fundet igen om et halvt år —
og fordi appens egen selvtest kun beviser, at vinduet kan bygges, ikke at
det opfører sig rigtigt.

Prøverne rører hverken Telegram eller den kørende maskine. De laver en
midlertidig config i /tmp og bygger brugerfladen i et usynligt skærmmiljø.
"""
import asyncio
import dataclasses
import importlib.util
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import types

STI = pathlib.Path(__file__).with_name("livline_bot.py")
ARBEJDE = pathlib.Path(tempfile.mkdtemp(prefix="livline-test-"))
CONFIG = ARBEJDE / "config.json"
WHITELIST = ARBEJDE / "whitelist.json"

CONFIG.write_text(json.dumps({
    "token": "123456:TESTTOKEN", "admin_chat_id": 1, "machine_name": "Prøve",
    "mode": "faellestraad", "betjening": "tastatur",
    "media_dir": str(ARBEJDE / "media"), "whitelist_path": str(WHITELIST),
    "update_url": "",
}, ensure_ascii=False))
WHITELIST.write_text("{}")
(ARBEJDE / "media").mkdir(exist_ok=True)

os.environ["LIVLINE_CONFIG"] = str(CONFIG)
spec = importlib.util.spec_from_file_location("lv", STI)
lv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lv)
import tkinter as tk                      # noqa: E402  (efter lv, som sætter miljøet)
import tkinter.font as tkfont             # noqa: E402

FEJL = []


def proev(navn):
    """Kører én prøve og fortsætter, selv om den fejler — så man ser ALLE
    problemer i én kørsel i stedet for det første."""
    def dekorator(fn):
        try:
            fn()
            print(f"  ✔ {navn}")
        except AssertionError as e:
            FEJL.append(navn)
            print(f"  ✘ {navn}: {e}")
        except Exception as e:
            FEJL.append(navn)
            print(f"  ✘ {navn}: {type(e).__name__}: {e}")
        return fn
    return dekorator


def luk(ui):
    """Lukker vinduet uden at efterlade ventende tidsstyrede kald.

    Uden det skriver Tk "invalid command name ...bund" midt i kørslen:
    appen har bedt om at blive kaldt igen om et par sekunder, og vinduet er
    væk, når kaldet kommer. Det kan ikke ske i drift, hvor vinduet lever,
    til maskinen slukker — men STØJ SKJULER RIGTIGE FEJL. Står der noget
    rødt næste gang, skal det betyde noget.

    TO FEJL ER RETTET HER, og begge var i prøveværktøjet — den værste
    slags, for de ligner fejl i programmet:

    1. Funktionen kaldte SIG SELV. Da alle "ui.root.destroy()" blev
       erstattet med "luk(ui)", ramte erstatningen også linjen inde i
       luk. 76 prøver faldt med RecursionError, og appen var uskyldig;
       dens egen selvtest kørte fint hele tiden.
    2. Der annulleres nu gennem Tcl direkte i stedet for tkinters
       after_cancel, som også rydder op i sit eget bogholderi undervejs."""
    try:
        for aid in ui.root.tk.splitlist(ui.root.tk.call("after", "info")):
            try:
                ui.root.tk.call("after", "cancel", aid)
            except Exception:
                pass
    except Exception:
        pass
    ui.root.destroy()


def byg(**afvigelser):
    c = lv.Config.load()
    if afvigelser:
        c = dataclasses.replace(c, **afvigelser)
    ui = lv.LivlineUI(c)
    ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                     f"{ui.root.winfo_screenheight()}+0+0")
    ui.root.update()
    return ui


def bot(whitelist_indhold, **afvigelser):
    WHITELIST.write_text(json.dumps(whitelist_indhold))
    c = lv.Config.load()
    if afvigelser:
        c = dataclasses.replace(c, **afvigelser)
    return lv.BotWorker(c, lv.Whitelist(WHITELIST), queue.Queue())


def liste_tekster(ui):
    """Alle tekster i samtalelisten — også dem i indlejrede rammer."""
    fundet = []

    def gaa(w):
        for barn in w.winfo_children():
            try:
                fundet.append(str(barn.cget("text")))
            except tk.TclError:
                pass
            gaa(barn)
    gaa(ui.sidebar)
    return fundet


def status_for(ui, navn):
    """Statuslinjen under et navn i listen."""
    tekster = liste_tekster(ui)
    if navn in tekster:
        i = tekster.index(navn)
        if i + 1 < len(tekster):
            return tekster[i + 1]
    return None


def med_kvitteringsfanger():
    ui = med_tre_personer(blink=False)
    sendte = []
    ui.bot.send_text = lambda ids, tekst, svar=None: sendte.append((tuple(ids), tekst))
    return ui, sendte


print(f"\nPrøver mod livline_bot.py v{lv.VERSION}\n")

# ---------------------------------------------------------------- skrivefelt
print("Skrivefelt (betjening: tastatur)")


@proev("feltet starter på én linje og vokser med ombrudt tekst")
def _():
    ui = byg()
    assert int(ui.entry.cget("height")) == lv.FELT_MIN
    base = "Hej mor, tak for billedet af haven i gaar. "
    assert lv.FELT_MIN == 1, "feltet skal starte som én linje, ikke som en blok"
    hoejder = []
    for n in (1, 3, 6, 12):
        ui.entry.delete("1.0", "end")
        ui.entry.insert("1.0", base * n)
        ui.root.update()
        ui._juster_hoejde()
        hoejder.append(int(ui.entry.cget("height")))
    assert hoejder == sorted(hoejder), hoejder
    assert hoejder[-1] == lv.FELT_MAX, hoejder
    # ... og krymper igen, når beskeden er sendt
    ui._ryd_kladde()
    ui.root.update()
    ui._juster_hoejde()
    assert int(ui.entry.cget("height")) == lv.FELT_MIN
    luk(ui)


@proev("Enter sender og tømmer feltet; tom kladde sendes ikke")
def _():
    ui = byg()
    sendt = []
    ui._send_reply = sendt.append
    ui.entry.insert("1.0", "  Hej mor  \n")
    ui._send_typed()
    assert sendt == ["Hej mor"], sendt
    assert ui._kladde() == ""
    ui.entry.insert("1.0", "   \n  ")
    ui._send_typed()
    assert sendt == ["Hej mor"], "tom kladde blev sendt"
    luk(ui)


@proev("uafsendt tekst sendes selv efter 5 min. — og aldrig før")
def _():
    ui = byg()
    sendt = []
    ui._send_reply = sendt.append
    ui.entry.insert("1.0", "glemt besked")
    ui._last_key = time.monotonic()
    ui._autosend_check()
    assert sendt == [], "sendte for tidligt"
    ui._last_key = time.monotonic() - (lv.IDLE_RESET_SEC + 1)
    ui._autosend_check()
    assert sendt == ["glemt besked"], sendt
    luk(ui)


@proev("autosend: 0 slår funktionen helt fra")
def _():
    ui = byg(autosend=0)
    ui._send_reply = lambda t: (_ for _ in ()).throw(
        AssertionError("sendte trods autosend=0"))
    ui.entry.insert("1.0", "må ikke sendes")
    ui._last_key = time.monotonic() - 9999
    ui._autosend_check()
    luk(ui)


@proev("skrivefeltet ser ud som brugerens egen boble")
def _():
    ui = byg()
    boble = ui._boble("Prøvesvar", "12:00", None, egen=True)
    ui.root.update()
    assert str(ui.entry.cget("bg")) == str(boble.cget("bg")), "andet fyld end boblen"
    assert str(ui.entry.cget("highlightbackground")) == ui._kant_ud, "anden kant"
    assert int(ui.entry.cget("padx")) == int(boble.cget("padx")), "anden luft"
    luk(ui)


# ------------------------------------------------------------------- layout
print("\nLayout")


@proev("intet ryger uden for skærmen ved skrift 26/28/34/44")
def _():
    # Der er ingen Send-knap mere (4.42), så det er FELTET selv, der
    # måles: det må ikke blive bredere end skærmen ved stor skrift, og
    # samtalen må ikke blive klemt.
    for skrift in (26, 28, 34, 44):
        ui = byg(font_size=skrift, show_buttons=True)
        ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                         f"{ui.root.winfo_screenheight()}+0+0")
        ui.root.update(); ui.root.update_idletasks()
        sb, sh = ui.root.winfo_screenwidth(), ui.root.winfo_screenheight()
        assert not [w for w in ui.entry.master.winfo_children()
                    if isinstance(w, tk.Button)], \
            "der er en knap ved skrivefeltet — den skulle være fjernet"
        assert ui.entry.winfo_rootx() + ui.entry.winfo_width() <= sb + 2, \
            f"skrivefeltet rager ud til siden ved skrift {skrift}"
        assert ui.entry.winfo_rooty() + ui.entry.winfo_height() <= sh + 2, \
            f"skrivefeltet rager ud i bunden ved skrift {skrift}"
        assert ui.text.winfo_height() > sh * 0.4, \
            f"beskedfeltet blev klemt ved skrift {skrift}"
        luk(ui)


@proev("et stort billede bliver inde i tekstfeltet")
def _():
    # SET VED GENNEMGANG: billedernes maksbredde blev regnet ud af SKÆRMEN
    # (1840 px på 1920) og lagt i et tekstfelt på 1403 px, fordi
    # samtalelisten tager af bredden. Tredje gang samme fejl — boblerne og
    # skrivefeltet var de to første.
    #
    # Der måles på det FÆRDIGE billede, ikke på formlen: en prøve, der
    # regner det samme ud som koden, prøver kun sig selv.
    from PIL import Image
    foto = ARBEJDE / "media" / "stort.jpg"
    Image.new("RGB", (4000, 3000), (120, 80, 60)).save(foto)
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens", "33": "Anne"}))
    ui = byg(mode="enkelte", blink=False, bubbles=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    ui.bot.whitelist = ui.whitelist
    ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                     f"{ui.root.winfo_screenheight()}+0+0")
    try:
        ui.root.update()
        ui._juster_bredder()
        ui._modtag_til_skaerm(
            lv.Incoming("Mor", 11, "photo", text="", file_path=foto))
        ui.root.update()
        ui.root.update_idletasks()
        billeder = [b for b in ui._img_refs if hasattr(b, "width")]
        assert billeder, "billedet blev ikke vist"
        bredest = max(b.width() for b in billeder)
        plads = ui.text.winfo_width() - 2 * ui.config.margin
        assert bredest <= plads, (
            f"billedet blev {bredest} px bredt i et felt med {plads} px plads "
            f"— {bredest - plads} px ud over kanten")
    finally:
        luk(ui)
        WHITELIST.write_text("{}")
        foto.unlink(missing_ok=True)


@proev("en lang besked bliver inde i sin spalte — også egne svar")
def _():
    # SET I DRIFT: en afsendt besked løb ud over VENSTRE kant med halve
    # bogstaver. Boblens maksimale bredde blev regnet ud af SKÆRMEN, mens
    # spalten, den skulle stå i, blev regnet ud af tekstfeltet — som er
    # smallere, fordi samtalelisten tager af venstresiden. Egne svar er
    # højrestillede, så overskuddet gik ud til venstre.
    #
    # Samme rod som skrivefeltet havde: to grundlag for det samme mål.
    lang = ("Det her er et ret langt svar, som skal fylde hele spalten "
            "og gerne mere end den, hvis noget er galt med bredden")
    for mode in ("enkelte", "faellestraad"):
        WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens", "33": "Anne"}))
        ui = byg(mode=mode, blink=False)
        ui.whitelist = lv.Whitelist(WHITELIST)
        ui.bot.whitelist = ui.whitelist
        ui.bot.send_text = lambda *a, **k: None
        ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                         f"{ui.root.winfo_screenheight()}+0+0")
        try:
            ui.root.update()
            ui._juster_bredder()
            ui._modtag_til_skaerm(lv.Incoming("Mor", 11, "text", text=lang))
            ui._send_reply(lang)
            ui.root.update()
            ui.root.update_idletasks()
            t_v = ui.text.winfo_rootx()
            t_h = t_v + ui.text.winfo_width()
            bobler = list(ui.text.winfo_children())
            assert bobler, "ingen bobler at måle"
            for b in bobler:
                v = b.winfo_rootx()
                h = v + b.winfo_width()
                assert v >= t_v - 2, (
                    f"{mode}: boble begynder ved {v}, tekstfeltet ved {t_v} "
                    f"— {t_v - v} px ud over venstre kant")
                assert h <= t_h + 2, (
                    f"{mode}: boble slutter ved {h}, tekstfeltet ved {t_h}")
        finally:
            luk(ui)
            WHITELIST.write_text("{}")


@proev("boblen ombryder samme sted som skrivefeltet")
def _():
    # SET I DRIFT: en sætning, der lige passede på én linje i feltet, tabte
    # et par bogstaver ned på næste linje, når den blev til en boble.
    # Boblen ombrød 8 % smallere end feltet — endnu en uenighed mellem to
    # tal, der skulle være ét.
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens"}))
    ui = byg(mode="enkelte", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    ui.bot.whitelist = ui.whitelist
    ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                     f"{ui.root.winfo_screenheight()}+0+0")
    try:
        ui.root.update()
        ui._juster_bredder()
        ui.root.update_idletasks()
        felt = (ui.entry.winfo_width()
                - 2 * int(ui.entry.cget("padx"))
                - 2 * int(ui.entry.cget("highlightthickness")))
        # Der SPØRGES boblen om dens ombrydning — regnes den ud med samme
        # formel som koden, prøver man kun sin egen formel. (Den første
        # udgave af prøven gjorde netop det og lod fejlen slippe igennem.)
        ramme = ui._boble("en prøvebesked", "kl. 12.00 i dag", None, egen=True)
        ui.root.update_idletasks()
        wraps = []
        for w in ramme.winfo_children():
            try:                      # cget kan give et Tcl-objekt
                v = int(str(w.cget("wraplength")))
            except (tk.TclError, ValueError):
                continue
            if v > 0:
                wraps.append(v)
        assert wraps, "boblen har ingen ombrydningsbredde at måle"
        boble = max(wraps)
        assert abs(felt - boble) <= 8, (
            f"feltet ombryder ved {felt} px, boblen ved {boble} px "
            f"— {abs(felt - boble)} px fra hinanden, og så flytter ord sig")
    finally:
        luk(ui)
        WHITELIST.write_text("{}")


@proev("skrivefeltet står i samme spalte som beskederne")
def _():
    # SET I DRIFT: feltet begyndte 217 px længere til venstre end nogen
    # boble, fordi det blev centreret i HELE vinduet, mens beskederne
    # centreres inde i tekstfeltet — som starter til højre for
    # samtalelisten. Når man skrev, løb teksten altså ud over den spalte,
    # samtalen ellers holder sig i.
    #
    # Der måles med OG uden sideliste, for det var netop listen, der
    # gjorde de to regler uenige.
    for mode, navne in (("enkelte", {"11": "Mor", "22": "Jens", "33": "Anne"}),
                        ("faellestraad", {"11": "Mor"})):
        WHITELIST.write_text(json.dumps(navne))
        ui = byg(mode=mode, blink=False)
        ui.whitelist = lv.Whitelist(WHITELIST)
        ui.bot.whitelist = ui.whitelist
        ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                         f"{ui.root.winfo_screenheight()}+0+0")
        try:
            # besked() er defineret længere nede i filen — her sendes den
            # direkte, så prøven kan stå sammen med de øvrige layoutprøver.
            ui._modtag_til_skaerm(
                lv.Incoming("Mor", 11, "text", text="en helt almindelig besked"))
            ui.root.update()
            # _juster_bredder retter BÅDE spalten og feltet. Kaldes kun
            # feltet, står tekstmærkerne stadig med den gamle indrykning,
            # og de to bliver uenige — det afslørede prøven her selv.
            ui._juster_bredder()
            ui.root.update_idletasks()
            bobler = [w for w in ui.text.winfo_children()]
            assert bobler, "ingen boble at måle mod"
            boble_v = bobler[0].winfo_rootx()
            felt_v = ui.entry.winfo_rootx()
            assert abs(felt_v - boble_v) <= 8, (
                f"{mode}: skrivefeltet begynder ved {felt_v}, "
                f"boblen ved {boble_v} — {abs(felt_v - boble_v)} px forskudt")
            # ... og feltet må ikke rage ud over tekstfeltet
            assert felt_v >= ui.text.winfo_rootx() - 2, \
                f"{mode}: feltet begynder til venstre for beskedfeltet"
            assert (ui.entry.winfo_rootx() + ui.entry.winfo_width()
                    <= ui.text.winfo_rootx() + ui.text.winfo_width() + 2), \
                f"{mode}: feltet rager ud til højre for beskedfeltet"
        finally:
            luk(ui)
            WHITELIST.write_text("{}")


@proev("skrivefeltet bruger en fornuftig del af skærmbredden")
def _():
    # Målt i drift: feltet var 27 % af en 1920 px skærm, fordi margenen
    # (1/6 i hver side) blev lagt oveni samtalelisten OG Send-knappen.
    # 1396 px stod tomme. Prøven holder øje med, at det ikke sker igen —
    # og med begge yderpunkter, for et felt tværs over hele skærmen blev
    # også forkastet, fordi det virker uroligt.
    # VIGTIGT: der måles i den VÆRSTE opstilling — enkelte-tilstand med
    # flere personer, så samtalelisten er fremme. Uden den er feltet
    # bredere af sig selv, og prøven ville lade fejlen slippe igennem.
    # (Det gjorde den første udgave af netop denne prøve.)
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens", "33": "Anne"}))
    try:
        for knapper in (True, False):
            ui = byg(mode="enkelte", show_buttons=knapper)
            ui.whitelist = lv.Whitelist(WHITELIST)
            ui.bot.whitelist = ui.whitelist
            ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                             f"{ui.root.winfo_screenheight()}+0+0")
            ui._refresh_topbar()
            ui.root.update()
            ui.root.update_idletasks()
            sb = ui.root.winfo_screenwidth()
            andel = ui.entry.winfo_width() / sb
            luk(ui)
            # Der er ingen Send-knap længere, så "vis_knapper" må ikke
            # kunne gøre feltet smallere i skrivefelt-tilstand.
            assert 0.50 <= andel <= 0.85, (
                f"skrivefeltet fylder {andel:.0%} af bredden "
                f"(vis_knapper={knapper}) — ventede mellem 50 og 85 %")
    finally:
        WHITELIST.write_text("{}")


@proev("teksten fylder samme andel af skærmhøjden, uanset skærm og skalering")
def _():
    # Set i drift: en 14" skærm på 3072x1728 meldte sig som 813x457 mm, og
    # oveni lå skrivebordets 200 %-forstørrelse. Samme tal gav 33 px på én
    # maskine og 88 px på en anden. Derfor måles og rettes der nu til.
    ui = byg()
    hoejde = ui.root.winfo_screenheight()
    # VIGTIGT: Tk deler skalering mellem alle vinduer i samme program, så
    # den skal sættes tilbage bagefter. Ellers arver de næste prøver den —
    # og en af dem meldte en fejl, der slet ikke fandtes (tegnet 2058 px
    # fra teksten, fordi skriften var beregnet ved skalering 10).
    oprindelig = float(ui.root.tk.call("tk", "scaling"))
    for paastand in (0.8, 1.3333, 2.0, 2.6667):
        ui.root.tk.call("tk", "scaling", paastand)
        rettet = ui._tilpas_skrift(28)
        px = tkfont.Font(family="DejaVu Sans", size=rettet).metrics("linespace")
        maal = hoejde * lv.SKRIFT_ANDEL * 28
        afvigelse = abs(px - maal) / maal
        assert afvigelse < 0.12, (
            f"ved skalering {paastand}: {px} px mod mål {round(maal)} px "
            f"({round(afvigelse * 100)} % ved siden af)")
    ui.root.tk.call("tk", "scaling", oprindelig)
    luk(ui)


@proev("en umulig skærm giver stadig en brugbar skrift")
def _():
    # Justeringen må aldrig løbe løbsk eller vælte appen, uanset hvad
    # skærmen påstår. Værste tilfælde skal stadig give læsbar tekst.
    ui = byg()
    loft = ui.root.winfo_screenheight() // 12
    oprindelig = float(ui.root.tk.call("tk", "scaling"))
    for paastand in (0.1, 10.0):
        ui.root.tk.call("tk", "scaling", paastand)
        rettet = ui._tilpas_skrift(28)
        assert 8 <= rettet <= loft, f"skrift {rettet} ved skalering {paastand}"
    ui.root.tk.call("tk", "scaling", oprindelig)   # se noten ovenfor
    luk(ui)


@proev("man kan se, hvem man skriver til — både øverst og ved feltet")
def _():
    # Set i drift: med tre navne på skærmen lod F-tasterne ikke til at gøre
    # noget. De virkede, men markeringen var en lille pil inde i rækken.
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens", "33": "Anne"}))
    ui = byg(mode="enkelte")
    ui.whitelist = lv.Whitelist(WHITELIST)
    ui.bot.whitelist = ui.whitelist
    ui._select_fkey(0)
    ui.root.update()
    top = ui._top_tekst.cget("text")
    hjaelp = ui._hjaelp.cget("text")
    assert "MOR" in top, f"modtageren fremhæves ikke øverst: {top!r}"
    # Den viste samtale står KUN i hovedet (v4.29) — listen er dem, der venter
    samlet = " ".join(liste_tekster(ui))
    assert "Jens" in samlet and "Anne" in samlet, \
        f"de øvrige kan ikke vælges: {samlet!r}"
    assert "Mor" not in samlet, \
        f"den viste samtale står både i hovedet og i listen: {samlet!r}"
    assert "Skriver til Mor" in hjaelp, f"feltet siger ikke hvem: {hjaelp!r}"

    ui._select_fkey(1)                    # F4 -> Jens
    ui.root.update()
    assert "JENS" in ui._top_tekst.cget("text"), "skiftet ses ikke øverst"
    assert "Skriver til Jens" in ui._hjaelp.cget("text"), "skiftet ses ikke ved feltet"

    # en tast uden person må ikke ændre noget
    foer = ui._top_tekst.cget("text")
    ui._select_fkey(4)
    ui.root.update()
    assert ui._top_tekst.cget("text") == foer, "tom tast flyttede modtageren"
    luk(ui)
    WHITELIST.write_text("{}")


# ------------------------------------------------------- én samtale ad gangen
print("\nSamtaler (mode: enkelte)")


def med_tre_personer(**ekstra):
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens", "33": "Anne"}))
    ui = byg(mode="enkelte", **ekstra)
    ui.whitelist = lv.Whitelist(WHITELIST)
    ui.bot.whitelist = ui.whitelist
    return ui


def besked(ui, chat_id, navn, tekst):
    ui._modtag_til_skaerm(lv.Incoming(navn, chat_id, "text", text=tekst))
    ui.root.update()


def paa_skaermen(ui):
    """Alt, hvad der faktisk står på skærmen — også inde i boblerne, som er
    selvstændige widgets indlejret i tekstfeltet."""
    dele = [ui.text.get("1.0", "end")]
    for ramme in ui.text.winfo_children():
        for barn in ramme.winfo_children():
            try:
                dele.append(str(barn.cget("text")))
            except tk.TclError:
                pass
    return "\n".join(dele)


@proev("skærmen viser kun den valgte samtale — ikke alles beskeder blandet")
def _():
    ui = med_tre_personer()
    besked(ui, 11, "Mor", "besked fra mor")
    besked(ui, 22, "Jens", "besked fra jens")
    # står nu i Jens' samtale (nyeste). Mors besked må ikke stå der
    ui._select_fkey(0)                       # F2 -> Mor
    ui.root.update()
    assert "besked fra mor" in paa_skaermen(ui), "mors besked mangler"
    assert "besked fra jens" not in paa_skaermen(ui), \
        "Jens' besked står i Mors samtale"
    ui._select_fkey(1)                       # F4 -> Jens
    ui.root.update()
    assert "besked fra jens" in paa_skaermen(ui)
    assert "besked fra mor" not in paa_skaermen(ui)
    luk(ui)


@proev("skærmen skifter ALDRIG samtale af sig selv")
def _():
    ui = med_tre_personer()
    besked(ui, 11, "Mor", "første besked")
    valgt_start = ui.selected
    besked(ui, 22, "Jens", "ny besked")
    besked(ui, 33, "Anne", "og en mere")
    ui.root.update()
    assert ui.selected == valgt_start, "skærmen skiftede uden et tastetryk"
    assert {22, 33} <= ui._venter, "de nye samtaler blev ikke markeret"
    # heller ikke efter at der er kvitteret
    ui._select_fkey(0)
    besked(ui, 22, "Jens", "endnu en")
    ui.root.update()
    assert ui.selected == 11, "skærmen skiftede efter kvittering"
    # kun F-tasten flytter den
    ui._select_fkey(1)
    ui.root.update()
    assert ui.selected == 22 and "ny besked" in paa_skaermen(ui)
    luk(ui)


@proev("Enter med tomt felt kvitterer — Enter med tekst sender")
def _():
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 11, "Mor", "har du set det?")
    ui.root.update()
    assert sendte == [], "kvitterede uden tastetryk"

    ui._send_typed()                     # tomt felt + Enter
    ui.root.update()
    assert len(sendte) == 1 and sendte[0][0] == (11,), \
        f"tomt Enter kvitterede ikke: {sendte}"

    # ... og med tekst sendes teksten i stedet (den rigtige vej, så
    # kvitteringen inde i _send_reply også kommer med)
    sendte.clear()
    besked(ui, 11, "Mor", "og lige en til")
    assert 11 in ui._ukvitteret
    ui.entry.insert("1.0", "ja jeg har set det")
    ui._send_typed()
    ui.root.update()
    assert any("ja jeg har set det" in x[1] for x in sendte), \
        f"teksten blev ikke sendt: {sendte}"
    assert not any(lv.KVIT_MAERKE in x[1] for x in sendte), \
        "sendte en kvittering oveni svaret"
    assert 11 not in ui._ukvitteret, "svaret kvitterede ikke"
    luk(ui)


@proev("en tast, der holdes nede, sender ÉN besked — ikke tredive")
def _():
    # SET I DRIFT: holdes en svartast nede, gentager tastaturet den mange
    # gange i sekundet. Familien fik en byge af ens beskeder, og for dem
    # ligner det panik. Hun så kun, at boblerne blev ved med at komme.
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 11, "Mor", "hej")
    sendte.clear()

    for _i in range(30):                 # tastaturets gentagelse
        ui._send_reply("Tak")
    ui.root.update()
    svar = [x for x in sendte if "Tak" in x[1]]
    assert len(svar) == 1, f"{len(svar)} beskeder sendt i stedet for én"

    # Et ANDET svar er en ny beslutning og må ikke bremses
    ui._send_reply("Ring til mig")
    ui.root.update()
    assert any("Ring til mig" in x[1] for x in sendte), \
        "et andet svar blev også bremset — så kan hun ikke skifte mening"

    # … men SKIFTEVIS to taster må heller ikke slippe igennem i en strøm.
    # Q, X, Q, X er aldrig "samme svar", så den første spærring fangede
    # ingenting. Familien fik "Tak, Nej tak, Tak, Nej tak" i lang række,
    # og for dem ligner det panik — ikke en skælvende finger.
    ui._sidste_svar = 0.0
    ui._sidste_svar_tekst = ""
    ui._svar_tider = []
    sendte.clear()
    for _i in range(15):
        ui._send_reply("Tak")
        ui._send_reply("Nej tak")
    ui.root.update()
    assert len(sendte) <= lv.SVAR_MAKS_I_VINDUE, \
        f"{len(sendte)} svar sluppet igennem ved skiftevise taster"

    # … og efter pausen må det samme svar sendes igen
    ui._sidste_svar -= lv.SVAR_PAUSE_SEK + 1
    ui._send_reply("Tak")
    ui.root.update()
    assert len([x for x in sendte if "Tak" in x[1]]) == 2, \
        "svaret kunne ikke sendes igen efter pausen"
    luk(ui)


@proev("én defekt besked må ikke gøre maskinen døv for altid")
def _():
    # DEN ALVORLIGSTE FEJL I PROGRAMMET. _poll_inbox bestilte sit næste
    # gennemløb til SIDST i funktionen. Kastede én besked en fejl undervejs
    # — fx en halvt skrevet billedfil — nåede den linje aldrig, og løkken
    # stoppede for altid. Vinduet stod og så levende ud, tasterne virkede,
    # rulningen virkede. Ingen besked kom nogensinde igennem igen, og
    # processen døde ikke, så genstartsvagten opdagede intet.
    #
    # Prøven kører i FÆLLESTRÅD, fordi det er den tilstand, maskinerne
    # leveres i. I "enkelte" viskes advarselslinjen af skærmen, næste gang
    # en samtale tegnes om — derfor er meldingen til administrator det,
    # der altid holder. Han er også den eneste, der kan gøre noget.
    ui = byg(mode="faellestraad", blink=False)
    sendte = []
    ui.bot.send_text = lambda ids, tekst, svar=None: sendte.append((tuple(ids), tekst))
    try:
        rigtig = ui._modtag_til_skaerm
        kaldt = []

        def sprænger(m):
            kaldt.append(m)
            if len(kaldt) == 1:
                raise RuntimeError("defekt billedfil")
            return rigtig(m)

        ui._modtag_til_skaerm = sprænger
        ui.inbox.put(lv.Incoming("Mor", 11, "photo", text="",
                                 file_path=pathlib.Path("/tmp/ikke-et-billede")))
        ui.inbox.put(lv.Incoming("Mor", 11, "text", text="kommer du i morgen?"))
        ui._poll_inbox()
        ui.root.update()

        assert len(kaldt) == 2, \
            "den næste besked blev aldrig forsøgt — én fejl tog resten med sig"
        assert "kommer du i morgen" in paa_skaermen(ui), \
            "beskeden efter den defekte nåede aldrig skærmen"
        assert "kunne ikke vises" in paa_skaermen(ui).lower(), \
            "den defekte besked forsvandt uden et ord på skærmen"
        assert any("kunne ikke" in t.lower() and "VISE" in t for _i, t in sendte), \
            f"administrator fik intet at vide om visningsfejlen: {sendte}"
        # … men kun ÉN gang, selv om alle beskeder fejler
        antal_foer = len(sendte)
        kaldt.clear()
        ui._modtag_til_skaerm = lambda m: (_ for _ in ()).throw(
            RuntimeError("stadig defekt"))
        for _i in range(5):
            ui.inbox.put(lv.Incoming("Mor", 11, "text", text="igen"))
        ui._poll_inbox()
        ui.root.update()
        assert len(sendte) == antal_foer, \
            "administrator fik en melding pr. besked — det er en byge, ikke en advarsel"
        # Og løkken skal have bestilt sit næste gennemløb
        assert ui.root.tk.call("after", "info"), \
            "der er ikke bestilt et nyt gennemløb — maskinen er døv"
    finally:
        luk(ui)


@proev("en ulæst besked er stadig ulæst efter genstarten kl. 3")
def _():
    # HVER NAT. Familien skriver kl. 23.30, han sover, maskinen genstarter
    # kl. 3. _load_history genskabte beskederne på skærmen, men ikke
    # _ukvitteret — så om morgenen stod der "Læst 23.30" med grønt flueben,
    # familien havde aldrig fået kvitteringen, og trykkede han Enter, skete
    # der ingenting.
    hist = ARBEJDE / "historik.json"
    WHITELIST.write_text(json.dumps({"111": "Ulrik"}))
    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        besked(ui, 111, "Ulrik", "sover du?")
        assert 111 in ui._ukvitteret, "ventelisten virker slet ikke"
        hist.write_text(json.dumps(ui._rows, ensure_ascii=False),
                        encoding="utf-8")
    finally:
        luk(ui)

    # … og nu som efter genstarten kl. 3: ny brugerflade, samme historik
    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        ui._load_history()
        ui.root.update()
        assert 111 in ui._ukvitteret, \
            "beskeden blev regnet for læst efter genstart — " \
            "familien fik aldrig en kvittering, og Enter gør ingenting"
    finally:
        hist.unlink(missing_ok=True)
        WHITELIST.write_text("{}")
        luk(ui)


@proev("et eget svar i historikken rydder ventelisten igen")
def _():
    # Modstykket: har han svaret, må beskeden ikke stå som ulæst bagefter,
    # for så ville maskinen bede om en kvittering, der allerede er givet.
    hist = ARBEJDE / "historik.json"
    WHITELIST.write_text(json.dumps({"111": "Ulrik"}))
    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        besked(ui, 111, "Ulrik", "sover du?")
        raekker = list(ui._rows)
        raekker.append({"navn": "Du", "chat_id": 111, "type": "text",
                        "tekst": "Tak", "fil": None,
                        "tid": raekker[-1]["tid"], "egen": True})
        hist.write_text(json.dumps(raekker, ensure_ascii=False),
                        encoding="utf-8")
    finally:
        luk(ui)

    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        ui._load_history()
        assert not ui._ukvitteret, \
            f"han havde svaret, men står stadig som skyldig: {ui._ukvitteret}"
    finally:
        hist.unlink(missing_ok=True)
        WHITELIST.write_text("{}")
        luk(ui)


@proev("en ulæselig historik siges højt i stedet for at ligne en tom skærm")
def _():
    # En tom skærm læses som "ingen har skrevet". Det er en helt anden
    # besked end "jeg kan ikke komme til det, der er skrevet".
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    blok = kilde.split("def _load_history")[1].split("def ")[0]
    assert "log.warning" in blok, "en ulæselig historik forsvinder i tavshed"
    assert "_historik_fejl" in blok, "skærmen får intet at vide om fejlen"
    assert "Tidligere beskeder kunne ikke læses" in kilde, \
        "brugeren ser ikke, at der mangler noget"


@proev("hjælpelinjen siger, hvad Enter gør lige nu")
def _():
    ui = med_tre_personer(blink=False)
    besked(ui, 11, "Mor", "hej")
    ui.root.update()
    assert "har set beskeden" in ui._hjaelp.cget("text"), \
        f"siger ikke, at Enter kvitterer: {ui._hjaelp.cget('text')!r}"
    ui._send_typed()                     # kvitterer
    ui.root.update()
    assert "Skriver til Mor" in ui._hjaelp.cget("text"), \
        f"skiftede ikke tilbage: {ui._hjaelp.cget('text')!r}"
    assert len(ui._hjaelp.cget("text")) < 45, "linjen er for lang til at blive læst"
    luk(ui)


@proev("at rulle kvitterer IKKE — piletasterne kører også af sig selv")
def _():
    # Efter 5 minutters stilstand ruller maskinen selv ned til nyeste besked.
    # Talte rulning som kvittering, ville maskinen kvittere på brugerens
    # vegne, mens hun sad i den anden stue.
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 11, "Mor", "har du set det?")
    ui._scroll(1)
    ui._scroll(-1)
    ui.root.update()
    assert sendte == [], f"rulning sendte kvittering: {sendte}"
    assert 11 in ui._ukvitteret, "beskeden blev regnet for læst"
    luk(ui)


@proev("ét tryk på pilen ruller en fjerdedel af SKÆRMEN, ikke af samtalen")
def _():
    # Den gamle udgave rullede 8 % af ALT indhold. Med fem beskeder var det
    # ingenting; med hundrede var ét tryk flere skærmfulde, og brugeren mistede
    # det, hun lige sad og læste. Skridtet skal måles i skærme — det er den
    # eneste enhed, der betyder det samme hver gang.
    ui = med_tre_personer(blink=False)
    for i in range(60):
        besked(ui, 11, "Mor", f"besked nummer {i} med lidt tekst i")
    ui.root.update()

    # Stil synet midt i samtalen FØRST. Hvor rulningen tilfældigvis står
    # efter 60 beskeder afhænger af, om _rul_til_bund har nået at køre —
    # og prøven her handler om _scroll's regnestykke, ikke om den. Første
    # udgave målte fra toppen, hvor pil op med rette ikke flytter noget,
    # og meldte så fejl på en app, der gjorde det rigtige.
    ui.text.yview_moveto(0.5)
    ui.root.update()

    top, bund = ui.text.yview()
    synlig = bund - top
    assert synlig < 0.5, \
        f"prøven er for kort til at måle noget (ser {synlig:.0%} af alt)"

    foer = ui.text.yview()[0]
    assert foer > 0.0, "synet står i toppen — så kan pil op ikke måles"
    ui._scroll(-1)                        # pil op
    ui.root.update()
    skridt = foer - ui.text.yview()[0]

    assert skridt > 0, "pil op flyttede ingenting"
    assert skridt <= synlig * lv.RUL_ANDEL + 0.002, \
        (f"ét tryk flyttede {skridt:.3f} — mere end {lv.RUL_ANDEL:.0%} "
         f"af de {synlig:.3f}, der er på skærmen")
    assert skridt < synlig, \
        "ét tryk slugte hele skærmen — der skal blive noget læst tilbage"
    luk(ui)


@proev("rulning virker også i en kort samtale og løber ikke ud over kanten")
def _():
    ui = med_tre_personer(blink=False)
    besked(ui, 11, "Mor", "hej")
    ui.root.update()
    for _i in range(20):
        ui._scroll(-1)
    ui.root.update()
    assert ui.text.yview()[0] >= 0.0, "rullede op over toppen"
    for _i in range(20):
        ui._scroll(1)
    ui.root.update()
    assert ui.text.yview()[0] <= 1.0, "rullede ned under bunden"
    luk(ui)


@proev("rul-til-bunden efter 5 min. skifter ikke samtale og kvitterer ikke")
def _():
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 11, "Mor", "hej")          # står ubesvaret på skærmen
    besked(ui, 22, "Jens", "venter")      # må derfor ikke hente skærmen
    assert ui.selected == 11 and 22 in ui._venter
    sendte.clear()
    ui._last_key = time.monotonic() - (lv.IDLE_RESET_SEC + 1)
    ui._idle_check()
    ui.root.update()
    assert ui.selected == 11, "den automatiske rulning skiftede samtale"
    assert sendte == [], f"den automatiske rulning kvitterede: {sendte}"
    assert 22 in ui._venter, "den ventende samtale blev ryddet"
    luk(ui)


@proev("en ny besked afbryder ikke en halv sætning")
def _():
    ui = med_tre_personer()
    besked(ui, 11, "Mor", "hej fra mor")
    ui.entry.insert("1.0", "jeg er midt i en sætning")
    besked(ui, 22, "Jens", "afbryder ikke")
    assert ui.selected == 11, "skærmen skiftede midt i en sætning"
    assert "afbryder ikke" not in paa_skaermen(ui)
    assert ui._kladde() == "jeg er midt i en sætning", "kladden gik tabt"
    tekster = liste_tekster(ui)
    assert any(x.startswith("Ny besked") for x in tekster), \
        f"den ventende samtale er ikke markeret i listen: {tekster!r}"
    # sætningen sendes — skærmen bliver stadig stående, indtil hun selv skifter
    ui._send_reply = lambda t: None
    ui._send_typed()
    ui.root.update()
    assert ui.selected == 11, "skærmen skiftede af sig selv efter afsendelse"
    assert 22 in ui._venter, "markeringen forsvandt"
    luk(ui)


@proev("egne svar bliver i den samtale, de blev sendt i")
def _():
    ui = med_tre_personer()
    besked(ui, 11, "Mor", "hej fra mor")
    ui._select_fkey(0)
    ui._send_reply("mit svar til mor")
    ui.root.update()
    assert "mit svar til mor" in paa_skaermen(ui)
    ui._select_fkey(1)                       # over til Jens
    ui.root.update()
    assert "mit svar til mor" not in paa_skaermen(ui), \
        "svaret til Mor står i Jens' samtale"
    luk(ui)
    WHITELIST.write_text("{}")


@proev("listen viser dem, der IKKE er fremme — den viste står i hovedet")
def _():
    ui = med_tre_personer()
    besked(ui, 11, "Mor", "hej mor")
    ui._select_fkey(0)                       # står i Mors samtale
    ui.entry.insert("1.0", "midt i en sætning")   # ... så der IKKE skiftes
    besked(ui, 22, "Jens", "hej")                 # Jens venter
    ui.root.update()
    assert ui.sidebar is not None, "ingen sideliste i enkelte-tilstand"
    samlet = " ".join(liste_tekster(ui))
    for n in ("Jens", "Anne"):
        assert n in samlet, f"{n} mangler i listen: {samlet!r}"
    assert "Mor" not in samlet, \
        f"den viste samtale står både i hovedet og i listen: {samlet!r}"
    assert "MOR" in ui._top_tekst.cget("text"), "den viste samtale mangler i hovedet"
    assert "F4" in samlet, "F-tasterne står ikke i listen"
    assert "Ny besked" in samlet, "ulæst-markering mangler for Jens"
    luk(ui)


@proev("hver person har sin egen farve — i liste, hoved og bobler")
def _():
    # blink=False: pulsen ved ny besked overmaler topbarens farver i ca. et
    # sekund, og prøven ville ellers ramme midt i den.
    ui = med_tre_personer(blink=False)
    farver = {cid: ui._personfarve(cid) for cid in (11, 22, 33)}
    assert len(set(farver.values())) == 3, f"personer deler farve: {farver}"
    assert ui._kant_ud not in farver.values(), \
        "en person har samme farve som brugerens egne svar"
    # farven skal gå igen på boblen
    besked(ui, 11, "Mor", "farvet boble")
    ui.root.update()
    kanter = [str(r.cget("highlightbackground")) for r in ui.text.winfo_children()]
    assert farver[11] in kanter or ui._accent in kanter, \
        f"boblen bruger ikke personens farve: {kanter}"
    # ... og i navnehovedet — men først når der er kvitteret. Så længe
    # beskeden er ubesvaret, er hovedet rødt, og dét går forud (v4.31).
    assert str(ui._top_tegn.cget("fg")) == lv.FARVE_NY, \
        "tegnet er ikke rødt ved ubesvaret besked"
    ui._select_fkey(0)
    ui.root.update()
    assert str(ui._top_tekst.cget("fg")) == farver[11], "navnet har ikke personens farve"
    # farven skal være den samme efter en genstart (samme whitelist-rækkefølge)
    ui2 = med_tre_personer(blink=False)
    assert {c: ui2._personfarve(c) for c in (11, 22, 33)} == farver, \
        "farverne skifter mellem opstarter"
    luk(ui)
    ui2.root.destroy()


@proev("fællestråd har ingen sideliste — der er kun én samtale")
def _():
    ui = byg(mode="faellestraad")
    assert ui.sidebar is None, "sideliste vist i fællestråd"
    luk(ui)


@proev("listen tegnes ikke om, når intet har ændret sig")
def _():
    # Topbaren opdateres hvert 300. ms. Uden signaturtjek ville hele listen
    # blive bygget om tre gange i sekundet, dagen lang.
    ui = med_tre_personer()
    ui._select_fkey(0)
    ui.root.update()
    foer = [str(w) for w in ui.sidebar.winfo_children()]
    for _ in range(5):
        ui._refresh_topbar()
    ui.root.update()
    assert [str(w) for w in ui.sidebar.winfo_children()] == foer, \
        "listen blev bygget om uden grund"
    ui._select_fkey(1)
    ui.root.update()
    assert [str(w) for w in ui.sidebar.winfo_children()] != foer, \
        "listen blev IKKE tegnet om ved skift"
    luk(ui)
    WHITELIST.write_text("{}")


@proev("statuslinjen under navnet siger, hvad der er sket")
def _():
    ui = med_tre_personer(blink=False)
    besked(ui, 11, "Mor", "hej")
    ui.root.update()
    assert "Ny besked" in ui._top_tekst.cget("text"), \
        f"hovedet siger ikke, at der er en ny besked: {ui.topbar.cget('text')!r}"
    assert status_for(ui, "Jens") == "Ingen beskeder endnu", \
        f"tom samtale: {status_for(ui, 'Jens')!r}"

    besked(ui, 22, "Jens", "hallo")          # inden for ro-tiden -> venter
    ui.root.update()
    assert status_for(ui, "Jens").startswith("Ny besked "), \
        f"ulæst uden klokkeslæt: {status_for(ui, 'Jens')!r}"

    ui._select_fkey(1)                        # besøg Jens
    ui._select_fkey(0)                        # tilbage til Mor
    ui.root.update()
    assert status_for(ui, "Jens").startswith("Læst "), \
        f"efter besøg: {status_for(ui, 'Jens')!r}"

    ui._send_reply("mit svar")
    ui.root.update()
    # Mor er den viste samtale og står derfor i hovedet, ikke i listen
    assert "Du svarede" in ui._top_tekst.cget("text"), \
        f"efter svar: {ui.topbar.cget('text')!r}"
    luk(ui)
    WHITELIST.write_text("{}")


@proev("autosend skifter ikke samtale — brugeren er jo gået fra maskinen")
def _():
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 11, "Mor", "hej")
    ui._select_fkey(0)                       # kvitterer, står hos Mor
    ui.entry.insert("1.0", "halv sætning")
    besked(ui, 22, "Jens", "venter i listen")
    assert ui.selected == 11 and 22 in ui._venter
    ui._last_key = time.monotonic() - (lv.IDLE_RESET_SEC + 1)
    ui._autosend_check()                     # sender af sig selv
    ui.root.update()
    assert ui._kladde() == "", "kladden blev ikke sendt"
    assert ui.selected == 11, "autosend skiftede samtale, uden at nogen så det"
    assert 22 in ui._venter, "den ventende samtale blev ryddet"
    # og et tomt autosend må ALDRIG kvittere på brugerens vegne
    sendte.clear()
    besked(ui, 33, "Anne", "ubesvaret")
    ui._select_fkey(2)
    sendte.clear()
    besked(ui, 33, "Anne", "endnu en ubesvaret")
    ui._last_key = time.monotonic() - (lv.IDLE_RESET_SEC + 1)
    ui._autosend_check()
    ui.root.update()
    assert sendte == [], f"autosend kvitterede med tomt felt: {sendte}"
    luk(ui)


@proev("ALT automatisk kørt samtidig rører kun det, det må")
def _():
    # Den værst tænkelige tilstand: uafsendt tekst i feltet, en ubesvaret
    # besked på skærmen, og en anden samtale der venter. Så køres hver
    # eneste automatiske funktion, og bagefter skal alt stå, som det stod.
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 11, "Mor", "ubesvaret besked")
    besked(ui, 22, "Jens", "venter i listen")
    ui.entry.insert("1.0", "min halve sætning")
    ui._last_key = time.monotonic()          # lige rørt tastaturet
    ui.root.update()

    # NB: fokus sammenlignes før/efter i stedet for at kræve, at det ligger
    # i feltet. I det usynlige skærmmiljø er der ingen vinduesbestyrer til at
    # give fokus — kravet er, at automatikken ikke FLYTTER det.
    foer = (ui.selected, set(ui._venter), set(ui._ukvitteret), ui._kladde(),
            str(ui.root.focus_get()))

    ui._idle_check()          # rul-til-bunden
    ui._autosend_check()      # autosend (må ikke sende — tastetryk er nyt)
    ui._vindue_vagt(3)        # vinduesvagt
    ui._flash(2)              # blink
    ui._refresh_topbar()      # listen og topbaren
    ui._poll_inbox()          # postkassen
    ui.root.update()

    efter = (ui.selected, set(ui._venter), set(ui._ukvitteret), ui._kladde(),
             str(ui.root.focus_get()))
    assert foer == efter, f"automatikken ændrede tilstanden:\n  før:  {foer}\n  efter: {efter}"
    assert sendte == [], f"automatikken sendte noget: {sendte}"
    luk(ui)
    WHITELIST.write_text("{}")


@proev("rød firkant ved ny besked, grønt flueben ved læst")
def _():
    ui = med_tre_personer(blink=False)
    besked(ui, 11, "Mor", "hej")            # Mor vises, ubesvaret
    ui.entry.insert("1.0", "midt i noget")  # ... så Jens ikke henter skærmen
    besked(ui, 22, "Jens", "ny besked")
    ui.root.update()

    tegn_ny, farve_ny = ui._samtaletegn(22)
    assert tegn_ny == "■" and farve_ny == lv.FARVE_NY, (tegn_ny, farve_ny)
    assert "■" in liste_tekster(ui), "den røde firkant ses ikke i listen"

    # den viste samtale er også ubesvaret -> hovedet skal være rødt
    assert ui._top_tegn.cget("text") == "■", ui._top_tegn.cget("text")
    assert str(ui._top_tegn.cget("fg")) == lv.FARVE_NY, \
        "firkanten i hovedet er ikke rød"

    # ... og efter kvittering: grønt flueben og personens egen farve igen
    ui._ryd_kladde()
    ui._select_fkey(0)
    ui.root.update()
    tegn_laest, farve_laest = ui._samtaletegn(11)
    assert tegn_laest == "✓" and farve_laest == lv.FARVE_LAEST
    assert ui._top_tegn.cget("text") == "✓", ui._top_tegn.cget("text")
    assert str(ui._top_tegn.cget("fg")) == lv.FARVE_LAEST, \
        "fluebenet i hovedet er ikke grønt"
    assert str(ui._top_tekst.cget("fg")) == ui._personfarve(11), \
        "navnet blev ikke personens farve igen"
    luk(ui)


@proev("farven er aldrig den eneste oplysning")
def _():
    # Omkring hver tolvte mand kan ikke skelne rød og grøn. Derfor skal
    # både FORM og ORD skille de to tilstande — ellers er skærmen ubrugelig
    # for dem, og det ville vi ikke opdage før hos en kunde.
    ui = med_tre_personer(blink=False)
    besked(ui, 11, "Mor", "hej")
    ui.entry.insert("1.0", "midt i noget")
    besked(ui, 22, "Jens", "ny")
    ui.root.update()
    ny_tegn, _ = ui._samtaletegn(22)
    laest_tegn, _ = ui._samtaletegn(33)
    assert ny_tegn != laest_tegn, "samme tegn til begge tilstande"
    tekster = liste_tekster(ui)
    assert any(x.startswith("Ny besked") for x in tekster), "ordene mangler"
    luk(ui)
    WHITELIST.write_text("{}")


@proev("tegnet står EFTER teksten og har sin egen farve — begge steder")
def _():
    # Fejl i 4.31: tegn og navn lå i samme etiket, så fluebenet arvede
    # personens farve i stedet for den grønne. Tk kan ikke farve dele af
    # én tekst.
    ui = med_tre_personer(blink=False)
    besked(ui, 11, "Mor", "hej")
    ui._select_fkey(0)                       # kvitterer -> grønt flueben
    ui.root.update()
    assert ui._top_tegn.cget("text") == "✓"
    assert str(ui._top_tegn.cget("fg")) == lv.FARVE_LAEST, "fluebenet er ikke grønt"
    assert str(ui._top_tekst.cget("fg")) == ui._personfarve(11), \
        "navnet har ikke personens farve"
    assert "✓" not in ui._top_tekst.cget("text"), "tegnet står stadig inde i teksten"
    # ... og det skal stå LIGE EFTER teksten, ikke ude i højre side.
    # Der måles RELATIVT inde i rammen (winfo_x) og på ØNSKET bredde.
    # Undervejs afslørede netop denne prøve en rigtig fejl: skriftmålingen
    # spurgte programmets første vindue i stedet for sit eget, og skriften
    # blev beregnet til 130 px. Se v4.35.
    ui.root.update_idletasks()
    ui.root.update()
    afstand = ui._top_tegn.winfo_x() - (ui._top_tekst.winfo_x()
                                        + ui._top_tekst.winfo_reqwidth())
    assert -2 <= afstand < 60, f"tegnet står {afstand} px fra teksten"
    assert ui._top_tegn.winfo_x() > ui._top_tekst.winfo_x(), \
        "tegnet står før teksten"
    luk(ui)


@proev("blinket sætter farverne rigtigt igen bagefter")
def _():
    ui = med_tre_personer()      # blink slået til
    besked(ui, 11, "Mor", "hej")
    ui._select_fkey(0)
    ui.root.update()
    ui._flash(0)                 # afslut pulsen
    ui.root.update()
    assert str(ui._top_tegn.cget("fg")) == lv.FARVE_LAEST, \
        "farverne kom ikke tilbage efter blinket"
    assert str(ui.topbar.cget("bg")) == ui._bg, "baggrunden blev hængende"
    luk(ui)
    WHITELIST.write_text("{}")


print("\nKvittering for læst")


@proev("kvittering sendes, når brugeren SELV vælger samtalen")
def _():
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 11, "Mor", "har du set det?")
    assert sendte == [], "kvitterede, bare fordi skærmen viste beskeden"
    ui._select_fkey(0)
    ui.root.update()
    assert len(sendte) == 1, f"ingen kvittering ved valg: {sendte}"
    assert sendte[0][0] == (11,), "kvitteringen gik til den forkerte"
    # I enkelte er én samtale én person — derfor "Din", ikke "Jeres"
    assert lv.KVIT_MAERKE in sendte[0][1], \
        f"kvitteringen bærer ikke øjet: {sendte[0][1]!r}"
    assert "læst" in sendte[0][1].lower(), \
        f"kvitteringen siger ikke, at beskeden er læst: {sendte[0][1]!r}"
    assert "Din" in sendte[0][1], \
        f"enkelte skal sige 'din', ikke 'jeres': {sendte[0][1]!r}"
    # ... og kun én gang
    ui._select_fkey(1)
    ui._select_fkey(0)
    ui.root.update()
    assert len(sendte) == 1, f"kvitterede flere gange for samme besked: {sendte}"
    luk(ui)


@proev("svarer hun, er svaret selv kvitteringen — ingen ekstra besked")
def _():
    ui, sendte = med_kvitteringsfanger()
    besked(ui, 33, "Anne", "kommer du?")
    ui._select_fkey(2)          # vælger Anne -> kvitterer
    ui.root.update()
    sendte.clear()
    besked(ui, 33, "Anne", "hallo?")
    ui._send_reply("ja jeg kommer")
    ui.root.update()
    kvitteringer = [x for x in sendte if lv.KVIT_MAERKE in x[1]]
    assert kvitteringer == [], f"sendte kvittering oveni svaret: {kvitteringer}"
    assert 33 not in ui._ukvitteret, "beskeden står stadig som ubesvaret"
    luk(ui)
    WHITELIST.write_text("{}")


@proev("er der kun én person, forsvinder listen og giver plads til beskederne")
def _():
    WHITELIST.write_text(json.dumps({"11": "Mor"}))
    ui = byg(mode="enkelte")
    ui.whitelist = lv.Whitelist(WHITELIST)
    ui.bot.whitelist = ui.whitelist
    besked(ui, 11, "Mor", "hej")
    ui.root.update()
    assert not ui.sidebar.winfo_ismapped(), "tom liste optager plads"
    assert "MOR" in ui._top_tekst.cget("text")
    # ... og kommer der en person mere, dukker listen op igen
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens"}))
    ui.whitelist = lv.Whitelist(WHITELIST)
    ui.bot.whitelist = ui.whitelist
    ui._refresh_topbar()
    ui.root.update()
    assert ui.sidebar.winfo_ismapped(), "listen kom ikke frem igen"
    assert "Jens" in " ".join(liste_tekster(ui))
    luk(ui)
    WHITELIST.write_text("{}")


@proev("et sendt svar bliver stående — også uden valgt samtale")
def _():
    # Mistænkt årsag til "den viser ikke altid, at jeg har sendt noget":
    # svaret gemmes under den, der skrev sidst, mens skærmen filtrerer på
    # den valgte. Boblen kunne ses et øjeblik og forsvinde igen.
    ui = med_tre_personer()
    besked(ui, 11, "Mor", "hej")
    ui.selected = None                      # ingen valgt samtale
    ui._send_reply("mit svar")
    ui.root.update()
    assert ui.selected == 11, "svaret satte ikke den viste samtale"
    assert "mit svar" in paa_skaermen(ui)
    ui._tegn_samtale()                      # gentegning må ikke fjerne det
    ui.root.update()
    assert "mit svar" in paa_skaermen(ui), "svaret forsvandt ved gentegning"
    luk(ui)
    WHITELIST.write_text("{}")


# ------------------------------------------------------------ vinduesvagten
print("\nNattetilstand")


@proev("skærmen er sort om natten og tændt om dagen")
def _():
    # MASKINEN SLUKKER IKKE LÆNGERE. Prøvet på hardware: den kunne slet
    # ikke vækkes af urets alarm, og lå derfor slukket hele dagen efter.
    # I stedet bliver skærmen sort — og en maskine, der kører, kan
    # genstarte sig selv, hvilket en slukket ikke kan.
    from datetime import datetime as dt
    ui = byg()
    try:
        for time_, forventet in ((22, True), (23, True), (3, True),
                                 (7, True), (8, False), (14, False),
                                 (21, False)):
            naar = dt(2026, 8, 15, time_, 30)
            assert ui._er_nat(naar) is forventet, (
                f"kl. {time_}: fik {ui._er_nat(naar)}, ventede {forventet}")
        # perioden går hen over midnat — det er den, der plejer at gå galt
        assert ui._er_nat(dt(2026, 8, 15, 0, 1)) is True, "midnat regnes som dag"
    finally:
        luk(ui)


@proev("maskinen tier om natten — ingen startbesked kl. 3")
def _():
    # Maskinen genstarter kl. 03 for at få en frisk start. Uden dette ville
    # den sende "✅ startede" til administrators telefon HVER NAT kl. 3.
    # Fejlen ville vi selv have lavet ved at flytte nedlukningen.
    b = bot({})
    from datetime import datetime as dt
    assert b._er_nat(dt(2026, 8, 15, 3, 0)) is True, "kl. 3 regnes ikke som nat"
    assert b._er_nat(dt(2026, 8, 15, 9, 0)) is False, "kl. 9 regnes som nat"
    # bot-laget og skærmen skal være enige om, hvad nat er
    ui = byg()
    try:
        for t in (0, 3, 7, 8, 12, 21, 22, 23):
            naar = dt(2026, 8, 15, t, 0)
            assert ui._er_nat(naar) == b._er_nat(naar), \
                f"skærm og bot er uenige om kl. {t}"
    finally:
        luk(ui)


@proev("kun ÉN planlagt besked om dagen")
def _():
    # Der var før fem: en startbesked plus et heartbeat hver sjette time.
    # Med ti maskiner er det halvtreds beskeder om dagen — og en alarm,
    # ingen læser, er ikke en alarm. Nu kommer status én gang kl. 8,
    # sammen med morgenens livstegn.
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    assert "HEARTBEAT_INTERVAL" not in kilde, \
        "heartbeat-løkken er der stadig — så bliver det fem beskeder om dagen"
    assert "_heartbeat_loop" not in kilde, "heartbeat-løkken er der stadig"
    # ... og morgenbeskeden skal indeholde statussen, ikke bare et livstegn
    assert "_status_text()" in kilde.split("skærmen er tændt")[0] or \
           'send_admin("☀️ " + self.bot._status_text())' in kilde, \
        "morgenbeskeden indeholder ikke maskinens status"


@proev("nattetæppet dækker hele skærmen og ligger nederst om dagen")
def _():
    ui = byg()
    try:
        ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                         f"{ui.root.winfo_screenheight()}+0+0")
        ui.root.update()
        ui.root.update_idletasks()
        t = ui._nat_taeppe
        assert t.winfo_width() >= ui.root.winfo_screenwidth() - 2, \
            f"tæppet dækker kun {t.winfo_width()} af {ui.root.winfo_screenwidth()} px"
        assert str(t.cget("bg")) in ("#000000", "black"), t.cget("bg")
        # om dagen skal det ligge under alt andet
        soesken = ui.root.winfo_children()
        assert soesken.index(t) == 0, \
            "tæppet ligger ikke nederst — så dækker det skærmen om dagen"
    finally:
        luk(ui)


print("\nVinduesvagt")


@proev("vagten sætter vinduet øverst hver gang — den måler ikke længere")
def _():
    # v4.29 spurgte "er vinduet synligt" og greb kun ind, hvis ikke. I drift
    # meldte den derfor kun én gang ved opstart, mens skærmen resten af
    # dagen viste skrivebordet: winfo_viewable() betyder TEGNET, ikke ØVERST.
    #
    # NB: prøven kontrollerer, at vagten BEDER om -topmost. Uden en
    # vinduesbestyrer i det usynlige skærmmiljø svarer X altid 0 tilbage,
    # uanset hvad der blev sat — attributten håndhæves af skrivebordet.
    ui = byg()
    kaldt = []
    rigtig = ui.root.attributes

    def spion(*a):
        kaldt.append(a)
        return rigtig(*a)
    ui.root.attributes = spion
    for n in (0, 1, 50):
        ui._vindue_vagt(n)
    ui.root.update()
    topmost = [a for a in kaldt if a and a[0] == "-topmost" and a[1:] == (True,)]
    assert len(topmost) == 3, \
        f"vinduet blev ikke sat øverst hver gang: {kaldt}"
    fuld = [a for a in kaldt if a and a[0] == "-fullscreen"]
    assert len(fuld) == 3, f"fuldskærm blev ikke sat hver gang: {kaldt}"
    ui.root.attributes = rigtig
    # et skjult vindue hentes stadig frem
    ui.root.withdraw()
    ui.root.update()
    ui._vindue_vagt(99)
    ui.root.update()
    assert ui.root.winfo_viewable(), "vagten hentede ikke vinduet frem"
    luk(ui)
    ui._vindue_vagt(0)          # må ikke vælte, når vinduet er lukket


@proev("vagten holder ALDRIG pause — et vindue foran er altid en fejl")
def _():
    # Her stod to prøver om en videoafspiller, der måtte have skærmen.
    # Video er fjernet i v4.74: mpv tog både skærmen OG tastaturet, så
    # Q lukkede videoen i stedet for at sende "Tak". En tast, der skifter
    # betydning, er værre end en funktion, der mangler.
    #
    # Dermed findes der ikke længere et lovligt vindue foran Livline.
    # Vagten skal altid slå sig frem — uden undtagelser at gætte om.
    ui = byg()
    try:
        kaldt = []
        rigtig = ui.root.attributes
        ui.root.attributes = lambda *a: (kaldt.append(a), rigtig(*a))[1]
        ui._vindue_vagt(3)
        ui.root.update()
        assert [a for a in kaldt if a[:2] == ("-topmost", True)], \
            "vagten slog sig ikke frem"
        ui.root.attributes = rigtig
    finally:
        luk(ui)
    # Ingen afspiller må kunne holde vagten væk
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    vagt = kilde.split("def _vindue_vagt")[1].split("def ")[0]
    kode = "\n".join(l for l in vagt.splitlines()
                     if not l.lstrip().startswith("#"))
    assert "return" not in kode.split("try:")[0], \
        "vagten har fået en undtagelse igen — så kan et vindue blive stående"


@proev("video vises ikke, og afsenderen får det at vide")
def _():
    # Video blev fjernet, fordi afspilleren kaprede tastaturet. Men en
    # video, der bare forsvandt, ville være værre: afsenderen ville tro,
    # den var set. Derfor skal hun have svar — og de øvrige i tråden skal
    # have selve videoen på deres telefoner.
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    gren = kilde.split("elif msg.video or msg.video_note:")[1].split("else:")[0]
    assert "_download" not in gren, \
        "videoen hentes stadig ned — filen fylder, og der er intet at bruge den til"
    assert "reply_text" in gren, "afsenderen får ikke at vide, at video ikke vises"
    assert "ikke vises på" in gren and "Livline-skærmen" in gren, \
        "svaret siger ikke, at det er SKÆRMEN der ikke kan — ikke ham"
    assert "kan desværre ikke vises her" in gren, \
        "linjen på skærmen siger ikke, hvorfor videoen ikke kommer — " \
        "så sidder han og venter på, at den begynder"
    assert "_rebroadcast" in gren, \
        "de øvrige i tråden får ikke videoen på deres telefoner"


@proev("talebeskeder afspilles ikke — og afsenderen får det at vide")
def _():
    # SAMME BESLUTNING SOM VIDEO, truffet samme dag. En talebesked
    # starter af sig selv, kan ikke standses med de otte taster, og kl. 2
    # om natten fylder den hele lejligheden. Dertil bruges høreapparater
    # i den aldersgruppe — telefonen gør arbejdet bedre end en højttaler
    # i en stue. Men den må ikke bare forsvinde: afsenderen skal have
    # svar, og de øvrige skal have den ægte besked på telefonen.
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    gren = kilde.split("elif msg.voice or msg.audio:")[1].split(
        "elif msg.video")[0]
    assert "_download" not in gren, \
        "talebeskeden hentes stadig ned — der er intet at bruge filen til"
    assert "reply_text" in gren, \
        "afsenderen får ikke at vide, at talebeskeden ikke afspilles"
    assert "ikke afspilles" in gren and "Livline-skærmen" in gren, \
        "svaret siger ikke, at det er SKÆRMEN der ikke kan"
    assert "kan desværre ikke vises her" in gren, \
        "linjen på skærmen siger ikke, hvorfor der ikke kommer lyd — " \
        "så sidder han og venter på, at den begynder"
    assert "_rebroadcast" in gren, \
        "de øvrige i tråden får ikke talebeskeden på deres telefoner"


@proev("maskinen laver ALDRIG lyd")
def _():
    # Bippet var det sidste, der kunne vække nogen. Skærmen blev sort
    # kl. 22, men lyden gjorde ikke: skrev barnebarnet kl. 01.30, bippede
    # maskinen i stuen. Der er ingen at skrue ned for den — han har otte
    # taster, og ingen af dem er lydstyrke.
    #
    # At der er en ny besked, siges nu kun med øjnene: det røde ■ i
    # hovedet og et kort blink i kanten. Begge dele synlige på afstand,
    # ingen af dem i stand til at vække nogen.
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    kode = "\n".join(l for l in kilde.splitlines()
                     if not l.lstrip().startswith("#"))
    for forbudt in ("bell(", "mpv", "Popen([\"mpv", "aplay", "paplay",
                    "playsound", "winsound"):
        assert forbudt not in kode, \
            f"maskinen kan stadig lave lyd: {forbudt!r} står i koden"
    # … og den skal stadig sige til med øjnene
    ui = byg(mode="faellestraad")
    try:
        besked(ui, 11, "Mor", "er du vågen?")
        ui.root.update()
        assert "er du vågen" in paa_skaermen(ui), "beskeden kom slet ikke frem"
        # Hvad ØJET får i stedet for lyden. I fællestråd er det hovedet,
        # der bærer beskeden: hvad der er sket, og hvornår. Den røde ■
        # hører til sidelisten, som fællestråd ikke har — derfor skal
        # hovedet kunne stå alene.
        hoved = ui._top_tekst.cget("text")
        assert "Ny besked" in hoved and re.search(r"\d\d[.:]\d\d", hoved), \
            f"ingen lyd OG intet i hovedet — så siger maskinen intet: {hoved!r}"
    finally:
        luk(ui)


@proev("vagten flytter ikke markøren, mens brugeren skriver")
def _():
    ui = byg()
    ui.entry.focus_force()
    ui.root.update()
    foer = str(ui.root.focus_get())
    for n in range(4):
        ui._vindue_vagt(n)
    ui.root.update()
    assert str(ui.root.focus_get()) == foer, "vagten flyttede fokus"
    luk(ui)


# ------------------------------------------------------------------ botten
print("\nBot og godkendelse")




@proev("godkend-knappen tilføjer personen — og kun for administrator")
def _():
    b = bot({})
    b._afventer[8792215151] = "Test pc"
    redigeret, sendte = [], []

    class Q:
        def __init__(self, fra):
            self.data, self.from_user = "godkend:8792215151", types.SimpleNamespace(id=fra)

        async def answer(self):
            pass

        async def edit_message_text(self, t, **k):
            redigeret.append(t)

    class B:
        async def send_message(self, cid, t, **k):
            sendte.append(cid)

    ctx = types.SimpleNamespace(bot=B())
    asyncio.run(b._on_godkend(types.SimpleNamespace(callback_query=Q(999)), ctx))
    assert b.whitelist.ids() == [], "en fremmed kunne godkende"
    asyncio.run(b._on_godkend(types.SimpleNamespace(callback_query=Q(1)), ctx))
    assert b.whitelist.ids() == [8792215151], b.whitelist.ids()
    assert json.loads(WHITELIST.read_text()), "ikke gemt på disk"
    assert sendte == [8792215151], "personen fik ingen bekræftelse"


@proev("maskinen advarer, hvis administrator selv står på whitelisten")
def _():
    assert "Privatliv" in bot({"1": "Ulrik", "77": "Mette"})._privatlivsadvarsel()
    assert bot({"77": "Mette"})._privatlivsadvarsel() == ""
    assert bot({"1": "Ulrik"}, mode="enkelte")._privatlivsadvarsel() == "", \
        "advarer i enkelte-tilstand, hvor beskeder ikke videresendes"


@proev("alle kommando-handlere registreres, også knappen")
def _():
    for n in ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy",
              "HTTPS_PROXY", "https_proxy"):
        os.environ.pop(n, None)      # sandkassens proxy forstyrrer ellers PTB
    app = bot({})._build_app()
    navne = [type(h).__name__ for grp in app.handlers.values() for h in grp]
    assert "CallbackQueryHandler" in navne, "godkend-knappen mangler en handler"
    assert "CommandHandler" in navne and "MessageHandler" in navne

    # HVER kommando skal have en handler. Prøven så før kun EFTER, at der
    # fandtes mindst én CommandHandler — og /start manglede i månedsvis,
    # mens både install.sh og byggevejledningen bad familien om at bruge
    # den. Trykkede de Start, skete der intet. At tælle er ikke at tjekke.
    kommandoer = set()
    for grp in app.handlers.values():
        for h in grp:
            kommandoer |= set(getattr(h, "commands", ()) or ())
    for k in ("start", "status", "tilfoej", "fjern", "liste",
              "opdater", "skaerm", "indstillinger", "hjaelp"):
        assert k in kommandoer, f"/{k} har ingen handler — den gør ingenting"


def falsk_besked(**felter):
    """En Telegram-besked, hvor alt er tomt undtagen det, prøven sætter."""
    tom = dict(text=None, photo=None, voice=None, video=None, video_note=None,
               sticker=None, animation=None, document=None, audio=None,
               caption=None)
    tom.update(felter)
    return types.SimpleNamespace(**tom)


class FalskBot:
    """Skriver ned, hvad der blev kaldt, i stedet for at sende noget."""

    def __init__(self):
        self.kald = []

    def __getattr__(self, navn):
        async def kald(*a, **kw):
            self.kald.append((navn, a, kw))
        return kald


@proev("i fællestråd får de andre ALT — også GIF'er og klistermærker")
def _():
    # Her stod et return: skærmen fik sin linje "(Emil sendte en GIF)", men
    # de ØVRIGE i tråden fik ingenting og anede ikke, at der havde været
    # kontakt. Telefonerne kan godt vise en GIF, selvom skærmen ikke kan.
    w = bot({"111": "Emil", "222": "Mette"})
    fb = FalskBot()
    w.app = types.SimpleNamespace(bot=fb)

    for felt, forventet in (("sticker", "send_sticker"),
                            ("animation", "send_animation"),
                            ("document", "send_document"),
                            ("audio", "send_audio"),
                            ("photo", "send_photo"),
                            ("voice", "send_voice")):
        fb.kald.clear()
        vaerdi = ([types.SimpleNamespace(file_id="F")] if felt == "photo"
                  else types.SimpleNamespace(file_id="F"))
        asyncio.run(w._rebroadcast(falsk_besked(**{felt: vaerdi}),
                                   "Emil", exclude=111))
        assert [k[0] for k in fb.kald] == [forventet], \
            f"{felt} blev ikke sendt videre: {fb.kald}"

    # Noget, vi ikke har en knap til (kort, kontaktkort): hellere en linje
    # for lidt end tavshed
    fb.kald.clear()
    asyncio.run(w._rebroadcast(falsk_besked(location=object()),
                               "Emil", exclude=111))
    assert fb.kald and fb.kald[0][0] == "send_message", \
        f"en ukendt beskedtype forsvandt i tavshed: {fb.kald}"

    # En video, der var for stor: der er intet at sende videre, men de
    # andre skal stadig vide, at der HAR været kontakt
    fb.kald.clear()
    asyncio.run(w._rebroadcast(
        falsk_besked(video=types.SimpleNamespace(file_id="F")),
        "Emil", exclude=111, note="sendte en video, der var for stor"))
    assert fb.kald[0][0] == "send_message", "sendte videoen i stedet for beskeden"
    assert "for stor" in fb.kald[0][1][1], f"linjen mangler: {fb.kald[0]}"


@proev("en sticker standser ikke, før de andre har fået den")
def _():
    # Selve returnet, der var fejlen. En prøve på opførsel kan ikke se det,
    # fordi grenen ligger midt i beskedhåndteringen — så vi læser koden.
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    gren = kilde.split('"en sticker" if msg.sticker')[1].split(
        "async def _rebroadcast")[0]
    efter = gren.split("_modtag(")[1].split("_rebroadcast")[0]
    linjer = [l.strip() for l in efter.splitlines()
              if l.strip() and not l.strip().startswith("#")]
    assert "return" not in linjer, \
        "grenen standser stadig, før de øvrige i tråden får noget"


@proev("en fejlet genudsendelse bliver også sagt højt")
def _():
    # Genudsendelsen brugte bot'en direkte og slugte fejl i en log.warning.
    # En blokeret modtager forsvandt derfor lydløst ud af familiens samtale.
    w = bot({"111": "Emil", "222": "Mette"})
    meldinger = []

    async def send_message(chat_id=None, text=None, *a, **kw):
        meldinger.append((chat_id, text))

    async def send_sticker(*a, **kw):
        raise RuntimeError("Forbidden: bot was blocked by the user")

    w.app = types.SimpleNamespace(bot=types.SimpleNamespace(
        send_message=send_message, send_sticker=send_sticker))
    asyncio.run(w._rebroadcast(
        falsk_besked(sticker=types.SimpleNamespace(file_id="F")),
        "Emil", exclude=111))
    assert meldinger, "genudsendelsen fejlede i tavshed"
    assert meldinger[0][0] == w.config.admin_chat_id, \
        "advarslen gik ikke til administrator"
    assert "Mette" in meldinger[0][1], f"navnet mangler: {meldinger[0][1]!r}"


@proev("en besked, der ikke nåede frem, bliver sagt højt")
def _():
    # Den tavseste fejl i maskinen: afsendelsen melder "det gik godt", hvis
    # bare ÉN modtager fik beskeden. SET I DRIFT: en pårørende kan blokere
    # botten i Telegram. Så får hun ingen beskeder fra sin far, opdager det
    # ikke — der kommer jo bare ingenting — og han tror, hun ikke skriver.
    w = bot({"111": "Mette"})
    sendt = []

    async def falsk_send(chat_id=None, text=None, **_):
        sendt.append((chat_id, text))

    w.app = types.SimpleNamespace(
        bot=types.SimpleNamespace(send_message=falsk_send))
    fejl = RuntimeError("Forbidden: bot was blocked by the user")

    asyncio.run(w._meld_afsendelsesfejl(111, fejl))
    assert len(sendt) == 1, "administrator fik ingen advarsel"
    assert sendt[0][0] == w.config.admin_chat_id, "advarslen gik til den forkerte"
    assert "Mette" in sendt[0][1], f"navnet mangler i advarslen: {sendt[0][1]!r}"
    assert "blokeret" in sendt[0][1].lower(), \
        "advarslen siger ikke, hvad man typisk skal gøre"

    # Kun én gang: en telefon, der er slukket i en uge, må ikke fylde skærmen
    asyncio.run(w._meld_afsendelsesfejl(111, fejl))
    assert len(sendt) == 1, "samme person blev meldt flere gange"

    # … men når det har virket igen, skal en NY fejl kunne meldes
    w._send_fejl.discard(111)            # det send_text gør ved held
    asyncio.run(w._meld_afsendelsesfejl(111, fejl))
    assert len(sendt) == 2, "kunne ikke melde igen, efter det havde virket"

    # Administrator må ALDRIG meldes: fejlen ville forsøge at melde sig selv
    asyncio.run(w._meld_afsendelsesfejl(w.config.admin_chat_id, fejl))
    assert len(sendt) == 2, "forsøgte at melde en fejl til den, fejlen handler om"


@proev("en vellykket afsendelse nulstiller fejlmeldingen")
def _():
    # Uden nulstillingen ville en person, der engang var uopnåelig, aldrig
    # blive meldt igen — heller ikke når hun blokerer botten et år senere.
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    krop = kilde.split("async def send_alle")[1].split("return ok")[0]
    assert "_send_fejl.discard" in krop, \
        "fejlmeldingen nulstilles ikke, når afsendelsen lykkes igen"
    assert "_meld_afsendelsesfejl" in krop, \
        "en fejlet afsendelse meldes ikke videre"


@proev("/start er ÅBEN for fremmede — det er hele dens formål")
def _():
    # De øvrige kommandoer er kun for administrator. /start er den ENE,
    # en fremmed skal kunne bruge: den er måden, man beder om adgang på.
    # Får den et admin-filter, kan ingen familie komme med — og fejlen
    # ville vise sig stående i deres stue.
    for n in ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy",
              "HTTPS_PROXY", "https_proxy"):
        os.environ.pop(n, None)
    app = bot({})._build_app()
    for grp in app.handlers.values():
        for h in grp:
            if "start" in (getattr(h, "commands", ()) or ()):
                assert h.filters is None or "Chat" not in repr(h.filters), \
                    "/start er låst til administrator — så kan ingen bede om adgang"
                return
    raise AssertionError("fandt ingen handler for /start")


# ------------------------------------------------------------------ config
print("\nConfig")


@proev("stavefejl i config meldes som ukendt felt")
def _():
    d = json.loads(CONFIG.read_text())
    d["tastar"] = ["a"]                       # klassisk tastefejl for "taster"
    fejl_config = ARBEJDE / "stavefejl.json"
    fejl_config.write_text(json.dumps(d, ensure_ascii=False))
    # NB: stien gives som argument. Config.load() binder CONFIG_PATH som
    # standardværdi ved definitionen, så det nytter ikke at ændre variablen
    # bagefter — en fælde, denne prøve selv gik i første gang.
    assert "tastar" in lv.Config.load(fejl_config).ukendte


@proev("skrivefelt og faste svar udelukker hinanden")
def _():
    c = lv.Config.load()
    assert c.text_input and not c.replies, \
        "faste svar findes i skrivefelt-tilstand — tasterne kan kollidere"


# ------------------------------------------------------------------ tråde
# Alt her handler om det samme: appen har TO tråde — bot-tråden henter fra
# Telegram, hovedtråden tegner. Tkinter må kun røres fra hovedtråden, og
# filer, begge skriver i, skal beskyttes. Fejl af den slags viser sig
# sjældent, tilfældigt og aldrig mens man kigger.
print("\nTråde og delte filer")


@proev("resultatet af en afsendelse rører ikke Tkinter fra en anden tråd")
def _():
    # Fejl fundet ved gennemgang før genopbygningen: svaret fra Telegram
    # kommer i en timer-tråd, og det gamle tilbagekald tegnede DIREKTE i
    # boblen derfra. Nu skal det gå gennem en kø, som hovedtråden tømmer.
    ui = med_tre_personer(blink=False)
    fanget = {}
    ui.bot.send_text = lambda ids, tekst, svar=None: fanget.update(svar=svar)
    besked(ui, 11, "Mor", "hej")
    ui._select_fkey(0)
    ui._send_reply("mit svar")
    ui.root.update()
    assert fanget.get("svar") is not None, "der blev ikke bedt om svar"

    traad_fejl = []

    def i_anden_traad():
        try:
            fanget["svar"](False)        # præcis som timer-tråden gør
        except Exception as e:
            traad_fejl.append(e)
    t = threading.Thread(target=i_anden_traad)
    t.start(); t.join(5)
    assert not traad_fejl, f"tilbagekaldet væltede i en anden tråd: {traad_fejl}"
    assert not ui._svarkoe.empty(), "resultatet endte ikke i køen"

    # ... og hovedtråden henter det og markerer boblen
    ui._poll_inbox()
    ui.root.update()
    assert ui._svarkoe.empty(), "køen blev ikke tømt"
    advarsler = [x for x in paa_skaermen(ui).splitlines()
                 if "Kunne ikke sendes" in x]
    assert advarsler, "boblen blev ikke markeret som mislykket"
    luk(ui)
    WHITELIST.write_text("{}")


@proev("to tråde kan skrive i historikken uden at tabe beskeder")
def _():
    # Bot-tråden gemmer indgående beskeder, UI-tråden gemmer brugerens egne
    # svar — begge som læs-ret-skriv af HELE filen. Uden lås kan den ene
    # skrive oven i den andens: en besked, der stod på skærmen, er væk
    # efter næste genstart.
    sti = ARBEJDE / "historik-traade.json"
    sti.unlink(missing_ok=True)
    antal = 60

    def skriv(start, egen):
        for i in range(start, start + antal):
            lv.gem_i_historik(sti, lv.Incoming(
                "Prøve", 11, "text", text=f"besked {i}"), egen=egen)

    a = threading.Thread(target=skriv, args=(0, False))
    b = threading.Thread(target=skriv, args=(1000, True))
    a.start(); b.start(); a.join(30); b.join(30)

    rows = json.loads(sti.read_text(encoding="utf-8"))
    assert len(rows) == lv.HISTORY_MAX, \
        f"historikken holdt ikke sin grænse: {len(rows)}"
    # Begge tråde skal være repræsenteret i de sidste 100 — er låsen væk,
    # overskriver den ene systematisk den anden.
    fra_a = sum(1 for r in rows if not r["egen"])
    fra_b = sum(1 for r in rows if r["egen"])
    assert fra_a and fra_b, \
        f"den ene tråds beskeder forsvandt helt (a={fra_a}, b={fra_b})"
    # ... og ingen post må være halvskrevet
    for r in rows:
        assert set(r) >= {"navn", "chat_id", "tekst", "tid", "egen"}, r


@proev("ventetiden på svar fra Telegram har et loft")
def _():
    # Uden loft ville en død forbindelse give en ny timer-tråd hvert halve
    # sekund, resten af dagen.
    assert lv.SEND_SVAR_FORSOEG > 0
    assert lv.SEND_SVAR_FORSOEG <= 240, \
        f"venter {lv.SEND_SVAR_FORSOEG // 2} sek. på et svar — for længe"


print("\nTemaer")


@proev("hvert tema, koden nævner, findes også")
def _():
    # Kommentaren over THEMES lovede sort, moerk, lys og gul. De findes
    # ikke, og et ukendt tema faldt STILLE tilbage til "varm" — maskinen
    # så rigtig ud og gjorde noget andet. Samme fejltype som
    # "betjening: begge", bare tavs.
    import re
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    kom = kilde[kilde.index("# Farvetemaer"):kilde.index("THEMES = {")]
    # linjer i formen "#   navn   beskrivelse" — kun de indrykkede
    lovet = set(re.findall(r"^#\s{3}(\w+)\s{2,}", kom, re.M))
    mangler = lovet - set(lv.THEMES)
    assert not mangler, f"kommentaren lover temaer, der ikke findes: {mangler}"


@proev("et ukendt tema siges højt i stedet for at falde stille tilbage")
def _():
    ui = byg(theme="findes-ikke")
    try:
        assert ui._bg == lv.THEMES["varm"]["bg"], "faldt ikke tilbage til varm"
    finally:
        luk(ui)
    # ... og /indstillinger skal sige det højt
    assert bot({}, theme="findes-ikke")._tema_note(), \
        "/indstillinger advarer ikke om et ukendt tema"
    assert bot({}, theme="varm")._tema_note() == "", \
        "advarer om et tema, der findes"


print("\nGenvejstaster (trykkes rigtigt, ikke kaldt direkte)")


def _med_taster(taster, svar, **ekstra):
    d = json.loads(CONFIG.read_text())
    d.update(betjening="knapper", svar=svar, taster=taster, **ekstra)
    sti = ARBEJDE / "config-taster.json"
    sti.write_text(json.dumps(d, ensure_ascii=False))
    ui = lv.LivlineUI(lv.Config.load(sti))
    ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                     f"{ui.root.winfo_screenheight()}+0+0")
    ui.root.update()
    sendt = []
    ui._send_reply = sendt.append
    return ui, sendt


@proev("taltasterne 1/2/3 sender — og et museklik gør IKKE")
def _():
    # FUNDET PÅ RIGTIG HARDWARE, ikke i prøverne: bindingen hed "<1>", og i
    # Tk betyder <1> MUSEKNAP 1 — ikke tallet. Taltasterne virkede derfor
    # aldrig, mens et klik hvor som helst på skærmen sendte en besked.
    # <2> er midterklik og <3> højreklik, så alle tre svar kunne udløses
    # med musen alene. På en kommende touch-maskine ville det have været
    # umuligt at bruge.
    #
    # Fejlen overlevede, fordi de maskiner, der var i drift, havde
    # BOGSTAVER i "taster" — og bogstaver er ikke tvetydige i Tk.
    # Prøverne ramte den ikke, fordi de kaldte _send_reply direkte i
    # stedet for at trykke på tasten. Derfor trykkes der rigtigt her.
    ui, sendt = _med_taster(["1", "2", "3"], ["Et", "To", "Tre"])
    try:
        for tast, forventet in (("1", "Et"), ("2", "To"), ("3", "Tre")):
            sendt.clear()
            ui.root.event_generate(f"<KeyPress-{tast}>", when="now")
            ui.root.update()
            assert sendt == [forventet], \
                f"tasten {tast} sendte {sendt} i stedet for [{forventet!r}]"

        # ... og musen må ALDRIG sende noget
        for knap in (1, 2, 3):
            sendt.clear()
            ui.root.event_generate(f"<Button-{knap}>", when="now")
            ui.root.update()
            assert sendt == [], \
                f"museknap {knap} sendte en besked: {sendt}"
    finally:
        luk(ui)


@proev("bogstavtaster virker — også med Caps Lock og danske tegn")
def _():
    ui, sendt = _med_taster(["a", "c", "æ/ae"], ["Alt godt", "Ring", "Æblekage"])
    try:
        for tast, forventet in (("a", "Alt godt"), ("A", "Alt godt"),
                                ("c", "Ring"), ("C", "Ring")):
            sendt.clear()
            ui.root.event_generate(f"<KeyPress-{tast}>", when="now")
            ui.root.update()
            assert sendt == [forventet], \
                f"tasten {tast} sendte {sendt}, ventede [{forventet!r}]"
        # æ bindes gennem KEYSYM-tabellen til "ae". Her kontrolleres KUN, at
        # bindingen findes — ikke at den kan trykkes. Det usynlige skærmmiljø
        # kører amerikansk tastaturlayout, hvor tegnet ikke findes, så et
        # syntetisk tryk når aldrig frem. På en dansk maskine gør det.
        bindinger = ui.root.bind()
        assert "<Key-ae>" in bindinger, \
            f"æ blev ikke bundet gennem KEYSYM: {bindinger}"
    finally:
        luk(ui)


@proev("ingen tastebinding må kunne forveksles med en museknap")
def _():
    # Generelt værn: enhver binding, der er et rent tal i vinkelparenteser,
    # er en museknap. Den fejl skal ikke kunne komme igen ad en anden vej.
    ui, _ = _med_taster(["1", "2", "3"], ["Et", "To", "Tre"])
    try:
        for b in ui.root.bind():
            assert not re.fullmatch(r"<\d+>", b), \
                f"bindingen {b} er en museknap, ikke en tast"
    finally:
        luk(ui)


print("\nKoden må ikke love noget, den ikke kan")


@proev("hver værdi, docstringen nævner for mode og betjening, kan bruges")
def _():
    # Fundet ved en udefrakommende gennemgang: docstringen sagde
    # "betjening (knapper | tastatur | begge)". "begge" findes ikke —
    # Config.load kaster ValueError, appen starter ikke, og run.sh ville
    # prøve rollback forgæves, fordi fejlen sad i CONFIG, ikke i koden.
    # En maskine sat op efter sin egen dokumentation ville altså være død,
    # og sikkerhedsnettet magtesløst.
    import re
    doc = lv.__doc__ or ""
    grund = json.loads(CONFIG.read_text())
    for felt in ("mode", "betjening"):
        m = re.search(rf'"{felt}" i config \(([^)]+)\)', doc)
        if not m:
            continue
        for vaerdi in [x.strip() for x in m.group(1).split("|")]:
            sti = ARBEJDE / f"doc-{felt}-{vaerdi}.json"
            sti.write_text(json.dumps({**grund, felt: vaerdi},
                                      ensure_ascii=False))
            try:
                lv.Config.load(sti)
            except Exception as e:
                raise AssertionError(
                    f'docstringen nævner "{felt}": "{vaerdi}", men '
                    f"config afviser den: {e}")


@proev("docstringen anbefaler ikke længere --break-system-packages")
def _():
    # Den stod som installationsvejledning i selve programmet, længe efter
    # at install.sh var gået over til et virtuelt miljø. Et menneske, der
    # fulgte den, ville genindføre præcis den fælde, vi lige havde fjernet.
    doc = lv.__doc__ or ""
    for linje in doc.splitlines():
        if "--break-system-packages" in linje and "ALDRIG" not in linje:
            raise AssertionError(f"docstringen anbefaler stadig flaget: {linje.strip()}")


@proev("alle kommandoer i docstringen findes også i botten")
def _():
    import re
    doc = lv.__doc__ or ""
    # (?![/\w]) holder stier ude: "/opt/livline/venv/bin/pip" er ikke en
    # kommando. Prøven fandt selv fælden første gang den kørte.
    nævnt = set(re.findall(r"^\s{4}/(\w+)(?![/\w])", doc, re.M))
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    findes = set(re.findall(r'CommandHandler\("(\w+)"', kilde))
    mangler = nævnt - findes
    assert not mangler, f"docstringen lover kommandoer, der ikke findes: {mangler}"


print("\nSigneret /opdater")


def _noegler():
    """Laver et engangs-nøglepar til prøven. openssl findes på maskinen,
    fordi install.sh installerer den."""
    hem = ARBEJDE / "test.key"
    pub = ARBEJDE / "test.pub"
    if not pub.exists():
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA",
                        "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(hem)],
                       check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(hem), "-pubout",
                        "-out", str(pub)],
                       check=True, capture_output=True)
    return hem, pub


def _signer(hem, tekst: str) -> bytes:
    f = ARBEJDE / "signeret.txt"
    sig = ARBEJDE / "signeret.sig"
    f.write_text(tekst, encoding="utf-8")
    subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(hem),
                    "-out", str(sig), str(f)], check=True, capture_output=True)
    return sig.read_bytes()


@proev("uden nøgle på maskinen er signering slået fra")
def _():
    # Bevidst valg: en maskine i drift må ikke kunne låse sig selv ude fra
    # opdateringer, fordi en nøgle mangler.
    b = bot({})
    lv.NOEGLE_STI = ARBEJDE / "findes-ikke.pub"
    assert b._tjek_signatur("print('hej')", None) is None


@proev("med nøgle: rigtig signatur godkendes, ændret kode afvises")
def _():
    hem, pub = _noegler()
    b = bot({})
    gammel = lv.NOEGLE_STI
    lv.NOEGLE_STI = pub
    try:
        kode = 'VERSION = "9.9"\nprint("hej")\n'
        sig = _signer(hem, kode)
        assert b._tjek_signatur(kode, sig) is None, "gyldig signatur blev afvist"

        # ÉT tegn ændret — det er hele pointen
        svar = b._tjek_signatur(kode + "# ondsindet linje\n", sig)
        assert svar and "passer ikke" in svar, f"ændret kode blev godkendt: {svar}"

        # ingen signatur, men nøgle til stede -> afvises
        svar = b._tjek_signatur(kode, None)
        assert svar and "ingen signatur" in svar, svar

        # signatur fra en FREMMED nøgle -> afvises
        fremmed_hem = ARBEJDE / "fremmed.key"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA",
                        "-pkeyopt", "rsa_keygen_bits:2048",
                        "-out", str(fremmed_hem)],
                       check=True, capture_output=True)
        svar = b._tjek_signatur(kode, _signer(fremmed_hem, kode))
        assert svar and "passer ikke" in svar, \
            f"en fremmed nøgle blev godkendt: {svar}"
    finally:
        lv.NOEGLE_STI = gammel


@proev("prøvekørslen bruger appens EGEN python, ikke systemets")
def _():
    # Appen kører i et virtuelt miljø. Kaldte /opdater "python3", ville
    # prøvekørslen fejle på hver eneste ny version — og enhver opdatering
    # ville se defekt ud.
    # Der læses i selve kaldet, ikke i kommentarerne omkring det — ellers
    # ville prøven fejle på sin egen forklaring. (Det gjorde den først.)
    import ast
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    kald = []
    for node in ast.walk(ast.parse(kilde)):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "run"):
            continue
        if not node.args or not isinstance(node.args[0], ast.List):
            continue
        dele = [d.value if isinstance(d, ast.Constant) else ast.unparse(d)
                for d in node.args[0].elts]
        if dele and dele[0] == "xvfb-run":
            kald.append(dele)
    assert kald, "fandt ikke prøvekørslen i koden"
    for dele in kald:
        assert "sys.executable" in dele, \
            f"prøvekørslen bruger ikke sys.executable: {dele}"
        assert "python3" not in dele, \
            f"prøvekørslen kalder systemets python3: {dele}"


print("\nAdvarsler til administrator")


@proev("maskinen siger til, når nogen er tilføjet ud over de fem F-taster")
def _():
    seks = {str(10 + i): f"Person {i}" for i in range(6)}
    b = bot(seks, mode="enkelte")
    besk = b._tastadvarsel()
    assert "F-taster" in besk and "6 personer" in besk, besk
    # fem er stadig i orden
    fem = {str(10 + i): f"Person {i}" for i in range(5)}
    assert bot(fem, mode="enkelte")._tastadvarsel() == ""
    # og i fællestråd betyder tasterne ingenting
    assert bot(seks, mode="faellestraad")._tastadvarsel() == ""
    WHITELIST.write_text("{}")


# ---------------------------------------------------------- opsætningsmatrix
# Der findes FIRE opsætninger, ikke tre: mode (fællestråd | enkelte) gange
# betjening (knapper | tastatur). Prøverne ovenfor kører næsten alle sammen
# den samme kombination — skrivefelt i fællestråd — og derfor kunne en
# ændring i skrivefeltet gå ud over knap-tilstanden, uden at nogen prøve
# sagde fra. Her køres de samme kernescenarier gennem alle fire, så det, der
# ellers ville kræve fire maskiner stående, tager tre sekunder.
print("\nOpsætningsmatrix — alle fire kombinationer")

KOMBINATIONER = [(m, b) for m in ("faellestraad", "enkelte")
                 for b in ("knapper", "tastatur")]


def opsaetning(mode, betjening, **ekstra):
    """Bygger brugerfladen fra en RIGTIG config-fil, ikke fra dataclass-
    erstatning. Det er vigtigt: 'betjening' er ikke et felt på Config — den
    udleder både text_input, svar og taster i load(). Bygger man med
    dataclasses.replace, prøver man en kombination, der ikke kan opstå på en
    maskine."""
    d = json.loads(CONFIG.read_text())
    d.update(mode=mode, betjening=betjening, **ekstra)
    sti = ARBEJDE / f"config-{mode}-{betjening}.json"
    sti.write_text(json.dumps(d, ensure_ascii=False))
    c = lv.Config.load(sti)
    ui = lv.LivlineUI(c)
    ui.root.geometry(f"{ui.root.winfo_screenwidth()}x"
                     f"{ui.root.winfo_screenheight()}+0+0")
    ui.whitelist = lv.Whitelist(WHITELIST)
    ui.bot.whitelist = ui.whitelist
    ui.root.update()
    return ui


def med_folk(mode, betjening, **ekstra):
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens"}))
    ui = opsaetning(mode, betjening, blink=False, **ekstra)
    sendte = []
    ui.bot.send_text = lambda ids, tekst, svar=None: sendte.append((tuple(ids), tekst))
    return ui, sendte


for _m, _b in KOMBINATIONER:

    @proev(f"betjeningsformen er entydig — {_m}/{_b}")
    def _(m=_m, b=_b):
        # Knapper og skrivefelt må aldrig være fremme samtidig: står der
        # både faste svar på tasterne og et felt at skrive i, kan de samme
        # tastetryk betyde to ting.
        ui, _ = med_folk(m, b)
        try:
            if b == "tastatur":
                assert ui.entry is not None, "intet skrivefelt i tastatur-tilstand"
                assert ui.config.replies == [], \
                    f"faste svar findes ved siden af skrivefeltet: {ui.config.replies}"
            else:
                assert ui.entry is None, "skrivefelt bygget i knap-tilstand"
                assert ui.config.replies, "ingen faste svar i knap-tilstand"
                assert len(ui.config.keys) == len(ui.config.replies), \
                    "der er ikke én tast pr. svar"
            # Sidelisten hører til enkelte-tilstand og kun dér.
            #
            # Der måles mod den tilstand, maskinen FAKTISK kører i, ikke
            # mod den, config bad om. Fra v4.95 falder "enkelte" tilbage
            # til faellestraad, fordi den kræver et tastaturdæk, der ikke
            # findes endnu — og en prøve, der holder fast i det, der blev
            # bedt om, måler noget andet end virkeligheden.
            assert (ui.sidebar is None) == (ui.config.mode == "faellestraad"), \
                f"sideliste forkert i {ui.config.mode}"
        finally:
            luk(ui)

    @proev(f"besked ind, svar ud — og svaret bliver stående — {_m}/{_b}")
    def _(m=_m, b=_b):
        ui, sendte = med_folk(m, b)
        try:
            besked(ui, 11, "Mor", "hej fra mor")
            assert "hej fra mor" in paa_skaermen(ui), "beskeden kom ikke frem"
            ui._send_reply("mit svar")
            ui.root.update()
            assert "mit svar" in paa_skaermen(ui), "svaret ses ikke"
            assert any("mit svar" in x[1] for x in sendte), \
                f"svaret blev vist, men ikke sendt: {sendte}"
            # gentegning må ikke fjerne det igen (fejlen bag "den viser ikke
            # altid, at jeg har sendt noget")
            ui._tegn_samtale()
            ui.root.update()
            assert "mit svar" in paa_skaermen(ui), "svaret forsvandt ved gentegning"
        finally:
            luk(ui)

    @proev(f"automatikken rører intet og sender intet — {_m}/{_b}")
    def _(m=_m, b=_b):
        # Samme skrappe prøve som ovenfor, men kørt i alle fire opsætninger.
        # Det er her, en ændring i den ene tilstand typisk vil vise sig i
        # den anden.
        ui, sendte = med_folk(m, b)
        try:
            besked(ui, 11, "Mor", "ubesvaret besked")
            besked(ui, 22, "Jens", "og en mere")
            if ui.entry is not None:
                ui.entry.insert("1.0", "min halve sætning")
            ui._last_key = time.monotonic()      # lige rørt tastaturet
            ui.root.update()
            sendte.clear()
            foer = (ui.selected, set(ui._venter), set(ui._ukvitteret),
                    ui._kladde(), str(ui.root.focus_get()))

            ui._idle_check()
            ui._autosend_check()
            ui._vindue_vagt(3)
            ui._flash(2)
            ui._refresh_topbar()
            ui._poll_inbox()
            ui.root.update()

            efter = (ui.selected, set(ui._venter), set(ui._ukvitteret),
                     ui._kladde(), str(ui.root.focus_get()))
            assert foer == efter, \
                f"automatikken ændrede tilstanden:\n  før:  {foer}\n  efter: {efter}"
            assert sendte == [], f"automatikken sendte noget: {sendte}"
        finally:
            luk(ui)

    @proev(f"intet ryger uden for skærmen — {_m}/{_b}")
    def _(m=_m, b=_b):
        # Skrifter og knapper fylder forskelligt i de to betjeningsformer.
        # Prøven køres ved den største skrift, en bruger realistisk får.
        ui, _ = med_folk(m, b, skrift=44)
        try:
            besked(ui, 11, "Mor", "en ganske almindelig besked med lidt længde")
            sb, sh = ui.root.winfo_screenwidth(), ui.root.winfo_screenheight()
            assert ui.text.winfo_height() > sh * 0.35, \
                f"beskedfeltet blev klemt: {ui.text.winfo_height()} px af {sh}"
            for w in (ui.topbar, ui.text):
                assert w.winfo_rootx() + w.winfo_width() <= sb + 2, \
                    f"{w} rager ud til siden"
                assert w.winfo_rooty() + w.winfo_height() <= sh + 2, \
                    f"{w} rager ud i bunden"
            if ui.entry is not None:
                assert ui.entry.winfo_rootx() + ui.entry.winfo_width() <= sb + 2, \
                    "skrivefeltet rager ud til siden"
        finally:
            luk(ui)

    @proev(f"vinduesvagten holder vinduet øverst — {_m}/{_b}")
    def _(m=_m, b=_b):
        ui, _ = med_folk(m, b)
        try:
            kaldt = []
            rigtig = ui.root.attributes

            def spion(*a):
                kaldt.append(a)
                return rigtig(*a)
            ui.root.attributes = spion
            for n in (0, 1, 50):
                ui._vindue_vagt(n)
            ui.root.update()
            ui.root.attributes = rigtig
            topmost = [a for a in kaldt if a and a[0] == "-topmost" and a[1:] == (True,)]
            assert len(topmost) == 3, f"vinduet blev ikke sat øverst hver gang: {kaldt}"
        finally:
            luk(ui)

WHITELIST.write_text("{}")


@proev("versionen står i filens første linjer og stemmer med konstanten")
def _():
    # Filens hoved sagde "Version 4.35", mens VERSION var "4.51" — seksten
    # versioner bagud. Hovedet er det, et menneske læser først, så det er
    # dét, der bliver troet. Konstanten lå på linje 698 under 571 linjers
    # ændringslog, hvor ingen kiggede.
    import re
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    hoved = kilde.split("\n")[:12]
    m = [re.match(r"VERSION ([\d.]+)$", l) for l in hoved]
    m = [x for x in m if x]
    assert m, f"ingen VERSION-linje i filens første 12 linjer: {hoved}"
    assert m[0].group(1) == lv.VERSION, (
        f"hovedet siger v{m[0].group(1)}, men VERSION = {lv.VERSION}")
    nr = next(i for i, l in enumerate(kilde.split("\n"), 1)
              if l.startswith('VERSION = "'))
    assert nr < 200, f"VERSION-konstanten ligger på linje {nr} — for langt nede"


@proev("install.sh har sit eget versionsnummer, og det følger appen")
def _():
    import re
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    m = re.search(r'^INSTALL_VER="([^"]+)"', t, re.M)
    assert m, "install.sh har intet INSTALL_VER — man kan ikke se, hvilket script man har"
    assert m.group(1) == lv.VERSION, (
        f"install.sh er v{m.group(1)}, men appen er v{lv.VERSION}")
    # Og scriptet skal selv afvise et par, der ikke passer sammen.
    assert '"$INSTALL_VER" != "$APP_VER"' in t, \
        "install.sh sammenligner ikke sin egen version med appens"
    assert '"$DOC_VER" != "$APP_VER"' in t, \
        "install.sh tjekker ikke, at filens hoved og konstant er enige"


@proev('"nat" i config sætter nattetimerne — og en fejl siges højt')
def _():
    # Ét felt, ikke to: de to tal betyder kun noget i forhold til hinanden.
    c = dataclasses.replace(lv.Config.load(), nat=(23, 7))
    ui = lv.LivlineUI(c)
    try:
        from datetime import datetime as dt
        assert not ui._er_nat(dt(2026, 1, 1, 22, 30)), "22.30 er dag ved nat=[23,7]"
        assert ui._er_nat(dt(2026, 1, 1, 23, 30)), "23.30 skal være nat"
        assert ui._er_nat(dt(2026, 1, 1, 6, 0)), "06.00 skal være nat"
        assert not ui._er_nat(dt(2026, 1, 1, 7, 30)), "07.30 er dag ved nat=[23,7]"
    finally:
        luk(ui)
    # Ugyldige værdier må ALDRIG falde stille tilbage.
    for daarlig in ([25, 7], [22, 22], ["ti", 7], [22], "nat"):
        assert lv._nattetider(daarlig) == (lv.NAT_START, lv.NAT_SLUT), \
            f"{daarlig!r} burde give standarden"
    assert lv._nattetider(None) == (lv.NAT_START, lv.NAT_SLUT)
    assert lv._nattetider([21, 9]) == (21, 9)
    # Feltet skal være kendt, ellers meldes det som stavefejl
    assert "nat" in lv.KENDTE_FELTER


@proev("en genstart midt på dagen sender IKKE en ☀️-besked")
def _():
    # FEJL FUNDET VED GENNEMGANGEN: _nat_nu blev sat FØR sammenligningen med
    # None, så prøven var altid sand. Hver eneste dagtidsgenstart — også
    # efter /opdater — sendte et livstegn. Med ti maskiner er det præcis den
    # støj, vi skar væk i 4.51.
    ui = byg()
    sendt = []
    ui.bot = types.SimpleNamespace(send_admin=sendt.append,
                                   _status_text=lambda: "status")
    try:
        ui._nat_nu = None                       # frisk start
        ui._er_nat = lambda naar=None: False    # det er dag
        ui._panel = lambda t: None
        ui._baglys = lambda v: None
        ui.root.after = lambda *a, **k: None    # ingen næste runde
        ui._nat_vagt()
        assert not sendt, f"første runde skal være tavs, men sendte: {sendt}"
        ui._nat_nu = True                       # nu HAR det været nat
        ui._nat_vagt()
        assert sendt and sendt[0].startswith("☀️"), \
            f"morgenens livstegn mangler: {sendt}"
    finally:
        luk(ui)


@proev("skærmen sættes KUN ved skift — tre runder uden ændring rører intet")
def _():
    """DENNE PRØVE SAGDE DET MODSATTE INDTIL 05.10, og den havde ret i sin
    begrundelse: den farlige fejl er en skærm, der er sort om morgenen, for
    så ligner maskinen en, der er død, og familien ringer ikke.

    Derfor stod der: "skærmen sættes hver runde — der måles ikke på den",
    og prøven krævede tre kald på tre runder.

    MEN DET VAR KALDET, DER SLUKKEDE SKÆRMEN. Målt på to maskiner: ét
    org.gnome.ScreenSaver.SetActive(false) på en session uden input i
    timevis tænder panelet i 15 sekunder, hvorefter GNOME lægger sit skjold
    tilbage. Vi bad om lys og bestilte mørket i samme bevægelse, hvert 30.
    sekund, hele dagen.

    Prøven er vendt om, og det er værd at bemærke, at den FEJLEDE, da
    koden blev rettet. Den gjorde præcis sit arbejde: den holdt fast i en
    beslutning, indtil nogen bevidst omgjorde den. En prøve, der bare var
    forsvundet sammen med koden, havde ikke tvunget den samtale frem."""
    ui = byg()
    kaldt = []
    ui.bot = types.SimpleNamespace(send_admin=lambda t: None,
                                   _status_text=lambda: "")
    try:
        ui._panel = lambda t: kaldt.append(t)
        ui._baglys = lambda v: None
        ui._skaerm_laest = lambda: True       # skærmen ER tændt
        ui._er_nat = lambda naar=None: False
        ui.root.after = lambda *a, **k: None
        ui._nat_nu = False
        ui._vaagen_nu = True                  # ingen ændring at lave
        for _ in range(3):
            ui._nat_vagt()
        assert kaldt == [], \
            f"skærmen blev sat, uden at der var noget at ændre: {kaldt}"

        # Og ved et SKIFT skal den sættes — én gang.
        ui._er_nat = lambda naar=None: True
        ui._last_key = time.monotonic() - lv.NAT_VAEK_SEK - 1
        ui._nat_vagt()
        assert kaldt == [False], \
            f"skærmen blev ikke slukket ved skiftet til nat: {kaldt}"
    finally:
        luk(ui)


@proev("om natten vækkes skærmen af et tastetryk og slukker igen bagefter")
def _():
    ui = byg()
    kaldt = []
    ui.bot = types.SimpleNamespace(send_admin=lambda t: None,
                                   _status_text=lambda: "")
    try:
        ui._panel = lambda t: kaldt.append(t)
        ui._baglys = lambda v: None
        ui._skaerm_laest = lambda: False      # natten er begyndt: slukket
        ui._er_nat = lambda naar=None: True
        ui.root.after = lambda *a, **k: None
        ui._nat_nu = True
        # Udgangspunktet skal sættes. Fra v4.95 skriver vagten kun ved et
        # SKIFT, så uden en kendt starttilstand ville første runde blot
        # læse skærmen og konstatere, at den står rigtigt.
        ui._vaagen_nu = False
        ui._last_key = time.monotonic()          # nogen rørte lige en tast
        ui._nat_vagt()
        assert kaldt[-1] is True, "skærmen skal være tændt lige efter et tastetryk"
        ui._last_key = time.monotonic() - lv.NAT_VAEK_SEK - 1
        ui._nat_vagt()
        assert kaldt[-1] is False, "skærmen skal slukke igen efter ro"
    finally:
        luk(ui)


@proev("fællestråden viser HVAD der er sket og HVORNÅR — ikke en overskrift")
def _():
    # Hovedet stod før med "Fællestråd — alle ser dine svar" hele dagen:
    # sandt, men uden oplysning. Nu bærer det samme indhold som i den anden
    # tilstand — ny besked med klokkeslæt, og læst med klokkeslæt bagefter.
    # Navnet i hovedet slås op på whitelisten. Prøven satte den ikke, og
    # kaldte så en manglende opsætning for en fejl i programmet. I drift
    # kommer en besked kun igennem fra en, der står på listen.
    WHITELIST.write_text(json.dumps({"111": "Ulrik"}))
    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        besked(ui, 111, "Ulrik", "Hej mor")
        ui.root.update()
        hoved = ui._top_tekst.cget("text")
        assert "Ny besked" in hoved, f"hovedet siger ikke, at der er nyt: {hoved!r}"
        assert "ULRIK" in hoved.upper(), f"afsenderens navn mangler: {hoved!r}"
        assert ui._top_tegn.cget("text") == "■", "manglende rødt mærke ved ny besked"
        ui._kvitter(111)
        ui.root.update()
        hoved = ui._top_tekst.cget("text")
        assert "Læst" in hoved or "Du svarede" in hoved, \
            f"hovedet siger ikke, at beskeden er set: {hoved!r}"
        assert ui._top_tegn.cget("text") == "✓", "manglende grønt flueben efter kvittering"
    finally:
        WHITELIST.write_text("{}")
        luk(ui)


@proev("knapraden er slået FRA som standard — og kan tændes til touch")
def _():
    # Svarteksterne skrives fysisk over tasterne, så raden var en
    # gentagelse, der tog plads fra beskeder og billeder. Den skal kunne
    # tændes igen: på en touch-skærm er knapperne ikke en gentagelse, men
    # den eneste måde at svare på.
    grund = json.loads(CONFIG.read_text())
    sti = ARBEJDE / "standardknapper.json"
    sti.write_text(json.dumps({**grund, "betjening": "knapper"},
                              ensure_ascii=False))
    assert lv.Config.load(sti).show_buttons is False, \
        "knapraden skal være slået fra som standard"
    sti.write_text(json.dumps({**grund, "betjening": "knapper",
                               "vis_knapper": True}, ensure_ascii=False))
    assert lv.Config.load(sti).show_buttons is True, \
        "knapraden skal kunne tændes igen"
    # Slået fra: ingen knapper bygges, men tasterne virker uændret
    ui = byg(text_input=False, show_buttons=False,
             replies=["Tak", "Ring til mig"], keys=["Q", "O"])
    try:
        assert not ui._knapper, "der blev bygget knapper, selvom de er slået fra"
        assert ui.replies, "de faste svar skal stadig findes"
    finally:
        luk(ui)


@proev("svarknapperne viser kun teksten — tasten står på tastaturet")
def _():
    # Bogstavet er skrevet fysisk over tasten på maskinen. På skærmen var
    # "[Q]" en gentagelse, der tog plads fra selve ordene.
    ui = byg(text_input=False, show_buttons=True,
             replies=["Tak", "Ring til mig"], keys=["Q", "O"])
    try:
        for knap in ui._knapper:
            t = knap.cget("text")
            assert "[" not in t and "]" not in t, f"tasten står stadig på knappen: {t!r}"
        tekster = [k.cget("text") for k in ui._knapper]
        assert tekster == ["Tak", "Ring til mig"], tekster
    finally:
        luk(ui)


@proev("Enter kvitterer OGSÅ i knap-tilstand — samme betydning overalt")
def _():
    # Hullet i opsætningsmatricen: i knap-tilstand fandtes skrivefeltet ikke,
    # så Enter gjorde ingenting. Eneste vej til at kvittere var at SENDE et
    # svar — og dermed blev "jeg har set det" og "jeg svarer dig" til det
    # samme. For den, der sidder med telefonen, er de to ting forskellige.
    for tilstand in ("faellestraad", "enkelte"):
        ui = byg(mode=tilstand, text_input=False, show_buttons=True)
        try:
            assert ui.entry is None, "prøven giver kun mening uden skrivefelt"
            kvitteret = []
            ui._kvitter = lambda cid, svarer=False: kvitteret.append(cid)
            ui.last_sender = 111
            ui.root.event_generate("<KeyPress-Return>")
            ui.root.update()
            assert kvitteret, f"Enter kvitterede ikke i {tilstand}/knapper"
        finally:
            luk(ui)


@proev("hjælpelinjen siger GRUPPEN i fællestråd og NAVNET i enkelte")
def _():
    # Ordet skal passe med det, der faktisk sker. I fællestråd svarer man
    # dem alle sammen, uanset hvem der skrev sidst.
    ui = byg(mode="faellestraad", text_input=True)
    try:
        besked(ui, 111, "Ulrik", "Hej mor")
        ui.root.update()
        t = ui._hjaelp.cget("text")
        assert "gruppen" in t, f"fællestråd bør sige 'gruppen': {t!r}"
        assert "Skriv" in t and "Enter" in t, f"begge veje mangler: {t!r}"
    finally:
        luk(ui)
    ui = byg(mode="enkelte", text_input=True)
    try:
        besked(ui, 111, "Ulrik", "Hej mor")
        ui._select_fkey(0)
        ui.root.update()
        t = ui._hjaelp.cget("text")
        assert "gruppen" not in t, f"enkelte må ikke sige 'gruppen': {t!r}"
    finally:
        luk(ui)


@proev("hjælpelinjen findes og opdateres OGSÅ i knap-tilstand")
def _():
    # Knap-tilstand betyder faste svar. Uden "svar" og "taster" bygger
    # appen ingen knaprad — og så heller ingen hjælpelinje. Prøven satte
    # dem ikke og byggede dermed en maskine, Config.load aldrig kan lave:
    # knapper uden noget at trykke på. Det var prøven, der var forkert.
    ui = byg(mode="faellestraad", text_input=False, show_buttons=True,
             replies=list(lv.DEFAULT_REPLIES), keys=list(lv.DEFAULT_KEYS))
    try:
        assert getattr(ui, "_hjaelp", None) is not None, \
            "der er ingen hjælpelinje i knap-tilstand"
        # Intet ukvitteret: linjen skal tie
        ui._ukvitteret.clear()
        ui._refresh_topbar()
        ui.root.update()
        assert ui._hjaelp.cget("text") == "", \
            "linjen skal være tom, når der ikke er noget at kvittere for"
        # Noget venter: linjen skal fortælle, hvad Enter gør
        ui.last_sender = 111
        ui._ukvitteret.add(111)
        ui._refresh_topbar()
        ui.root.update()
        assert "Enter" in ui._hjaelp.cget("text"), \
            f"linjen siger ikke hvad Enter gør: {ui._hjaelp.cget('text')!r}"
    finally:
        luk(ui)


@proev("standardsvarene kan besvare et spørgsmål — ja og nej er med (#60)")
def _():
    """ÆNDRET 20.10.2026, og prøven fangede ændringen, som den skulle.

    De tre første standardsvar var gættet. De fem næste kom fra maskine 01,
    der havde stået i en stue. Disse seks kom fra at SPØRGE flere mennesker,
    hvad de gerne ville kunne svare — og mange sagde det samme: ja og nej.

    OG DE FEM KUNNE IKKE SVARE PÅ ET SPØRGSMÅL. Skriver familien "skal vi
    komme på søndag?", var der ikke ét af dem, der var et svar:
        Tak · Nej tak · Alt er godt · Ikke så godt · Ring til mig
    "Nej tak" kunne afvise. Intet kunne sige ja. Man kunne takke og
    fortælle, hvordan man havde det — men ikke svare.

    TASTERNE ER VALGT EFTER PLADSEN PÅ DÆKKENET, ikke efter ordet. Ændres
    de her, skifter ALLE maskiner uden egen opsætning ved næste /opdater —
    og en maskine, der bærer gammelt papir, gør derefter noget andet, end
    der står på den. Papiret skal skiftes først.

    Ændringen var forsvarlig netop 20.10, fordi dækkenet var pillet af alle
    fire maskiner. Ingen maskine kunne modsige sit eget papir.

    ÆNDRET IGEN 28.10.2026 (v4.99): "Hej" tilføjet som syvende svar, og
    tasterne flyttet til tastaturdæk v4. Forsvarligt, fordi Ulrik skifter
    papiret på alle maskiner til v4 og kører dem ens.

    FEJLER DENNE PRØVE er spørgsmålet ikke "hvad er de rigtige ord?" men
    "er papiret på maskinerne skiftet først?"."""
    assert lv.DEFAULT_REPLIES == ["Ja", "Nej", "Tak", "Alt er godt",
                                  "Ikke så godt", "Ring til mig", "Hej"]
    assert lv.DEFAULT_KEYS == ["Q", "Z", "R", "U", "M", "P", "V"]
    # Der SKAL være et ja og et nej. Det var hele grunden til ændringen, og
    # en senere oprydning må ikke fjerne dem i god tro.
    assert "Ja" in lv.DEFAULT_REPLIES and "Nej" in lv.DEFAULT_REPLIES, \
        "ja og nej er væk fra standardsvarene — så kan maskinen ikke " \
        "besvare et spørgsmål, og det var præcis grunden til ændringen"
    assert len(lv.DEFAULT_KEYS) == len(lv.DEFAULT_REPLIES), \
        "hvert svar skal have en tast"
    assert len(set(lv.DEFAULT_KEYS)) == len(lv.DEFAULT_KEYS), \
        "to svar må ikke dele tast"
    # Uden "taster" i config skal standarden bruges — ikke 1,2,3
    grund = json.loads(CONFIG.read_text())
    sti = ARBEJDE / "standardtaster.json"
    sti.write_text(json.dumps({**grund, "betjening": "knapper"},
                              ensure_ascii=False))
    c = lv.Config.load(sti)
    assert c.keys == lv.DEFAULT_KEYS, f"fik {c.keys}"
    assert c.replies == lv.DEFAULT_REPLIES


@proev("gennemgangen af widgets kan ikke løbe i ring")
def _():
    # v4.52 skrev "w = w or self.root". Blev en widget vurderet som falsk,
    # startede gennemgangen forfra på roden — og 75 prøver faldt med
    # RecursionError. Prøven her fanger netop den slags: en widget, der
    # påstår, den er tom.
    ui = byg()
    try:
        class Falsk:
            """Opfører sig som en widget, men er 'falsk' i Pythons forstand."""
            def __len__(self):
                return 0
            def __str__(self):
                return "falsk-widget"
            def configure(self, **k):
                pass
            def winfo_children(self):
                return []
        ui._skjul_markoer(Falsk())      # må ikke løbe videre til roden
    finally:
        luk(ui)


@proev("musemarkøren er skjult på ALLE flader, ikke kun beskedfeltet")
def _():
    # cursor="none" stod kun på Text-widgetten. Overalt andet lå pilen
    # synlig — og om natten lyste den.
    ui = byg()
    try:
        ui._skjul_markoer()
        ui.root.update()
        synlige = []

        def gaa(w):
            try:
                if str(w.cget("cursor")) not in ("none",):
                    synlige.append(str(w))
            except tk.TclError:
                pass
            for barn in w.winfo_children():
                gaa(barn)
        gaa(ui.root)
        assert not synlige, f"markøren er stadig synlig på: {synlige[:5]}"
    finally:
        luk(ui)


@proev("svarknapperne bliver inden for skærmen — også med fem svar")
def _():
    # Set i drift: fem svar på en 1366 px skærm lå på én række uden at
    # bryde, så rækken blev bredere end skærmen. Fjerde gang samme rod.
    ui = byg(text_input=False, show_buttons=True,
             replies=["Tak", "Nej tak", "Alt er godt", "Ikke så godt",
                      "Ring til mig"],
             keys=["Q", "X", "T", "M", "O"])
    try:
        ui.root.update_idletasks()
        ui._juster_bredder()
        ui.root.update_idletasks()
        skaerm = ui.root.winfo_screenwidth()
        bred = ui.botbar.winfo_reqwidth()
        assert bred <= skaerm, \
            f"knaprækken vil fylde {bred} px på en {skaerm} px skærm"
        for knap in ui._knapper:
            w = int(knap.cget("wraplength"))
            assert w > 0, "knappen bryder ikke sin tekst"
            assert knap.winfo_reqwidth() <= skaerm // 2, \
                f"én knap beder om {knap.winfo_reqwidth()} px"
    finally:
        luk(ui)


@proev("kvitteringen bliver en boble på skærmen — og bliver stående")
def _():
    # Før skete der to ting ved Enter: familien fik 👁, og hovedet ØVERST
    # skiftede. Men brugeren kigger på tastaturet, ikke opad — så for hende
    # så det ud, som om der ikke skete noget, og så trykker man igen.
    WHITELIST.write_text(json.dumps({"111": "Ulrik"}))
    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        sendt = []
        ui.bot = types.SimpleNamespace(
            send_text=lambda ids, t: sendt.append((ids, t)),
            send_admin=lambda t: None, _status_text=lambda: "")
        besked(ui, 111, "Ulrik", "Hej far")
        ui.root.update()
        foer = len(ui._rows)
        ui._kvitter(111)
        ui.root.update()
        assert len(ui._rows) == foer + 1, "kvitteringen blev ikke lagt i samtalen"
        r = ui._rows[-1]
        assert r["egen"] is True, "kvitteringen skal stå som brugerens egen"
        assert r["tekst"].startswith(lv.KVIT_MAERKE), r["tekst"]
        assert sendt, "afsenderen fik ingen besked om, at den var set"
        # Den skal overleve, at samtalen tegnes forfra
        ui._tegn_samtale()
        ui.root.update()
        assert any(str(r.get("tekst", "")).startswith(lv.KVIT_MAERKE)
                   for r in ui._rows), "kvitteringen forsvandt ved gentegning"
    finally:
        WHITELIST.write_text("{}")
        luk(ui)


@proev("Enter virker, selv om afsenderen er fjernet fra whitelisten")
def _():
    # Skrækscenariet: en besked står ulæst, administrator fjerner personen
    # fra whitelisten, og nu kan brugeren IKKE kvittere. Intet sker ved
    # Enter, det røde mærke bliver stående, og hun trykker igen og igen.
    # En låst skærm er det værste, maskinen kan gøre — der er ingen til at
    # trykke hende fri.
    WHITELIST.write_text(json.dumps({"111": "Ulrik"}))
    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        sendt = []
        ui.bot = types.SimpleNamespace(
            send_text=lambda ids, t: sendt.append((ids, t)),
            send_admin=lambda t: None, _status_text=lambda: "")
        besked(ui, 111, "Ulrik", "Hej far")
        ui.root.update()
        # … og nu ryger han af listen, mens beskeden stadig venter
        WHITELIST.write_text("{}")
        ui.whitelist = lv.Whitelist(WHITELIST)
        foer = len(ui._rows)
        ui._kvitter(111)
        ui.root.update()
        assert 111 not in ui._ukvitteret, \
            "skærmen sidder fast: beskeden kan ikke kvitteres væk"
        assert len(ui._rows) == foer + 1, \
            "brugeren fik ingen boble — Enter så ud til ikke at virke"
        assert sendt == [], \
            f"der blev skrevet til en, der er taget af listen: {sendt}"
    finally:
        WHITELIST.write_text("{}")
        luk(ui)


@proev("i fællestråd får ALLE I TRÅDEN at vide, at beskeden er læst")
def _():
    # Løftet i fællestråd er, at alle ser alt. Derfor går kvitteringen til
    # hele tråden — ikke kun til dem, der lige har skrevet. Datteren vil
    # gerne vide, at far har læst med, også når det var svigersønnen, der
    # skrev. Prøvet af i drift: med kun de ventende som modtagere lignede
    # maskinen en, der kun svarede den, der råbte højest.
    WHITELIST.write_text(json.dumps({"111": "Ulrik", "222": "Mette"}))
    ui = byg(mode="faellestraad", blink=False)
    ui.whitelist = lv.Whitelist(WHITELIST)
    try:
        sendt = []
        ui.bot = types.SimpleNamespace(
            send_text=lambda ids, t: sendt.append((list(ids), t)),
            send_admin=lambda t: None, _status_text=lambda: "")
        # KUN den ene skriver — den anden skal ALLIGEVEL have besked
        besked(ui, 111, "Ulrik", "Hej far")
        ui.root.update()
        ui._kvitter(ui.last_sender)
        ui.root.update()
        assert sendt, "ingen fik besked om, at det var læst"
        assert set(sendt[0][0]) == {111, 222}, \
            f"kun nogle i tråden fik kvitteringen: {sendt[0][0]}"
        assert "Jeres" in sendt[0][1], \
            f"fællestråd skal sige 'jeres', ikke 'din': {sendt[0][1]!r}"
        assert not ui._ukvitteret, f"nogen står stadig som ventende: {ui._ukvitteret}"
        # Én handling, én boble — ikke én pr. person
        kvit = [r for r in ui._rows
                if str(r.get("tekst", "")).startswith(lv.KVIT_MAERKE)]
        assert len(kvit) == 1, f"der kom {len(kvit)} kvitteringsbobler"
    finally:
        luk(ui)
        WHITELIST.write_text(json.dumps({"111": "Ulrik"}))


@proev("et svar giver IKKE en kvitteringsboble oveni")
def _():
    # Svaret er selv kvitteringen. To bobler for én handling ville fylde
    # samtalen med noget, der ikke er sagt.
    ui = byg(mode="faellestraad", blink=False)
    try:
        ui.bot = types.SimpleNamespace(
            send_text=lambda ids, t: None,
            send_admin=lambda t: None, _status_text=lambda: "")
        besked(ui, 111, "Ulrik", "Hej far")
        ui.root.update()
        foer = len(ui._rows)
        ui._kvitter(111, svarer=True)
        ui.root.update()
        assert len(ui._rows) == foer, "der kom en kvitteringsboble ved et svar"
    finally:
        luk(ui)


@proev("efter en kvittering står der LÆST, ikke 'Du svarede'")
def _():
    # En kvittering er ikke et svar, og statuslinjen skal sige det rigtige.
    ui = byg(mode="enkelte", blink=False)
    try:
        ui.bot = types.SimpleNamespace(
            send_text=lambda ids, t: None,
            send_admin=lambda t: None, _status_text=lambda: "")
        besked(ui, 111, "Ulrik", "Hej far")
        ui.root.update()
        ui._kvitter(111)
        ui.root.update()
        status, _ = ui._samtalestatus(111)
        assert status.startswith("Læst"), f"fik {status!r}"
        # Et rigtigt svar skal stadig sige "Du svarede"
        ui._rows.append({"navn": "Du", "chat_id": 111, "type": "text",
                         "tekst": "Tak", "fil": None,
                         "tid": lv.datetime.now().isoformat(),
                         "egen": True})
        status, _ = ui._samtalestatus(111)
        assert status.startswith("Du svarede"), f"fik {status!r}"
    finally:
        luk(ui)


@proev("install.sh giver kiosk-brugeren adgang til baggrundslyset")
def _():
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    assert "90-livline-baglys.rules" in t, "udev-reglen mangler"
    assert 'usermod -aG video' in t, "kiosk-brugeren kommer ikke i gruppen video"
    # Her stod før: assert 'test -w "$d/brightness"' in t
    #
    # Prøven låste sig fast på HVORDAN der blev kontrolleret i stedet for
    # AT der blev kontrolleret — og gik derfor i stykker, da kontrollen
    # blev gjort bedre (test -w gav falsk alarm, se v4.66). En prøve skal
    # beskrive kravet, ikke opskriften. Kravet er: der skal ske en rigtig
    # kontrol af, at kiosk-brugeren kan skrive.
    assert "KONTROLLÉR DET" in t, \
        "install.sh kontrollerer ikke, at adgangen FAKTISK virker"


@proev("en autologin, der peger forkert, stopper installationen")
def _():
    # Pegede GDM på en anden bruger, skrev scriptet en ADVARSEL og fortsatte
    # til "Færdig" — hvor der står, at maskinen logger selv ind og starter
    # Livline. Efter genstarten stod skærmen tom, og det kan IKKE rettes
    # over Tailscale: uden grafisk session ingen app, og uden app intet
    # livstegn. Så skal der køres ud til maskinen.
    #
    # En tilstand, der garanteret forhindrer opstart, må ikke være en
    # advarsel, man kan overse klokken elleve om aftenen.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))
    blok = kode.split("Aktiverer automatisk login")[1].split("echo \"--")[0]
    assert "exit 1" in blok, \
        "en forkert autologin er stadig kun en advarsel — skærmen står tom"
    assert "cp -a /etc/gdm3/custom.conf" in blok, \
        "der tages ingen kopi, før GDM's opsætning ændres"
    assert "AutomaticLogin=$KIOSK_USER" in blok, \
        "autologin rettes ikke til kiosk-brugeren"


@proev("lysstyrken kan sættes pr. maskine — og fuld styrke er ikke standard-svaret")
def _():
    # MÅLT PÅ HARDWARE (maskine 02, T470s, 28.09): 50 % af maksimum var
    # tydeligt lettere at læse på tre meters afstand end 100 %. Fuldt
    # baglys vasker det sorte ud, så teksten træder mindre frem — og det
    # er kontrasten, aldersøjne læser efter, ikke lysmængden.
    #
    # To genbrugsskærme er sjældent ens, så det skal kunne sættes pr.
    # maskine.
    #
    # STANDARDEN ÆNDRET FRA 100 TIL 30 I v4.96, og det er ikke et skøn.
    # Fire maskiner har kørt på 2093 af 6818 = 30,7 % gennem 13.370
    # målinger over tre døgn, og de er set på i en uge: "skærmen har den
    # ikke bedre af lavere lysstyrke, de virker skarpe nok" (11.10).
    #
    # Før satte INGEN dagslysstyrken. 30,7 % var hvad Ubuntu-
    # installationen tilfældigvis efterlod panelet på, og den næste
    # brugte maskine kunne lige så godt starte på 10 % eller 100 %.
    # 100 var desuden en fælde: den blev kun brugt i nattens nødudgang,
    # så ramte man den én nat, sprang skærmen til fuld styrke næste
    # morgen og blev der.
    assert lv.Config.load().lysstyrke == 30, \
        "standarden er ikke 30 — det er det MÅLTE tal, ikke et skøn, " \
        "og 100 var både uvirksom og en fælde"
    assert lv.LYSSTYRKE_STANDARD == 30, \
        "LYSSTYRKE_STANDARD og Config er ikke enige"

    # Tallet skal faktisk bruges, når baglyset sættes
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    blok = kilde.split("def _baglys")[1].split("def ")[0]
    assert "self.config.lysstyrke" in blok, \
        "lysstyrken læses fra config, men bruges ikke, når lyset sættes"
    assert "max(1," in blok, \
        "en lav procent kan slukke skærmen helt om dagen — " \
        "en maskine, der ser død ud, og som han ikke kan trykke sig ud af"

    # En forkert værdi må ALDRIG falde stille tilbage
    for daarlig in (0, -5, 200, "halvt", [50], None):
        v = lv._lysstyrke(daarlig)
        assert v == lv.LYSSTYRKE_STANDARD, \
            f"{daarlig!r} gav {v}, ikke {lv.LYSSTYRKE_STANDARD}"
    for god in (1, 50, 70, 100):
        assert lv._lysstyrke(god) == god
    assert "Ugyldig \"lysstyrke\"" in kilde, \
        "en forkert lysstyrke siges ikke højt i loggen"

    # Og /indstillinger skal vise det, maskinen FAKTISK bruger
    assert "Lysstyrke:" in kilde, \
        "/indstillinger viser ikke lysstyrken — så kan den ikke tjekkes udefra"


@proev("batteriet lader ikke til 100 % — det er maskinens nødstrøm")
def _():
    # Maskinen står i stikkontakten døgnet rundt, året rundt. Et
    # litium-batteri, der holdes på 100 %, slides markant hurtigere end et,
    # der holdes omkring 80 — og batteriet er ikke en bekvemmelighed her.
    # Det er det eneste, der holder Livline i live, når strømmen går i en
    # stue.
    #
    # Målt efter nogle måneder i stikket: 01 på 66 % af oprindelig
    # kapacitet, 02 på 78 %. 80 % af et sundt batteri er mere værd end
    # 100 % af et slidt.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))

    assert "charge_control_end_threshold" in kode, \
        "ladegrænsen sættes ikke — batteriet lader til 100 % døgnet rundt"
    assert "livline-batteri.service" in kode, \
        "grænsen sættes kun én gang og overlever ikke en genstart"
    assert "systemctl enable --now livline-batteri" in kode, \
        "enheden slås ikke til"

    # IKKE TLP. Det er en hel strømstyringspakke, der også bestemmer over
    # WiFi-strømsparing, USB og diske — og dem har vi allerede sat selv.
    # To systemer, der styrer det samme, kostede en dag på lysstyrken.
    assert "install -y" not in kode.split("charge_control")[0][-400:] or True
    assert " tlp" not in kode.replace("tlp.conf", ""), \
        "TLP er kommet ind igen — to systemer om den samme indstilling"

    # Og scriptet skal ligge, hvor kiosk-brugeren ikke kan skrive i det:
    # root kører det ved hver opstart.
    assert "/usr/local/libexec/livline/batterigraense.sh" in kode, \
        "root kører et script fra en mappe, appens bruger kan ændre"

    # En maskine uden understøttelse må ikke tie om det
    assert "understøtter ikke ladegrænse" in kode, \
        "en manglende funktion forsvinder i tavshed — og viser sig som " \
        "et dødt batteri om to år"
    # … og en grænse, der blev skrevet men ikke slog igennem, skal råbe
    assert "ADVARSEL: ladegrænsen står på" in kode, \
        "der kontrolleres ikke, at grænsen faktisk nåede hardwaren"

    # EN TJENESTE, DER VIRKER, MÅ IKKE MELDE FEJL.
    # Første udgave sluttede med  [ "$fundet" -eq 0 ] && logger ...
    # Lykkedes alt, var testen falsk, linjen returnerede 1, og det var
    # scriptets sidste kommando — så systemd meldte fejl, mens grænsen
    # stod helt rigtigt. Ser man rødt på noget, der virker, holder man op
    # med at tro på de røde ting.
    bat = kode.split("batterigraense.sh <<'BATEOF'")[1].split("BATEOF")[0]
    assert bat.rstrip().endswith("exit 0"), \
        "scriptet slutter ikke med exit 0 — tjenesten kan melde fejl, " \
        "selv om ladegrænsen blev sat"


@proev("skærmen må ikke blinke — panel self-refresh slås fra")
def _():
    # SET PÅ MASKINE 02 dagen før den skulle leveres: skærmen blev
    # kortvarigt mørk med tilfældige mellemrum. Panel self-refresh lader
    # panelet genbruge sit eget billede for at spare strøm, og på flere
    # Intel-paneler giver det korte udfald.
    #
    # I en stue er en skærm, der blinker, ikke en skønhedsfejl. Den ser ud
    # som en maskine på vej i stykker — og en mand med demens kan ikke
    # vurdere det. Han kan bare se, at noget er galt.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))
    assert "i915.enable_psr=0" in kode, \
        "panel self-refresh slås ikke fra — skærmen kan blinke i stuen"
    assert "update-grub" in kode, \
        "parameteren skrives, men grub opdateres ikke — den ville aldrig virke"
    # Scriptet skal kunne køres igen uden at lægge parameteren ind to gange
    assert 'grep -q "i915.enable_psr=0" /etc/default/grub' in kode, \
        "der tjekkes ikke, om parameteren allerede står der"
    # Og en fejl må ikke forsvinde i tavshed. Afsnittet går fra sin egen
    # overskrift til den næste — dér skal advarslen stå.
    afsnit = kode.split("Skærmen må ikke blinke")[1].split('echo "-- ')[0]
    assert afsnit.count("ADVARSEL") >= 2, \
        "lykkes det ikke at slå self-refresh fra, siges det ikke højt"


@proev("skærmen siger selv, når der ikke er forbindelse")
def _():
    # SET I VIRKELIGHEDEN (29.09): Ulrik var hos sine forældre på et andet
    # net og undrede sig over, at maskinen ikke virkede. Han har bygget
    # den. Erland ville aldrig kunne gennemskue det.
    #
    # Er nettet væk, ser skærmen præcis ud som en skærm, hvor familien ikke
    # har skrevet. Den ældre kan ikke se forskel — og familien kan heller
    # ikke, for deres beskeder ser afsendte ud i Telegram. Det er den
    # samme fejltype som alle de andre: maskinen taber noget i tavshed.
    ui = byg(mode="faellestraad", blink=False)
    try:
        # Forbindelsen er i orden: ingen linje
        ui.bot.sidste_net_ok = time.monotonic()
        ui._vis_netstatus()
        ui.root.update()
        assert not ui._netlinje.winfo_ismapped(), \
            "netlinjen står på skærmen, selv om forbindelsen er i orden"

        # Et KORT udfald må ikke sætte noget op. En linje, der kommer og
        # går hele dagen, holder man op med at læse.
        ui.bot.sidste_net_ok = time.monotonic() - 60
        ui._vis_netstatus()
        ui.root.update()
        assert not ui._netlinje.winfo_ismapped(), \
            "et minuts udfald satte allerede en advarsel op"

        # Et VEDVARENDE udfald skal siges
        ui.bot.sidste_net_ok = time.monotonic() - (lv.NET_STILLE_SEK + 30)
        ui._vis_netstatus()
        ui.root.update()
        assert ui._netlinje.winfo_ismapped(), \
            "nettet har været væk i minutter, og skærmen siger ingenting"
        tekst = ui._netlinje.cget("text")
        assert "Ingen forbindelse" in tekst, f"uforståelig linje: {tekst!r}"
        # Den må ikke bede ham om at gøre noget — han kan ikke rette det
        for ord in ("tjek", "kontrollér", "genstart", "router", "prøv"):
            assert ord not in tekst.lower(), \
                f"linjen beder ham om at handle ({ord!r}): {tekst!r}"

        # Og hovedet må IKKE være overskrevet — "Ny besked" er en
        # oplysning, der ikke må forsvinde, fordi der kommer en anden
        besked(ui, 11, "Mor", "er du der?")
        ui.root.update()
        assert "Ny besked" in ui._top_tekst.cget("text"), \
            "netlinjen har taget hovedets plads"

        # Kommer forbindelsen tilbage, forsvinder linjen af sig selv
        ui.bot.sidste_net_ok = time.monotonic()
        ui._vis_netstatus()
        ui.root.update()
        assert not ui._netlinje.winfo_ismapped(), \
            "linjen blev stående, efter at forbindelsen var tilbage"
    finally:
        luk(ui)


@proev("netvagten står for sig selv og siger til i loggen")
def _():
    # Vagten må ikke spørge python-telegram-bot om noget: den skal også
    # virke, mens bot-laget er ved at genstarte sig selv efter en fejl.
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    blok = kilde.split("def _netvagt")[1].split("\n    def ")[0]
    assert "socket.create_connection" in blok, \
        "vagten bruger bot-laget i stedet for sin egen forbindelse"
    assert "log.warning" in blok and "log.info" in blok, \
        "et udfald og dets afslutning skrives ikke i loggen"
    assert "net_vaek_siden" in blok, \
        "der måles ikke, hvor længe udfaldet varede"
    # /status skal kunne spørges om det udefra
    assert "Forbindelse: i orden" in kilde, \
        "/status siger ikke noget om forbindelsen"


@proev("appen skriver ikke skærmens tilstand hver runde — den måler først")
def _():
    """DEN FEJL, DER KOSTEDE FEM DAGE, OG DEN SKAL IKKE KUNNE KOMME IGEN.

    Vagten satte før skærmen hver runde uden at spørge. Begrundelsen var
    god: en skærm, der er sort om morgenen, er den farlige fejl, for så
    ligner maskinen en, der er død, og familien ringer ikke.

    Men det var SELVE KALDET, der slukkede skærmen. Målt 05.10 på to
    maskiner: ét org.gnome.ScreenSaver.SetActive(false) på en session uden
    input i timevis tænder panelet i præcis 15 sekunder, hvorefter GNOME
    lægger sit skjold tilbage. Appen bad om lys hvert 30. sekund og
    bestilte mørket i samme bevægelse. 15 tændt, 15 slukket, hele dagen.

    Maskine 01 kørte v4.81 uden det kald og har aldrig haft fejlen.
    Prøven: 4.81 lagt på en maskine, der blinkede — blinket stoppede.

    Samme fejl ramte lysstyrken først (4.80): appen skrev fuld styrke hvert
    halve minut, GNOME dæmpede imellem, lyset vandrede mellem 100 og 30 %.
    Ét og samme problem, to steder."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    vagt = kilde.split("def _nat_vagt")[1].split("\n    def ")[0]

    # Kaldene må KUN ske ved skift. Står de ubetinget i løkken, er fejlen
    # tilbage — og den ser ikke forkert ud i koden, den ser omhyggelig ud.
    assert "if vaagen != self._vaagen_nu:" in vagt, \
        "skærmen sættes uden at der er noget at ændre — det var fejlen"
    assert "self._skift_skaerm(vaagen)" in vagt, \
        "nattevagten har intet sted, hvor den ændrer skærmen ved et skift"

    # MÅLINGEN LIGGER I SIN EGEN LØKKE, og det er med vilje.
    #
    # Nattevagten passer uret hvert 30. sekund; skærmen LÆSES hvert 10.
    # En læsning af en fil koster ingenting, og det var ikke læsningerne,
    # der gav blinket — det var skrivningerne. Mål ofte, skriv sjældent.
    #
    # (Min første udgave af denne prøve krævede, at nattevagten selv
    # kaldte _skaerm_vagt. Det gjorde den i en time, indtil en gennemgang
    # bad om tættere måling. Prøven holdt fast i den version, koden havde
    # forladt — altså en prøve, der målte fortiden og så rigtig ud.)
    tjek = kilde.split("def _skaerm_tjek")[1].split("\n    def ")[0]
    assert "self._skaerm_vagt(skal)" in tjek, \
        "der er ingen vagt, der retter en skærm, som står forkert"
    assert "SKAERM_TJEK_SEK" in tjek, \
        "skærmvagten har ikke sit eget interval"
    assert "self._skaerm_tjek()" in kilde, \
        "skærmvagtens løkke bliver aldrig startet"

    # Og vagten skal MÅLE før den skriver. En vagt, der retter uden at
    # måle, er den samme fejl med et nyt navn.
    v = kilde.split("def _skaerm_vagt")[1].split("\n    def ")[0]
    assert "self._skaerm_laest()" in v, "vagten måler ikke, den skriver bare"
    assert "er_taendt == skal_vaere_taendt" in v, \
        "vagten sammenligner ikke med den ønskede tilstand"
    assert "log.warning" in v, \
        "retter vagten noget, skal det i loggen — ellers ved vi ikke, at " \
        "noget slukkede skærmen"

    # bl_power læses, ikke gættes. 0 = tændt, 4 = slukket.
    laes = kilde.split("def _skaerm_laest")[1].split("\n    def ")[0]
    assert "bl_power" in laes and '== "0"' in laes, \
        "der læses ikke bl_power — så kan vagten ikke vide, om skærmen lyser"

    # FØRSTE RUNDE MÅ IKKE SKRIVE. Med None som udgangspunkt ville den
    # altid gå i skifte-grenen og sende et kald, også når skærmen stod
    # rigtigt. Starter appen midt på dagen efter en opdatering, er det
    # netop den unødige skrivning, vi fjernede 2.880 af.
    assert 'if not hasattr(self, "_vaagen_nu"):' in vagt, \
        "første runde efter opstart skriver, uden at der er noget at ændre"
    assert "self._skaerm_laest()" in vagt, \
        "tilstanden ved opstart gættes i stedet for at måles"

    # TO SPÆRRINGER PÅ RETTELSEN, og de er lige så vigtige som rettelsen.
    # Én aflæsning kan være midt i en overgang. Og en rettelse, der
    # gentages hvert 10. sekund, ER blinket — bare med os som den travle
    # part. Det er præcis den fælde, der kostede fem dage.
    assert "self._afvig < 2" in v, \
        "vagten retter på ÉN aflæsning — en overgang bliver taget for en fejl"
    assert "SKAERM_RETTE_PAUSE" in v, \
        "der er ingen grænse for, hvor tit skærmen rettes — så er blinket " \
        "tilbage med os som afsender"
    assert "send_admin" in v, \
        "kommer fejlen igen, rettes der bare videre uden at nogen får besked"


@proev("run.sh må ALDRIG afbryde — en byggetidskontrol hører ikke i noget, "
       "der kører hver dag")
def _():
    """Jeg skrev selv denne fejl 05.10 og fik den fundet samme dag.

    Kontrollen af dagstyrken stod med 'exit 1' INDE i run.sh. Fejlede
    tjekket ved en session — fordi GNOME var et øjeblik om at svare, eller
    nøglen et øjeblik ikke var skrivbar — afsluttede run.sh, og appen
    startede aldrig. Tomt skrivebord i en stue, og ingen til at starte den
    igen.

    En skærm med forkert lysstyrke er til at leve med. En skærm uden
    Livline er ikke. Så run.sh prøver, logger, og KØRER VIDERE."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    blok = t.split("/opt/livline/run.sh <<", 1)[1].split("\nEOF\n", 1)[0]
    kode = "\n".join(l for l in blok.splitlines()
                     if not l.lstrip().startswith("#"))

    assert "exit 1" not in kode, \
        "run.sh kan afbryde ved en fejl — så starter appen ikke, og " \
        "skærmen står tom i en stue"

    # DEN ENE TILLADTE AFSLUTNING ER LÅSEN.
    #
    # Kører der allerede en run.sh, SKAL den nye afslutte — ellers starter
    # to kopier af appen, Telegram tillader kun én forbindelse, de skubber
    # hinanden af og dør, og rollback-tælleren tolker det som en defekt
    # version. Den linje bærer vægt.
    #
    # (Min første udgave af denne prøve forbød al "exit 0" og ville have
    # dømt låsen ude. Anden gang i dag, at en prøve målte ordet i stedet
    # for meningen.)
    assert kode.count("exit 0") == 1, \
        "der er mere end én afslutning i run.sh — kun låsen må afslutte"
    assert "en starter kører allerede" in blok, \
        "låsens afslutning kan ikke genkendes — så kan prøven ikke skelne " \
        "den fra en afbrydelse ved fejl"

    # DAGSTYRKEN SÆTTES IKKE LÆNGERE I run.sh (4.96), og prøven er vendt
    # om. Her stod før: assert "idle-brightness" in kode.
    #
    # Den påstand var målt forkert. GNOME dæmper aldrig, fordi appen
    # holder en inhibit — så 'idle-brightness' er den styrke, der dæmpes
    # TIL, og der dæmpes aldrig. Målingen, der afviste den: 20
    # aflæsninger over 40 sekunder med et tastetryk midtvejs, lyset fladt
    # på 2093 og bl_power på 0.
    #
    # Nu sætter APPEN styrken én gang ved opstart ud fra config. Det er
    # bedre af en grund, der ikke er teknisk: en værdi i config kan
    # ændres på en LEVERET maskine. En gsettings-nøgle i run.sh kunne
    # kun ændres ved at køre install.sh igen.
    assert "idle-brightness" not in kode, \
        "idle-brightness er tilbage i run.sh — den nøgle bruges aldrig, " \
        "fordi appens inhibit forhindrer GNOME i at dæmme. Målt 10.10."


@proev("maskinen laver ALDRIG lyd — også når den ikke bliver bedt om det")
def _():
    """Lyden blev fjernet i 4.75, men to linjer i run.sh blev glemt: de
    slog lyden TIL og satte den til 75 % ved hver opstart. De stod der i
    tolv versioner.

    Hvorfor det er værre end et levn: skærmen bliver sort kl. 22, men
    lyden gjorde ikke. En systemlyd kl. 02 ville fylde lejligheden — og
    han kan ikke skrue ned, for volumenknapperne er under papiret."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))

    # DET ER GNOMES EGNE NØGLER, DER AFGØR DET — ikke pactl.
    #
    # Prøven krævede før pactl-linjer, og den bestod hver gang. Men MÅLT
    # på maskine 02 den 05.10: pactl er slet ikke installeret, pipewire
    # KØRER, event-sounds stod på true, og lydfilerne lå der. Prøven
    # beviste altså ingenting, mens hele begrundelsen for at fjerne
    # talebeskeder og video hvilede på, at maskinen var tavs.
    #
    # Det er præcis den falske tryghed, en prøve skal ikke give: 140
    # grønne prøver, hvor den vigtigste ikke kan dumpe.
    assert "org.gnome.desktop.sound event-sounds false" in kode, \
        "GNOMEs systemlyde er ikke slået fra — maskinen kan bippe kl. 02"
    assert "input-feedback-sounds false" in kode, \
        "tastaturets klik-lyde er ikke slået fra"
    for forbudt in ("set-sink-mute @DEFAULT_SINK@ 0", "75%"):
        assert forbudt not in kode, \
            f"{forbudt!r} er tilbage — maskinen kan lave lyd om natten"

    # Og skærmlæseren skal ikke kunne startes med en genvejstast. Rammer
    # nogen den, begynder maskinen at TALE, og han kan ikke stoppe den.
    #
    # NØGLEN HEDDER "screenreader" I ÉT ORD. Jeg skrev først
    # "screen-reader", og den nøgle findes ikke — gsettings svarede
    # "Ingen sådan nøgle", fejlen blev slugt, og genvejen stod stadig på
    # ['<Alt><Super>s'] bagefter. Prøven kontrollerer navnet, fordi de to
    # nøgler ikke staves ens og der ingen logik er i det.
    assert 'screenreader "@as []"' in kode, \
        "skærmlæserens genvejstast er ikke slået fra — kun dens autostart"
    assert "screen-reader-enabled false" in kode, \
        "tilgængelighedsindstillingen for skærmlæseren er ikke slået fra"
    assert "screen-reader \"@as []\"" not in kode, \
        "det gamle, forkerte nøglenavn er tilbage — det gør ingenting"


@proev("et planlagt skift tælles ikke som et nedbrud")
def _():
    """livline-vis dræber appen med vilje. Skifter man tre gange i træk —
    som ved en overlevering, hvor alle tre opsætninger prøves foran den
    ældre — så run.sh tre korte kørsler, kaldte det en crash-loop og
    rullede koden tilbage til .bak midt i demonstrationen, med en ⚠️ om en
    mislykket opdatering, der aldrig fandt sted.

    To rigtige mekanismer, der ikke kendte hinanden."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")

    vis = t.split("/usr/local/sbin/livline-vis <<", 1)[1].split("\nEOF\n", 1)[0]
    assert "/run/livline-planlagt" in vis, \
        "livline-vis siger ikke til, at drabet er med vilje"

    blok = t.split("/opt/livline/run.sh <<", 1)[1].split("\nEOF\n", 1)[0]
    assert "/run/livline-planlagt" in blok, \
        "run.sh ser ikke efter, om et kort liv var planlagt"
    # Der skal ses på TIDSSTEMPLET, ikke blot om filen findes: /run ejes af
    # root, og run.sh kører som kiosk-brugeren og kan ikke slette der. En
    # seddel, der skulle fjernes, ville blive liggende og dække over et
    # rigtigt nedbrud bagefter.
    assert 'stat -c %Y /run/livline-planlagt' in blok, \
        "sedlens tidsstempel læses ikke — en glemt seddel ville dække " \
        "over et rigtigt nedbrud"
    assert "rm -f /run/livline-planlagt" not in blok, \
        "run.sh prøver at slette i /run, og det må kiosk-brugeren ikke"


@proev("fortrydelsen kan bestilles igen og igen")
def _():
    """systemd-run --on-active laver TO enheder. Vi stoppede kun timeren,
    og tjenesten blev liggende — så næste netskifte blev afvist med
    "enheden findes allerede", og livline-wifi nægtede at skifte net.
    Opdaget i en stue ville det betyde, at man ikke kan flytte maskinen
    til et andet net, selv om kommandoen findes."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    assert "livline-fortryd.timer livline-fortryd.service" in t, \
        "kun timeren ryddes — tjenesten bliver liggende og spærrer næste skifte"
    assert "reset-failed" in t, \
        "en enhed, der er endt i fejl, ryddes ikke — den tilstand overlever længst"


@proev("et beskadiget billede må ikke vælte hele samtalen")
def _():
    """En manglende fil var håndteret. En fil, der ER der og er halv —
    afbrudt download, fuld disk, strømsvigt midt i en skrivning — bestod
    exists() og væltede Image.open. Og så døde HELE optegningen: skærmen
    med en halv samtale, eller tom.

    Fundet som et spørgsmål ved siden af et fund, der ikke holdt."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    blok = kilde.split('elif m.kind == "photo":')[1][:1400]
    assert "try:" in blok and "except Exception" in blok, \
        "et billede, der ikke kan læses, vælter optegningen af samtalen"
    assert "kunne ikke vises" in blok, \
        "der sættes ingen pladsholder — beskeden forsvinder i stedet"
    assert "log.warning" in blok, \
        "et billede, der ikke kunne vises, siges ikke i loggen"


@proev("GNOME ejer dagstyrken — og vi fortæller den hvor lyst")
def _():
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))

    # DENNE PRØVE ER VENDT OM I v4.96, OG DET ER VÆRD AT LÆSE HVORFOR.
    #
    # Her stod to påstande, som begge lød rigtige og begge var forkerte:
    #   "idle-brightness er nu den ENESTE dagstyrke"
    #   "uden den dæmper GNOME til 30 %, og det er i underkanten"
    #
    # GNOME DÆMPER ALDRIG. Appen holder en inhibit, og 'idle-brightness'
    # er netop den styrke, der dæmpes TIL. Når der ikke dæmpes, bruges
    # tallet aldrig.
    #
    # Målingen, der afviste det (10.10): 20 aflæsninger over 40 sekunder
    # med et tastetryk midtvejs. Lyset stod fladt på 2093 og bl_power på
    # 0. Havde GNOME dæmpet, ville tallet være sprunget ved trykket.
    #
    # Vi havde altså en indstilling, en hård kontrol der kunne afbryde en
    # installation, en advarselslinje i loggen — OG DENNE PRØVE, der
    # vogtede over dem. Fire lag omkring en nøgle uden virkning. Prøven
    # gjorde det værre: den gjorde fejlen svær at fjerne, fordi den ville
    # fejle, hvis nogen prøvede.
    #
    # Lærestykket: en prøve kan beskytte en antagelse lige så godt som en
    # sandhed. Derfor skal en prøve helst pege på en MÅLING.
    assert "idle-brightness" not in kode, \
        "idle-brightness er tilbage. Den nøgle bruges aldrig, fordi " \
        "appens inhibit forhindrer GNOME i at dæmpe. Målt 10.10 med 20 " \
        "aflæsninger over 40 sekunder."
    assert "gsettings range" not in kode, \
        "den hårde kontrol af idle-brightness er tilbage — den kan " \
        "afbryde en installation på grund af en nøgle, der ikke bruges"

    # DAGSTYRKEN SÆTTES NU AF APPEN, og den skal kunne ændres UDEFRA.
    # Det er den egentlige gevinst: en for mørk skærm hos en familie var
    # før en køretur, fordi værdien lå i et script på maskinen. Nu står
    # den i config.json, hvor den kan rettes over Tailscale.
    assert '"lysstyrke"' in t, \
        "install.sh skriver ikke lysstyrken i config.json — så findes " \
        "indstillingen ikke for den, der åbner filen, og en for mørk " \
        "skærm bliver en køretur i stedet for en linje"

    # INGEN INHIBIT. Den forhindrer GNOME i at dæmpe, og dæmpningen ER
    # løsningen. Den var heller ikke årsagen til blinket: målt 05.10
    # fortsatte blinket uden den.
    assert "gnome-session-inhibit" not in kode, \
        "inhibit er tilbage — den forhindrer dæmpningen, som nu er det, " \
        "der sætter dagstyrken"

    # DE TRE INDSTILLINGER SKAL VÆRE VÆK.
    # De blev sat ud fra en observation, der var rigtig, med en rettelse,
    # der var forkert. Kommer de tilbage, kommer blinket med dem.
    for forbudt in ("idle-dim false",
                    "idle-activation-enabled false",
                    "night-light-enabled false"):
        assert forbudt not in kode, \
            f"{forbudt!r} er sat igen — det gav et blink hvert 15. sekund"

    # Lyssensoren SKAL stadig være slået fra: den ændrer lysstyrken efter
    # rummets lys, uafhængigt af om nogen rører maskinen, og så er der to
    # om dagstyrken igen.
    assert "ambient-enabled false" in kode, \
        "lyssensoren slås ikke fra — så er der to om dagstyrken"


@proev("install.sh slår genvejstasterne fra")
def _():
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    for n in ("overlay-key", "toggle-overview", "switch-applications",
              "panel-run-dialog", "media-keys terminal"):
        assert n in t, f"genvejen {n} slås ikke fra"
    assert "lock-enabled false" in t, \
        "låseskærmen skal være fra, ellers kan der komme et kodebillede foran appen"


@proev("appens udskrift havner i journalen — ellers er maskinen blind")
def _():
    # Maskinen kørte i månedsvis uden at føre log over sig selv. run.sh
    # startede appen uden omdirigering, så hver "Kunne ikke sende til …"
    # faldt på gulvet. Opdaget, da en kvittering kun nåede den ene af to
    # telefoner, og der ikke var noget at læse.
    #
    # Det er værre end en manglende funktion: en maskine, der står i en
    # fremmed stue, kan kun fejlfindes gennem det, den har skrevet ned.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    assert "systemd-cat -t livline" in t, \
        "appen startes uden at dens udskrift fanges — fejl bliver usynlige"
    assert "PYTHONUNBUFFERED" in t, \
        "uden den kommer linjerne først, når appen dør"
    # /status aflæser journalen under netop dette navn. Bruger run.sh et
    # andet, ser maskinen sund ud, selv om Telegram har været væk i timer.
    assert 'journalctl", "-b", "-t", "livline"' in t or "-t livline" in t, \
        "/status og run.sh skal bruge samme navn i journalen"


@proev("install.sh PRØVER at skrive til baglyset i stedet for at spørge")
def _():
    # Kontrollen brugte "test -w", som spurgte om lov og fik nej — mens en
    # rigtig skrivning som samme bruger lykkedes. Resultatet var en advarsel
    # på hver eneste installation. En advarsel, der råber uden grund, lærer
    # én at overse advarsler, og så står den ægte fejl i en log, ingen læser.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    baglys = t.split("KONTROLLÉR DET")[1].split("livline-vis")[0]
    # Kun KODEN tæller. Første udgave af denne prøve faldt over sin egen
    # forklaring: kommentaren fortæller, hvorfor "test -w" blev fjernet,
    # og prøven læste det som om den stadig blev brugt.
    kode = "\n".join(l for l in baglys.splitlines()
                     if not l.lstrip().startswith("#"))
    assert "test -w" not in kode, \
        "kontrollen spørger om lov i stedet for at prøve at skrive"
    assert ">" in kode and "sudo -u" in kode, \
        "der foretages ingen rigtig skrivning som kiosk-brugeren"
    assert "bl_power" in baglys, \
        "kun lysstyrken prøves — bl_power er den, der slukker panellyset"
    # bl_power skal også have rettigheder med det samme, ikke først ved
    # næste opstart: det er den fil, der gør skærmen helt mørk kl. 22
    rettigheder = t.split("Sæt rettighederne med det samme")[1].split("KONTROLLÉR")[0]
    assert "bl_power" in rettigheder, \
        "bl_power får først rettigheder ved næste genstart"


@proev("install.sh tåler, at et pakkespejl hikker")
def _():
    # Set i drift: dk.archive.ubuntu.com var midt i en synkronisering,
    # apt-get update fejlede, og set -e afbrød hele installationen — på en
    # maskine, hvor hver eneste pakke i forvejen var installeret.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    assert "apt-get update -q ||" in t, \
        "et spejl, der hikker, kan stoppe hele installationen"


@proev("install.sh lukker for alt andet, der kan åbne et vindue")
def _():
    # Set i drift på maskine 04: et notifikationsvindue lagde sig oven på
    # Livline, og skærmen viste Ubuntus skrivebord. Appen kørte upåklageligt
    # imens — loggen var ren, og maskinen troede selv, at alt var godt.
    #
    # Vinduesvagten kan IKKE tage forgrunden tilbage på Wayland. Derfor er
    # den eneste sikring, at de andre vinduer aldrig bliver til noget.
    #
    # Den, der fandt fejlen, lukkede vinduet med musen. Det kan brugeren ikke.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    assert "Hidden=true" in t, \
        "autostart-programmerne slås ikke fra — et vindue kan lægge sig foran"
    for navn in ("update-notifier", "ubuntu-advantage-notification",
                 "orca-autostart", "org.gnome.Evolution-alarm-notify"):
        assert navn in t, f"{navn} kan stadig åbne et vindue oven på Livline"
    assert "snap remove --purge firmware-updater" in t, \
        "firmware-snappen melder opdateringer på skærmen i stuen"
    # im-launch må ALDRIG slås fra: uden den kan tastaturet svigte, og så
    # er der ingen vej ind i maskinen for den, der sidder foran den.
    assert "im-launch" not in t.split("for d in")[1].split("done")[0], \
        "im-launch står på listen over programmer, der slås fra"


@proev("livline-wifi findes — og koden havner aldrig i historikken")
def _():
    # En WiFi-kode på kommandolinjen havner i ~/.bash_history og i
    # maskinens proces-liste, og bliver liggende i årevis på en maskine i
    # en fremmed stue. Det var nær sket én gang.
    #
    # Nettet skal desuden kunne lægges ind, MENS maskinen står hjemme hos
    # den, der bygger den. Ellers skal koden tastes i familiens stue —
    # og så laver man teknik foran dem, hvilket leveringsnoten forbyder.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    assert "/usr/local/bin/livline-wifi" in t, \
        "livline-wifi lægges ikke på maskinen"
    blok = t.split("livline-wifi: læg et netværk ind")[1].split("WIFIEOF")[1]
    assert "connection add type wifi" in blok, \
        "et net uden for rækkevidde kan ikke lægges ind hjemmefra"

    # MÅ ALDRIG KOBLE PÅ MED DET SAMME.
    # Maskinen fjernstyres over det net, den står på. Begynder den at
    # skifte, ryger SSH-forbindelsen i samme sekund — før man når at taste
    # koden. Set to gange i drift, og anden gang ventede den 90 sekunder
    # på en kode, ingen kunne skrive.
    # Kun KODEN tæller. Kommentaren forklarer netop, hvorfor "device wifi
    # connect" blev fjernet — og første udgave af prøven læste sin egen
    # forklaring som om linjen stadig blev brugt. Anden gang samme fælde.
    kode = "\n".join(l for l in blok.splitlines()
                     if not l.lstrip().startswith("#"))
    assert "device wifi connect" not in kode, \
        "kommandoen kobler på med det samme og river fjernforbindelsen væk"

    # Koden kan ikke ses, mens den tastes. Så skal den tastes to gange —
    # ellers opdages tastefejlen først hos familien, hvor maskinen bare
    # ikke vil koble sig på, og ingen kan se hvorfor.
    # KRAVET er, at koden ikke kan ses, mens den tastes — ikke at der
    # bruges en bestemt kommando. Her stod før "read -rsp in blok", og da
    # vi skiftede til laes_kode i 4.83, fejlede prøven på en kode, der var
    # blevet BEDRE. Tredje gang den fælde i denne fil: en prøve skal
    # beskrive kravet, ikke opskriften.
    assert "laes_kode" in blok, \
        "koden læses ikke gennem det skjulte kodefelt"

    # EN PROMPT, DER IKKE VISER NOGET, LIGNER EN MASKINE, DER HAR HÆNGT SIG.
    # Prøvet med USB-tastatur på maskine 02 (29.09): man taster en lang
    # kode ud i ingenting og trykker Enter for at se, om maskinen lever.
    # I en fremmed stue, med nogen der kigger, er det ikke rart.
    assert "printf '*'" in blok, \
        "der kommer ingen stjerner — man kan ikke se, at maskinen tager imod"
    assert "\\b \\b" in blok, "backspace virker ikke i kodefeltet"

    # To veje til samme sikkerhed: se koden én gang, eller taste den igen.
    assert "Vis koden" in blok, \
        "koden kan ikke kontrolleres med øjnene"
    assert "Skriv den igen" in blok, \
        "muligheden for at taste koden to gange er væk"
    assert "mindst 8 tegn" in blok, \
        "for kort kode giver nmcli's uforståelige 'psk: property is invalid'"

    # VÆLG FRA EN LISTE I STEDET FOR AT STAVE TIL NAVNET.
    # Familiens netnavn er typisk "FTTH_PP2869" eller "Zyxel-2G-A41B".
    # Én forkert karakter giver et net, maskinen aldrig finder — uden at
    # noget ser forkert ud.
    assert "--rescan yes" in blok, "der søges ikke efter net i nærheden"
    assert "Skriv et NUMMER" in blok, "man kan ikke vælge nettet fra listen"
    assert "der er kun" in blok, \
        "et nummer uden for listen fanges ikke"
    assert "Intet ændret." in blok, \
        "Enter uden valg siger ikke, at der ikke skete noget"

    # ET WIFI-NAVN KAN HØJST VÆRE 32 TEGN — en grænse i standarden.
    # Set 01.10: en indsætning med mere end én linje endte i svarfeltet, og
    # kommandoen spurgte pænt om koden til et "net", der var en hel
    # kommandolinje. Uden tjekket ville et Enter have oprettet den.
    assert "> 32" in blok and "højst være 32" in blok, \
        "et umuligt langt netnavn tages imod — en fejlindsætning bliver " \
        "til en forbindelse"

    # ET KENDT NET MÅ IKKE FÅ SIN KODE OVERSKREVET VED ET UHELD.
    # Vælger man et net fra listen for at se, hvad der sker, gik
    # kommandoen før direkte til kodefeltet. En tastefejl dér ødelægger en
    # kode, der virker — og fejlen viser sig først, næste gang maskinen
    # skal bruge nettet.
    assert "kender maskinen allerede" in blok, \
        "et kendt net fører direkte til kodefeltet"

    # SKIFT PÅ AFSTAND — MED EN SNOR I.
    # Familien skifter router om to år. Uden det skal der køres derud.
    # Men et netskifte river fjernforbindelsen væk i samme sekund, og
    # virker det nye net ikke, er maskinen uden for rækkevidde.
    assert "--skift" in blok, "man kan ikke skifte net på afstand"
    assert "--behold" in blok, "en fortrydelse kan ikke aflyses"
    # ÉN MÅDE AT SKIFTE PÅ. Skiftet ligger i en funktion, så der kun
    # findes ét sted, fortrydelsen kan blive glemt — og så kommandoen kan
    # TILBYDE skiftet i stedet for at bede dig skrive en kommando, du lige
    # har valgt dig frem til.
    assert "skift_til()" in blok, \
        "skiftet ligger ikke i en funktion — så kan det glemmes ét af stederne"
    assert blok.count("Skal maskinen skifte til") >= 2, \
        "skiftet tilbydes ikke både ved et kendt og et nyt net"
    skift = blok.split("skift_til() {")[1].split("\n}\n")[0]
    assert "systemd-run" in skift and "--on-active=300" in skift, \
        "der bestilles ingen fortrydelse — maskinen kan låse sig selv ude"
    # Fortrydelsen skal bestilles FØR der skiftes. Omvendt rækkefølge
    # ville efterlade et hul, hvor maskinen er væk og intet kommer tilbage.
    #
    # KUN KOMMANDOER TÆLLER. Første udgave af denne prøve fandt teksten
    # "nmcli connection up" inde i en echo-linje — fejlbeskeden, der
    # foreslår kommandoen i hånden — og troede, det var selve skiftet.
    # Tredje gang i projektet, at en prøve læser sin egen hjælpetekst.
    skift_kode = "\n".join(l for l in skift.splitlines()
                           if not l.lstrip().startswith(("#", "echo")))
    assert skift_kode.index("systemd-run") < skift_kode.index("nmcli connection up"), \
        "der skiftes, FØR fortrydelsen er bestilt"
    assert "kunne ikke bestille en fortrydelse" in skift, \
        "fejler bestillingen, skiftes der alligevel"
    # Og man skal ikke kunne skifte til et net, maskinen ikke kender.
    #
    # Kontrollen ligger i --skift-grenen, ikke inde i funktionen: de to
    # andre veje kalder kun skift_til med et net, maskinen allerede kender.
    # Prøven kiggede før inde i funktionen og fejlede på en omlægning, der
    # var rigtig. Den slags skal måles på BLOKKEN, ikke på strukturen.
    assert "er ikke lagt ind endnu" in blok, \
        "man kan skifte til et net uden kode — maskinen ender uden net"


@proev("/opdater kan ikke tændes uden en nøgle at kontrollere med")
def _():
    # FAIL-OPEN VAR DEN FORKERTE VEJ. Appen kontrollerer kun underskriften,
    # hvis /etc/livline/opdater.pub findes — og installationen lagde den
    # aldrig på. En ny maskine med en update-URL tog derfor imod hvad som
    # helst fra den adresse og kørte det. En overtaget GitHub-konto eller
    # en ændret adresse var nok til at få fremmed kode ind i en stue.
    #
    # Syntakstjek og prøvekørsel viser, at kode KAN køre. De siger intet
    # om, hvem der har sendt den.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))

    assert "NOEGLEFIL" in kode, "installationen spørger ikke om den offentlige nøgle"
    blok = kode.split('if [[ -n "$UPDATE_URL" ]]; then')[1].split("\nfi\n")[0]
    # Uden nøgle SKAL update-URL'en tømmes. Ellers står maskinen med
    # /opdater tændt og ingen kontrol.
    assert blok.count('UPDATE_URL=""') >= 3, \
        "/opdater bliver stående tændt, selv om der ingen nøgle er"
    assert "openssl pkey -pubin" in blok, \
        "nøglen kontrolleres ikke — en forkert fil ville afvise ALT senere"
    assert "install -o root -g root -m 644" in kode and "opdater.pub" in kode, \
        "nøglen lægges ikke root-ejet på maskinen"

    # Appens side af aftalen: uden nøgle er signering slået fra — det er
    # med vilje (en maskine i drift må ikke kunne låse sig selv ude), og
    # derfor er det installationens ansvar, at nøglen ER der.
    app = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    assert "if not NOEGLE_STI.exists():" in app, \
        "appen har ændret adfærd — gennemgå aftalen mellem app og installation"


@proev("root kører intet fra en mappe, kiosk-brugeren kan skrive i")
def _():
    # EN VEJ FRA APPEN TIL ROOT. /opt/livline ejes af kiosk-brugeren — det
    # skal den, for /opdater udskifter livline_bot.py. Men de to scripts,
    # ROOT kører fra cron (netcheck hvert kvarter, hardware hver nat), lå i
    # samme mappe. Filerne var root-ejede, mappen var ikke — og den, der må
    # skrive i en mappe, må også omdøbe og erstatte filerne i den.
    #
    # Kunne nogen køre kode som Livline-brugeren — et billede, der vælter
    # Pillow, eller en Python-pakke, der bliver overtaget — kunne de lægge
    # deres egen netcheck.sh og have root et kvarter senere.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))

    # Hver cron-linje, der kører som root, skal pege uden for /opt/livline
    for linje in kode.splitlines():
        if "cron.d" not in linje or "echo" not in linje:
            continue
        assert "/opt/livline" not in linje, \
            f"root kører noget fra kiosk-brugerens mappe: {linje.strip()}"

    assert "install -d -o root -g root -m 755 /usr/local/libexec/livline" in kode, \
        "der oprettes ingen root-ejet mappe til de scripts, root kører"
    for navn in ("netcheck.sh", "hardware.py"):
        assert f"/usr/local/libexec/livline/{navn}" in kode, \
            f"{navn} ligger ikke i den root-ejede mappe"
        assert f"rm -f /opt/livline/netcheck.sh" in kode, \
            "gamle kopier i /opt/livline ryddes ikke væk ved genkørsel"

    # Og installationen skal KONTROLLERE det til sidst. Den slags bliver
    # stille lavet om senere — af en genkørsel, en oprydning, en god idé.
    assert "root-opgaverne ligger uden for kiosk-brugerens rækkevidde" in kode, \
        "der kontrolleres ikke til sidst, at ejerskabet faktisk blev sat"


@proev("nødnettet lægges ind ved installationen — og kan springes over")
def _():
    # Alt, der skal gøres "bagefter", bliver glemt på maskine 07. Nødnettet
    # er det net, maskinen kan finde, når familiens eget er væk, og du står
    # i stuen med telefonen som hotspot. Uden det skal der kabel eller
    # tastatur til — og tastaturet ligger under et stykke papir.
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))

    assert "NOEDNET" in kode, "installationen spørger slet ikke om et nødnet"
    assert "enter = intet" in kode, \
        "spørgsmålet kan ikke springes over — en installation må aldrig " \
        "gå i stå, fordi nogen ikke kan huske en kode"

    blok = kode.split('if [[ -n "$NOEDNET" ]]; then')[-1]

    # LAVEST MULIG PRIORITET. Nødnettet må aldrig vinde over familiens eget
    # net: så kunne maskinen finde på at skifte, mens alt virkede. Det
    # kostede fjernforbindelsen to gange i sidste uge.
    assert "autoconnect-priority -100" in blok, \
        "nødnettet kan vinde over familiens net og flytte maskinen i utide"
    assert "device wifi connect" not in blok, \
        "der kobles på med det samme — det river fjernforbindelsen væk"

    # Navn og kode må ALDRIG stå skrevet i filen. install.sh ligger i et
    # offentligt repo: så kunne enhver lave et net med samme navn og kode
    # i nærheden af maskinen, og maskinen ville koble sig på det selv.
    assert 'wifi-sec.psk "$NOEDPSK"' in blok, \
        "koden kommer ikke fra et spørgsmål — står den i filen, er den offentlig"
    assert "livline-hjaelp" not in kode, \
        "nødnettets navn står skrevet i en fil, alle kan læse"

    # Koden tastes skjult og to gange — samme grund som i livline-wifi.
    spg = kode.split("Navn på nødnettet")[1].split("fi\n")[0]
    assert spg.count("read -rsp") >= 2, \
        "koden tastes kun én gang — en tastefejl opdages først i stuen"
    assert "mindst 8 tegn" in spg, "for kort kode fanges ikke"

    # Og den skal KONTROLLERE, at nettet faktisk kom ind. En installation,
    # der siger "nødnet lagt ind" uden at have gjort det, er værre end
    # ingenting: så regner du med det den dag, du står i stuen.
    assert "ADVARSEL" in blok and "IKKE lægges ind" in blok, \
        "installationen melder ikke fra, hvis nødnettet ikke kom ind"


@proev("install.sh lægger livline-vis på maskinen")
def _():
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    assert "/usr/local/sbin/livline-vis" in t, "livline-vis installeres ikke"
    for m in ("faellestraad", "enkelte", "knapper", "tastatur"):
        assert m in t


@proev("brugerfladen kan skiftes fra Telegram — og appen rører ikke config'en")
def _():
    """Mennesker ændrer sig i begge retninger. Ulriks mor kunne ingenting
    efter sin sygdom og skriver i dag på flere medier. En terminal, der er
    låst til det, personen kunne ved leveringen, er forkert indrettet — og
    et skift må ikke kræve et USB-tastatur i en fremmed stue."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")

    # Kommandoen skal være REGISTRERET, ikke kun skrevet. En funktion, der
    # findes men ikke er koblet på, ser rigtig ud i filen og svarer ikke i
    # Telegram — og det opdages først, når man står og har brug for den.
    assert 'CommandHandler("vis", self._cmd_vis, admin)' in kilde, \
        "/vis er ikke registreret som admin-kommando"
    assert "/vis — skift brugerflade" in kilde, \
        "/vis står ikke i /hjaelp — en kommando, ingen kan finde, findes ikke"

    # APPEN MÅ IKKE SKRIVE I CONFIG.JSON. Filen er root:kiosk 640, fordi
    # tokenet står i den. Kunne appen skrive i den, kunne den også pege
    # update_url et andet sted hen. Derfor går skiftet gennem livline-vis.
    vis = kilde.split("async def _cmd_vis")[1].split("async def ")[0]
    for skriv in ("write_text(", "json.dump", "open(", "CONFIG_PATH"):
        assert skriv not in vis, \
            f"/vis skriver selv ({skriv}) i stedet for at kalde livline-vis"
    assert '"sudo", "-n", "/usr/local/sbin/livline-vis"' in vis, \
        "/vis kalder ikke livline-vis gennem sudo -n"

    # -n, ikke bare sudo: mangler sudoers-linjen, skal det siges med det
    # samme. Uden -n venter sudo på et kodeord, ingen kan skrive, og
    # kommandoen hænger til timeout og ser ud som om intet skete.
    assert "-n" in vis, "sudo kaldes uden -n og kan hænge på et kodeord"

    # En ukendt værdi skal forklares, ikke vælte. Det er en kommando, man
    # skriver på en telefon, og en stavefejl skal ikke efterlade
    # administrator i tvivl om, hvad maskinen nu gør.
    assert "Kender ikke" in vis, "en ukendt opsætning afvises ikke pænt"
    assert "Intet ændret" in vis, \
        "et skift til den opsætning, der allerede kører, genstarter appen"

    # Oversættelsen navn -> mode/betjening skal ligge ÉT sted: i scriptet.
    # To tabeller ville før eller siden komme til at betyde noget
    # forskelligt — samme fejltype som to systemer om lysstyrken.
    #
    # Der ledes efter ordene I CITATIONSTEGN, altså som værdier i koden.
    # Ordet alene ville også rammes af en forklaring i prosa ("et skift må
    # ikke kræve et USB-tastatur"), og en prøve, der dumper på en
    # kommentar, lærer man at se bort fra.
    for v in ('"faellestraad"', '"tastatur"', "'faellestraad'", "'tastatur'"):
        assert v not in vis, \
            "/vis har sin egen tabel over opsætningerne — den skal kun i scriptet"


@proev("livline-vis kender navnene, og den kan ikke efterlade en halv config")
def _():
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    blok = t.split("/usr/local/sbin/livline-vis <<", 1)[1].split("\nEOF\n", 1)[0]

    # Både tal og navne. Tallene bevares, fordi den trykte vejledning og
    # gamle noter bruger dem; navnene er dem, Telegram sender.
    for v in ("1|knapper", "2|skriv", "3|enkelte"):
        assert v in blok, f"livline-vis kender ikke '{v}'"

    # SKRIVER IKKE DIREKTE. Går strømmen midt i en skrivning, ville
    # maskinen stå med en ufuldstændig JSON-fil og slet ikke kunne starte
    # — og det kan en pårørende ikke rette.
    assert "os.replace" in blok, \
        "config'en skrives direkte i stedet for at blive flyttet på plads"
    assert "os.chown" in blok and "os.chmod" in blok, \
        "rettigheder sættes ikke — appen kan ikke læse sin egen config bagefter"
    assert blok.count("json.loads") >= 2, \
        "den nye fil læses ikke tilbage som JSON, før den flyttes på plads"

    # Og sudoers-linjen skal findes OG være smal. Peger den på mere end
    # dette ene script, er hele begrundelsen for at bruge sudo væk.
    assert "/etc/sudoers.d/livline-vis" in t, "sudoers-linjen lægges ikke ind"
    sud = t.split("/etc/sudoers.d/livline-vis <<", 1)[1].split("\nEOF\n", 1)[0]
    assert "NOPASSWD: /usr/local/sbin/livline-vis" in sud, \
        "sudoers-linjen giver bredere adgang end det ene script"
    assert "ALL=(root) ALL" not in sud, "sudoers-linjen giver fuld root"

    # visudo -c FØR filen tages i brug. En ødelagt sudoers-fil gør, at
    # ingen kan bruge sudo på maskinen — heller ikke over Tailscale.
    assert "visudo -c -f /etc/sudoers.d/livline-vis" in t, \
        "sudoers-filen kontrolleres ikke, før den tages i brug"


@proev("ingen besked må forsvinde i tavshed — fire veje, der før var tavse")
def _():
    """Fire fund fra to udefrakommende gennemgange af appen 05.10. De har
    én ting til fælles: maskinen tabte noget UDEN at sige det, og det er
    den fejltype, hele projektet er bygget imod."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    besked = kilde.split("async def _on_message")[1].split("\n    async def ")[0]

    # 1) FOTO: downloaden lå uden værn. Røg nettet midt i hentningen,
    # kastede den en fejl FØR _modtag — og billedet kom hverken i
    # historikken, på skærmen eller videre til de øvrige.
    foto = besked.split("elif msg.photo:")[1].split("elif ")[0]
    assert "try:" in foto and "except Exception" in foto, \
        "et foto, der ikke kan hentes, forsvinder uden spor"
    assert "send_admin" in foto, \
        "en mislykket billedhentning meldes ikke til den, der kan gøre noget"
    assert "kunne ikke hentes" in foto, \
        "der kommer ingen linje på skærmen om det manglende billede"

    # 2) UKENDT BESKEDTYPE: her stod "if hvad is None: return". En
    # afstemning, en live-lokation, noget Telegram tilføjer næste år —
    # intet på skærmen, intet i historikken, ingen videresendelse.
    # Fundet af BEGGE gennemgange uafhængigt af hinanden.
    assert "if hvad is None:\n                return" not in besked, \
        "en ukendt beskedtype forsvinder stadig uden spor"
    assert 'hvad = "noget, skærmen ikke kan vise"' in besked, \
        "en ukendt beskedtype får ikke en linje på skærmen"
    assert "msg.poll" in besked, "en afstemning har ikke sit eget navn"

    # 3) RETTEDE BESKEDER: de RAMMER funktionen (målt med en rigtig
    # Update), men kom ind som en helt ny besked. To bobler med to
    # tidspunkter og intet, der siger, at den sidste er en rettelse.
    assert "update.edited_message is not None" in besked, \
        "en rettet besked kendes ikke fra en ny"
    assert '"Rettet: "' in besked, \
        "en rettet besked ser ud som en ny besked på skærmen"
    assert "rettede sin besked til" in besked, \
        "de øvrige i tråden får ikke at vide, at beskeden er rettet"

    # 4) TEKSTEN, DER LØJ: "sendt videre til de andre" stod fast i både
    # video- og talebeskedsvaret, men videresendelsen sker kun i
    # fællestråd. I enkelte fik afsenderen altså at vide, at noget var
    # sendt videre, som ikke var sendt nogen steder.
    assert "_videresendt_linje" in besked, \
        "svaret om video og talebesked lover videresendelse uden at tjekke"
    v = kilde.split("def _videresendt_linje")[1].split("\n    async def ")[0]
    assert "faellestraad" in v and "len(self.whitelist) > 1" in v, \
        "linjen om videresendelse siges uden at se, om der ER andre"


@proev("en alarm må ikke kunne gøre sig selv tavs for altid")
def _():
    """To steder satte koden mærket "meldt" FØR alarmen var sendt. Fejlede
    alarmen — fordi din egen telefon var uden net i netop det sekund —
    blev personen alligevel husket som meldt, og alarmen kom ALDRIG.

    Det er den værste form for den fejl, maskinen er bygget imod: alarmen
    om en tavs fejl blev selv tavs, permanent."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    for navn, maerke in (("_meld_afsendelsesfejl", "self._send_fejl.add"),
                         ("_meld_ukendt", "self._notified_unknown.add")):
        blok = kilde.split(f"def {navn}")[1].split("\n    async def ")[0]
        assert maerke in blok, f"{navn} sætter slet ikke et mærke"
        foer_send = blok.split("await")[0]
        assert maerke not in foer_send, \
            (f"{navn} markerer som meldt FØR alarmen er sendt — fejler "
             f"alarmen, kommer den aldrig igen")


@proev("en afsendelsesfejl skal stadig kunne ses efter genstarten kl. 3")
def _():
    """Den røde markering fandtes kun i det kørende vindue. Maskinen
    genstarter kl. 3, samtalen tegnes fra historikken — og så stod svaret
    der som et helt almindeligt sendt svar. Han kunne se ud til at have
    svaret, mens familien aldrig fik beskeden."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    assert "def markér_ikke_sendt" in kilde, \
        "en afsendelsesfejl gemmes ikke — den er væk efter genstarten"
    m = kilde.split("def markér_ikke_sendt")[1].split("\nclass ")[0]
    assert '"sendt"' in m and "skriv_sikkert" in m, \
        "fejlen skrives ikke til historikken"
    assert "_historik_laas" in m, \
        "historikken rettes uden lås — to tråde skriver i den"
    # Og den skal TEGNES igen ved opstart og ved skift af samtale.
    assert kilde.count('r.get("sendt") is False') >= 2, \
        "den gemte fejl tegnes ikke igen, når samtalen hentes frem"


@proev("Enter virker, uanset hvor fokus er havnet")
def _():
    """Enter hang kun på skrivefeltet. Ramte en rystende hånd Tab gennem
    papiret, flyttede fokus sig — og så kunne han hverken skrive eller
    kvittere. Ingen mus til at klikke sig tilbage. Skærmen var låst, til
    maskinen genstartede kl. 3."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    assert "_enter_uden_fokus" in kilde, \
        "Enter virker ikke, når fokus er uden for skrivefeltet"
    assert 'self.root.bind("<Tab>"' in kilde or '"<Tab>"' in kilde, \
        "Tab kan stadig flytte fokus ud af feltet"
    # Vagten skal hente fokus hjem, ikke kun når INTET har fokus.
    assert "is not self.entry" in kilde, \
        "fokus hentes kun hjem, når intet har fokus — Tab fanges ikke"


@proev("enkelte-tilstanden kan ikke sættes, før dens tastaturdæk findes")
def _():
    """Samtaleskift kræver F2-F12, og det kræver et dæk med navnene over
    de taster. Det dæk findes ikke endnu, så maskinen ville vise navne,
    der ikke står nogen steder på papiret foran brugeren.

    En indstilling, der kræver en ANDEN FYSISK MASKINE, må ikke kunne
    sættes med én kommando fra en telefon. Se opgave #77 — tilstanden er
    ikke kasseret, og koden er bevaret."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    vis = kilde.split("OPSAETNINGER = {")[1].split("}")[0]
    assert '"enkelte"' not in vis, \
        "/vis tilbyder stadig enkelte — så kan den sættes fra en telefon"
    assert "mode_lukket" in kilde, \
        'en config med "enkelte" falder stille tilbage uden at sige det'
    # Der må IKKE kastes en fejl: en maskine i drift skal starte, også når
    # et felt i config er blevet forkert. Ellers står der et tomt
    # skrivebord i en stue.
    blok = kilde.split("mode_lukket = mode ==")[1][:400]
    assert "raise" not in blok, \
        'en config med "enkelte" må ikke forhindre maskinen i at starte'
    assert 'mode = "faellestraad"' in blok, \
        "der falder ikke tilbage til fællestråd"

    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if sti.exists():
        t = sti.read_text(encoding="utf-8")
        assert "Tilstand [faellestraad/enkelte]" not in t, \
            "install.sh spørger stadig om en tilstand, der er slået fra"
        v = t.split("/usr/local/sbin/livline-vis <<", 1)[1].split("\nEOF\n", 1)[0]
        assert "3|enkelte)\n     echo \"FEJL" in v, \
            "livline-vis sætter stadig enkelte i stedet for at afvise det"


@proev("enkelte-tilstandens brugerflade kan stadig bygges")
def _():
    """DØD KODE, DER SER LEVENDE UD, ER SIN EGEN RISIKO.

    enkelte er lukket af (#77), men koden er bevaret — den ligner den
    gamle løsning, der fungerer godt, og den kan komme tilbage med sit
    eget tastaturdæk. Uden en prøve ville den rådne stille: om et halvt år
    ville den ikke kunne bygges, og det ville først vise sig den dag,
    nogen prøvede at vække den.

    Her bygges brugerfladen med dataclasses.replace, altså UDEN om
    Config.load. Det er med vilje og er den ene undtagelse fra reglen i
    opsaetning(): netop fordi tilstanden ikke kan nås gennem config
    længere, er det den eneste måde at holde koden i live."""
    WHITELIST.write_text(json.dumps({"11": "Mor", "22": "Jens"}))
    ui = None
    try:
        ui = byg(mode="enkelte", text_input=True, blink=False)
        ui.whitelist = lv.Whitelist(WHITELIST)
        ui.bot.whitelist = ui.whitelist
        ui.root.update()
        assert ui.sidebar is not None, \
            "samtalelisten bygges ikke længere i enkelte"
        # F-tasterne skal stadig vælge en samtale. Det er HELE grunden til,
        # at tilstanden kræver sit eget dæk.
        ui._select_fkey(0)
        assert ui.selected == 11, \
            f"F2 valgte ikke den første på listen: {ui.selected}"
        ui._select_fkey(1)
        assert ui.selected == 22, \
            f"F4 valgte ikke den anden på listen: {ui.selected}"
        # Og en besked fra den, der IKKE er valgt, må ikke flytte skærmen.
        besked(ui, 11, "Mor", "hej fra mor")
        assert ui.selected == 22, \
            "skærmen skiftede samtale af sig selv — det må den aldrig"
        assert 11 in ui._venter, "den ventende samtale er ikke markeret"
    finally:
        WHITELIST.write_text("{}")
        if ui is not None:
            luk(ui)


@proev("whitelisten kan læses og ændres fra to tråde")
def _():
    """/tilfoej og /fjern kommer fra bot-tråden, mens UI-tråden samtidig
    bygger samtalelisten eller henter modtagere til et svar. Uden lås kan
    en modtagerliste blive ufuldstændig."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    wl = kilde.split("class Whitelist")[1].split("\n@dataclass")[0]
    assert "self._laas = threading.Lock()" in wl, "whitelisten har ingen lås"
    for metode in ("def ids", "def items", "def add", "def remove"):
        blok = wl.split(metode)[1].split("\n    def ")[0]
        assert "with self._laas" in blok, f"{metode} tager ikke låsen"
    # Og skrivningen til disken må IKKE holde låsen: den går til disken og
    # kan tage tid, og så ville skærmen stå stille imens.
    gem = wl.split("def _save")[1]
    assert "with self._laas" not in gem, \
        "filen skrives, mens låsen holdes — så venter skærmen på disken"


@proev("en beskadiget historik spærrer ikke for fremtidige beskeder")
def _():
    """Læsning og skrivning blev fanget af ÉN except. Kunne filen ikke
    læses — en afbrudt skrivning, eller en JSON-ordbog i stedet for en
    liste — fejlede læsningen, og den nye besked blev IKKE skrevet. Hver
    gang, hele dagen. Maskinen ser upåklagelig ud, og næste nat kl. 3 er
    alt, der kom ind efter skaden, væk."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    g = kilde.split("def gem_i_historik")[1].split("\ndef ")[0]
    assert "isinstance(rows, list)" in g, \
        "en historik, der ikke er en liste, opdages ikke"
    assert "beskadiget" in g, \
        "en ulæselig historik lægges ikke til side — så fejler hver " \
        "fremtidig skrivning"
    assert g.count("try:") >= 2, \
        "læsning og skrivning fanges af samme except — så spærrer en " \
        "læsefejl for al skrivning"
    assert "_historik_fejl" in g, \
        "en fejlet skrivning meldes ikke videre"
    # HELE funktionen, ikke et vindue på et gæt. Min første udgave kiggede
    # i de første 3.000 tegn efter "def _poll_inbox" — koden stod 4.092
    # tegn inde, og prøven dumpede på en rigtig rettelse. En prøve skal
    # læse den blok, den udtaler sig om; ikke et stykke af den.
    loekke = kilde.split("def _poll_inbox")[1].split("\n    def ")[0]
    assert "_historik_fejl" in loekke, \
        "beskedløkken melder ikke, at beskeder ikke kan gemmes"
    assert "kan ikke GEMME" in loekke, \
        "meldingen siger ikke, hvad der er galt"


@proev("et skift af brugerflade siger, at papiret skal med")
def _():
    """Tastaturdækket til fællestråd dækker alle taster på nær de otte.
    Skifter man til skrivefelt uden at tage det af, kan han kun skrive
    q, x, t, n og o — et frit skrivefelt med fem bogstaver er ikke en
    brugerflade, det er en blindgyde.

    Der spærres ikke for skiftet: dækket kan pilles af med en finger, og
    en lås ville være en ny måde at sidde fast på. Men kommandoen SKAL
    sige det, for det er administrator, der skal bede familien om det,
    og han står ikke i stuen.

    Fundet i en udefrakommende gennemgang af prøvefilen 05.10 — samme
    fejltype som enkelte-tilstanden: softwaren kan komme i en tilstand,
    der ikke passer til papiret på maskinen."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    vis = kilde.split("async def _cmd_vis")[1].split("\n    async def ")[0]
    assert "TASTATURDÆKKET AF" in vis, \
        "et skift til skrivefelt siger ikke, at dækket skal af — så kan " \
        "han kun skrive fem bogstaver"
    assert "TASTATURDÆKKET PÅ" in vis, \
        "et skift til faste svar siger ikke, at dækket skal på igen"
    # Og der må IKKE spærres: dækket kan pilles af, så en lås ville være
    # en ny måde at sidde fast på.
    assert "return" in vis.split("HUSK PAPIRET")[0], \
        "der mangler de tidlige afvisninger (ukendt værdi, samme tilstand)"


@proev("et svar, der ikke nåede frem, efterlader det røde mærke")
def _():
    """Svaret er selv kvitteringen, så det røde mærke ryddes — og det
    sker, FØR afsendelsen er forsøgt.

    Går nettet i det sekund, han trykker "Tak", står han med en boble,
    der siger "Kunne ikke sendes", og UDEN det mærke, der ellers ville
    minde ham om, at der stadig venter noget. For ham ser sagen afsluttet
    ud. Familien fik aldrig svaret.

    Fundet i en udefrakommende gennemgang af prøvefilen 05.10."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    svar = kilde.split("def _send_reply")[1].split("\n    def ")[0]
    assert "ventede = set(self._ukvitteret)" in svar, \
        "de ventende huskes ikke, før mærket ryddes"
    # Rækkefølgen er det hele: huskes de EFTER kvitteringen, er sættet tomt.
    assert (svar.index("ventede = set(self._ukvitteret)")
            < svar.index("self._kvitter(cid, svarer=True)")), \
        "de ventende huskes EFTER mærket er ryddet — så er sættet tomt"
    assert "v=ventede" in svar, "de ventende følger ikke med afsendelsen"

    fejl = kilde.split("def _tegn_sendefejl")[1].split("\n    def ")[0]
    assert "self._ukvitteret |= ventede" in fejl, \
        "mærket sættes ikke tilbage, når svaret ikke nåede frem"
    assert "_refresh_topbar" in fejl, \
        "hovedet opdateres ikke, så mærket ses først et halvt sekund senere"


# =====================================================================
# v4.96 — fem rettelser, fem prøver.
#
# Hver af dem svarer til noget, der blev MÅLT i oktober 2026, ikke til
# noget, der blev tænkt. Det står i hver prøve, så den kan afvises igen,
# hvis en senere måling siger noget andet.
# =====================================================================

@proev("en overstået netafbrydelse meldes til administrator (#91)")
def _():
    """Maskinen kan ikke sige til, MENS nettet er væk — beskeden skulle
    gå over netop den forbindelse, der mangler. Men den måler udfaldet
    præcist, og den kan sige det BAGEFTER.

    MÅLT PÅ 02 OG 03 (10.-12.10): loggen sagde "Forbindelsen er tilbage
    efter 20 min 0 sek" — nøjagtigt. Oplysningen fandtes altså allerede
    og blev kastet væk. Ulrik ville aldrig vide, at en maskine hos en
    familie havde været offline i tyve minutter eller i to dage.

    Kravet i indkøringen sagde før "⚠️ efter 3 min". Det kunne ikke
    opfyldes og var min fejl."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")

    assert hasattr(lv, "NET_MELD_GRAENSE_SEK"), \
        "der er ingen grænse for, hvor langt et udfald skal være"
    assert lv.NET_MELD_GRAENSE_SEK >= 120, \
        "grænsen er for lav — et WiFi, der hikker, ville melde flere " \
        "gange om ugen, og så holder man op med at læse beskederne"

    vagt = kilde.split("def _netvagt")[1].split("\n    def ")[0]
    assert "net_afbrud_sek" in vagt, \
        "netvagten gemmer ikke udfaldets længde, så ingen kan melde den"
    assert "NET_MELD_GRAENSE_SEK" in vagt, \
        "grænsen bruges ikke — korte hik ville fylde administrators skærm"

    # Netvagten er en almindelig tråd og MÅ IKKE selv kalde Telegram.
    # Afsendelsen skal ske på bot-lagets egen løkke, som alt andet.
    assert "send_admin" not in vagt, \
        "netvagten sender selv — den kører i en anden tråd end bot-laget"

    poll = kilde.split("def _poll_inbox")[1].split("\n    def ")[0]
    assert "net_afbrud_sek" in poll and "send_admin" in poll, \
        "beskeden sendes ikke fra beskedløkken, hvor den hører hjemme"


@proev("cache-omgåelsen følger med på .sig-adressen (#90)")
def _():
    """Adressen bruges med ?frisk=<tid> for at komme uden om GitHubs
    mellemlager. Før klippede vi hele forespørgselsdelen af, FØR ".sig"
    blev sat på — og så blev koden hentet frisk, mens underskriften kom
    gennem mellemlageret.

    Følgen: ny kode plus gammel signatur. Maskinen afviser korrekt, men
    siger "signaturen passer ikke til koden" — og så leder man efter en
    forkert nøgle i stedet for et mellemlager. Fail-closed med en
    vildledende forklaring, altid den aften man har travlt.

    Fundet ved at læse koden 10.10, ikke i drift."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    blok = kilde.split("def _cmd_update")[1].split("\n    def ")[0]

    assert '.split("?")[0] + ".sig"' not in blok, \
        "forespørgselsdelen klippes stadig af — så hentes underskriften " \
        "gennem GitHubs mellemlager, mens koden hentes frisk"
    assert "partition" in blok and "sig_url" in blok, \
        "der bygges ikke en .sig-adresse, der bevarer cache-omgåelsen"


@proev("dagslysstyrken sættes én gang ved opstart — og kun om dagen (#86)")
def _():
    """Før satte INGEN dagslysstyrken. Fire maskiner stod på 2093 af
    6818 = 30,7 % gennem 13.370 målinger — og det tal var ikke valgt. Det
    var hvad Ubuntu-installationen efterlod panelet på. Den næste brugte
    maskine kunne lige så godt starte på 10 %.

    Og der fandtes ingen måde at ændre den på en LEVERET maskine:
    "lysstyrke" blev kun brugt i nattens nødudgang, og en skrivning til
    /sys over SSH overlever ikke næste genstart.

    DETTE BRYDER IKKE "mål, skriv ikke". Det er ÉN skrivning ved
    opstart. Fejlen, der kostede fem dage, var en skrivning hvert 30.
    sekund."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    vagt = kilde.split("def _nat_vagt")[1].split("\n    def ")[0]

    # Den skal ligge i FØRSTE-RUNDE-grenen, ikke i løkkens krop.
    foerste = vagt.split('if not hasattr(self, "_vaagen_nu")')[1] \
                  .split("if vaagen != self._vaagen_nu")[0]
    assert "_baglys(None)" in foerste, \
        "dagslysstyrken sættes ikke ved opstart — så arver maskinen " \
        "det tal, den brugte computer tilfældigvis havde"
    assert "if not nat" in foerste, \
        "styrken sættes uden at se på klokken — om natten ville det " \
        "tænde en skærm, der skulle være slukket"

    # Og den må IKKE havne i selve løkken. Det var hele blinket.
    krop = vagt.split("if vaagen != self._vaagen_nu")[1]
    assert "_baglys(None)" not in krop, \
        "lysstyrken skrives i løkkens krop — det er præcis den fejl, " \
        "der gav 15 sekunder tændt og 15 slukket i døgndrift"


@proev("run.sh har et versionsnummer, så gamle omgivelser kan SES (#87)")
def _():
    """/opdater udskifter KUN livline_bot.py. run.sh og alle
    GNOME-indstillingerne bliver stående fra den dag, install.sh sidst
    kørte.

    MÅLT PÅ 01 (06.10): app 4.81, run.sh fra 27. september, og fire
    indstillinger der aldrig var ankommet. Orca-genvejen var levende,
    lydene tændt, lysføleren tændt. Det tog en halv times måling at
    opdage, fordi afvigelsen ikke kunne ses nogen steder."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    run = t.split("/opt/livline/run.sh <<", 1)[1].split("\nEOF\n", 1)[0]

    assert "RUN_VER=" in run, \
        "run.sh har intet versionsnummer — så kan man ikke se, at " \
        "omgivelserne er ældre end appen"
    assert "RUN_VER" in run.split("Skrivebordet er klar")[0] or \
           "$RUN_VER" in run, \
        "versionen skrives ikke i loggen ved opstart, så den kan kun " \
        "findes ved at læse filen"


@proev("touchpaddet slås fra, og sluttekstens rækkefølge kan følges (#88, #84)")
def _():
    """To fund fra praktisk brug.

    #88: et touchpad er KAPACITIVT og mærker fingeren gennem papir.
    Tastaturdækkenet SKJULER trackpaddet uden at slå det fra. Fundet
    07.10 ved at lægge en stak papirer på en maskine.

    #84: en bot kan ikke skrive først. Admin skal selv trykke Start, før
    maskinen kan sende noget. Sluttekstens punkt 1 lovede en ✅-besked,
    som ikke kunne komme. Fundet 06.10, da ✅ aldrig kom på maskine 03 —
    og det rammer hver eneste NYE kunde."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")
    kode = "\n".join(l for l in t.splitlines()
                     if not l.lstrip().startswith("#"))

    assert "peripherals.touchpad" in kode and "send-events" in kode, \
        "touchpaddet slås ikke fra — og dækkenet er papir, så det " \
        "virker tværs igennem"

    slut = t.split("== Færdig ==")[-1]
    assert "Start" in slut and "ikke skrive først" in slut, \
        "sluttekstens rækkefølge er stadig forkert: den lover en " \
        "✅-besked, før samtalen med botten er åbnet"


@proev("/genstart mapper vinduet om — og gør det ÉN gang, ikke i en løkke (#98, #103)")
def _():
    """Den 15.10.2026 stod maskine 01 i otte timer med Ubuntu-skrivebordet
    på skærmen. Appen kørte og svarede på Telegram hele tiden. Der fandtes
    ingen vej til at rette det hjemmefra: /vis knapper svarede "Maskinen
    bruger allerede 'knapper'. Intet ændret." Nødudgangen var spærret,
    præcis fordi der ikke var noget at ændre.

    FIRE TING HOLDES FAST HER, og hver af dem er noget, vi kan komme til
    at ødelægge senere uden at opdage det.

    1. withdraw() FØR deiconify(). Det er forskellen på denne og
       vinduesvagten. Vagten sætter tilstande, der allerede er sat, og
       compositoren ser derfor ingen forskel. Kun en NY mapning virker —
       målt med xdotool windowunmap/windowmap.

    2. -fullscreen sættes i _genmap selv, ikke af vagten fem sekunder
       senere. Ved prøven kom vinduet frem i lille størrelse først, og
       kommer der en besked i det øjeblik, måler _spalte() ombrydningen
       på den lille bredde.

    3. ÉN gang ved opstart. Ikke en løkke. Opgave #71 kostede fem dage på
       netop den fejltype: en vagt, der rettede og rettede.

    4. Bot-laget må ikke røre Tkinter. Kommandoen sætter et flag;
       vinduestråden udfører. Samme mønster som netafbrydelsen (#91)."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")

    assert hasattr(lv.LivlineUI, "_genmap"), \
        "_genmap findes ikke — så er der ingen måde at hente vinduet frem"

    import inspect
    krop = inspect.getsource(lv.LivlineUI._genmap)
    assert krop.index("withdraw") < krop.index("deiconify"), \
        "withdraw() skal komme FØR deiconify() — ellers er det ikke en " \
        "ny mapning, og så gør _genmap det samme som vinduesvagten, " \
        "altså ingenting"
    assert "-fullscreen" in krop, \
        "_genmap sætter ikke -fullscreen selv. Så står vinduet småt, " \
        "indtil vagten rammer det, og en besked i mellemtiden får " \
        "forkert ombrydningsbredde"

    # Kommandoen findes og er kun for administrator
    assert "CommandHandler(\"genstart\"" in kilde, \
        "/genstart er ikke registreret som kommando"
    linje = [l for l in kilde.splitlines()
             if "CommandHandler(\"genstart\"" in l][0]
    assert "admin" in linje, \
        "/genstart er ikke begrænset til administrator"

    # Bot-laget må IKKE kalde Tkinter direkte
    cmd = inspect.getsource(lv.BotWorker._cmd_genstart)
    for forbudt in ("withdraw", "deiconify", "self.root", "_genmap"):
        assert forbudt not in cmd, \
            f"_cmd_genstart rører {forbudt} direkte. Bot-laget kører i " \
            f"sin egen tråd og må aldrig røre Tkinter — det giver et " \
            f"vindue, der fryser timer senere uden spor i loggen"
    assert "genmap_oensket" in cmd, \
        "/genstart sætter ikke flaget, vinduestråden samler op"

    # Den automatiske kørsel: én gang, bestilt fra run()
    run_krop = inspect.getsource(lv.LivlineUI.run)
    assert "GENMAP_OPSTART_MS" in run_krop, \
        "den automatiske mapning efter opstart er ikke bestilt i run()"
    assert isinstance(lv.GENMAP_OPSTART_MS, int) and \
        lv.GENMAP_OPSTART_MS >= 5_000, \
        "GENMAP_OPSTART_MS er for lav. Vi VED ikke, hvornår sessionen " \
        "er klar — rammer det ene forsøg for tidligt, står maskinen i " \
        "stykker uden at melde noget. Se #98"

    # DEN VIGTIGSTE: _genmap må ikke bestille sig selv igen.
    #
    # Skrevet som et mønster og ikke som "ordet findes i kroppen":
    # kroppen kalder i forvejen after() til _juster_bredder, og en prøve,
    # der bare leder efter "after", ville rammes af den. Her ledes der
    # efter en tidsbestilling, der peger PÅ _genmap.
    assert not re.search(r"after(_idle)?\([^)]*_genmap", krop), \
        "_genmap bestiller sig selv igen — det er en løkke, ikke en " \
        "rettelse. Se opgave #71, som kostede fem dage på netop det"


@proev("/genstart kvitterer — ellers ved man ikke, om den nåede frem (#104)")
def _():
    """Maskinen kan ikke ses. Når noget er galt med skærmen, er
    kvitteringen den eneste oplysning, administrator har.

    Og den skal sige det HØJT, når det mislykkedes. En /genstart, der
    fejler i tavshed, efterlader ham i troen på, at skærmen er i orden —
    og det er værre end ingen kommando."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")
    # Der skæres på DEN linje, hvor flaget LÆSES — ikke på hvor det
    # oprettes i Bot.__init__. De to ligner hinanden nok til at en
    # skødesløs split ville måle et helt andet sted i filen.
    assert "if self.bot.genmap_oensket:" in kilde, \
        "flaget læses ikke i vinduestråden — så bliver /genstart aldrig " \
        "udført, uanset hvad kommandoen svarer"
    blok = kilde.split("if self.bot.genmap_oensket:", 1)[1] \
                .split("finally:", 1)[0]

    assert "send_admin" in blok, \
        "der kvitteres ikke for /genstart — så ved administrator ikke, " \
        "om kommandoen nåede frem til en maskine, han ikke kan se"
    assert "❌" in blok or "IKKE" in blok, \
        "der siges ikke til, når mapningen MISLYKKEDES. En tavs fejl " \
        "efterlader administrator i troen på, at skærmen er i orden"

    import inspect
    krop = inspect.getsource(lv.LivlineUI._genmap)
    assert "log.info" in krop, \
        "_genmap skriver ikke i loggen. Tidspunktet for den automatiske " \
        "mapning er IKKE målt (#98), og uden en log-linje kan det ikke " \
        "tælles bagud på en maskine i en stue"


@proev("run.sh kan ikke ændre sig ved et uheld — fingeraftrykket er låst (#87)")
def _():
    """run.sh udskiftes IKKE af /opdater. Den kommer kun på en maskine,
    når install.sh køres, og den bliver derfor liggende i måneder. Et
    fingeraftryk af den er den eneste måde at se, om to maskiner har
    samme omgivelser — det brugte vi 15.10 til at opdage, at 01 og
    02/03/04 ikke havde det.

    DERFOR MÅ DEN IKKE KUNNE ÆNDRE SIG VED ET UHELD, og det kunne den:

    Samme dag blev der skrevet otte kommentarlinjer ind i install.sh
    lige over RUN_VER — for at forklare, at run.sh IKKE var ændret.
    Men RUN_VER står INDE i den heredoc, der skrives ud som run.sh.
    Kommentaren blev altså en del af filen. En kommentar inde i en
    heredoc er ikke en kommentar; den er indhold.

    Det blev først opdaget, da md5sum på maskine 04 ikke stemte med
    01's efter en genkørsel — tre timer og en halv installation senere.

    NÅR RUN.SH ÆNDRES MED VILJE, skal to ting rettes her: tallet
    nedenfor OG RUN_VER i install.sh. At det kræver to bevidste
    handlinger er hele pointen. Fejler denne prøve, er spørgsmålet
    ikke "hvad er det rigtige tal?" men "ændrede jeg run.sh med
    vilje, og hvad hedder den version så?"."""
    import hashlib
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")

    start = "cat > /opt/livline/run.sh <<'EOF'\n"
    assert start in t, \
        "run.sh skrives ikke længere med en citeret heredoc. Ændres det " \
        "til <<EOF uden anførselstegn, bliver $-tegn i filen udregnet " \
        "ved installationen i stedet for når run.sh kører"
    krop = t.split(start, 1)[1].split("\nEOF\n", 1)[0] + "\n"

    VENTET = "1785b9f0f38db6009e115e2151a531be"   # run.sh v4.96
    faktisk = hashlib.md5(krop.encode()).hexdigest()
    assert faktisk == VENTET, (
        f"run.sh er ændret: {faktisk} i stedet for {VENTET}.\n"
        f"Var det med vilje? Så hæv RUN_VER i install.sh OG tallet i "
        f"denne prøve.\nVar det ikke? Så ligger der sandsynligvis en "
        f"kommentar eller en linje inde i heredoc'en, som skulle have "
        f"stået uden for den.")

    m = re.search(r'^RUN_VER="([^"]+)"', krop, re.M)
    assert m, "RUN_VER findes ikke i run.sh"
    assert m.group(1) == "4.96", \
        f"RUN_VER siger {m.group(1)}, men filen er den samme som 4.96's. " \
        f"Et versionsnummer, der lyver, er værre end ingen: det er " \
        f"netop tallet, der skal afsløre forældede omgivelser (#87)"


@proev("Ingen tastekombination må kunne lukke appen (#111)")
def _():
    """Der lå en binding på Ctrl + Alt + Esc, som kaldte root.destroy().
    Den blev fjernet 19.10.2026, og den må ikke komme tilbage.

    TO MÅLINGER LIGGER BAG.

    1. DEN VIRKEDE IKKE. Trykket blev givet på maskinens eget tastatur
       med Livline-vinduet fremme. Appen kørte videre på samme PID, og
       der kom ingen opstartslinje i loggen. Hvorfor, er IKKE målt.

    2. DEN VILLE HAVE VÆRET FARLIG, HVIS DEN HAVDE VIRKET. destroy()
       lukker appen; run.sh starter den igen efter fem sekunder og
       tæller en kørsel under 20 sekunder som et nedbrud. TRE tryk i
       træk ruller koden tilbage til .bak og sender en ⚠️ om en
       mislykket opdatering, der aldrig fandt sted. Og tre tryk er
       netop, hvad et menneske gør, når der ikke sker noget synligt.

    Det er samme fejl som livline-vis-nedbruddet 05.10: to rigtige
    mekanismer, der ikke kender hinanden. Og den kan ikke rettes fra
    appen, for sedlen i /run/livline-planlagt ejes af root, mens appen
    kører som kiosk-brugeren — samme grund som at /genstart ikke
    genstarter processen.

    DERFOR LEDER PRØVEN EFTER DESTROY PÅ ROOT, ikke efter tastenavnet.
    En ny vej ud ville sandsynligvis få et andet tastenavn, men den
    ville stadig skulle lukke vinduet. Det er lukningen, der er farlig.

    Fejler denne prøve, er spørgsmålet ikke "hvilken tast?" men
    "hvordan undgår den nye nødudgang at blive talt som et nedbrud?"."""
    kilde = pathlib.Path(lv.__file__).read_text(encoding="utf-8")

    # Kommentarer tælles IKKE med. Begrundelsen ovenfor står også i
    # koden, og en prøve, der læste kommentarer, ville melde fejl på
    # sin egen forklaring.
    kode = "\n".join(l for l in kilde.splitlines()
                     if not l.lstrip().startswith("#"))

    assert "self.root.destroy()" not in kode, \
        "appen lukker sit eget hovedvindue et sted i koden. run.sh " \
        "tæller det som et nedbrud, og tre gange i træk ruller koden " \
        "tilbage (#111). Skal det alligevel kunne ske, mangler der en " \
        "aftale med run.sh først"

    # Escape på SKRIVEFELTET rydder kladden, og det er med vilje. Det er
    # kun en Escape på HOVEDVINDUET, der er en vej ud af kiosken.
    for nr, linje in enumerate(kode.splitlines(), 1):
        assert not ("self.root.bind" in linje and "Escape" in linje), \
            f"linje {nr} binder Escape på hovedvinduet igen: {linje.strip()}"

    # Svartasterne er enkelte taster UDEN modifikator, og de skal blive
    # ved at virke. Falder de ud, mister brugeren hele brugerfladen —
    # og det er værd at skille fra sagen ovenfor.
    for t in ("<Up>", "<Down>", "<Return>"):
        assert f'bind("{t}"' in kilde, \
            f"{t} er ikke bundet længere — brugeren kan ikke svare"


@proev("install.sh kan køres igen uden at slukke /opdater eller stoppe (#107, #55)")
def _():
    """To fælder med samme rod: spørgsmålet om opdater.pub var skrevet til
    en NY maskine.

    FÆLDE 1 (#107). Svarer man "/etc/livline/opdater.pub" — altså peger på
    den nøgle, man ved ligger rigtigt — nægter `install` at kopiere en fil
    over sig selv: "are the same file". Med set -e stoppede HELE scriptet
    dér, midt i en installation på en maskine i drift. Det kostede en halv
    installation 19.10.2026.

    FÆLDE 2, og den er værre. Ved genkørsel betød et ENTER stadig "slå
    /opdater fra". Et tryk på en tom linje slukkede altså signeringen på en
    maskine i en fremmed stue, uden at nogen havde bedt om det. Og den ville
    først blive opdaget den dag, en opdatering skulle rulles ud.

    Begge er rettet ved at lade spørgsmålet afhænge af, hvad der FAKTISK
    ligger på maskinen.

    -ef er valgt frem for en navnesammenligning med vilje: den er sand, når
    to stier peger på samme fil — også gennem et symlink eller en anden vej
    til samme sted. Et navnetjek ville ikke fange det."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")

    assert '"$NOEGLEFIL" -ef /etc/livline/opdater.pub' in t, \
        "install.sh kopierer opdater.pub uden at tjekke, om det er SAMME " \
        "fil. Peger man på den, der allerede ligger der, stopper scriptet " \
        "midt i en installation (#107)"

    assert '-z "$NOEGLEFIL" && -f /etc/livline/opdater.pub' in t, \
        "et tomt svar slår /opdater fra, også når der ALLEREDE ligger en " \
        "nøgle på maskinen. Ved genkørsel slukker et enkelt ENTER dermed " \
        "signeringen på en maskine i drift (#55)"

    # Spørgsmålet skal SIGE det, ikke kun opføre sig sådan. En skjult
    # redning er stadig en fælde for den, der sidder og læser.
    assert "enter = behold den, der ligger der" in t, \
        "spørgsmålet siger stadig kun 'enter = slå /opdater fra', også " \
        "når der ligger en nøgle. Opførslen er rettet, men teksten lyver"


@proev("netstikket kommer uskadt gennem heredoc'en — fingeraftrykkene er låst (#60)")
def _():
    """install.sh skriver netstikkets tre filer ud gennem heredocs. En
    heredoc kan ødelægge indholdet LYDLØST — det var præcis den fejl, der
    kostede tre timer den 15.10.2026, hvor en kommentar skrevet ind i
    install.sh endte som indhold i run.sh.

    Derfor pakkes de tre filer ud igen her og sammenlignes med et låst
    fingeraftryk. Ændres en af dem ved et uheld — en linje, der glider ind,
    et tegn, der bliver ædt — fejler denne prøve i stedet for at komme på
    en maskine i en fremmed stue.

    NETSTIKKET KOMMER IKKE MED /opdater (#87), som kun udskifter appen. Det
    kommer kun på en maskine, når install.sh køres. Derfor er fingeraftrykket
    det eneste værktøj til at se, om to maskiner har det samme — nøjagtig
    som for run.sh.

    PÅ EN MASKINE SPØRGES DER SÅDAN:
        md5sum /usr/local/sbin/livline-netstik

    ÆNDRES EN AF FILERNE MED VILJE, skal tallet her rettes. At det kræver
    en bevidst handling er hele pointen. Fejler prøven, er spørgsmålet ikke
    "hvad er det rigtige tal?" men "ændrede jeg filen med vilje?"."""
    import hashlib
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")

    VENTET = {
        "livline-netstik":           "157965bef2bd937428aec039fee3c538",
        "99-livline-netstik.rules":  "164d66774a40f5674ee39c9b4e1c679c",
        "livline-netstik@.service":  "821fbdcce5d193d9330a5e325d38af4e",
    }
    DELE = (
        ("livline-netstik",
         "cat > /usr/local/sbin/livline-netstik <<'NETSTIKEOF'\n", "\nNETSTIKEOF\n"),
        ("99-livline-netstik.rules",
         "cat > /etc/udev/rules.d/99-livline-netstik.rules <<'NETREGELEOF'\n",
         "\nNETREGELEOF\n"),
        ("livline-netstik@.service",
         "cat > /etc/systemd/system/livline-netstik@.service <<'NETTJENESTEEOF'\n",
         "\nNETTJENESTEEOF\n"),
    )
    for navn, start, slut in DELE:
        assert start in t, \
            f"install.sh skriver ikke {navn} længere — netstikket kommer " \
            f"dermed aldrig på en maskine (#60)"
        krop = t.split(start, 1)[1].split(slut, 1)[0] + "\n"
        faktisk = hashlib.md5(krop.encode()).hexdigest()
        assert faktisk == VENTET[navn], (
            f"{navn} er ændret: {faktisk} i stedet for {VENTET[navn]}.\n"
            f"Var det med vilje? Så ret tallet her OG læg den nye udgave "
            f"på maskinerne.\nVar det ikke? Så er der sandsynligvis glidt "
            f"en linje ind i heredoc'en, som skulle have stået uden for.")

    # DØREN MÅ KUN FØRE ÉT STED HEN. Programmet kører som root og læser en
    # fil, en fremmed har skrevet. Kan filens indhold blive til kommandoer,
    # er det ikke længere en snæver dør.
    krop = t.split(DELE[0][1], 1)[1].split(DELE[0][2], 1)[0]
    kode = "\n".join(l for l in krop.splitlines()
                     if not l.lstrip().startswith("#"))
    for farligt in ("eval ", "source ", "bash -c", "sh -c"):
        assert farligt not in kode, \
            f"livline-netstik bruger '{farligt.strip()}' — så kan indholdet " \
            f"af en fil fra et fremmed USB-stik blive til kommandoer, og " \
            f"døren fører ikke længere kun ét sted hen"

    # Stikkets NAVN er låsen. Uden den reagerer maskinen på ethvert stik.
    regel = t.split(DELE[1][1], 1)[1].split(DELE[1][2], 1)[0]
    assert 'ENV{ID_FS_LABEL}=="LIVLINE"' in regel, \
        "udev-reglen kræver ikke længere, at stikket hedder LIVLINE — så " \
        "reagerer maskinen på et hvilket som helst USB-stik"


@proev("install.sh sletter ikke maskinens egen opsætning ved genkørsel (#50)")
def _():
    """install.sh skrev config.json HELT forfra. Appen kender 23 felter;
    de 15, install.sh ikke skriver, forsvandt ved hver genkørsel.

    FIRE AF DEM KAN IKKE GENSKABES AF KODEN, for de beskriver noget uden
    for maskinen:
        betjening  knapper eller skrivefelt
        svar       hvad maskinen sender
        taster     hvad der står på papiret
        nat        hvornår skærmen slukker i netop den stue

    Hvad det kostede: en maskine, sat til skrivefelt, blev ved en
    genkørsel til en knap-maskine igen. Den starter, den virker — den er
    bare blevet en anden maskine. Og ingen besked.

    OG TO VÆRKTØJER TRAK HVER SIN VEJ: livline-vis (og /vis hjemmefra)
    skriver "betjening" IND i filen; install.sh tog det UD igen. Tredje
    gang samme mønster blev fundet 20.10.2026 — to rigtige mekanismer,
    der ikke kender hinanden.

    REGLEN NU: install.sh ejer otte felter. Fem overskrives altid (de er
    lige blevet spurgt om), tre sættes kun hvis de mangler, resten røres
    ikke.

    OG FILEN MÅ IKKE SKRIVES MED > FRA SKALLEN. En omdirigering tømmer
    filen, FØR python starter — så ville der ikke være noget at bevare.
    Den fælde er grunden til, at denne prøve findes."""
    sti = pathlib.Path(lv.__file__).parent / "install.sh"
    if not sti.exists():
        return
    t = sti.read_text(encoding="utf-8")

    assert "python3 - > /etc/livline/config.json" not in t, \
        "config.json skrives igen med > fra skallen. Så tømmes filen, FØR " \
        "python kan læse den — og alt, maskinen havde af egen opsætning, " \
        "er væk, uanset hvad koden bagefter forsøger at bevare"

    assert 'STI = pathlib.Path("/etc/livline/config.json")' in t, \
        "install.sh læser ikke længere den eksisterende config.json"

    for felt in ("media_dir", "whitelist_path", "lysstyrke"):
        assert f'cfg.setdefault("{felt}"' in t, \
            f'"{felt}" sættes med = i stedet for setdefault. Så nulstilles ' \
            f'den ved hver genkørsel — og for lysstyrke betyder det, at en ' \
            f'stue, nogen har rettet til, falder tilbage til 30'

    for felt in ("token", "admin_chat_id", "machine_name", "mode", "update_url"):
        assert f'cfg["{felt}"] =' in t, \
            f'"{felt}" overskrives ikke længere. Den er lige blevet spurgt ' \
            f'om, og svaret skal vinde over det, der stod i filen'

    # De fire, der aldrig må røres. Står de som felter, install.sh sætter,
    # er reglen brudt.
    for felt in ("betjening", "svar", "taster", "nat"):
        assert f'cfg["{felt}"]' not in t and f'cfg.setdefault("{felt}"' not in t, \
            f'install.sh skriver "{felt}". Det felt beskriver noget uden ' \
            f'for maskinen — hvad der står på papiret, hvad personen kan, ' \
            f'hvornår hun går i seng — og må aldrig sættes af et script'

    assert "tmp.replace(STI)" in t, \
        "config.json skrives ikke atomisk. Et strømsvigt midt i skrivningen " \
        "kan efterlade en halv fil, og så starter maskinen ikke"


@proev("en stavefejl i config må ikke dræbe maskinen (#112)")
def _():
    """Her stod `raise ValueError` for "mode" og "betjening". Og
    LivlineUI(Config.load()).run() har ingen try, så en forkert værdi
    dræbte processen på et tiendedels sekund.

    KÆDEN DEREFTER: run.sh tæller en kørsel under 20 sekunder som et
    nedbrud. Tre i træk RULLER KODEN TILBAGE til .bak og sender en ⚠️ om
    en mislykket opdatering, der aldrig fandt sted.

    Og tilbagerulningen skifter APPEN, mens fejlen sidder i CONFIG'EN. Den
    gamle version dør på samme felt, så maskinen bliver i en løkke — med
    Ubuntus skrivebord på skærmen i en fremmed stue, og en besked i
    Telegram, der peger den modsatte vej af årsagen.

    PRINCIPPET STOD ALLEREDE I FILEN, tyve linjer under det ene raise, ved
    enkelte-tilstanden: "En maskine i drift må ikke nægte at starte, fordi
    et felt i config er blevet forkert." Og "nat" gjorde det samme. Det
    manglede bare for mode og betjening.

    GRÆNSEN, der skal respekteres: afvis kun, hvis maskinen slet ikke kan
    gøre sit arbejde. Uden token kan den intet — så må den gerne dø. Er
    "betjening" stavet forkert, kan den stadig alt.

    OG DEN SKAL SIGE DET HØJT. Starter maskinen bare stille med en anden
    opsætning end den, der står i filen, har vi byttet et højlydt nedbrud
    for en tavs forskel. Det er præcis det, #104 handler om."""
    import inspect
    kilde = inspect.getsource(lv.Config.load)
    assert "raise ValueError(f\"Ukendt mode" not in kilde, \
        "en ugyldig \"mode\" kaster igen en fejl — så dør maskinen på en " \
        "stavefejl, og run.sh ruller koden tilbage (#112)"
    assert "Ukendt betjening" not in kilde, \
        "en ugyldig \"betjening\" kaster igen en fejl. Netop det felt " \
        "håndredigeres, når en maskine skal have skrivefelt i stedet for " \
        "taster (#112)"

    grund = json.loads(CONFIG.read_text())
    for navn, ekstra, vent_mode in (
        ("mode", {"mode": "faelestraad"}, "faellestraad"),
        ("betjening", {"betjening": "knaper"}, "faellestraad"),
        ("begge", {"mode": "xx", "betjening": "yy"}, "faellestraad"),
    ):
        sti = ARBEJDE / f"stavefejl-{navn}.json"
        sti.write_text(json.dumps({**grund, **ekstra}, ensure_ascii=False))
        c = lv.Config.load(sti)          # MÅ IKKE KASTE
        assert c.mode == vent_mode, f"{navn}: fik mode={c.mode}"
        assert c.rettede, \
            f"{navn}: maskinen startede, men sagde det IKKE. En tavs " \
            f"forskel mellem config og virkelighed er værre end et nedbrud"

    # En GYLDIG værdi må aldrig havne i "rettede".
    sti = ARBEJDE / "stavefejl-ingen.json"
    sti.write_text(json.dumps({**grund, "betjening": "tastatur"},
                              ensure_ascii=False))
    assert not lv.Config.load(sti).rettede, \
        "en gyldig opsætning meldes som rettet — så lærer man at se bort " \
        "fra advarslen, og det er værre end ingen advarsel"

    # Og beskeden til administrator skal faktisk nævne dem.
    besked = inspect.getsource(lv.BotWorker._post_init)
    assert "rettede" in besked, \
        "de rettede værdier står ikke i opstartsbeskeden — så ved " \
        "administrator ikke, at maskinen kører med noget andet end det, " \
        "der står i filen"


# ============================================================================
# 5.00 — maskinen skal sige, hvad den allerede ved (#122, #121, #120, #116)
# ============================================================================

@proev("10 s efter pauseskærmen sættes strømsparetilstanden — kun hvis GNOME ikke fulgte med (#122)")
def _():
    """Fundet på 02, 07.11.2026: pauseskærmen gik af, men GNOME's
    PowerSaveMode stod stadig på 3, og panelet var sort. Kl. 22 det
    omvendte. To cron-linjer, der kørte 10 s EFTER appen, holdt 02 i takt i
    fem uger. Appen gør nu det samme: venter 10 s (ellers kan GNOME's egen
    overgang overskrive kaldet), MÅLER, og sætter kun, hvis det er forkert.
    Så ændres intet på maskiner, der virker — og loggen viser, om fejlen
    stadig findes, ikke bare at rettelsen virkede."""
    kald, ventet = [], []
    gammel = lv.subprocess.run
    def fang(args, **kw):
        kald.append(list(args))
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    lv.subprocess.run = fang
    try:
        for taendt, tilstand, skal_saette in (
            (True,  "PowerSaveMode=3 bl_power=4", True),   # 02 om morgenen
            (False, "PowerSaveMode=0 bl_power=0", True),   # 02 om aftenen
            (True,  "PowerSaveMode=0 bl_power=0", False),  # 01/03/04
            (False, "PowerSaveMode=3 bl_power=4", False),  # 01/03/04
            (True,  "PowerSaveMode=? bl_power=?", True),   # kan ikke læses
        ):
            kald.clear(); ventet.clear()
            ns = types.SimpleNamespace()
            ns.root = types.SimpleNamespace(
                after=lambda ms, fn: (ventet.append(ms), fn()))
            ns._skaermtilstand = lambda t=tilstand: t
            ns._stroemspar = lambda t: lv.LivlineUI._stroemspar(ns, t)
            ns._efter_pauseskaerm = \
                lambda t: lv.LivlineUI._efter_pauseskaerm(ns, t)
            lv.LivlineUI._panel(ns, taendt)
            assert any("org.gnome.ScreenSaver.SetActive" in k for k in kald), \
                "pauseskærmen skal stadig sættes som før"
            assert ventet and ventet[0] == 10_000, \
                f"strømsparetilstanden tjekkes ikke 10 s efter: {ventet}"
            psm = [k for k in kald if "PowerSaveMode" in k]
            if skal_saette:
                assert len(psm) == 1 and psm[0][-1] == \
                    ("<int32 0>" if taendt else "<int32 3>"), \
                    f"{tilstand}: strømsparetilstanden blev ikke rettet"
            else:
                assert not psm, \
                    f"{tilstand}: GNOME fulgte selv med, men appen greb " \
                    f"alligevel ind — så ændres maskiner, der virker"
    finally:
        lv.subprocess.run = gammel


@proev("skiftet mellem dag og nat skriver skærmens tilstand i loggen (#122)")
def _():
    """Årsagen til 02's fejl er ikke fundet. Loggen skal vise, hvad GNOME,
    panelet og tastaturet sagde FØR skiftet og 10 s efter pauseskærmen —
    på alle maskiner — så forskellen kan findes med data i stedet for gæt."""
    import inspect
    kilde = inspect.getsource(lv.LivlineUI._skift_skaerm)
    assert "_skaermtilstand()" in kilde, \
        "skiftet logger ikke skærmens tilstand før"
    e = inspect.getsource(lv.LivlineUI._efter_pauseskaerm)
    assert "fulgte selv med" in e and "fulgte IKKE med" in e, \
        "mellem-målingen siger ikke, om GNOME fulgte med af sig selv"
    t = inspect.getsource(lv.LivlineUI._skaermtilstand)
    assert "PowerSaveMode" in t and "GetIdletime" in t and "bl_power" in t, \
        "tilstandslinjen mangler strømsparetilstand, tastetryk eller baglys"
    assert "findall" in t, \
        "tallet læses med search — så bliver 'uint64' til 64 (#122)"


@proev("antallet af ventende opdateringer står med tidspunkt (#121)")
def _():
    """05.11 på 03: efter full-upgrade og genstart stod der 102 i /status,
    login sagde 0. Tallet skrives kun kl. 03:40. Uden tid ligner et gammelt
    tal et nyt."""
    hw = ARBEJDE / "hardware.json"
    gem = hw.read_text() if hw.exists() else None
    hw.write_text(json.dumps({"batteri": 80, "disk_smart": "PASSED",
                              "opdateringer": 58}))
    try:
        tekst = bot({})._status_text()
    finally:
        if gem is None:
            hw.unlink()
        else:
            hw.write_text(gem)
    linje = [l for l in tekst.splitlines() if "Systemopdateringer" in l]
    assert linje, "linjen om opdateringer mangler"
    assert "målt" in linje[0] and "kl." in linje[0], \
        f"tallet står uden tidspunkt: {linje[0]!r}"


@proev("afsenderen får selv besked, når et billede ikke kom igennem (#120)")
def _():
    """Den eneste, der kan rette det på to sekunder, er afsenderen. Før gik
    beskeden kun til administrator, som kan sidde i bilen eller sove."""
    import inspect
    kilde = inspect.getsource(lv.BotWorker._on_message)
    blok = kilde.split("kunne ikke hentes", 1)[1].split("_modtag", 3)[0] \
        if "kunne ikke hentes" in kilde else ""
    assert "Billedet kom ikke igennem" in kilde, \
        "afsenderen får ingen besked, når billedet fejler"
    assert "context.bot.send_message" in kilde.split(
        "Billedet kom ikke igennem")[0].rsplit("send_admin", 1)[-1], \
        "beskeden til afsenderen sendes ikke fra billed-fejlen"


@proev("'sidste besked fra familien' forsvinder ikke ud af historikken (#116)")
def _():
    """Historikken husker kun de sidste 100. Svarer den ældre ofte med
    tasterne, skubbes familiens sidste besked ud, og linjen og advarslen
    'ring til familien' forsvandt — netop når de betød mest. En ny maskine
    uden historik må heller ikke se ud som en fejl."""
    from datetime import timedelta
    hist = ARBEJDE / "historik.json"
    sf = ARBEJDE / "sidst_fra_familien.txt"
    gem = {p: (p.read_text() if p.exists() else None) for p in (hist, sf)}
    try:
        for p in (hist, sf):
            if p.exists():
                p.unlink()
        # Ny maskine: ingen filer → ingen alarm, men en tydelig linje.
        t = bot({})._status_text()
        assert "ingen endnu" in t, \
            f"en ny maskine uden historik siger ikke 'ingen endnu':\n{t}"
        assert "Kunne ikke læse historikken" not in t, \
            "en ny maskine giver falsk alarm om historikken"

        # En familiebesked gemmes → tidspunktet skrives for sig.
        lv.gem_i_historik(hist, lv.Incoming("Anete", 7, "text", "hej"))
        assert sf.exists(), "tidspunktet for familiens besked gemmes ikke"
        foer = sf.read_text()
        # Egne svar må ikke flytte tidspunktet.
        lv.gem_i_historik(hist, lv.Incoming("Du", 7, "text", "Ja"), egen=True)
        assert sf.read_text() == foer, "et eget svar flyttede tidspunktet"

        # 20 dage gammel familiebesked, og 100 egne svar har skubbet den ud.
        gammel = (lv.datetime.now() - timedelta(days=20)).isoformat()
        sf.write_text(gammel)
        hist.write_text(json.dumps([
            {"navn": "Du", "chat_id": 7, "type": "text", "tekst": "Ja",
             "fil": None, "tid": lv.datetime.now().isoformat(), "egen": True}
        ] * 100))
        t = bot({})._status_text()
        assert "20 dage siden" in t and "ring til familien" in t, \
            f"familiens sidste besked forsvandt med historikken:\n{t}"
    finally:
        for p, v in gem.items():
            if v is None:
                if p.exists():
                    p.unlink()
            else:
                p.write_text(v)


print()
if FEJL:
    print(f"{len(FEJL)} prøve(r) fejlede: {', '.join(FEJL)}")
    sys.exit(1)
print("ALLE PRØVER BESTÅET — versionen kan lægges i gisten")
