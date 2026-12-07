#!/usr/bin/env bash
# Livline-PC installationsscript (Ubuntu 26.04 LTS)
INSTALL_VER="5.00"
# Brug:  sudo bash install.sh
# Forudsætning: livline_bot.py ligger i samme mappe.
#
# INSTALL_VER står i linje 3, så man kan se hvilket script man har uden at
# læse det. Scriptet og programmet skal følges ad: en gist, hvor kun den ene
# fil blev opdateret, er set flere gange, og fejlen viser sig først, når
# installationen mangler noget, den nye app regner med. Derfor afbryder
# scriptet, hvis de to numre ikke er ens.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then echo "Kør med sudo."; exit 1; fi
HERE="$(cd "$(dirname "$0")" && pwd)"

# ER DET OVERHOVEDET PROGRAMMET? Set i drift tre gange: den forkerte fil
# blev lagt i gisten (prøvefilen livline-test.py), og fejlen viste sig
# først, da maskinen ikke ville starte. Filen skal indeholde både
# versionsnummeret og brugerfladen for at være det rigtige program.
if [[ ! -f "$HERE/livline_bot.py" ]]; then
    echo "FEJL: livline_bot.py findes ikke i $HERE"; exit 1
fi
if ! grep -q '^VERSION = "' "$HERE/livline_bot.py" \
   || ! grep -q '^class LivlineUI' "$HERE/livline_bot.py"; then
    echo "FEJL: $HERE/livline_bot.py ligner ikke Livline-programmet."
    echo "      (mangler VERSION eller class LivlineUI — er det prøvefilen?)"
    exit 1
fi
APP_VER=$(grep -m1 '^VERSION = "' "$HERE/livline_bot.py" | cut -d'"' -f2)
DOC_VER=$(grep -m1 '^VERSION ' "$HERE/livline_bot.py" | awk '{print $2}')

# Filens eget hoved skal sige det samme som konstanten. Stod der før 4.35
# øverst i en fil, der kørte 4.51 — og hovedet er det, mennesker læser.
if [[ "$DOC_VER" != "$APP_VER" ]]; then
    echo "FEJL: livline_bot.py siger v$DOC_VER øverst, men VERSION = $APP_VER."
    echo "      Filen er redigeret halvt. Hent den frisk fra gisten."
    exit 1
fi
if [[ "$INSTALL_VER" != "$APP_VER" ]]; then
    echo "FEJL: install.sh er v$INSTALL_VER, men livline_bot.py er v$APP_VER."
    echo "      Kun den ene fil er opdateret i gisten. Hent begge igen."
    exit 1
fi

echo "== Livline-PC installation (app v$APP_VER · install.sh v$INSTALL_VER) =="
# -s: tokenen vises ikke på skærmen. Den er maskinens eneste hemmelighed,
# og en installation foregår ofte med nogen kigger med.
read -rsp "Bot-token (fra @BotFather): " TOKEN; echo
read -rp "Dit admin chat_id (din egen Telegram): " ADMIN_ID
[[ "$ADMIN_ID" =~ ^-?[0-9]+$ ]] || { echo "FEJL: chat_id skal være et tal."; exit 1; }
[[ "$TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || {
    echo "FEJL: tokenen ser ikke rigtig ud (forventet form 123456789:AA…)."; exit 1; }
read -rp "Maskinnavn (fx 'Farmors Livline'): " MACHINE_NAME
# ET SPØRGSMÅL MINDRE (v4.95). Der blev spurgt om tilstand, og "enkelte"
# var et gyldigt svar. Den tilstand er slået fra: samtaleskift kræver
# F2-F12, og det kræver et tastaturdæk med navnene over de taster — et dæk,
# der ikke findes endnu.
#
# Et spørgsmål, hvor det ene svar ikke virker, er en fælde ved et bord kl.
# 23. Nu er der ikke noget at svare forkert på.
#
# Se opgave #77. Tilstanden er ikke kasseret, og koden er bevaret.
MODE=faellestraad
read -rp "Update-URL til /opdater (enter = slået fra): " UPDATE_URL
UPDATE_URL=${UPDATE_URL:-}

# SIGNERING SKAL VÆRE OBLIGATORISK, NÅR /opdater ER TÆNDT.
#
# Appen kontrollerer kun underskriften, hvis /etc/livline/opdater.pub
# findes — og installationen lagde den aldrig på. En ny maskine med en
# update-URL tog derfor imod hvad som helst fra den adresse og kørte det.
# Det er fail-OPEN, og det er den forkerte vej: en overtaget GitHub-konto
# eller en ændret adresse var nok til at få egen kode ind i en stue.
#
# Nu er det fail-CLOSED. Er der en update-URL, skal der være en nøgle,
# ellers slås /opdater fra. Syntakstjek og prøvekørsel viser, at kode KAN
# køre — de siger intet om, hvem der har sendt den.
#
# Nøglen skal komme et andet sted fra end koden. Ligger de begge i det
# samme repo, beskytter underskriften mod ingenting. Derfor en fil, du
# har med — typisk fra USB-nøglen, hvor sikkerhedskopien også ligger.
NOEGLEFIL=""
if [[ -n "$UPDATE_URL" ]]; then
    echo
    echo "/opdater kræver den OFFENTLIGE nøgle (opdater.pub), så maskinen kan"
    echo "kontrollere, at en ny version er underskrevet af dig. Den ligger"
    echo "typisk på din USB-nøgle. Uden den slås /opdater fra."
    # VED GENKØRSEL MÅ ET ENTER IKKE SLÅ /opdater FRA.
    #
    # Spørgsmålet var skrevet til en NY maskine, hvor et tomt svar rimeligt
    # betyder "jeg har ingen nøgle". På en maskine i DRIFT, hvor nøglen
    # allerede ligger, betød samme tryk, at signeringen blev slået fra —
    # på en maskine i en fremmed stue, uden at nogen havde bedt om det.
    #
    # Nu afhænger spørgsmålet af, hvad der faktisk ligger på maskinen.
    # Se også #107: install nægter at kopiere en fil over sig selv, så den,
    # der svarede "/etc/livline/opdater.pub", fik scriptet til at stoppe
    # midt i en installation. Begge fælder havde samme rod — spørgsmålet
    # gik ud fra, at maskinen var ny.
    if [[ -f /etc/livline/opdater.pub ]]; then
        echo "  (Der ligger allerede en nøgle på maskinen. ENTER beholder den.)"
        read -rp "  Sti til opdater.pub (enter = behold den, der ligger der): " NOEGLEFIL
    else
        read -rp "  Sti til opdater.pub (enter = slå /opdater fra): " NOEGLEFIL
    fi
    if [[ -z "$NOEGLEFIL" && -f /etc/livline/opdater.pub ]]; then
        echo "  beholder den nøgle, der allerede ligger på maskinen ✔"
    elif [[ -z "$NOEGLEFIL" ]]; then
        echo "  /opdater SLÅS FRA — ingen nøgle angivet."
        echo "  Maskinen opdateres i stedet i hånden over Tailscale."
        UPDATE_URL=""
    elif [[ ! -f "$NOEGLEFIL" ]]; then
        echo "  FEJL: '$NOEGLEFIL' findes ikke. /opdater slås fra."
        UPDATE_URL=""; NOEGLEFIL=""
    elif ! openssl pkey -pubin -in "$NOEGLEFIL" -noout 2>/dev/null; then
        # En fil, der ikke ER en offentlig nøgle, ville give en maskine,
        # der afviser ALLE opdateringer — og fejlen ville først vise sig
        # den dag, du havde travlt med at rette noget.
        echo "  FEJL: '$NOEGLEFIL' er ikke en gyldig offentlig nøgle."
        echo "  (Kontrollér med: openssl pkey -pubin -in FIL -noout)"
        echo "  /opdater slås fra."
        UPDATE_URL=""; NOEGLEFIL=""
    else
        echo "  nøglen ser rigtig ud ✔"
    fi
fi

# NØDNETTET. Det net, maskinen kan finde, når familiens eget er væk, og du
# står i stuen med telefonen som hotspot. Uden det skal der kabel eller
# tastatur til — og tastaturet ligger under et stykke papir.
#
# Navn og kode står IKKE i scriptet, selv om det ville være nemmere. Filen
# her ligger i et offentligt repo: enhver kunne så lave et net med samme
# navn og kode i nærheden af maskinen, og maskinen ville koble sig på det
# af sig selv. Du taster dem i stedet — det er dit eget nødnet, og du
# kender det udenad.
#
# ENTER SPRINGER OVER. En maskine uden nødnet er bedre end en installation,
# der går i stå, fordi nogen ikke kunne huske koden.
echo
echo "Nødnet (valgfrit): det net, maskinen tager, når familiens er væk."
echo "Typisk din telefons hotspot. Tryk blot Enter for at springe over."
read -rp "  Navn på nødnettet (enter = intet): " NOEDNET
NOEDPSK=""
if [[ -n "$NOEDNET" ]]; then
    read -rsp "  Kode til \"$NOEDNET\" (mindst 8 tegn): " NOEDPSK; echo
    if [[ ${#NOEDPSK} -lt 8 ]]; then
        echo "  FEJL: koden skal være mindst 8 tegn. Nødnettet springes over."
        NOEDNET=""; NOEDPSK=""
    else
        # Tastes to gange. Koden kan ikke ses, mens den skrives, og en
        # tastefejl ville først vise sig den dag, maskinen skulle bruge
        # nettet — altså netop når intet andet virker.
        read -rsp "  Skriv den igen: " NOEDPSK2; echo
        if [[ "$NOEDPSK" != "$NOEDPSK2" ]]; then
            echo "  FEJL: de to koder er ikke ens. Nødnettet springes over."
            NOEDNET=""; NOEDPSK=""
        fi
        NOEDPSK2=""
    fi
fi
# Kiosk-bruger: SKAL være den bruger, den grafiske session logger ind som,
# ellers starter appen aldrig. Vi foreslår derfor den bruger, GDM allerede
# har autologin på (typisk den, du oprettede under Ubuntu-installationen),
# og ellers den eneste rigtige bruger på maskinen.
GDM_CONF=$(ls /etc/gdm*/custom.conf 2>/dev/null | head -1 || true)
SUGGESTED=""
[[ -n "$GDM_CONF" ]] && SUGGESTED=$(grep -oP '^AutomaticLogin=\K.*' "$GDM_CONF" 2>/dev/null || true)
[[ -z "$SUGGESTED" ]] && SUGGESTED=$(awk -F: '$3>=1000 && $3<65534 {print $1}' /etc/passwd | head -1)
SUGGESTED=${SUGGESTED:-livline}
read -rp "Kiosk-brugernavn (enter = $SUGGESTED): " KIOSK_USER
KIOSK_USER=${KIOSK_USER:-$SUGGESTED}
if ! id -u "$KIOSK_USER" &>/dev/null; then
    echo "ADVARSEL: brugeren '$KIOSK_USER' findes ikke og bliver oprettet."
    echo "Er det ikke den bruger, skærmen logger ind som, starter appen aldrig."
    read -rp "Fortsæt? [j/N]: " SVAR
    [[ "$SVAR" =~ ^[jJyY]$ ]] || { echo "Afbrudt."; exit 1; }
fi

echo "-- Installerer pakker..."
# Et spejl, der hikker, må ikke kunne stoppe en installation. Set i drift:
# dk.archive.ubuntu.com var midt i en synkronisering, apt-get update fejlede,
# og set -e afbrød hele scriptet — på en maskine, hvor hver eneste pakke i
# forvejen var installeret. Fejler det HER, går vi videre med de lister,
# maskinen allerede har; mangler der reelt en pakke, råber install nedenfor.
apt-get update -q || echo "   ADVARSEL: pakkelisterne kunne ikke hentes fuldt ud"
apt-get install -y -q python3 python3-pip python3-venv python3-tk python3-pil \
    python3-pil.imagetk \
    xvfb smartmontools fonts-noto-color-emoji cron openssl
#   INGEN AFSPILLER OG INGEN LYDPAKKER. mpv, ffmpeg og alsa-utils er væk.
#                     Livline er skærm og tastatur: video vises ikke,
#                     talebeskeder afspilles ikke, og maskinen bipper ikke.
#                     Lyd er telefonens arbejde — og i den aldersgruppe
#                     høres en besked bedre i et høreapparat end i en
#                     højttaler i en stue.
#   xvfb            → /opdater prøvekører en ny version, før den installeres
#   smartmontools   → diskens SMART-status med i heartbeat
#   noto-color-emoji→ giver emoji en chance for at vises (test på skærmen!)
#   cron            → uden den virker INGEN af de fire tidsstyrede opgaver
#   python3-venv    → afhængighederne holdes for sig selv, se nedenfor
#   openssl         → verificerer signaturen på en ny version (valgfrit, se
#                     "Signeret /opdater" i byggevejledningen)
systemctl enable --now cron 2>/dev/null || true

echo "-- Virtuelt Python-miljø (holder afhængighederne for sig selv)..."
# Tidligere blev python-telegram-bot installeret globalt med
# --break-system-packages. Det flag findes af en grund: Ubuntu beskytter
# systemets egen Python (PEP 668), fordi pip ellers kan overskrive pakker,
# som systemværktøjer afhænger af. Vi brød den beskyttelse, og prisen var
# en fælde med lang lunte: ved en større systemopgradering kan Python
# skifte version, biblioteket forsvinde fra stien — og appen ville ikke
# starte. Rollback ville være magtesløs, for den gendanner appens kode,
# ikke miljøet omkring den.
#
# --system-site-packages er nødvendigt: tkinter og PIL kan ikke installeres
# med pip, de kommer fra apt. Pakker i miljøet vinder over systemets, så
# python-telegram-bot er stadig isoleret.
VENV=/opt/livline/venv
install -d /opt/livline
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
# --ignore-installed er IKKE overflødigt. Med --system-site-packages ser pip
# også pakker uden for miljøet, og finder den en kopi der, springer den over
# med "Requirement already satisfied" — tilsyneladende uden problemer.
# Miljøet ville så være tomt, og appen ville køre videre på den globale
# pakke, altså præcis det, vi ville væk fra. Det rammer hver eneste maskine,
# hvor python-telegram-bot tidligere blev installeret med
# --break-system-packages. Fanget ved en prøveinstallation, ikke i koden.
"$VENV/bin/pip" install --quiet --ignore-installed "python-telegram-bot>=22,<23"
# ... og så kontrolleres det. En påstand om isolering er ikke isolering.
"$VENV/bin/python" - <<'PYEOF'
import pathlib, sys
import telegram, tkinter, PIL          # noqa: F401 — skal kunne importeres
miljoe = pathlib.Path(sys.prefix).resolve()
sti = pathlib.Path(telegram.__file__).resolve()
if miljoe not in sti.parents:
    raise SystemExit(
        f"FEJL: python-telegram-bot ligger uden for miljøet ({sti}).\n"
        "       Afhængighederne er ikke isolerede — installation afbrudt.")
print(f"   miljø ok: python-telegram-bot {telegram.__version__} i venv")
PYEOF

echo "-- Sikrer bruger og mapper..."
id -u "$KIOSK_USER" &>/dev/null || useradd -m -s /bin/bash "$KIOSK_USER"
usermod -s /bin/bash "$KIOSK_USER"   # grafisk autologin kræver rigtig shell
install -d -o "$KIOSK_USER" -g "$KIOSK_USER" /var/lib/livline /var/lib/livline/media
install -d /opt/livline /etc/livline

echo "-- Kopierer program..."
install -m 755 "$HERE/livline_bot.py" /opt/livline/livline_bot.py
# kiosk-brugeren skal kunne udskifte programmet ved /opdater
chown -R "$KIOSK_USER":"$KIOSK_USER" /opt/livline

# ROOT KØRER ALDRIG NOGET FRA EN MAPPE, KIOSK-BRUGEREN KAN SKRIVE I.
#
# /opt/livline ejes af kiosk-brugeren — det SKAL den, for /opdater
# udskifter livline_bot.py og lægger en .bak ved siden af. Men mappen lå
# før også med de to scripts, root kører fra cron: netcheck.sh hvert
# kvarter og hardware.py hver nat.
#
# Filerne selv var root-ejede, men MAPPEN var ikke. Og den, der må skrive
# i en mappe, må også omdøbe og erstatte filerne i den. Kunne nogen køre
# kode som Livline-brugeren — gennem et billede, der vælter Pillow, eller
# en Python-pakke, der bliver overtaget — kunne de lægge deres egen
# netcheck.sh og have root et kvarter senere.
#
# Derfor bor de to nu her, hvor kun root må skrive:
install -d -o root -g root -m 755 /usr/local/libexec/livline
# Ryd op efter tidligere installationer, så de gamle ikke bliver liggende
# og forvirre den, der leder efter dem.
rm -f /opt/livline/netcheck.sh /opt/livline/hardware.py

echo "-- Syntakstjek..."
"$VENV/bin/python" -m py_compile /opt/livline/livline_bot.py || {
    echo "FEJL: livline_bot.py har en syntaksfejl — installation afbrudt."; exit 1; }

echo "-- Skriver konfiguration..."
# JSON skrives af python, ikke af skallen. Et maskinnavn med anførselstegn
# eller en backslash ("Mor's PC" er harmløst, 'Farmors "Livline"' er ikke)
# ville ellers ødelægge filen — og appen ville ikke starte, uden at det
# stod noget sted, hvorfor.
#
# INSTALL.SH EJER OTTE FELTER. ALT ANDET I FILEN RØRER DEN IKKE.
#
# Her blev filen før skrevet HELT forfra. Appen kender 23 felter; de 15,
# install.sh ikke skriver, forsvandt ved hver genkørsel — og fire af dem
# kan ikke genskabes af koden, for de beskriver noget uden for maskinen:
#
#   betjening  knapper eller skrivefelt — om der overhovedet ER svartaster
#   svar       hvad maskinen sender
#   taster     hvilken tast der sender hvad — altså hvad der står på papiret
#   nat        hvornår skærmen slukker i netop den stue
#
# Hvad det kostede: en maskine, sat til skrivefelt, blev ved en genkørsel
# til en knap-maskine igen. Den starter, den virker — den er bare blevet
# en anden maskine. Og på en maskine med dækken ville tasterne falde
# tilbage til standarden, mens papiret sagde noget andet.
#
# Og de to værktøjer trak hver sin vej: livline-vis (og /vis hjemmefra)
# skriver "betjening" IND i filen; install.sh tog det UD igen. To rigtige
# mekanismer, der ikke kendte hinanden — tredje gang samme mønster blev
# fundet den 20.10.2026.
#
# DEN GAMLE BEGRUNDELSE STÅR VED MAGT, MEN KUN SÅ LANGT DEN RÆKKER:
# udseendet (tema, skrift, linjebredde) hører til i programmets
# standardværdier, så hele flåden ser ens ud. Men betjening, svar, taster
# og nat må netop IKKE være ens — det er dem, der gør to maskiner
# forskellige.
#
# FILEN SKRIVES AF PYTHON, IKKE MED > FRA SKALLEN. En omdirigering tømmer
# filen, FØR python starter — så ville der ikke være noget at bevare.
# Skrivningen er atomisk (.tmp og et navneskift), så et strømsvigt midt i
# den ikke kan efterlade en halv config.
MACHINE_NAME="$MACHINE_NAME" MODE="$MODE" UPDATE_URL="$UPDATE_URL" \
TOKEN="$TOKEN" ADMIN_ID="$ADMIN_ID" python3 - <<'PYEOF'
import json, os, pathlib, sys

os.umask(0o077)          # tokenen må ikke ligge læsbar et øjeblik
STI = pathlib.Path("/etc/livline/config.json")

# LÆS DET, DER LIGGER. Er filen ulæselig, begynder vi forfra — men vi
# SIGER det. En ødelagt config, der forsvinder i tavshed, ville tage
# maskinens egen opsætning med sig uden at nogen opdagede det.
cfg = {}
if STI.exists():
    try:
        cfg = json.loads(STI.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            raise ValueError("config.json er ikke et objekt")
        print("   beholder den opsætning, der allerede står i config.json",
              file=sys.stderr)
    except Exception as e:
        print(f"   ADVARSEL: config.json kunne ikke læses ({e}).",
              file=sys.stderr)
        print("   Der skrives en ny. Tidligere opsætning er IKKE bevaret.",
              file=sys.stderr)
        cfg = {}

# DE FEM, DER LIGE ER SPURGT OM. De skal vinde over det, der stod i filen
# — det er netop derfor, der blev spurgt.
cfg["token"] = os.environ["TOKEN"]
cfg["admin_chat_id"] = int(os.environ["ADMIN_ID"])
cfg["machine_name"] = os.environ["MACHINE_NAME"]
cfg["mode"] = os.environ["MODE"]
cfg["update_url"] = os.environ["UPDATE_URL"]

# DE TRE, DER KUN SÆTTES, HVIS DE MANGLER.
#
# DAGSLYSSTYRKEN SKRIVES MED (4.96), selv om appen har samme standard.
# Grunden er ikke teknisk, men menneskelig: en indstilling, der ikke står
# i filen, findes ikke for den, der åbner filen. Og den her SKAL kunne
# findes — viser en stue sig lysere end forventet, rettes tallet her og
# maskinen genstartes. Det er forskellen på en linje og en køretur.
#
# 30 er målt, ikke valgt: fire maskiner har kørt på 2093 af 6818 = 30,7 %
# gennem 13.370 målinger, og de er set på i en uge. Før satte ingen
# tallet — det var hvad Ubuntu efterlod panelet på.
#
# Og NETOP derfor må en genkørsel ikke sætte den tilbage til 30, hvis
# nogen har rettet den for en lys stue. Derfor setdefault og ikke "=".
cfg.setdefault("media_dir", "/var/lib/livline/media")
cfg.setdefault("whitelist_path", "/var/lib/livline/whitelist.json")
cfg.setdefault("lysstyrke", 30)

tmp = STI.with_suffix(".tmp")
tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=4) + "\n",
               encoding="utf-8")
tmp.replace(STI)
PYEOF
python3 -c 'import json,sys; json.load(open("/etc/livline/config.json"))' || {
    echo "FEJL: config.json blev ikke gyldig JSON — installation afbrudt."; exit 1; }
# Bemærk: udseendet (tema, skrift, linjebredde, svarknapper m.m.) sættes i
# programmets standardværdier — ikke her. Så gælder samme udseende for hele
# flåden, og det kan ændres med én gist-opdatering + /opdater.
# Config-filen bruges kun til afvigelser hos den enkelte bruger.
chown root:"$KIOSK_USER" /etc/livline/config.json
chmod 640 /etc/livline/config.json

# Den offentlige nøgle: root-ejet, læsbar for alle. Den er ikke hemmelig
# — den kan kun KONTROLLERE en underskrift, ikke lave en. Men den må kun
# kunne ændres af root: kunne kiosk-brugeren skrive i den, kunne han
# udskifte den med sin egen og dermed godkende sin egen kode.
if [[ -n "$NOEGLEFIL" ]]; then
    # #107: install NÆGTER at kopiere en fil over sig selv og svarer
    # "are the same file". Med set -e stoppede hele scriptet dér — midt i
    # en installation på en maskine i drift. Og svaret var helt rimeligt:
    # man peger på den nøgle, man ved ligger rigtigt.
    #
    # -ef er sand, når de to stier er SAMME fil — også gennem et symlink
    # eller en anden sti til det samme sted. En sammenligning på navnet
    # ville ikke fange det.
    if [[ "$NOEGLEFIL" -ef /etc/livline/opdater.pub ]]; then
        echo "   opdater.pub er allerede den fil, der ligger på maskinen — intet kopieret ✔"
    else
        install -o root -g root -m 644 "$NOEGLEFIL" /etc/livline/opdater.pub
        echo "   opdater.pub lagt på maskinen — /opdater kræver underskrift ✔"
    fi
elif [[ -f /etc/livline/opdater.pub ]]; then
    echo "   opdater.pub lå der i forvejen — beholdt"
else
    echo "   ingen opdater.pub — /opdater er slået fra på denne maskine"
fi

# Tom whitelist ved førstegangsinstallation (familien tilføjes med /tilfoej)
if [[ ! -f /var/lib/livline/whitelist.json ]]; then
    echo '{}' > /var/lib/livline/whitelist.json
    chown "$KIOSK_USER":"$KIOSK_USER" /var/lib/livline/whitelist.json
fi

# FINDES NØGLEN TIL DAGSTYRKEN OVERHOVEDET?
#
# Det er her, en hård kontrol hører hjemme: på byggetid, hvor du står ved
# maskinen og kan gøre noget. IKKE i run.sh, som kører hver dag — der
# ville en afbrydelse efterlade et tomt skrivebord i en stue.
#
# Og der kontrolleres kun, at NØGLEN FINDES. Værdien kan ikke måles her:
# install.sh kører som root, og root har sine egne indstillinger. Den
# værdi, der betyder noget, hører til kiosk-brugerens session, og den
# findes endnu ikke. Værdien kontrolleres i stedet under indkøringen, på
# en kørende maskine.
#
# FJERNET I 4.96: KONTROLLEN AF 'idle-brightness'.
#
# Her stod en hård kontrol, der kunne afbryde hele installationen, hvis
# GNOME-nøglen 'idle-brightness' ikke fandtes. Begrundelsen lød rigtig:
# uden den ville dagstyrken blive GNOMEs 30 %, og det var for mørkt.
#
# DET VAR MÅLT FORKERT (10.10). GNOME dæmper aldrig, fordi appen holder
# en inhibit — så 'idle-brightness' kommer aldrig i spil. Målingen, der
# afviste det: 20 aflæsninger over 40 sekunder med et tastetryk midtvejs.
# Lyset stod fladt, og bl_power på 0. Havde GNOME dæmpet, ville tallet
# være sprunget ved tastetrykket.
#
# Vi havde altså en indstilling, en kontrol der kunne afbryde en
# installation, og en advarselslinje i loggen — alt sammen omkring en
# nøgle uden virkning. Det var den fjerde af den slags, vi fandt.
#
# Dagstyrken sættes nu af APPEN, én gang ved opstart, ud fra "lysstyrke"
# i config. Så kan den også ændres hjemmefra på en leveret maskine, og
# det kunne den ikke før.

echo "-- Opretter start-script med auto-genstart..."
# RUN_VER (inde i run.sh nedenfor) FØLGER IKKE APPEN AUTOMATISK.
#
# Den hæves kun, når run.sh FAKTISK er ændret. v4.97 og v4.98 rørte kun
# livline_bot.py, så run.sh skal være byte-identisk med 4.96's — og en
# maskine, der melder RUN_VER 4.96, har derfor et korrekt og
# tidssvarende run.sh. Hævede vi tallet alligevel, ville enhver maskine
# installeret før i dag se forældet ud uden at være det, og så er
# tallet ubrugeligt til netop det, det er til: at se, om omgivelserne
# er bagud (#87).
#
# OG KOMMENTAREN STÅR HER, UDEN FOR HEREDOC'EN, AF EN MÅLT GRUND.
# Den blev første gang skrevet INDE i filen, lige over RUN_VER. Men
# alt mellem linjen nedenfor og EOF skrives ud som run.sh — så otte
# kommentarlinjer om at filen ikke var ændret, ændrede filen.
# Opdaget 15.10.2026, fordi md5sum af run.sh på maskine 04 ikke
# stemte med 01's efter en genkørsel. En kommentar inde i en heredoc
# er ikke en kommentar; den er indhold.
# HVOR gsettings-LINJERNE I run.sh LANDER — MÅLT 21.10.2026.
#
# Nedenfor i run.sh står en række "gsettings set ..." uden sudo. Det ser
# ud som en forglemmelse, fordi install.sh kræver root (linje 14), og ét
# andet sted i scriptet står der udtrykkeligt "sudo -u $KIOSK_USER
# gsettings". Mistanken er rimelig — og den er forkert.
#
# De linjer er en del af RUN.SH, ikke af install.sh. run.sh køres af
# kiosk-brugerens autostart, så gsettings skriver i HENDES database. Det
# ene sted med "sudo -u" står uden for denne heredoc, hvor scriptet
# virkelig er root — derfor den forskel.
#
# MÅLT PÅ MASKINE 04:
#   kiosk: ''         <- vores indstilling
#   root:  'Super'    <- standarden, urørt
# Havde de landet hos root, ville det have været omvendt.
#
# SÅDAN MÅLES DET, hvis tvivlen kommer igen: vælg en indstilling, hvis
# STANDARDVÆRDI er en ANDEN end den, vi sætter. Første forsøg brugte
# enable-hot-corners, som i forvejen er false i Ubuntu — den prøve kunne
# ikke fejle og målte derfor ingenting.
#
#   DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus \
#       gsettings get org.gnome.mutter overlay-key
#   sudo gsettings get org.gnome.mutter overlay-key
#
# OG EN SIDEGEVINST VED AT DE LIGGER I run.sh: de sættes ved HVER start.
# Har nogen rodet med dem, er de tilbage efter næste genstart.
cat > /opt/livline/run.sh <<'EOF'
#!/usr/bin/env bash
# RUN_VER — VERSIONEN AF DENNE FIL (4.96).
#
# Den står her af en konkret grund, fundet 06.10: /opdater udskifter KUN
# livline_bot.py. run.sh og alle GNOME-indstillingerne bliver stående fra
# den dag, install.sh sidst kørte på maskinen.
#
# En maskine kan altså køre ny app med gamle omgivelser — og det kunne
# ikke ses udefra. Maskine 01 havde app 4.81 og run.sh fra 27. september
# med fire indstillinger, der aldrig var ankommet: Orca-genvejen var
# levende, lydene var tændt, og lysføleren var tændt. Det tog en halv
# times måling at opdage.
#
# Nu skrives den i loggen ved hver opstart, så afvigelsen kan SES.
# Sammenlign med appens egen version: er de ikke i familie, skal
# install.sh køres igen. Det er ufarligt — målt 11.10 giver en genkørsel
# en byte-identisk run.sh (#50).
RUN_VER="4.96"

# KUN ÉN STARTER AD GANGEN. Uden denne lås kunne to run.sh-løkker køre
# samtidig (fx efter manuel start under fejlsøgning). De starter hver sin
# kopi af appen, Telegram tillader kun én forbindelse, kopierne skubber
# hinanden af og dør hurtigt — og rollback-tælleren tolker det som en
# defekt ny version og ruller tilbage uden grund.
exec 9>/run/lock/livline.lock 2>/dev/null || exec 9>/tmp/livline.lock
if ! flock -n 9; then
    echo "Livline: en starter kører allerede — afslutter" | logger -t livline
    exit 0
fi
# VENT PÅ, AT SKRIVEBORDET ER FÆRDIGT MED AT STARTE.
#
# Set i drift to gange: appen kørte, men skærmen viste Ubuntu-logoet.
# Logoet er ikke et vindue — det er Plymouth, som tegner direkte på
# skærmen under opstarten. Vinduesvagten kan derfor ikke lægge sig foran
# det, uanset hvor mange gange den prøver: den flytter vinduer, og et
# opstartsbillede er ikke et vindue.
#
# Starter appen, før GNOME er færdig, bygger den sit vindue ind i en
# session, der endnu ikke tegner. Løsningen er ikke at kæmpe hurtigere,
# men at lade være med at starte kapløbet: vent til gnome-shell kører,
# og giv den så et par sekunder til at falde på plads.
#
# Prisen er nul. Maskinen starter kl. 07:59, og ingen sidder og venter.
for _ in $(seq 1 40); do
    pgrep -x gnome-shell >/dev/null 2>&1 && break
    sleep 1
done
sleep 5
logger -t livline "Skrivebordet er klar — starter Livline (run.sh v$RUN_VER)"

# Kiosk-indstillinger (kører i den grafiske session — virker på Wayland)
gsettings set org.gnome.desktop.session idle-delay 0 2>/dev/null || true
gsettings set org.gnome.desktop.screensaver lock-enabled false 2>/dev/null || true
gsettings set org.gnome.settings-daemon.plugins.power \
    sleep-inactive-ac-type 'nothing' 2>/dev/null || true
# ... OG på batteri. Set i drift: da strømmen blev taget for at afprøve
# genstart efter strømsvigt, skiftede maskinen til batteri, og så gjaldt
# skrivebordets BATTERIREGLER i stedet. Den gik i dvale — sort skærm,
# lysende tændknap — og lignede en slukket maskine.
#
# Det værste ved det: en sovende maskine bliver hverken tændt af
# "Power On with AC Attach" eller af urets alarm. Et kort strømsvigt hos
# en familie kunne altså lægge skærmen død, indtil nogen trykkede på en
# tast — og det er præcis den situation, ingen af dem opdager.
gsettings set org.gnome.settings-daemon.plugins.power \
    sleep-inactive-battery-type 'nothing' 2>/dev/null || true
gsettings set org.gnome.settings-daemon.plugins.power \
    sleep-inactive-battery-timeout 0 2>/dev/null || true
gsettings set org.gnome.settings-daemon.plugins.power \
    power-button-action 'nothing' 2>/dev/null || true

# DAGSLYSSTYRKEN SÆTTES IKKE LÆNGERE HER (4.96).
#
# Her stod 'idle-brightness 45' med en lang og fornuftig begrundelse om,
# at GNOME ejer lysstyrken om dagen, og at vi fortæller den hvor lyst det
# skal være i stedet for at skrive imod den.
#
# DET VAR FORKERT, OG DET BLEV MÅLT 10.10. GNOME dæmper aldrig, fordi
# appen holder en inhibit. 'idle-brightness' er den styrke, GNOME dæmper
# TIL — og når der aldrig dæmpes, bruges tallet aldrig. Alle fire
# maskiner stod på 2093 af 6818 = 30,7 %, og det var ikke 45 %. Det var
# hvad Ubuntu-installationen efterlod panelet på.
#
# Lærestykket fra dengang står stadig og er værd at huske: en
# BYGGETIDSKONTROL må ikke stå i noget, der kører hver dag. Den hårde
# kontrol lå først HER i run.sh med "exit 1" — fejlede den, startede
# appen aldrig, og der stod et tomt skrivebord i en stue.
#
# NU SÆTTER APPEN DEN SELV, én gang ved opstart, ud fra "lysstyrke" i
# config.json. To ting vindes ved det: hver maskine får det SAMME tal i
# stedet for hvad der lå i den brugte computer, og værdien kan ændres på
# en leveret maskine med en linje i config og en genstart. Før var en
# for mørk skærm hos en familie en køretur.

# LYSSENSOREN SKAL VÆRE SLÅET FRA — og kun den.
#
# T470s har en lysføler ved skærmen. Med den tændt følger lysstyrken
# rummets lys, uafhængigt af om nogen rører maskinen. Og Livline skriver
# selv en fast lysstyrke ("lysstyrke" i config). To, der skriver i den
# samme fil, giver et lys, der vandrer.
#
# DE TRE ANDRE ER FJERNET IGEN (04.10), og det er værd at læse hvorfor.
#
# Vi slog også idle-dim, idle-activation og night-light fra. Begrundelsen
# var den samme observation: lysstyrken varierede. Den observation var
# rigtig — GNOME dæmpede til 30 %, mens appen skrev fuld styrke tilbage
# hvert halve minut.
#
# Men rettelsen var forkert. Da GNOME ikke længere måtte dæmpe, SLUKKEDE
# et lag længere nede panelet i stedet — helt, hvert 15. sekund. Vi
# byttede en dæmpning, ingen bemærkede, for et blink, alle kunne se.
#
# Målt på maskine 04 den 04.10: med de tre sat tilbage til Ubuntus
# standard blev skærmen tændt i timevis, og GNOME dæmpede pænt til 30 %.
# Med dem slået fra skiftede bl_power mellem 0 og 4 hvert 15. sekund.
#
# Den rigtige løsning står nedenfor: appen beder sessionen om ikke at gå
# i dvale. Så dæmper GNOME aldrig, slukker aldrig — og der er ingen at
# slås med. At fjerne nogens indstillinger er ikke det samme som at
# overtage arbejdet.
gsettings set org.gnome.settings-daemon.plugins.power \
    ambient-enabled false 2>/dev/null || true

gsettings set org.gnome.desktop.notifications show-banners false 2>/dev/null || true
# GENVEJSTASTERNE SLÅS FRA. Set på hardware: et tryk på Windows-tasten
# åbner GNOME's aktivitetsoversigt, og så står skrivebordet foran appen.
# Vinduesvagten henter den tilbage, men der går op til 30 sekunder — og i
# mellemtiden sidder brugeren og kigger på noget helt andet, som hun ikke
# selv kan komme væk fra.
#
# Pointen er ikke at FANGE fejlen. Det er, at den ikke kan laves: en
# maskine, der fanger fejlen, kræver, at brugeren opdager, at noget gik
# galt. En maskine, hvor fejlen ikke kan laves, kræver ingenting.
gsettings set org.gnome.mutter overlay-key '' 2>/dev/null || true
gsettings set org.gnome.shell.keybindings toggle-overview "[]" 2>/dev/null || true
gsettings set org.gnome.desktop.wm.keybindings switch-applications "[]" 2>/dev/null || true
gsettings set org.gnome.desktop.wm.keybindings switch-windows "[]" 2>/dev/null || true
gsettings set org.gnome.desktop.wm.keybindings close "[]" 2>/dev/null || true
gsettings set org.gnome.desktop.wm.keybindings panel-run-dialog "[]" 2>/dev/null || true
gsettings set org.gnome.settings-daemon.plugins.media-keys terminal "[]" 2>/dev/null || true
# Hot corner fra: markør i øverste hjørne må ikke åbne aktivitetsoversigten
gsettings set org.gnome.desktop.interface enable-hot-corners false 2>/dev/null || true
# MASKINEN SKAL VÆRE TAVS — OG DET VAR DEN IKKE.
#
# Det her er dagens mest ubehagelige fund, og det er vores eget.
#
# Vi fjernede talebeskeder og video i 4.75 med begrundelsen "maskinen
# laver aldrig lyd". Det stod i ændringsloggen, i prøverne og i
# gennemgangsprompten som en kendsgerning. MÅLT PÅ MASKINE 02 den 05.10
# var det aldrig sandt:
#
#   pipewire og pipewire-pulse KØRTE
#   /usr/share/sounds/freedesktop/stereo/ lå der
#   event-sounds stod på TRUE
#   input-feedback-sounds stod på TRUE
#
# Og de to pactl-linjer, der skulle have ordnet det — både den gamle
# "sæt til 75 %" og min nye "sæt i nul" — gjorde INGENTING, for pactl er
# slet ikke installeret på maskinen. Fejlen blev slugt af "|| true".
#
# En systemlyd kl. 02 i Erlands lejlighed var altså mulig hele tiden. Han
# kan ikke skrue ned — volumenknapperne er under papiret — og skærmen
# bliver sort kl. 22, men lyden gjorde ikke.
#
# LÆRESTYKKET: en begrundelse, der bygger på "maskinen gør ikke X", skal
# måles på en maskine, før den skrives ned. Ellers bliver den en
# forudsætning, som alle senere beslutninger hviler på — og ingen
# efterprøver en forudsætning.
#
# Disse to nøgler er GNOMEs egne og kræver ingen pakke. De er målt til at
# findes på Ubuntu 26.04.
gsettings set org.gnome.desktop.sound event-sounds false 2>/dev/null || true
gsettings set org.gnome.desktop.sound input-feedback-sounds false \
    2>/dev/null || true
# Og et bælte oveni, hvis værktøjerne findes på en fremtidig maskine.
# De gør det ikke på vores — derfor er de IKKE det, vi regner med.
pactl set-sink-mute @DEFAULT_SINK@ 1 2>/dev/null || true
pactl set-sink-volume @DEFAULT_SINK@ 0% 2>/dev/null || true
wpctl set-mute @DEFAULT_AUDIO_SINK@ 1 2>/dev/null || true
# SKÆRMLÆSEREN SKAL IKKE KUNNE STARTES MED EN GENVEJSTAST.
#
# Vi har slået orca-autostart fra, og kommentaren der advarer mod præcis
# det her: "rammer nogen dens genvejstast, begynder maskinen at TALE — og
# ingen i stuen ved, hvordan man stopper den igen." Men vi havde kun
# lukket den ene dør. GNOME har en global genvej (Super+Alt+S), og den
# starter Orca uanset autostart. Fundet i en udefrakommende gennemgang.
#
# Tre hænder kan ramme den: en hjælper, et barnebarn, eller en hånd der
# glider hen over papiret. Og han kan ikke stoppe den: Orca fanger selv
# tasterne, og ingen af hans otte gør det.
#
# Derfor lukkes BÅDE genvejen og tilgængelighedsindstillingen.
# NØGLEN HEDDER "screenreader" I ÉT ORD — uden bindestreg.
#
# Jeg skrev først "screen-reader", og den nøgle findes ikke. gsettings
# svarede "Ingen sådan nøgle", fejlen blev slugt af "|| true", og
# genvejen var stadig levende: målt på maskine 02 stod den på
# ['<Alt><Super>s'] efter at "rettelsen" var kørt.
#
# Det er præcis den fejltype, vi har jaget hele ugen — en rettelse, der
# ser rigtig ud og ikke gør noget. Og den blev kun fundet, fordi vi
# MÅLTE bagefter i stedet for at tro på, at kommandoen havde virket.
#
# Bemærk forskellen: a11y-nøglen HAR bindestreg. De to hedder ikke det
# samme, og der er ingen logik i det — derfor står begge her, og derfor
# kontrollerer prøven navnene.
gsettings set org.gnome.settings-daemon.plugins.media-keys \
    screenreader "@as []" 2>/dev/null || true
gsettings set org.gnome.desktop.a11y.applications \
    screen-reader-enabled false 2>/dev/null || true

# TOUCHPADDET SLÅS FRA (4.96).
#
# Et touchpad er KAPACITIVT — det måler et elektrisk felt, ikke tryk. Og
# tastaturdækkenet er papir. Fundet ved praktisk brug 07.10: man kan
# betjene trackpaddet TVÆRS GENNEM dækkenet, uden at det ligner noget.
#
# Appen skjuler musemarkøren, men skjult er ikke slået fra. En hånd, der
# hviler på dækkenet, flytter en markør, ingen kan se, og et tryk klikker
# et sted, ingen ved hvor. Brugeren kan ikke fortælle, hvad der skete.
#
# DETTE ER ET BÆLTE, IKKE LØSNINGEN. Den rigtige rettelse er i BIOS:
# Config -> Keyboard/Mouse -> slå både "Touch Pad" og "TrackPoint" fra.
# Den ligger under styresystemet, kan ikke sættes tilbage af software og
# overlever en geninstallation. Den står i byggevejledningens Fase 0.
#
# Denne linje dækker den maskine, hvor BIOS blev glemt. Den dækker IKKE
# TrackPointen — GNOME regner den som en mus, ikke et touchpad.
gsettings set org.gnome.desktop.peripherals.touchpad \
    send-events 'disabled' 2>/dev/null || true

# Kør terminalen — genstart automatisk hvis den lukker/fejler.
# Rollback: dør programmet 3 gange i træk inden for 20 sek. (fx efter en
# fejlslagen /opdater), gendannes den seneste fungerende version (.bak).
# Appen køres med miljøets egen python — ikke systemets. Bruges "python3"
# her, starter appen ikke, for python-telegram-bot ligger kun i miljøet.
LIVLINE_PY=/opt/livline/venv/bin/python
[ -x "$LIVLINE_PY" ] || LIVLINE_PY=/usr/bin/python3   # nødspor: gammel maskine
# APPENS UDSKRIFT SKAL I JOURNALEN.
#
# Her stod før bare programmet, uden omdirigering. Alt, hvad det skrev —
# hver modtaget besked, hver fejlet afsendelse — gik til autostartens
# udskrift, og den samler skrivebordet ikke op. Den forsvandt.
#
# Fundet, da en kvittering kun nåede den ene af to telefoner: fejlen
# skrives med log.warning, og der var ingen log at læse den i. Samme
# mønster som baglyset, der aldrig virkede, fordi fejlen lå i log.debug.
#
# Det ramte også /status, som aflæser "journalctl -t livline" for at se,
# hvornår Telegram sidst svarede. Den oplysning har aldrig været sand.
#
# PYTHONUNBUFFERED, fordi Python ellers gemmer udskriften i en buffer, når
# den ikke skriver til en skærm — og så kommer linjerne først, når appen
# dør. Netop dér, hvor man har mest brug for dem.
export PYTHONUNBUFFERED=1
# SESSIONEN MÅ ALDRIG GÅ I DVALE, MENS LIVLINE KØRER.
#
# Det her er rettelsen på fire dages jagt, og den er værd at forstå.
#
# GNOME dæmper skærmen, når ingen rører maskinen, og slukker den til
# sidst. For en maskine, der står i en stue og SKAL kunne læses på
# afstand uden at nogen rører den, er det forkert — men det er ikke
# GNOME, der tager fejl. Det er os, der ikke har sagt, hvad maskinen er.
#
# Vi prøvede først at slå GNOME's indstillinger fra. Det gav et blink
# hvert 15. sekund, fordi et lag længere nede overtog og slukkede
# panelet helt. Vi fjernede styringen uden at overtage arbejdet.
#
# gnome-session-inhibit holder en "jeg er i gang"-markering, så længe
# kommandoen kører — præcis som en videoafspiller gør under en film.
# Dør appen, forsvinder markeringen af sig selv. Der er ingen tilstand
# at rydde op i, og ingen indstilling at glemme at sætte tilbage.
#
# Findes værktøjet ikke (en maskine uden GNOME), kører appen som før.
# Så dæmper skærmen måske — men maskinen virker, og det siges i loggen.
# INGEN INHIBIT. Fjernet igen i v4.94, og begrundelsen er vigtigere end
# linjen:
#
# gnome-session-inhibit --inhibit idle siger "lad være med at gøre noget,
# fordi maskinen er uvirksom". Men GNOME's dæmpning ER en
# uvirksomhedshandling, og dæmpningen er nu selve løsningen: den er den
# ENE, der bestemmer dagstyrken. Med en inhibitor står skærmen på fuld
# styrke hele dagen, og så virker idle-brightness ikke.
#
# Den var heller ikke årsagen til blinket, som jeg troede i et døgn. Målt
# 05.10: blinket fortsatte uden den. Årsagen var appens eget kald til
# org.gnome.ScreenSaver.SetActive hvert 30. sekund — hvert kald tænder
# panelet i 15 sekunder og bestiller samtidig mørket bagefter. Rettet i
# appen, ikke her.
#
# Lad den ikke komme tilbage uden en måling, der viser, at den hjælper.

FAILS=0
while true; do
    START=$(date +%s)
    if command -v systemd-cat >/dev/null 2>&1; then
        systemd-cat -t livline "$LIVLINE_PY" /opt/livline/livline_bot.py
    else
        "$LIVLINE_PY" /opt/livline/livline_bot.py 2>&1 | logger -t livline
    fi
    DUR=$(( $(date +%s) - START ))
    # ET PLANLAGT SKIFT ER IKKE ET NEDBRUD.
    #
    # livline-vis dræber appen med vilje for at skifte brugerflade. Skifter
    # du tre gange i træk — og det gør man netop ved en overlevering, hvor
    # de tre opsætninger prøves foran den ældre — så så run.sh tre korte
    # kørsler, kaldte det en crash-loop, og RULLEDE KODEN TILBAGE til .bak
    # midt i demonstrationen. Med en ⚠️-besked om en mislykket opdatering,
    # der aldrig havde været der.
    #
    # Fundet i en udefrakommende gennemgang 05.10. Den slags fejl opstår,
    # fordi to rigtige mekanismer ikke kender hinanden.
    #
    # Nu lægger livline-vis en seddel, inden den dræber. Der ses på
    # sedlens TIDSSTEMPEL, ikke blot på om den findes:
    #
    #   er den skrevet EFTER denne kørsel begyndte, var drabet med vilje.
    #
    # Derfor skal ingen slette den — og det er netop pointen, for /run
    # ejes af root, mens run.sh kører som kiosk-brugeren og ikke KAN
    # slette der. En seddel, der skulle fjernes, ville blive liggende og
    # dække over et rigtigt nedbrud bagefter. (/run ryddes ved genstart,
    # så den kan heller ikke overleve natten.)
    FLAG=$(stat -c %Y /run/livline-planlagt 2>/dev/null || echo 0)
    if [ "$FLAG" -ge "$START" ]; then
        FAILS=0
        echo "Livline: kort kørsel, men skiftet var planlagt" | logger -t livline
    elif [ "$DUR" -lt 20 ]; then FAILS=$((FAILS+1)); else FAILS=0; fi
    if [ "$FAILS" -ge 3 ] && [ -f /opt/livline/livline_bot.py.bak ]; then
        echo "Livline: crash-loop — ruller tilbage til .bak" | logger -t livline
        cp /opt/livline/livline_bot.py.bak /opt/livline/livline_bot.py
        # Fortæl administrator det i Telegram — ellers opdages en mislykket
        # opdatering først, når nogen undrer sig over versionsnummeret
        /usr/bin/python3 /opt/livline/rollback-besked.py 2>/dev/null || true
        FAILS=0
    fi
    sleep 5
done
EOF
chmod 755 /opt/livline/run.sh

echo "-- Alarm i Telegram hvis en opdatering ruller tilbage..."
cat > /opt/livline/rollback-besked.py <<'EOF'
#!/usr/bin/env python3
"""Sender en besked til administrator, når run.sh har rullet en fejlet
opdatering tilbage. Kaldes af run.sh; fejler den, sker der intet skadeligt."""
import json, re, urllib.parse, urllib.request

cfg = json.load(open("/etc/livline/config.json"))
kode = open("/opt/livline/livline_bot.py", encoding="utf-8").read()
m = re.search(r'^VERSION\s*=\s*"([^"]+)"', kode, re.M)
tekst = (f"⚠️ {cfg.get('machine_name','Livline')}: den nye version kunne ikke "
         f"starte. Maskinen er rullet tilbage til v{m.group(1) if m else '?'} "
         f"og kører videre.\nSe fejlen med:\n"
         f"journalctl -b | grep -A12 Traceback | tail -30")
data = urllib.parse.urlencode({"chat_id": cfg["admin_chat_id"],
                               "text": tekst}).encode()
urllib.request.urlopen(
    f"https://api.telegram.org/bot{cfg['token']}/sendMessage", data, timeout=15)
EOF
chmod 755 /opt/livline/rollback-besked.py
chown "$KIOSK_USER":"$KIOSK_USER" /opt/livline/rollback-besked.py

echo "-- Sætter autostart op for brugeren $KIOSK_USER..."
install -d -o "$KIOSK_USER" -g "$KIOSK_USER" "/home/$KIOSK_USER/.config/autostart"
cat > "/home/$KIOSK_USER/.config/autostart/livline.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Livline
Exec=/opt/livline/run.sh
X-GNOME-Autostart-enabled=true
EOF
chown "$KIOSK_USER":"$KIOSK_USER" "/home/$KIOSK_USER/.config/autostart/livline.desktop"

echo "-- Aktiverer automatisk login (GDM)..."
# Uden autologin kommer skærmen aldrig længere end til login-billedet, og
# ingen af de andre sikkerhedsnet hjælper. Derfor skal det både sættes OG
# kontrolleres — også når linjen allerede stod der i forvejen og pegede på
# en anden bruger. Det er en fejl, ingen opdager før første genstart.
if [[ -f /etc/gdm3/custom.conf ]]; then
    if ! grep -q "^AutomaticLogin=" /etc/gdm3/custom.conf; then
        sed -i "s/^\[daemon\]/[daemon]\nAutomaticLoginEnable=true\nAutomaticLogin=$KIOSK_USER/" \
            /etc/gdm3/custom.conf
    fi
    NUVAERENDE=$(grep -oP '^AutomaticLogin=\K.*' /etc/gdm3/custom.conf || true)
    if [[ "$NUVAERENDE" != "$KIOSK_USER" ]]; then
        # HER STOD FØR EN ADVARSEL, OG SÅ KØRTE SCRIPTET VIDERE TIL "Færdig".
        #
        # Pegede GDM på en anden bruger, ville skærmen stå tom efter
        # genstarten — og sluttteksten sagde alligevel, at maskinen logger
        # selv ind og starter Livline. En tilstand, der GARANTERET
        # forhindrer opstart, må ikke være en advarsel, man kan overse
        # klokken elleve om aftenen.
        #
        # Nu rettes den. Med en kopi af filen først, så den kan lægges
        # tilbage, hvis noget går galt.
        echo "   GDM logger ind som '$NUVAERENDE' — retter til '$KIOSK_USER'"
        cp -a /etc/gdm3/custom.conf "/etc/gdm3/custom.conf.livline-$(date +%Y%m%d%H%M%S)"
        sed -i "s/^AutomaticLogin=.*/AutomaticLogin=$KIOSK_USER/" \
            /etc/gdm3/custom.conf
        sed -i "s/^AutomaticLoginEnable=.*/AutomaticLoginEnable=true/" \
            /etc/gdm3/custom.conf
        grep -q "^AutomaticLoginEnable=" /etc/gdm3/custom.conf || \
            sed -i "s/^\[daemon\]/[daemon]\nAutomaticLoginEnable=true/" \
                /etc/gdm3/custom.conf
        EFTER=$(grep -oP '^AutomaticLogin=\K.*' /etc/gdm3/custom.conf || true)
        if [[ "$EFTER" != "$KIOSK_USER" ]]; then
            echo "FEJL: autologin kunne ikke sættes til '$KIOSK_USER'."
            echo "Maskinen ville stå med en tom skærm efter genstart, og det"
            echo "kan ikke rettes over Tailscale. Ret /etc/gdm3/custom.conf"
            echo "i hånden, og kør installationen igen."
            exit 1
        fi
        echo "   autologin rettet til $KIOSK_USER ✔"
    else
        echo "   autologin som $KIOSK_USER ✔"
    fi
else
    # Uden GDM-konfiguration kommer skærmen aldrig forbi login-billedet.
    # Det er ikke en advarsel værd — det er en installation, der ikke kan
    # lykkes, og den skal stoppe, mens du står ved maskinen.
    echo "FEJL: /etc/gdm3/custom.conf findes ikke — autologin kan ikke sættes op."
    echo "Uden autologin står skærmen på login-billedet efter genstart, og"
    echo "Livline starter aldrig. Er GDM installeret? (Ubuntu Desktop, ikke Server)"
    exit 1
fi

echo "-- Skærmen må ikke blinke: Intels panel self-refresh slås fra..."
# SET PÅ MASKINE 02 (28.09), DAGEN FØR DEN SKULLE LEVERES.
#
# Skærmen blev kortvarigt mørk med tilfældige mellemrum. Panel self-refresh
# lader panelet genbruge sit eget billede for at spare strøm, og på flere
# Intel-paneler giver det korte udfald.
#
# På en maskine, der altid står i stikket, sparer den ingenting af værdi.
# Og i en stue er en skærm, der blinker, ikke en skønhedsfejl: den ser ud
# som en maskine på vej i stykker. Familien kan ikke vurdere det, og en
# mand med demens kan slet ikke. Han kan bare se, at noget er galt.
#
# Kun hvis den ikke står der i forvejen — scriptet skal kunne køres igen.
if ! grep -q "i915.enable_psr=0" /etc/default/grub 2>/dev/null; then
    sed -i 's/^\(GRUB_CMDLINE_LINUX_DEFAULT="[^"]*\)"/\1 i915.enable_psr=0"/' \
        /etc/default/grub
    if grep -q "i915.enable_psr=0" /etc/default/grub; then
        update-grub >/dev/null 2>&1 \
            && echo "   panel self-refresh slået fra (virker efter genstart) ✔" \
            || echo "   ADVARSEL: update-grub fejlede — skærmen kan stadig blinke"
    else
        echo "   ADVARSEL: kunne ikke skrive i /etc/default/grub."
        echo "   Blinker skærmen, så tilføj i915.enable_psr=0 til"
        echo "   GRUB_CMDLINE_LINUX_DEFAULT og kør update-grub."
    fi
else
    echo "   panel self-refresh var allerede slået fra ✔"
fi

echo "-- Ladegrænse: batteriet er maskinens nødstrøm og skal holde i årevis..."
# MASKINEN STÅR I STIKKONTAKTEN DØGNET RUNDT, ÅRET RUNDT.
#
# Et litium-batteri, der holdes på 100 %, slides markant hurtigere end et,
# der holdes omkring 80. Og batteriet er ikke en bekvemmelighed her — det
# er det eneste, der holder Livline i live, når strømmen går i en stue.
#
# Målt på to maskiner efter nogle måneder i stikket: 01 er nede på 66 %
# af oprindelig kapacitet, 02 på 78 %. De tal falder videre, så længe de
# lader til fuld.
#
# 80 % af et sundt batteri er mere værd end 100 % af et slidt.
#
# IKKE TLP. Det er en hel strømstyringspakke, der også bestemmer over
# WiFi-strømsparing, USB og diske — og dem har vi allerede sat selv. To
# systemer, der styrer det samme, er præcis det, der kostede en dag på
# lysstyrken. Kernen kan sætte grænsen direkte; det er ét tal i én fil.
install -d -o root -g root -m 755 /usr/local/libexec/livline
cat > /usr/local/libexec/livline/batterigraense.sh <<'BATEOF'
#!/usr/bin/env bash
# Sætter ladegrænsen igen ved hver opstart — værdierne overlever ikke
# en genstart af sig selv.
START=75
SLUT=80
fundet=0
for b in /sys/class/power_supply/BAT*; do
    [ -e "$b/charge_control_end_threshold" ] || continue
    # SLUT skrives FØRST. Flere ThinkPad-firmwares afviser en start-værdi,
    # der ligger over den nuværende slut-værdi.
    if echo "$SLUT" > "$b/charge_control_end_threshold" 2>/dev/null; then
        fundet=1
        if [ -e "$b/charge_control_start_threshold" ]; then
            echo "$START" > "$b/charge_control_start_threshold" 2>/dev/null || true
        fi
        logger -t livline "Ladegrænse sat på $(basename "$b"): $START-$SLUT %"
    fi
done
if [ "$fundet" -eq 0 ]; then
    # IKKE EN FEJL, MEN DET SKAL SIGES. Maskinen virker fint uden; den
    # slider bare batteriet hurtigere. En tavs manglende funktion ville
    # først vise sig som et dødt batteri om to år.
    logger -t livline "ADVARSEL: maskinen understøtter ikke ladegrænse — batteriet lader til 100 %"
fi
# SLUT MED 0, UANSET HVAD.
#
# Første udgave sluttede med  [ "$fundet" -eq 0 ] && logger ...
# Lykkedes alt, var testen falsk, linjen returnerede 1, og det var
# scriptets sidste kommando — så systemd meldte, at tjenesten FEJLEDE,
# mens ladegrænsen stod helt rigtigt på 80.
#
# Det er den værste slags: en tjeneste, der ser defekt ud, mens den gør
# sit arbejde. Kigger man på en maskine og ser rødt på noget, der virker,
# holder man op med at tro på de røde ting.
exit 0
BATEOF
chown root:root /usr/local/libexec/livline/batterigraense.sh
chmod 755 /usr/local/libexec/livline/batterigraense.sh

cat > /etc/systemd/system/livline-batteri.service <<'EOF'
[Unit]
Description=Livline: ladegraense, saa batteriet holder i aarevis
After=multi-user.target

[Service]
Type=oneshot
ExecStart=/usr/local/libexec/livline/batterigraense.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now livline-batteri.service >/dev/null 2>&1 || true
# Kontrollér at det FAKTISK blev sat. En grænse, der er skrevet i en fil,
# men aldrig nåede hardwaren, ser ud som om problemet var løst.
BATGR=""
for b in /sys/class/power_supply/BAT*; do
    [ -e "$b/charge_control_end_threshold" ] || continue
    BATGR=$(cat "$b/charge_control_end_threshold" 2>/dev/null || true)
    break
done
if [[ "$BATGR" == "80" ]]; then
    echo "   ladegrænse sat til 75-80 % ✔"
elif [[ -z "$BATGR" ]]; then
    echo "   maskinen understøtter ikke ladegrænse — batteriet lader til 100 %."
    echo "   Ikke en fejl, men batteriet slides hurtigere. Noter det på maskinen."
else
    echo "   ADVARSEL: ladegrænsen står på $BATGR, ikke 80. Undersøg med:"
    echo "   systemctl status livline-batteri.service"
fi

echo "-- Låg-lukning: maskinen kører videre (aldrig offline)..."
# STABILITET FØR ALT: låget ignoreres, så maskinen aldrig går offline, og
# der ikke køres dvale/opvågnings-cyklusser (en klassisk kilde til WiFi- og
# driverfejl på bærbare). Ingen vagthund til skærmen: et forsøg med chvt
# blev fravalgt, fordi konsolskift under en kørende Wayland-session selv
# kan forstyrre visningen. Sker det sjældne, at panelet ikke tænder efter
# en låg-lukning, klarer en almindelig genstart det — se byggevejledningen.
install -d /etc/systemd/logind.conf.d
cat > /etc/systemd/logind.conf.d/livline.conf <<'EOF'
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
EOF

# MASKINEN MÅ ALDRIG SOVE — heller ikke hvis en indstilling bliver ændret.
# gsettings i run.sh dækker skrivebordet, men de indstillinger kan
# overskrives af en opdatering, en profil eller et uheld. Her lukkes vejen
# i systemd i stedet, og så er der ikke noget lag tilbage, der kan gøre det.
#
# Grunden: en sovende maskine bliver hverken tændt af "Power On with AC
# Attach" eller af urets alarm. Dvale er derfor den eneste tilstand, hvor
# ingen af vores sikkerhedsnet virker.
systemctl mask sleep.target suspend.target hibernate.target \
    hybrid-sleep.target 2>/dev/null || true

# (Ingen skærm-vagthund: se begrundelsen ovenfor — færre bevægelige dele.)
# Rydder en tidligere version af vagthunden, hvis den har været installeret:
systemctl disable --now livline-lid.service 2>/dev/null || true
rm -f /etc/systemd/system/livline-lid.service /opt/livline/lid-watch.sh
systemctl daemon-reload

echo "-- WiFi må ikke gå i strømsparetilstand..."
cat > /etc/NetworkManager/conf.d/livline-wifi.conf <<'EOF'
[connection]
wifi.powersave = 2
EOF

echo "-- Netværks-vagthund (genstarter WiFi ved vedvarende udfald)..."
cat > /usr/local/libexec/livline/netcheck.sh <<'EOF'
#!/usr/bin/env bash
# Kører hvert 15. min via /etc/cron.d/livline-net.
# Genstarter NetworkManager, hvis internettet er væk ved to tjek i træk
# (nogle WiFi-drivere vågner aldrig selv af strømsparetilstand).
STATE=/run/livline-netfail
if ping -c 2 -W 5 8.8.8.8 >/dev/null 2>&1; then rm -f "$STATE"; exit 0; fi
if [ -f "$STATE" ]; then
    systemctl restart NetworkManager
    logger -t livline "Netværk nede ved to tjek i træk — NetworkManager genstartet"
    rm -f "$STATE"
else
    touch "$STATE"
fi
EOF
chown root:root /usr/local/libexec/livline/netcheck.sh
chmod 755 /usr/local/libexec/livline/netcheck.sh
echo "*/15 * * * * root /usr/local/libexec/livline/netcheck.sh" \
    > /etc/cron.d/livline-net

echo "-- Natterytme: maskinen slukker IKKE, den genstarter..."
# MASKINEN SLUKKER IKKE LÆNGERE.
#
# Tidligere slukkede den kl. 22 og skulle vækkes af urets alarm kl. 07:59
# via rtcwake. Prøvet på hardware: maskinen kunne slet ikke vækkes af uret
# — den lå slukket hele den følgende dag, og "Wake Up on Alarm" fandtes
# ikke i BIOS på modellen. Vi kan ikke regne med, at en genbrugt maskine
# kan vågne, og vi kan ikke vælge hardware efter det.
#
# En maskine, der KØRER, kan derimod genstarte sig selv. Så:
#   * skærmen bliver sort 22-08, tegnet af appen selv
#   * maskinen kører videre og modtager beskeder hele natten
#   * genstart kl. 03 giver den friske start, nedlukningen skulle give
#
# Væk er: livline-sengetid, nattevagten, rtcwake og hele afhængigheden af
# BIOS. Tre bevægelige dele færre.
rm -f /usr/local/sbin/livline-sengetid /etc/cron.d/livline-nat
cat > /etc/cron.d/livline-genstart <<'EOF'
0 3 * * * root /sbin/shutdown -r now
EOF
chmod 644 /etc/cron.d/livline-genstart

echo "-- Dagligt hardware-tjek (batteri + disk) til heartbeat..."
cat > /usr/local/libexec/livline/hardware.py <<'EOF'
#!/usr/bin/env python3
"""Skriver batteriets restkapacitet og diskens SMART-status til en fil,
som appen læser og sender med i /status og heartbeat. Kører som root via
cron, så appen selv slipper for særlige rettigheder."""
import json, pathlib, subprocess

ud = {"batteri": None, "disk_smart": None, "opdateringer": None}

# Antal pakker, der venter på en fuld opgradering. Sikkerhedsopdateringer
# installeres automatisk; det her er dem, du selv beslutter (kvartalsvis).
try:
    r = subprocess.run(["apt-get", "-s", "upgrade"],
                       capture_output=True, text=True, timeout=120,
                       env={"DEBIAN_FRONTEND": "noninteractive", "LANG": "C",
                            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"})
    for linje in r.stdout.splitlines():
        if linje.endswith("not upgraded.") or " upgraded, " in linje:
            ud["opdateringer"] = int(linje.split()[0])
            break
except Exception:
    pass

# Flere ThinkPads har to batterier (internt + udtageligt). Rapportér det
# DÅRLIGSTE — det er dét, der først bliver et problem.
for bat in pathlib.Path("/sys/class/power_supply").glob("BAT*"):
    for felt in ("energy", "charge"):   # maskiner bruger det ene eller andet
        try:
            nu = int((bat / f"{felt}_full").read_text())
            design = int((bat / f"{felt}_full_design").read_text())
            pct = round(100 * nu / design)
            if ud["batteri"] is None or pct < ud["batteri"]:
                ud["batteri"] = pct
            break
        except Exception:
            continue

# Find diskene automatisk i stedet for faste navne — så virker tjekket
# også på eMMC (mmcblk0) og maskiner med flere eller anderledes diske
diske = []
try:
    r = subprocess.run(["lsblk", "-dno", "NAME,TYPE"],
                       capture_output=True, text=True, timeout=15)
    diske = ["/dev/" + l.split()[0] for l in r.stdout.splitlines()
             if l.strip().endswith("disk")]
except Exception:
    diske = ["/dev/nvme0n1", "/dev/sda"]

for disk in diske:
    try:
        r = subprocess.run(["smartctl", "-H", disk],
                           capture_output=True, text=True, timeout=30)
        for linje in r.stdout.splitlines():
            if "overall-health" in linje or "SMART Health Status" in linje:
                ud["disk_smart"] = linje.split(":")[-1].strip()
                break
        if ud["disk_smart"] and ud["disk_smart"] != "PASSED":
            break        # en fejlende disk vejer tungest — meld den
    except Exception:
        pass

sti = pathlib.Path("/var/lib/livline/hardware.json")
sti.write_text(json.dumps(ud), encoding="utf-8")
EOF
chown root:root /usr/local/libexec/livline/hardware.py
chmod 755 /usr/local/libexec/livline/hardware.py
echo "40 3 * * * root /usr/bin/python3 /usr/local/libexec/livline/hardware.py" \
    > /etc/cron.d/livline-hardware
/usr/bin/python3 /usr/local/libexec/livline/hardware.py 2>/dev/null || true

echo "-- Baggrundslys: kiosk-brugeren skal kunne slukke det..."
# FUNDET PÅ HARDWARE, I ET MØRKT RUM: appen havde aldrig kunnet skrue lyset
# ned. /sys/class/backlight/*/brightness ejes af root, appen kører som
# kiosk-brugeren, og skrivningen fejlede hver eneste gang — men fejlen blev
# slugt af en log.debug. Skærmen stod på 313 af 1023 hele natten, mens alt
# så rigtigt ud i loggen.
#
# Reglen kører ved hver opstart, fordi filerne laves på ny af kernen.
cat > /etc/udev/rules.d/90-livline-baglys.rules <<'EOF'
ACTION=="add", SUBSYSTEM=="backlight", RUN+="/bin/chgrp video /sys/class/backlight/%k/brightness /sys/class/backlight/%k/bl_power"
ACTION=="add", SUBSYSTEM=="backlight", RUN+="/bin/chmod g+w /sys/class/backlight/%k/brightness /sys/class/backlight/%k/bl_power"
EOF
usermod -aG video "$KIOSK_USER"
# Sæt rettighederne med det samme, så de gælder uden en genstart
for d in /sys/class/backlight/*/; do
    for f in brightness bl_power; do
        #   bl_power manglede her. Udev-reglen tog begge filer, men den
        #   kører først ved næste opstart — og bl_power er netop den, der
        #   gør skærmen HELT mørk. Lysstyrken kan skrues ned; kun bl_power
        #   slukker panelet.
        [ -e "$d$f" ] || continue
        chgrp video "$d$f" 2>/dev/null || true
        chmod g+w  "$d$f" 2>/dev/null || true
    done
done
# KONTROLLÉR DET — VED AT GØRE DET.
#
# Her stod før "sudo -u $KIOSK_USER test -w". Den spurgte om lov, og fik
# nej — mens en RIGTIG skrivning som samme bruger lykkedes uden videre.
# De to var uenige, og kontrollen advarede på hver eneste installation.
#
# En advarsel, der råber uden grund, er værre end ingen advarsel: den
# lærer én at overse advarsler. Da den rigtige fejl kom (baglyset virkede
# faktisk ikke, i månedsvis), stod den i en log, ingen læste.
#
# Så vi prøver det, vi er interesserede i: kan appen slukke skærmen.
# Den nuværende værdi skrives tilbage til sig selv — ingen synlig ændring,
# men en ægte skrivning. Mål det, der betyder noget, ikke noget der ligner.
for d in /sys/class/backlight/*/; do
    [ -e "$d/brightness" ] || continue
    for f in brightness bl_power; do
        [ -e "$d$f" ] || continue
        vaerdi=$(cat "$d$f" 2>/dev/null) || continue
        if sudo -u "$KIOSK_USER" bash -c "echo '$vaerdi' > '$d$f'" 2>/dev/null; then
            echo "   OK: $KIOSK_USER kan skrive til $f"
        else
            echo "   ADVARSEL: $KIOSK_USER kan IKKE skrive til $d$f."
            if [[ "$f" == "bl_power" ]]; then
                echo "             Skærmen kan ikke slukkes helt — den vil lyse"
                echo "             svagt hele natten i et soveværelse."
            else
                echo "             Lysstyrken kan ikke skrues ned om natten."
            fi
            echo "             Prøv igen efter en genstart, hvor udev-reglen har kørt."
        fi
    done
done

echo "-- livline-wifi: læg et netværk ind uden at koden havner i historikken..."
cat > /usr/local/bin/livline-wifi <<'WIFIEOF'
#!/usr/bin/env bash
# Lægger et WiFi ind på maskinen — eller viser dem, der allerede er.
#
# KODEN TASTES. DEN SKAL IKKE STÅ I EN KOMMANDO, DU SELV SKRIVER.
# En kode, DU taster på kommandolinjen, havner i ~/.bash_history og ville
# blive liggende i årevis på en maskine i en fremmed stue. Det var nær
# sket én gang; derfor findes denne fil.
#
# ÆRLIGT OM GRÆNSEN: koden gives videre til nmcli som et argument, og i
# det sekund kommandoen kører, kan den ses i maskinens proces-liste af en,
# der kigger samtidig. Historikken rører den ikke, og filen gemmer den
# ikke. Fundet ved gennemgangen 28.09: den gamle kommentar her sagde
# "aldrig som argument", og det passede ikke. En kommentar, der lover for
# meget, er farligere end ingen kommentar — man holder op med at tænke
# over det, den dækker over.
#
# Nettet behøver IKKE være i nærheden. Familiens WiFi kan lægges ind,
# mens maskinen står på dit eget bord — og det er sådan, det skal gøres:
# der laves ikke teknik i stuen.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then echo "Kør med sudo."; exit 1; fi

# ---------------------------------------------------------------- kodefelt
# EN PROMPT, DER IKKE VISER NOGET, LIGNER EN MASKINE, DER HAR HÆNGT SIG.
#
# Prøvet på maskine 02 med et USB-tastatur (29.09): "read -rsp" viser
# intet overhovedet — ikke engang at markøren flytter sig. Man taster en
# lang kode ud i ingenting og trykker Enter for at se, om maskinen lever.
# I en fremmed stue, med nogen der kigger, er det ikke rart.
#
# Nu kommer der en stjerne pr. tegn. Koden kan stadig ikke læses over
# skulderen, men man kan SE, at maskinen tager imod. Backspace virker.
laes_kode() {
    local svar="" tegn
    printf '%s' "$1" >&2
    while IFS= read -rsn1 tegn; do
        [[ -z "$tegn" ]] && break                 # Enter
        if [[ "$tegn" == $'\177' || "$tegn" == $'\b' ]]; then
            if [[ -n "$svar" ]]; then
                svar="${svar%?}"; printf '\b \b' >&2
            fi
        else
            svar+="$tegn"; printf '*' >&2
        fi
    done
    printf '\n' >&2
    printf '%s' "$svar"
}

# SKIFT MED EN SNOR I. Bruges både af --skift og af spørgsmålene
# nedenfor, så der kun findes ÉN måde at skifte net på — og dermed kun
# ét sted, fortrydelsen kan blive glemt.
skift_til() {
    local NYT="$1" GAMMELT
    GAMMELT=$(nmcli -t -f NAME,TYPE connection show --active 2>/dev/null \
              | awk -F: '$2=="802-11-wireless"{print $1; exit}')
    if [[ -z "$GAMMELT" ]]; then
        echo "FEJL: maskinen står ikke på et WiFi lige nu — kan ikke fortryde."
        echo "      Skift i stedet i hånden med nmcli."
        return 1
    fi
    if [[ "$GAMMELT" == "$NYT" ]]; then
        echo "Maskinen står allerede på \"$NYT\". Intet ændret."
        return 0
    fi
    # RYD BÅDE TIMEREN OG TJENESTEN, FØR DER BESTILLES EN NY.
    #
    # systemd-run --on-active laver TO enheder: livline-fortryd.timer og
    # livline-fortryd.service. Vi stoppede kun timeren. Tjenesten blev
    # liggende som en indlæst enhed — og næste gang man ville skifte net,
    # afviste systemd bestillingen med "enheden findes allerede". Så
    # fejlede livline-wifi med "kunne ikke bestille en fortrydelse.
    # Skifter IKKE", og man stod i en stue uden at kunne skifte net.
    #
    # Fundet i en udefrakommende gennemgang 05.10. reset-failed rydder
    # også en enhed, der er endt i fejl — det er den tilstand, der ellers
    # overlever længst.
    systemctl stop livline-fortryd.timer livline-fortryd.service 2>/dev/null || true
    systemctl reset-failed livline-fortryd.timer livline-fortryd.service 2>/dev/null || true
    if ! systemd-run --unit=livline-fortryd --on-active=300 \
         --description="Livline: saetter nettet tilbage, hvis skiftet ikke virkede" \
         nmcli connection up "$GAMMELT" >/dev/null 2>&1; then
        echo "FEJL: kunne ikke bestille en fortrydelse. Skifter IKKE."
        echo "      Uden den kan maskinen ende uden for rækkevidde."
        return 1
    fi
    echo
    echo "Fortrydelse bestilt: om 5 minutter går maskinen tilbage til"
    echo "\"$GAMMELT\", medmindre du siger til."
    echo
    echo "Skifter nu til \"$NYT\" — forbindelsen ryger et øjeblik."
    echo
    echo "VIRKER DET? Så log ind igen og kør:"
    echo "   sudo livline-wifi --behold"
    echo
    nmcli connection up "$NYT" || true
    return 0
}

vis_gemte() {
    echo "Gemte net (maskinen vælger selv det, der er i nærheden):"
    nmcli -g NAME,TYPE connection show 2>/dev/null \
        | awk -F: '$2=="802-11-wireless"{print "   " $1}'
}

# SKIFT NET PÅ AFSTAND — MED EN SNOR I.
#
# Familien skifter router om to år. Uden det her skal du køre derud.
#
# Men et netskifte river fjernforbindelsen væk i samme sekund, og virker
# det nye net ikke, er maskinen uden for rækkevidde. Derfor bestilles en
# FORTRYDELSE, før der skiftes: om fem minutter sætter maskinen sig selv
# tilbage på det gamle net, medmindre du når at sige, at det nye virker.
#
# Samme regel som alt andet her: du må ikke kunne låse dig selv ude.
if [[ $# -ge 1 && "$1" == "--behold" ]]; then
    if systemctl stop livline-fortryd.timer 2>/dev/null; then
        echo "Fortrydelsen er aflyst. Maskinen bliver på det net, den står på."
    else
        echo "Der var ingen fortrydelse at aflyse — intet ændret."
    fi
    exit 0
fi

if [[ $# -ge 1 && "$1" == "--skift" ]]; then
    [[ $# -ge 2 ]] || { echo "Brug: sudo livline-wifi --skift \"navn\""; exit 1; }
    if ! nmcli -g NAME connection show 2>/dev/null | grep -qxF "$2"; then
        echo "FEJL: \"$2\" er ikke lagt ind endnu."
        echo "      Læg det ind først med: sudo livline-wifi"
        exit 1
    fi
    skift_til "$2"
    exit $?
fi

if [[ $# -ge 1 && "$1" == "--glem" ]]; then
    [[ $# -ge 2 ]] || { echo "Brug: sudo livline-wifi --glem \"navn\""; exit 1; }
    nmcli connection delete "$2" && echo "Fjernet: $2"
    exit 0
fi

if [[ $# -ge 1 ]]; then
    SSID="$1"
else
    # VÆLG FRA EN LISTE I STEDET FOR AT SKRIVE NAVNET.
    #
    # Familiens netnavn er typisk noget i retning af "FTTH_PP2869" eller
    # "Zyxel-2G-A41B". Det skal tastes rigtigt hver gang, og en enkelt
    # forkert karakter giver et net, maskinen aldrig finder — uden at
    # noget ser forkert ud. Er nettet i nærheden, kan maskinen læse
    # navnet selv, og så skal ingen stave til det.
    vis_gemte
    echo
    echo "Søger efter net i nærheden..."
    mapfile -t FUNDET < <(
        nmcli -t -f SIGNAL,SSID device wifi list --rescan yes 2>/dev/null \
        | awk -F: 'NF>=2 && $2 != ""' \
        | sort -t: -k1 -nr \
        | awk -F: '!set[$2]++ {print $2 "\t" $1}'
    )
    echo
    if (( ${#FUNDET[@]} == 0 )); then
        echo "Ingen net i nærheden. Du kan stadig lægge et ind til senere:"
        echo "   sudo livline-wifi \"Netværkets navn\""
        exit 0
    fi
    for i in "${!FUNDET[@]}"; do
        navn="${FUNDET[$i]%%$'\t'*}"; styrke="${FUNDET[$i]##*$'\t'}"
        printf '  %2d)  %-32s %s%%\n' "$((i+1))" "$navn" "$styrke"
    done
    echo
    echo "Skriv et NUMMER for at vælge, eller skriv navnet på et net, der"
    echo "ikke er i nærheden. Enter afslutter uden at ændre noget."
    read -rp "Valg: " VALG
    if [[ -z "$VALG" ]]; then
        echo "Intet ændret."
        exit 0
    elif [[ "$VALG" =~ ^[0-9]+$ ]]; then
        if (( VALG < 1 || VALG > ${#FUNDET[@]} )); then
            echo "FEJL: der er kun ${#FUNDET[@]} net på listen. Intet ændret."
            exit 1
        fi
        SSID="${FUNDET[$((VALG-1))]%%$'\t'*}"
        echo "Valgt: $SSID"
    else
        SSID="$VALG"
    fi
fi

# ET WIFI-NAVN KAN HØJST VÆRE 32 TEGN. Det er en grænse i standarden, og
# den er gratis at kontrollere.
#
# Set 01.10: en indsætning, der indeholdt mere end den ene linje, endte i
# svarfeltet — og kommandoen begyndte pænt at spørge om koden til et
# "net", der i virkeligheden var en hel kommandolinje. Uden det her tjek
# ville et Enter have oprettet en forbindelse med det navn.
if (( ${#SSID} > 32 )); then
    echo "FEJL: \"${SSID:0:40}…\""
    echo "      Det er ${#SSID} tegn. Et WiFi-navn kan højst være 32."
    echo "      Kom der mere end én linje med, da du satte ind? Prøv igen."
    exit 1
fi
if [[ -z "${SSID// }" ]]; then
    echo "FEJL: tomt netværksnavn. Intet ændret."
    exit 1
fi

# KOBL ALDRIG PÅ MED DET SAMME.
#
# Her stod før en gren, der brugte "nmcli --ask device wifi connect", når
# nettet var i nærheden. Den lod nmcli spørge om koden, så den aldrig rørte
# kommandolinjen — pænt i teorien.
#
# I praksis: maskinen fjernstyres over det net, den står på. Begynder den
# at skifte, ryger SSH-forbindelsen i samme sekund — FØR man når at taste
# koden. Set to gange. Anden gang lod jeg den stå, og den ventede 90
# sekunder på en kode, ingen kunne skrive.
#
# Nu gør kommandoen kun ÉN ting: den lægger nettet ind. Maskinen kobler
# sig selv på, når nettet er det bedste, den kan se — og hos familien er
# det det eneste, der findes.
# KENDES NETTET I FORVEJEN? Så spørg, før koden overskrives.
#
# Vælger man et net fra listen for at se, hvad der sker, gik kommandoen
# før direkte videre til kodefeltet — som om man ville ændre den. En
# tastefejl dér overskriver en kode, der virker, og fejlen viser sig
# først næste gang maskinen skal bruge nettet.
if nmcli -g NAME connection show 2>/dev/null | grep -qxF "$SSID"; then
    echo "\"$SSID\" kender maskinen allerede."
    read -rp "Vil du opdatere koden? [j/N]: " OPDAT
    if [[ ! "$OPDAT" =~ ^[jJyY]$ ]]; then
        echo "Koden er urørt."
        # TILBYD SKIFTET HER. Det var klodset at få besked om at skrive en
        # kommando, man lige har valgt sig frem til.
        read -rp "Skal maskinen skifte til \"$SSID\" nu? [j/N]: " SKIFT
        if [[ "$SKIFT" =~ ^[jJyY]$ ]]; then
            skift_til "$SSID"
            exit $?
        fi
        echo "Intet ændret."
        exit 0
    fi
fi

K1="$(laes_kode "Kode til \"$SSID\" (tom = åbent net): ")"
K2=""
if [[ -n "$K1" ]]; then
    # WPA kræver mindst 8 tegn. Uden dette tjek svarer nmcli
    # "psk: property is invalid", og det siger ingenting om hvorfor.
    if (( ${#K1} < 8 )); then
        echo "FEJL: koden skal være mindst 8 tegn (WPA's krav)."
        echo "      Sæt en længere kode på nettet, og prøv igen."
        exit 1
    fi
    # EN TASTEFEJL HER OPDAGES ELLERS FØRST HOS FAMILIEN, hvor maskinen
    # bare ikke vil koble sig på, og hvor ingen kan se hvorfor.
    #
    # To veje til samme sikkerhed, og du vælger selv:
    #   - se koden én gang og kontrollér den med øjnene
    #   - eller taste den igen
    # At se den er det stærkeste tjek, men gør det kun, når ingen kigger
    # med. Står du i en stue, så tast den hellere to gange.
    read -rp "Vis koden, så du kan kontrollere den? [j/N]: " VIS
    if [[ "$VIS" =~ ^[jJyY]$ ]]; then
        echo "   Koden er: $K1"
        read -rp "Er den rigtig? [j/N]: " OK
        if [[ ! "$OK" =~ ^[jJyY]$ ]]; then
            echo "Intet ændret."
            exit 1
        fi
    else
        K2="$(laes_kode "Skriv den igen: ")"
        if [[ "$K1" != "$K2" ]]; then
            echo "FEJL: de to koder er ikke ens. Intet ændret."
            exit 1
        fi
    fi
fi

if nmcli -g NAME connection show 2>/dev/null | grep -qxF "$SSID"; then
    echo "   \"$SSID\" findes i forvejen — opdaterer koden"
    if [[ -n "$K1" ]]; then
        nmcli connection modify "$SSID" \
            wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$K1"
    else
        nmcli connection modify "$SSID" wifi-sec.key-mgmt none
    fi
elif [[ -n "$K1" ]]; then
    nmcli connection add type wifi con-name "$SSID" ssid "$SSID" \
        wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$K1"
else
    nmcli connection add type wifi con-name "$SSID" ssid "$SSID"
fi
K1=""; K2=""

nmcli connection modify "$SSID" connection.autoconnect yes
echo
echo "Lagt ind: $SSID"
echo "Maskinen kobler sig selv på, når nettet er i nærheden — og når det"
echo "er det eneste, den kan se. Din fjernforbindelse er urørt."
echo
read -rp "Skal maskinen skifte til \"$SSID\" nu? [j/N]: " SKIFT
if [[ "$SKIFT" =~ ^[jJyY]$ ]]; then
    skift_til "$SSID"
fi
exit 0
WIFIEOF
chmod 755 /usr/local/bin/livline-wifi
echo "   livline-wifi lagt på maskinen ✔"

echo "-- Netstikket: et WiFi kan lægges ind med et USB-stik..."
# HVORFOR DEN FINDES: /wifi kræver internet for at nå frem. En maskine uden
# net kan altså ikke få net. Den anden vej ind — tekstskærmen — kræver
# administrator-kodeordet, og kiosk-brugeren har fuld sudo; at give en
# pårørende den vej er at give dem hele maskinen. Se netstik/LAES-MIG.md.
#
# Tre dele: et program, en udev-regel der ser stikket, og en systemd-
# tjeneste der kører programmet. Programmet rører IKKE livline_bot.py.
cat > /usr/local/sbin/livline-netstik <<'NETSTIKEOF'
#!/usr/bin/env bash
# Lægger et WiFi ind på maskinen ud fra en fil på et USB-stik.
#
# HVORFOR DEN FINDES
#
# /wifi-kommandoerne kræver internet for at nå frem. En maskine uden net
# kan altså ikke få net. Det er det ene hul, fjernadgang principielt ikke
# kan lukke — og det er ikke teoretisk: familien skifter udbyder, og de
# vil måske have maskinen med i sommerhuset.
#
# Den eneste anden vej ind var tekstskærmen (Ctrl+Alt+F3). Den VIRKER —
# målt 20.10.2026 — men den kræver administrator-kodeordet, og
# kiosk-brugeren har fuld sudo. At give en pårørende den vej er at give
# dem hele maskinen: config.json med bot-tokenen, historikken,
# whitelisten. Og en tekstskærm er ikke en halv Livline; det er en hel
# computer, og det kan man ikke skjule for den, der står og kigger.
#
# DERFOR DETTE: en dør, der kun fører ét sted hen. To linjer læses, ét
# kald til nmcli. Der er ingen menu, ingen skærm, ingen gren, hvor man
# kan ende et andet sted — fordi der ikke ER noget andet.
#
# DEN RØRER IKKE APPEN. livline_bot.py er uændret. Der er ikke lagt noget
# nyt i vejen for svartasterne, som er det ene, der skal virke.
#
# DEN TILFØJER, DEN SKIFTER IKKE. NetworkManager gemmer flere net og
# vælger selv det, der er i nærheden — så sommerhusets net lægges ind
# dér, og maskinen hopper tilbage på hjemmets, når de kommer hjem. Begge
# bliver liggende. Reglen i livline-wifi om, at der kun må findes ÉN måde
# at SKIFTE net på, er derfor ikke brudt.
#
# UNDTAGELSEN: står maskinen slet ikke på et trådløst net, kobles der på
# med det samme. Man kan ikke smide maskinen af et net, den ikke er på.
#
# ÆRLIGT OM GRÆNSEN: koden gives videre til nmcli som et argument, og i
# det sekund kan den ses i maskinens proces-liste af en, der kigger
# samtidig. Det er samme grænse som livline-wifi, og den står skrevet dér
# af samme grund: en kommentar, der lover for meget, er farligere end
# ingen kommentar.
#
# KALDES AF: /etc/systemd/system/livline-netstik@.service, som startes af
# /etc/udev/rules.d/99-livline-netstik.rules, når et stik med navnet
# LIVLINE sættes i. Argumentet er enhedens navn, fx sdb1.

set -euo pipefail

DEV="${1:?brug: livline-netstik <enhed>, fx sdb1}"
# ENHEDSNAVNET SKAL SE UD SOM ET ENHEDSNAVN.
#
# Det kommer fra systemd, som har det fra udev — så det er ikke noget, en
# fremmed kan skrive. Men navnet bruges til at bygge både en sti og en
# monteringskommando, og en kontrol, der er overflødig i dag, koster én
# linje og holder, hvis nogen en dag kalder programmet i hånden.
if [[ ! "$DEV" =~ ^[a-zA-Z0-9]+$ ]]; then
    log "ugyldigt enhedsnavn afvist: $DEV"
    exit 1
fi
# ET MONTERINGSPUNKT PR. ENHED.
#
# Her stod først /run/livline-netstik for alle. To stik i samtidig — eller
# et stik, der tages ud og sættes i igen, mens den forrige kørsel stadig
# venter — ville betyde, at to kørsler brugte SAMME mappe. Den ene ville
# afmontere under den anden midt i en skrivning.
#
# Fundet ved gennemgangen 20.10.2026, før udrulning. Det er ikke set ske,
# men det er den slags, der sker én gang hos en familie og aldrig kan
# genskabes bagefter.
MNT="/run/livline-netstik/$DEV"
FIL=net.txt
VENT=60                      # sekunder vi venter på, at nettet kommer op

log() { logger -t livline-netstik -- "$*"; }

# KODEN MÅ ALDRIG I LOGGEN. Alt herunder logger SSID, aldrig $KODE.
log "stik sat i: /dev/$DEV"

# ------------------------------------------------------------------ montering
#
# nosuid,nodev,noexec: stikket kommer udefra og skal behandles som data,
# ikke som noget, maskinen må køre. umask=0077: filen skal ikke kunne
# læses af andre, mens den er monteret.
#
# Kun vfat og exfat. Et ukendt filsystem er kerne-kode, der kører på
# indhold, en fremmed har lavet — og det er en større dør end den, vi er
# ved at bygge.
mkdir -p "$MNT"
MONTERET=0
for FS in vfat exfat; do
    if mount -t "$FS" -o rw,nosuid,nodev,noexec,noatime,umask=0077 \
             "/dev/$DEV" "$MNT" 2>/dev/null; then
        MONTERET=1; break
    fi
done
if [ "$MONTERET" -eq 0 ]; then
    log "kunne ikke montere /dev/$DEV (hverken vfat eller exfat)"
    exit 1
fi
trap 'umount "$MNT" 2>/dev/null || true; rmdir "$MNT" 2>/dev/null || true' EXIT

# MANGLER FILEN, LÆGGES DEN TILBAGE.
#
# Fundet 20.10.2026: Ulrik slettede indholdet af stikket ved et uheld. Det
# kan lige så godt ske for et familiemedlem — og så stod de med et stik,
# der ikke gjorde noget, og ingen måde at finde ud af hvorfor.
#
# Nu er en tom pind ikke en blindgyde: sæt den i, og skabelonen er der
# igen. Maskinen er det eneste sted, teksten ALTID findes.
#
# Der skrives KUN, når filen mangler. En udfyldt fil må aldrig overskrives.
if [ ! -f "$MNT/$FIL" ]; then
    log "ingen $FIL på stikket — lægger en ny skabelon på"
    if cat > "$MNT/$FIL" <<'SKABELON' 2>/dev/null
net:
kode:

Skriv jeres trådløse net og kode ovenfor, og gem filen.

Navnet skal staves præcis som det står — der er forskel på
store og små bogstaver.

Sæt stikket i computeren og lad det sidde i TO MINUTTER.
Tag det ud og åbn filen igen. Nederst står der, hvordan det gik.
SKABELON
    then
        sync 2>/dev/null || true
        log "skabelon lagt på stikket"
    else
        log "KUNNE IKKE SKRIVE SKABELONEN — er stikket skrivebeskyttet?"
    fi
    exit 0
fi

# ------------------------------------------------------------------ læsning
#
# Der læses KUN to felter. Alt andet i filen ignoreres — også det, vi selv
# skrev sidste gang. tr -d '\r' fjerner Windows-linjeskift; uden den ville
# et navn skrevet på en Windows-pc få et usynligt tegn med, og nettet
# ville "ikke kunne findes" uden at nogen kunne se hvorfor.
SSID=$(sed -n 's/^[[:space:]]*net:[[:space:]]*//p'  "$MNT/$FIL" | head -1 | tr -d '\r')
KODE=$(sed -n 's/^[[:space:]]*kode:[[:space:]]*//p' "$MNT/$FIL" | head -1 | tr -d '\r')
#
# MELLEMRUM BAGI KLIPPES VÆK — OGSÅ PÅ KODEN.
#
# sed ovenfor fjerner mellemrum FORAN. Bagved er sværere at se og værre
# at fejle på: en telefon sætter selv et mellemrum efter et ord, og en
# pårørende, der skriver koden på sin mobil, får det med uden at kunne se
# det. Maskinen ville så prøve med en kode, der ikke passer, svare "det er
# oftest koden" — og de ville skrive præcis det samme igen.
#
# PRISEN: en WiFi-kode MÅ slutte på et mellemrum, og sådan en ville ikke
# virke her. Det sker nærmest aldrig; et telefon-mellemrum sker hele
# tiden. Byttehandlen er bevidst, og den står her, så den kan laves om,
# hvis en familie en dag har netop sådan en kode.
SSID="${SSID%"${SSID##*[![:space:]]}"}"
KODE="${KODE%"${KODE##*[![:space:]]}"}"

# ------------------------------------------------------------------ svar
#
# Skrives i almindeligt dansk. Den, der læser det, står i en stue og er
# ikke teknisk — en fejlkode hjælper ingen.
#
# $2 = "slet" blanker kodelinjen. Det sker KUN, når forbindelsen er
# bekræftet: blev koden tastet forkert, skal den stå der, så den kan
# rettes i stedet for skrives forfra.
#
# SLETNINGEN ER RYDDELIGHED, IKKE SIKKERHED. En WiFi-kode kan kun bruges
# inden for rækkevidde af netop den router, og på de fleste hjemmeroutere
# står koden trykt på undersiden. Og det er FILEN, der bliver tom — et
# USB-stik flytter rundt på sine data internt, så de gamle bytes kan ligge
# tilbage et sted, man ikke kan se. Det skal ikke loves væk.
svar() {
    local tekst="$1" hvad="${2:-behold}" kodelinje="kode: $KODE"
    [ "$hvad" = "slet" ] && kodelinje="kode:"
    #
    # SVARET SKAL BÆRE ET TIDSPUNKT. Fundet 20.10.2026: rettes netnavnet i
    # filen uden at stikket sættes i igen, står det GAMLE svar stadig under
    # det NYE navn. Så sidder man med en besked, der handler om noget andet,
    # end der står lige over den — og tror den gælder.
    #
    # Et klokkeslæt gør et gammelt svar synligt gammelt. Det koster én linje
    # og fjerner en fejl, man ellers ikke kan se.
    #
    # ET MISLYKKET SKRIV MÅ IKKE VÆRE EN KRYPTISK LINJE I LOGGEN.
    # Målt 20.10.2026: stikket blev taget ud, før svaret skulle skrives,
    # og loggen sagde kun "Inddata/uddata-fejl". Det er ubrugeligt for
    # den, der leder efter grunden bagefter.
    if ! {
        printf 'net: %s\n' "$SSID"
        printf '%s\n' "$kodelinje"
        printf '\nSvar fra computeren %s:\n' "$(date '+%d.%m.%Y kl. %H.%M')"
        printf '%s\n' "$tekst"
    } > "$MNT/$FIL.ny" 2>/dev/null; then
        log "KUNNE IKKE SKRIVE SVARET — stikket er sandsynligvis taget ud for tidligt"
        return 0
    fi
    mv "$MNT/$FIL.ny" "$MNT/$FIL" 2>/dev/null || {
        log "KUNNE IKKE SKRIVE SVARET — stikket er sandsynligvis taget ud for tidligt"
        return 0
    }
    sync 2>/dev/null || true
    log "svar skrevet: $tekst"
    return 0
}

if [ -z "$SSID" ]; then
    svar "Der står ikke noget netnavn i filen. Skriv nettets navn efter \"net:\" og sæt stikket i igen."
    exit 0
fi

# ------------------------------------------------------- er der INTERNET?
#
# AT VÆRE PÅ ET NET ER IKKE DET SAMME SOM AT HAVE INTERNET, og forskellen
# kostede 20 minutter den 20.10.2026 (#113). Maskinen sad koblet på
# nødnettet — NetworkManager meldte forbindelsen aktiv, adressen var på
# plads — og den kunne ikke slå et eneste navn op:
#
#   [Errno -3] Temporary failure in name resolution
#
# Havde vi der skrevet "maskinen er på" og slettet koden fra stikket,
# havde familien fået besked om, at det lykkedes, mens maskinen stod
# fuldstændig afskåret. Det er den værste slags fejl: en grøn melding på
# noget, der ikke virker.
#
# nmcli svarer full, limited, portal, none eller unknown. Kun "full" er
# internet. Kan NetworkManager ikke svare — tjekket kan være slået fra —
# siger vi DET i stedet for at gætte.
#
# Der prøves nogle gange, fordi tilstanden lige efter en opkobling kan
# være "limited" et øjeblik, før den sætter sig.
internet() {
    local i svar=""
    for ((i = 0; i < 5; i++)); do
        svar=$(nmcli networking connectivity check 2>/dev/null | tr -d '[:space:]')
        # "check" MÅLER FORFRA og kræver root. Vi ER root her — men en
        # maskine med andre tilladelser ville få "Not authorized to
        # recheck connectivity", og svaret ville blive tomt. Så ville
        # stikket altid sige "jeg kunne ikke tjekke", uden at nogen vidste
        # hvorfor. Derfor læses den GEMTE tilstand som reserve; den kræver
        # ingen tilladelse og er kun et øjeblik bagud.
        case "$svar" in
            full|limited|portal|none) ;;
            *) svar=$(nmcli networking connectivity 2>/dev/null | tr -d '[:space:]') ;;
        esac
        [ "$svar" = "full" ] && { printf 'full'; return 0; }
        sleep 2
    done
    printf '%s' "${svar:-unknown}"
}

# KODEN SLETTES, SÅ SNART MASKINEN ER KOBLET PÅ — for dér er koden bevist
# rigtig. Om der så er internet bag nettet, er en anden sag, og den hører
# til i teksten, ikke i beslutningen om at slette.
svar_koblet_paa() {
    local f
    f=$(internet)
    log "forbindelsestilstand: $f"
    case "$f" in
        full)
            svar "Nettet \"$SSID\" er lagt ind, og maskinen er på internettet." slet ;;
        unknown)
            svar "Nettet \"$SSID\" er lagt ind, og maskinen er koblet på. Jeg kunne ikke tjekke, om der er internet." slet ;;
        *)
            svar "Maskinen er koblet på \"$SSID\", men den kommer ikke videre ud på internettet. Det er IKKE koden — den virkede. Tjek om routeren eller telefonen selv har forbindelse." slet ;;
    esac
}

# ------------------------------------------------------------------ findes nettet?
#
# Der scannes FØR der lægges noget ind, så en stavefejl fanges med det
# samme. Uden det ville et forkert stavet net blive gemt, og maskinen
# ville prøve at koble på noget, der ikke findes, i al fremtid.
# SKANNINGEN TAGER TID — DER SKAL VENTES, IKKE GÆTTES.
#
# Her stod først "sleep 5", og de fem sekunder var valgt uden at måle
# noget. nmcli dev wifi rescan vender tilbage MED DET SAMME, men selve
# skanningen tager typisk 5-10 sekunder — så vi nåede at kigge på en
# liste, der ikke var færdig.
#
# Og det ville ramme præcis det værste sted: SOMMERHUSET, hvor nettet er
# nyt og ukendt. Svaret ville sende familien ud at lede efter en
# stavefejl, der ikke findes.
#
# Nu kigges der én gang i sekundet i op til 30 sekunder og stoppes, så
# snart nettet dukker op. Den lykkelige vej bliver ikke langsommere.
nmcli dev wifi rescan >/dev/null 2>&1 || true
FUNDET=0
for ((i = 0; i < 30; i++)); do
    if nmcli -g SSID dev wifi list 2>/dev/null | grep -Fxq "$SSID"; then
        FUNDET=1; break
    fi
    sleep 1
done

if [ "$FUNDET" -eq 0 ]; then
    # STORE OG SMÅ BOGSTAVER ER DEN HYPPIGSTE FEJL, og "tjek stavemåden"
    # hjælper ikke den, der ikke kan se forskellen. Kan vi se et net, der
    # kun afviger i store/små bogstaver, så SIG HVAD DER STÅR i stedet for
    # at bede dem lede. Netnavne skelner mellem stort og småt — det er
    # ikke en fejl, vi kan rette for dem, men vi kan pege på den.
    LIGNENDE=$(nmcli -g SSID dev wifi list 2>/dev/null | grep -Fix "$SSID" | head -1)
    if [ -n "$LIGNENDE" ]; then
        svar "Jeg kan se et net, der hedder \"$LIGNENDE\" — men der står \"$SSID\" i filen. Der er forskel på store og små bogstaver. Ret det, og sæt stikket i igen."
    else
        svar "Jeg kan ikke se et net, der hedder \"$SSID\" herfra. Tjek stavemåden — der er forskel på store og små bogstaver. Står trådløst-nettet tændt?"
    fi
    exit 0
fi

# ------------------------------------------------------------------ læg ind
#
# Findes nettet allerede, RETTES koden i stedet for at afvise. Ellers
# opstod der en fælde: første forsøg med en forkert kode ville lægge
# nettet ind, og alle senere forsøg ville svare "det var der i forvejen"
# — og man kunne aldrig rette fejlen med stikket.
# EN FOR KORT KODE SKAL SIGES, IKKE DØ PÅ.
#
# WPA kræver mindst 8 tegn. Er der færre, AFVISER nmcli at oprette
# forbindelsen — og med set -e ville hele scriptet dø dér, uden at skrive
# et eneste ord på stikket. Familien ville stå med en maskine, der ikke
# gjorde noget, og en fil, der ikke sagde hvorfor.
#
# Det er samme fejlmåde, som kostede os hele eftermiddagen: tavshed, hvor
# der skulle stå et svar.
if [ -n "$KODE" ] && [ "${#KODE}" -lt 8 ]; then
    svar "Koden er for kort. En trådløs kode skal være mindst 8 tegn — der står ${#KODE}. Skriv den fulde kode og sæt stikket i igen."
    log "koden er for kort (${#KODE} tegn) — intet lagt ind"
    exit 0
fi

# INTET nmcli-KALD MÅ KUNNE DRÆBE SCRIPTET I TAVSHED.
#
# Fundet ved gennemgangen 20.10.2026, før udrulning: kaldene stod helt
# uden fejlhåndtering. Med set -e betyder ét afvist kald, at programmet
# stopper midt i det hele — og det eneste, familien kan se, er at der
# ikke skete noget. Nu fanges det, og der skrives et svar, man kan bruge.
laeg_ind() {
    if nmcli -g NAME con show 2>/dev/null | grep -Fxq "$SSID"; then
        if [ -n "$KODE" ]; then
            nmcli con modify "$SSID" wifi-sec.key-mgmt wpa-psk \
                  wifi-sec.psk "$KODE" || return 1
            log "nettet fandtes i forvejen — koden rettet: $SSID"
        else
            log "nettet fandtes i forvejen, ingen ny kode: $SSID"
        fi
    elif [ -n "$KODE" ]; then
        nmcli con add type wifi con-name "$SSID" ifname '*' ssid "$SSID" \
              wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$KODE" \
              connection.autoconnect yes >/dev/null || return 1
        log "nettet lagt ind: $SSID"
    else
        nmcli con add type wifi con-name "$SSID" ifname '*' ssid "$SSID" \
              connection.autoconnect yes >/dev/null || return 1
        log "åbent net lagt ind: $SSID"
    fi
    return 0
}

if ! laeg_ind; then
    svar "Jeg kunne ikke lægge nettet \"$SSID\" ind. Tjek at navnet og koden er skrevet rigtigt, og sæt stikket i igen."
    log "nmcli afviste nettet: $SSID"
    exit 0
fi

# ------------------------------------------------------------------ kobl på?
#
# Står maskinen allerede på et trådløst net, røres der IKKE. Det er
# NetworkManager, der vælger — så hjemmenettet bliver, hvor det er, og
# sommerhusets tages, når de er der.
#
# Er der INTET net, kobles der på med det samme. Man kan ikke smide en
# maskine af et net, den ikke er på — og det er netop den situation,
# stikket er lavet til.
# "AKTIV" ER IKKE DET SAMME SOM "OPPE" — OG DET KOSTEDE 20 MINUTTER.
#
# Her stod først:
#     nmcli -t -f NAME,TYPE con show --active
#
# Den liste indeholder OGSÅ forbindelser, der er i gang med at koble på.
# Målt 20.10.2026 (#113): NetworkManager prøvede at koble på nødnettet med
# den GAMLE kode. Midt i forsøget skiftede vi koden. Scriptet kiggede, så
# nettet stå på listen, og konkluderede "maskinen står allerede på det" —
# sprang opkoblingen over og skrev et svar, der ikke passede.
#
# Et minut senere stod der i NetworkManagers egen log:
#     Activation: failed for connection 'livline-hjaelp'
#
# Maskinen kom ALDRIG på. Den stod uden net i 20 minutter og 30 sekunder,
# og vi troede, den var på. To fejl, der forstærkede hinanden — og retter
# man denne, forsvinder den anden af sig selv: er intet oppe, kalder
# scriptet nmcli con up, og så kobles der på med den nye kode.
#
# Nu tælles KUN "activated" med.
AKTIVT=$(nmcli -t -f NAME,TYPE,STATE con show --active 2>/dev/null \
         | awk -F: '$2=="802-11-wireless" && $3=="activated"{print $1; exit}')

# DER VENTES KUN, NÅR VI FAKTISK HAR PRØVET AT KOBLE PÅ.
#
# Står maskinen allerede på et net, skifter vi ikke — og så VED vi med det
# samme, at der aldrig kommer en bekræftelse. Her ventede scriptet alligevel
# 60 sekunder, før det skrev svaret.
#
# Fundet i drift 20.10.2026: Ulrik satte stikket i, ventede "et minut" som
# vejledningen sagde, og trak det ud. Et sekund senere ville programmet
# skrive sit svar og fik "Inddata/uddata-fejl" — stikket var væk.
#
# FAMILIEN VILLE FÅ SLET INGEN BESKED. Det er det værste af alle udfald:
# ikke en fejl, men tavshed, hvor der skulle stå et svar.
#
# Rettelsen er ikke at bede dem vente længere. Det er at lade være med at
# vente på noget, vi allerede ved ikke kommer.
# ER MASKINEN ALLEREDE PÅ NETOP DET NET, VI LIGE LAGDE IND, ER DET EN
# BEKRÆFTELSE — IKKE "den står på noget andet".
#
# Fundet i drift 20.10.2026 under nødnets-prøven: koden blev rettet, og
# NetworkManager koblede på med det samme — hurtigere end vi nåede at
# kigge. Så svarede programmet "maskinen står på livline-hjaelp og
# skifter selv over, når den skal", som om der var tale om et andet net.
#
# Ulrik læste det som "den får ingen forbindelse", og det var en rimelig
# læsning af en forkert besked. Værre: koden blev IKKE fjernet fra
# stikket, fordi den gren beholder den.
#
# Handlingen var rigtig hele vejen. Det var kun beskeden, der løj.
if [ "$AKTIVT" = "$SSID" ]; then
    log "koblet på med det samme: $SSID"
    # Et foreløbigt svar FØR internet-tjekket, som kan tage nogle sekunder.
    # Trækkes stikket imens, står der i det mindste noget.
    svar "Nettet \"$SSID\" er lagt ind. Jeg tjekker forbindelsen — lad stikket sidde to minutter."
    svar_koblet_paa
    exit 0
fi

if [ -n "$AKTIVT" ]; then
    log "maskinen står allerede på \"$AKTIVT\" — skifter ikke"
    svar "Nettet \"$SSID\" er lagt ind. Maskinen står på \"$AKTIVT\" lige nu og skifter selv over, når den skal."
    exit 0
fi

# ------------------------------------------------------------------ kobl på
#
# Maskinen står ikke på noget. Man kan ikke smide den af et net, den ikke
# er på — og det er netop den situation, stikket er lavet til.
log "maskinen står ikke på et trådløst net — kobler på $SSID"

# ET FORELØBIGT SVAR, FØR VI VENTER. Trækkes stikket alligevel for tidligt,
# står der i det mindste noget, der forklarer hvorfor der ikke står mere.
svar "Nettet \"$SSID\" er lagt ind. Jeg prøver at komme på nettet nu — lad stikket sidde to minutter, så skriver jeg her, hvordan det gik."

# ET FORSØG, DER ALLEREDE ER I GANG, BRUGER DEN GAMLE KODE.
#
# Målt 20.10.2026: NetworkManager var midt i et forsøg med den gamle kode,
# da vi skiftede den. Forsøget fejlede — med den gamle kode — og NM prøvede
# ikke igen. Derfor rives et igangværende forsøg ned først, så opkoblingen
# begynder forfra med det, der nu står i profilen.
nmcli con down "$SSID" >/dev/null 2>&1 || true
nmcli con up "$SSID" >/dev/null 2>&1 || true

# ------------------------------------------------------------------ bekræft
for ((i = 0; i < VENT; i++)); do
    # Samme skelnen som ovenfor: "activating" tæller IKKE som oppe.
    if nmcli -t -f NAME,STATE con show --active 2>/dev/null \
       | grep -Fxq "$SSID:activated"; then
        log "koblet på: $SSID"
        svar_koblet_paa
        exit 0
    fi
    sleep 1
done

# Kom den ikke op, BEHOLDES koden, så den kan rettes.
svar "Nettet \"$SSID\" er lagt ind, men maskinen kom ikke på. Det er oftest koden. Ret den i linjen ovenfor og sæt stikket i igen."
log "ikke bekræftet oppe inden for $VENT sek: $SSID"
NETSTIKEOF
chmod 755 /usr/local/sbin/livline-netstik
chown root:root /usr/local/sbin/livline-netstik

cat > /etc/udev/rules.d/99-livline-netstik.rules <<'NETREGELEOF'
# Starter livline-netstik, når et USB-stik med navnet LIVLINE sættes i.
#
# LÆGGES I: /etc/udev/rules.d/99-livline-netstik.rules
#
# NAVNET ER LÅSEN. ENV{ID_FS_LABEL}=="LIVLINE" betyder, at reglen kun
# reagerer på et stik, der ER døbt LIVLINE. Et tilfældigt stik — en
# hjemmehjælper, der vil vise billeder, et barnebarn med musik — gør
# ingenting. Maskinen rører det ikke.
#
# DEVTYPE=="partition": der reageres på partitionen (fx sdb1), ikke på
# hele disken (sdb). Uden den ville reglen fyre to gange, og anden gang
# på noget, der ikke kan monteres.
#
# SUBSYSTEM=="block" og ACTION=="add": kun når noget sættes I, aldrig
# når det tages ud.
#
# TAG+="systemd" og SYSTEMD_WANTS: udev må ikke selv køre noget, der
# tager tid — den har en kort snor og dræber langsomme programmer.
# Derfor bedes systemd om at starte tjenesten, og udev slipper med det
# samme. Programmet må gerne være et minut om at vente på forbindelsen.
#
# %k er enhedens kernenavn, fx sdb1. Det gives videre som argument.

ACTION=="add", SUBSYSTEM=="block", ENV{DEVTYPE}=="partition", \
  ENV{ID_FS_LABEL}=="LIVLINE", TAG+="systemd", \
  ENV{SYSTEMD_WANTS}="livline-netstik@%k.service"
NETREGELEOF
chmod 644 /etc/udev/rules.d/99-livline-netstik.rules

cat > /etc/systemd/system/livline-netstik@.service <<'NETTJENESTEEOF'
# Kører livline-netstik, når udev har set stikket.
#
# LÆGGES I: /etc/systemd/system/livline-netstik@.service
#
# HVORFOR EN TJENESTE OG IKKE BARE UDEV. udev har en kort snor og dræber
# programmer, der tager tid. Vores venter op mod et minut på, at nettet
# kommer op — det er hele pointen, for det er dér, vi kan sige til
# familien, om det lykkedes. Derfor starter udev denne tjeneste og
# slipper selv med det samme.
#
# @ i navnet gør den til en skabelon: %i er enhedens navn, fx sdb1.
# Samme tjeneste kan altså bruges, uanset hvilket bogstav stikket får.
#
# After=NetworkManager.service: nmcli skal kunne svare. Uden den kunne
# stikket blive sat i under opstarten og møde en NetworkManager, der
# ikke var klar endnu.
#
# TimeoutStartSec=180: programmet venter selv højst 60 sekunder på
# forbindelsen plus lidt til scanning. 180 er en snor, der er lang nok
# til at den aldrig rammes ved et normalt forløb, men kort nok til at
# en hængende montering ikke bliver stående for evigt.
#
# Type=oneshot: den kører færdig og slutter. Der er ingen tjeneste, der
# skal blive liggende.

[Unit]
Description=Livline — læs net.txt fra USB-stikket LIVLINE (%i)
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/livline-netstik %i
TimeoutStartSec=180
NETTJENESTEEOF
chmod 644 /etc/systemd/system/livline-netstik@.service

systemctl daemon-reload
udevadm control --reload-rules 2>/dev/null || true
echo "   netstikket lagt på maskinen ✔"

if [[ -n "$NOEDNET" ]]; then
    echo "-- Nødnet: $NOEDNET..."
    # LAVEST MULIG PRIORITET. Nødnettet må ALDRIG vinde over familiens
    # eget net. Gjorde det det, kunne maskinen finde på at skifte, mens
    # alt virkede — og det kostede os fjernforbindelsen to gange i sidste
    # uge. Negativ autoconnect-priority betyder: tages kun, når intet
    # andet er at finde.
    #
    # Der kobles ikke på nu. Samme regel som livline-wifi: et skift af net
    # midt i en installation river SSH-forbindelsen væk.
    if nmcli -g NAME connection show 2>/dev/null | grep -qxF "$NOEDNET"; then
        nmcli connection modify "$NOEDNET" \
            wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$NOEDPSK" || true
    else
        nmcli connection add type wifi con-name "$NOEDNET" ssid "$NOEDNET" \
            wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$NOEDPSK" || true
    fi
    nmcli connection modify "$NOEDNET" connection.autoconnect yes \
        connection.autoconnect-priority -100 || true
    NOEDPSK=""
    # Kontrollér, at den faktisk ligger der. En installation, der SIGER
    # "nødnet lagt ind", men ikke gjorde det, er værre end ingenting:
    # så regner du med det den dag, du står i stuen.
    if nmcli -g NAME connection show 2>/dev/null | grep -qxF "$NOEDNET"; then
        echo "   nødnettet \"$NOEDNET\" lagt ind (laveste prioritet) ✔"
    else
        echo "   ADVARSEL: nødnettet kunne IKKE lægges ind. Læg det ind"
        echo "   manuelt med: livline-wifi \"$NOEDNET\""
    fi
else
    echo "-- Nødnet: sprunget over. Læg det ind senere med livline-wifi."
fi

echo "-- livline-vis: skift mellem de tre opsætninger..."
# Bruges ved levering: prøv alle tre med den ældre siddende foran, og vælg
# ud fra hvad hun FAKTISK gør. Pårørende svarer typisk for optimistisk om,
# hvad deres mor kan — det er svært at sige noget andet højt.
cat > /usr/local/sbin/livline-vis <<'EOF'
#!/usr/bin/env bash
# Skifter mellem de tre opsætninger og genstarter appen.
#
# TAGER BÅDE TAL OG NAVNE. Tallene er de oprindelige og bevares, så gamle
# noter og den trykte vejledning stadig passer. Navnene er til Telegram:
# appens /vis sender navnet HERIND i stedet for at have sin egen tabel.
# Oversættelsen findes derfor ét sted. To steder ville før eller siden
# komme til at betyde noget forskelligt — det er den fejl, der kostede en
# dag på lysstyrken.
set -euo pipefail
case "${1:-}" in
  1|knapper) M=faellestraad; B=knapper  ;;
  2|skriv)   M=faellestraad; B=tastatur ;;
  # 3|enkelte ER FJERNET (v4.95). Den satte maskinen i en tilstand, hvor
  # samtaleskift kræver F2-F12 — og det kræver et TASTATURDÆK med navnene
  # over de taster. Det dæk findes ikke endnu, så maskinen ville vise navne,
  # der ikke står nogen steder på papiret foran brugeren.
  #
  # En indstilling, der kræver en anden fysisk maskine, må ikke kunne
  # sættes med én kommando. Se opgave #77 — tilstanden er ikke kasseret.
  3|enkelte)
     echo "FEJL: 'enkelte' er slået fra."
     echo
     echo "Den kræver et tastaturdæk med navnene over F2-F12, og det"
     echo "findes ikke endnu. Uden det kan brugeren ikke skifte samtale,"
     echo "og en besked fra den ene kan ikke hentes frem, når skærmen"
     echo "står på den anden."
     exit 1 ;;
  *) echo "Brug: livline-vis 1|2  (eller knapper|skriv)"
     echo "  1  knapper   faste svar, én fælles samtale"
     echo "  2  skriv     frit skrivefelt, én fælles samtale"
     echo
     python3 - <<'NUEOF' || true
import json, pathlib
try:
    d = json.loads(pathlib.Path('/etc/livline/config.json').read_text())
    print("Kører nu: %s / %s" % (d.get("mode", "?"),
                                 d.get("betjening", "knapper")))
except Exception as e:
    print("Kunne ikke læse config: %s" % e)
NUEOF
     exit 1 ;;
esac
python3 - "$M" "$B" <<'PYEOF'
# SKRIVER IKKE DIREKTE I CONFIG.JSON. Går strømmen midt i en skrivning,
# ville maskinen stå med en halv JSON-fil og slet ikke kunne starte — og
# det er ikke noget, en pårørende kan rette. Derfor: skriv ved siden af,
# læs filen tilbage som JSON, og først derefter flyt den på plads.
# os.replace er atomisk inden for samme filsystem: enten den gamle eller
# den nye fil, aldrig noget midt imellem.
#
# Rettigheder sættes udtrykkeligt. En ny fil ville ellers arve root:root
# 600 fra umask, og så kunne appen ikke læse sin egen config bagefter.
import json, os, pathlib, sys
p = pathlib.Path('/etc/livline/config.json')
st = p.stat()
d = json.loads(p.read_text())
d["mode"], d["betjening"] = sys.argv[1], sys.argv[2]
t = p.with_suffix('.json.ny')
t.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")
os.chown(t, st.st_uid, st.st_gid)
os.chmod(t, st.st_mode & 0o7777)
json.loads(t.read_text())          # vælter her, hvis filen er ufuldstændig
os.replace(t, p)
PYEOF
# SIG TIL RUN.SH, AT DRABET ER MED VILJE.
#
# Uden denne seddel tæller run.sh den korte kørsel som et nedbrud. Tre
# skift i træk — som ved en overlevering, hvor alle tre opsætninger prøves
# foran den ældre — og koden bliver rullet tilbage til .bak midt i det
# hele, med en ⚠️ om en mislykket opdatering, der aldrig fandt sted.
#
# run.sh ser på sedlens TIDSSTEMPEL, ikke blot om den findes — så ingen
# behøver at slette den. /run ryddes ved genstart.
touch /run/livline-planlagt 2>/dev/null || true
pkill -f livline_bot.py || true
echo "Opsætning $1 — $M / $B. Skærmen skifter om et par sekunder."
EOF
chmod 755 /usr/local/sbin/livline-vis

# APPEN SKAL KUNNE KØRE livline-vis — OG KUN DEN.
#
# /vis i Telegram skal kunne skifte brugerfladen, uden at der køres ud til
# maskinen. Men config.json er root:KIOSK 640: appen må læse den, ikke
# skrive i den, og det skal den blive ved med. Tokenet står i filen, og en
# app, der kan skrive i sin egen config, kan også ændre update_url.
#
# Derfor den smalle vej: kiosk-brugeren får lov til at køre netop dette
# ene script som root. Kan nogen misbruge appen, kan de skifte
# brugerfladen og genstarte den. De kan ikke læse tokenet bedre end før,
# ikke pege opdateringer et andet sted hen, og ikke fjerne opdater.pub.
#
# visudo -c kontrollerer filen FØR den tages i brug. En ødelagt sudoers-fil
# gør, at INGEN kan bruge sudo på maskinen — heller ikke du, over Tailscale.
echo "-- sudo-adgang til livline-vis for $KIOSK_USER..."
cat > /etc/sudoers.d/livline-vis <<EOF
$KIOSK_USER ALL=(root) NOPASSWD: /usr/local/sbin/livline-vis
EOF
chmod 440 /etc/sudoers.d/livline-vis
if ! visudo -c -f /etc/sudoers.d/livline-vis >/dev/null 2>&1; then
    rm -f /etc/sudoers.d/livline-vis
    echo "FEJL: sudoers-linjen blev ikke gyldig — fjernet igen."
    echo "      /vis virker ikke, men maskinen er uskadt. Resten fortsætter."
fi

echo "-- livline-rapport: maskinens tilstand i én linje (til vagtcentralen)..."
# Ingen bruger den endnu. Den lægges ind NU, fordi den skal ligge på hver
# maskine, den dag en vagtcentral spørger dem — og uden den skal hver
# maskine besøges igen. Den koster ingenting at have med.
#
# VIGTIGT: den udleverer TAL OG TIDSPUNKTER, aldrig indhold. En
# overvågning, der kan læse familiens beskeder, er en anden slags
# overvågning, uanset hvad den bruges til.
cat > /usr/local/bin/livline-rapport <<'EOF'
#!/usr/bin/env python3
"""Skriver maskinens tilstand som én linje JSON. Beregnet til at blive
kaldt udefra over Tailscale SSH:  ssh livline@maskine livline-rapport

Indeholder aldrig beskedtekst — kun tal og tidspunkter."""
import json, pathlib, re, shutil, subprocess, time
from datetime import datetime

ud = {"tid": datetime.now().isoformat(timespec="seconds")}

# Kører programmet, og hvor længe har det kørt?
try:
    r = subprocess.run(["pgrep", "-f", "livline_bot.py"],
                       capture_output=True, text=True, timeout=10)
    pids = [p for p in r.stdout.split() if p]
    ud["koerer"] = bool(pids)
    if pids:
        with open(f"/proc/{pids[0]}/stat") as f:
            start_ticks = int(f.read().split()[21])
        hz = 100.0
        oppe = time.clock_gettime(time.CLOCK_BOOTTIME) - start_ticks / hz
        ud["app_oppetid_sek"] = int(oppe)
except Exception as e:
    ud["koerer"] = None
    ud["fejl_proces"] = str(e)

try:
    ud["version"] = re.search(
        r'^VERSION = "([^"]+)"',
        pathlib.Path("/opt/livline/livline_bot.py").read_text(encoding="utf-8"),
        re.M).group(1)
except Exception:
    ud["version"] = None

# Hvornår svarede Telegram sidst? Aflæses af httpx-linjer i journalen.
try:
    r = subprocess.run(
        ["journalctl", "-b", "-t", "livline", "--no-pager", "-n", "400",
         "-o", "short-iso"], capture_output=True, text=True, timeout=20)
    ud["fejl_i_log"] = sum(1 for l in r.stdout.splitlines()
                           if "ERROR" in l or "Kunne ikke sende" in l)
except Exception:
    ud["fejl_i_log"] = None

# Ubesvarede beskeder: kom ind, men brugeren har ikke kvitteret eller svaret.
# Det er den eneste fejl, der ikke kan ses indefra — maskinen kører jo fint.
try:
    rows = json.loads(pathlib.Path(
        "/var/lib/livline/historik.json").read_text(encoding="utf-8"))
    sidst_egen = {}
    for r_ in rows:
        if r_.get("egen"):
            sidst_egen[str(r_.get("chat_id"))] = r_.get("tid")
    ubesvarede = 0
    nyeste = None
    for r_ in rows:
        if r_.get("egen"):
            continue
        nyeste = max(nyeste or r_["tid"], r_["tid"])
        svar = sidst_egen.get(str(r_.get("chat_id")))
        if svar is None or svar < r_["tid"]:
            alder = datetime.now() - datetime.fromisoformat(r_["tid"])
            if alder.total_seconds() > 86400:
                ubesvarede += 1
    ud["ubesvarede_over_1_doegn"] = ubesvarede
    ud["sidste_besked_ind"] = nyeste
except Exception:
    ud["ubesvarede_over_1_doegn"] = None

du = shutil.disk_usage("/")
ud["disk_fri_gb"] = round(du.free / 1e9, 1)
try:
    ud.update(json.loads(pathlib.Path(
        "/var/lib/livline/hardware.json").read_text(encoding="utf-8")))
except Exception:
    pass
try:
    ud["maskine_oppetid_sek"] = int(float(open("/proc/uptime").read().split()[0]))
except Exception:
    pass

print(json.dumps(ud, ensure_ascii=False))
EOF
chmod 755 /usr/local/bin/livline-rapport
/usr/local/bin/livline-rapport >/dev/null 2>&1 \
    && echo "   livline-rapport svarer ✔" \
    || echo "   ADVARSEL: livline-rapport kunne ikke køre"

echo "-- Medie-oprydning: familiens billeder slettes efter 30 dage..."
# (Beskedhistorikken i historik.json holder sig selv på 100 poster.)
echo "30 20 * * * root find /var/lib/livline/media -type f -mtime +30 -delete" \
    > /etc/cron.d/livline-media

echo "-- Firewall (UFW): afvis alt indgående, tillad Tailscale..."
# NB: Blokerer også SSH fra lokalnettet — al fjernadgang går via Tailscale.
# Reglen for tailscale0 er gyldig, selv om interfacet først findes efter Fase 4.
if command -v ufw >/dev/null; then
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow in on tailscale0 2>/dev/null || true
    ufw --force enable
fi

echo "-- SSH: kun Tailscale-identitet, ingen adgangskoder..."
# Stod tidligere som et manuelt trin i kommandolisten. Et sikkerhedstrin,
# der skal huskes, bliver før eller siden glemt — og netop den maskine,
# hvor det blev glemt, er den, der står hos en familie i årevis.
#
# UFW lukker allerede alt indgående uden for tailnettet, så dette er det
# andet lag: selv med adgang til nettet kan en adgangskode ikke gættes.
if [[ -d /etc/ssh/sshd_config.d ]]; then
    cat > /etc/ssh/sshd_config.d/livline.conf <<'EOF'
# Livline: al fjernadgang går gennem Tailscale-identitet.
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
EOF
    if sshd -t 2>/dev/null; then
        systemctl reload ssh 2>/dev/null || systemctl restart ssh 2>/dev/null || true
        echo "   adgangskode-login slået fra ✔"
    else
        # Hellere en maskine, du kan komme ind på, end en du har låst dig ude af
        rm -f /etc/ssh/sshd_config.d/livline.conf
        echo "   ADVARSEL: sshd afviste indstillingen — den er fjernet igen"
    fi
else
    echo "   ADVARSEL: openssh-server ser ikke ud til at være installeret"
fi

echo "-- Silent Guard: stille drift + automatiske sikkerhedsopdateringer..."
apt-get install -y -q unattended-upgrades
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
sed -i 's/^Prompt=.*/Prompt=never/' /etc/update-manager/release-upgrades 2>/dev/null || true
[[ -f /etc/default/apport ]] && sed -i 's/^enabled=.*/enabled=0/' /etc/default/apport
systemctl mask --now cups.service cups.socket cups-browsed.service \
    cups.path 2>/dev/null || true
#   mask, ikke disable: disable holdt ikke. Set på maskine 04 startede cupsd
#   igen af sig selv, og to notifier-processer kørte. Mask lukker døren.

echo "-- Ingen andre programmer må åbne vinduer..."
# DEN VIGTIGSTE SIKRING PÅ HELE MASKINEN.
#
# Set i drift på maskine 04: et vindue lagde sig oven på Livline, og
# skærmen viste Ubuntus skrivebord. Programmet kørte upåklageligt hele
# tiden — appen var ikke død, loggen var ren, og maskinen troede selv,
# at alt var godt.
#
# Vinduesvagten kunne ikke tage forgrunden tilbage. Det kan den ikke på
# Wayland: et vindue, der beder om at komme frem, får lov, og vores
# -topmost bliver ikke altid respekteret. Den kamp kan vi ikke vinde.
#
# Så vi kæmper ikke om forgrunden. Vi sørger for, at der ikke findes
# andre vinduer. Det er den eneste sikring, der holder, og den koster
# ingenting: de her programmer har ingen opgave på en maskine, hvor
# ingen læser notifikationer.
#
# Den, der fandt fejlen, lukkede vinduet med musen. Det kan den, maskinen
# er bygget til, ikke. For ham ville skærmen bare være holdt op med at
# virke — og han ville ikke kunne sige hvorfor.
AUTOSTART="/home/$KIOSK_USER/.config/autostart"
install -d -o "$KIOSK_USER" -g "$KIOSK_USER" "$AUTOSTART"
for d in update-notifier \
         ubuntu-advantage-notification \
         ubuntu-report-on-upgrade \
         org.gnome.Evolution-alarm-notify \
         org.gnome.SettingsDaemon.DiskUtilityNotify \
         orca-autostart \
         geoclue-demo-agent \
         spice-vdagent \
         localsearch-3; do
    #   orca-autostart er skærmlæseren. Rammer nogen dens genvejstast,
    #   begynder maskinen at TALE — og ingen i stuen ved, hvordan man
    #   stopper den igen.
    #
    #   RØRT MED VILJE IKKE: im-launch (uden den kan tastaturet svigte),
    #   gnome-keyring (holder WiFi-nøglen), at-spi-dbus-bus. De åbner
    #   ingen vinduer, og de kan noget, vi har brug for.
    [[ -f "/etc/xdg/autostart/$d.desktop" ]] || continue
    cat > "$AUTOSTART/$d.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$d (slået fra af Livline)
Exec=/bin/true
Hidden=true
X-GNOME-Autostart-enabled=false
EOF
    chown "$KIOSK_USER":"$KIOSK_USER" "$AUTOSTART/$d.desktop"
    echo "   slået fra: $d"
done

# Firmware-opdateringer skal tages af dig over SSH, ikke meldes på en
# skærm i en fremmed stue. Snappen er kun en besked-boks.
if snap list firmware-updater &>/dev/null; then
    snap remove --purge firmware-updater 2>/dev/null \
        && echo "   firmware-updater-snappen fjernet" \
        || echo "   ADVARSEL: kunne ikke fjerne firmware-updater-snappen"
fi

# Bælte og seler: også selve beskederne slås fra, hvis skemaet findes
sudo -u "$KIOSK_USER" gsettings set com.ubuntu.update-notifier \
    no-show-notifications true 2>/dev/null || true

echo "-- Mørkt skrivebord og sort baggrund..."
# HVORFOR SKRIVEBORDET SKAL VÆRE SORT — OG HVORFOR DET IKKE ER PYNT.
#
# Brugeren ser aldrig skrivebordet. Men der er to tidspunkter, hvor det
# alligevel står på skærmen i en stue:
#
#   1. DE FØRSTE 20 SEKUNDER efter opstart, før appen får mappet sit
#      vindue om (#98). Målt på maskine 01: opstart 07:36:22, "Vinduet
#      mappet om" 07:36:43.
#   2. NÅR NOGET ER GÅET GALT og appen ikke er kommet op. Maskine 01 stod
#      otte timer sådan den 15.10.
#
# Med Ubuntus almindelige tapet er det et lyst, farvet billede midt i en
# dagligstue. Med sort baggrund er de tyve sekunder næsten ikke til at se.
#
# Ulrik har gjort det i hånden på hver maskine indtil nu. Det stod ingen
# steder — hverken i vejledningen eller i scriptet — og ville være
# forsvundet den dag, en anden byggede en maskine. Fundet 21.10.2026 ved
# at bygge 01 forfra og lægge mærke til, hvad han gjorde uden at tænke
# over det.
#
# DE LIGGER HER OG IKKE I run.sh MED VILJE. De øvrige gsettings står inde
# i run.sh og køres ved hver opstart; lægger man noget der, ændrer run.sh
# sig, RUN_VER skal hæves, fingeraftrykket skal opdateres, og hver maskine
# skal have install.sh kørt igen (#87). Det er en stor pris for et mørkt
# skrivebord. En engangsindstilling er rigeligt: ingen rører temaet på en
# maskine, hvor skrivebordet aldrig vises.
for _g in \
    "org.gnome.desktop.interface color-scheme 'prefer-dark'" \
    "org.gnome.desktop.background picture-uri ''" \
    "org.gnome.desktop.background picture-uri-dark ''" \
    "org.gnome.desktop.background primary-color '#000000'" \
    "org.gnome.desktop.screensaver picture-uri ''" \
    "org.gnome.desktop.screensaver primary-color '#000000'"
do
    sudo -u "$KIOSK_USER" bash -c "gsettings set $_g" 2>/dev/null || true
done
echo "   mørkt tema og sort baggrund sat ✔"

echo "-- Kontrollerer at de tidsstyrede opgaver er på plads..."
systemctl is-active --quiet cron \
    && echo "   cron kører ✔" \
    || echo "   ADVARSEL: cron kører ikke — nattevagt, netværkstjek, medie-"\
"oprydning og hardware-tjek vil IKKE køre. Undersøg med: systemctl status cron"
ls /etc/cron.d/livline-* 2>/dev/null | sed 's/^/   /'

# INGEN AF DE ROOT-KØRTE SCRIPTS MÅ LIGGE, HVOR KIOSK-BRUGEREN KAN SKRIVE.
# Kontrolleres til sidst, fordi det er den slags, der stille kan blive
# lavet om senere — af en genkørsel, en oprydning eller en god idé.
ROOTFEJL=0
for f in /usr/local/libexec/livline \
         /usr/local/libexec/livline/netcheck.sh \
         /usr/local/libexec/livline/hardware.py; do
    if [[ ! -e "$f" ]]; then
        echo "   ADVARSEL: $f mangler"
        ROOTFEJL=1
    elif [[ "$(stat -c '%U' "$f")" != "root" ]]; then
        echo "   ADVARSEL: $f ejes af $(stat -c '%U' "$f"), ikke root."
        echo "   Root kører den fra cron — så kan kiosk-brugeren blive root."
        ROOTFEJL=1
    elif sudo -u "$KIOSK_USER" test -w "$f" 2>/dev/null; then
        echo "   ADVARSEL: kiosk-brugeren kan skrive i $f"
        ROOTFEJL=1
    fi
done
[[ $ROOTFEJL -eq 0 ]] && echo "   root-opgaverne ligger uden for kiosk-brugerens rækkevidde ✔"

cat <<'SLUT'

== Færdig ==
Næste skridt:

 1. ÅBN SELV SAMTALEN MED BOTTEN, FØR DU GENSTARTER.
    Find den i Telegram på din egen telefon og tryk Start.

    En bot kan ikke skrive først — den kan kun svare i en samtale, DU
    har åbnet. Uden dette kan maskinen ikke sende dig noget, og ✅ i
    punkt 2 kommer aldrig. Loggen vil sige "Chat not found", og dit
    admin_chat_id vil være helt rigtigt.

    Det rammer kun den FØRSTE maskine med en ny bot — altså hver eneste
    nye kunde. Fundet 06.10, da ✅ aldrig kom på maskine 03.

 2. Genstart maskinen — den logger selv ind og starter Livline i fuldskærm.
    Du får en ✅-besked i din Telegram, når botten kører

 3. Bed familien søge botten frem i Telegram og trykke Start (= /start).
    De får svar med det samme, og du får en ⚠️-besked med navn, chat_id
    og en godkend-knap. Tryk på den, eller skriv /tilfoej <chat_id> <navn>.
    Navnet i Telegram er selvvalgt — godkend kun en, du selv har bedt om.

Husk i @BotFather: /setjoingroups -> Disable
Se byggevejledningen for strømstyring (8-22), TLP, Tailscale og kloning.
SLUT
