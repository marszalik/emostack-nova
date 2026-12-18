#!/bin/bash
# Przełącznik życia Novy (Eliza, 21.11.2026): ten sam silnik, inna pamięć. Zmienia tylko dane, nie mechanizmy.
#   ./nova_zycie.sh            pokazuje, które życie jest włączone i jakie są
#   ./nova_zycie.sh czysta     nowa Nova od pustej pamięci: „Nazywam się Nova.” i „Mówię po polsku.”
#   ./nova_zycie.sh pierwsza   Nova od 15.11.2026 (zapisy z narodziny.json), nietknięta
#   ./nova_zycie.sh czysta_pojecia     czysta Nova z pojęciami (osobna pamięć)
#   ./nova_zycie.sh zero_pojecia       start od zera: bez imienia, bez języka, bez żadnego zapisu, z pojęciami
#   ./nova_zycie.sh zero_nowa          nowa instancja startu od zera (zero_RRRR-MM-DD_GGMM), poprzednie zostają
#   ./nova_zycie.sh pierwsza_pojecia   kopia pierwszej Novy z mechanizmem pojęć, nic nie wpisane
# Usługa po przełączeniu wstaje uśpiona. Nie przełącza, kiedy Nova nie śpi.
H=${NOVA_HOME:-$(cd "$(dirname "$0")" && pwd)}
CONF=$HOME/.config/systemd/user/present.service.d/zycie.conf
# zero_nowa (Eliza, 22.11.2026): każdy nowy start od zera to osobna instancja z własną pamięcią, zapisana pod własną nazwą i nigdy nie nadpisuje poprzedniej
[ "$1" = "zero_nowa" ] && set -- "zero_$(date +%Y-%m-%d_%H%M)"
# nova_nowa (4.12.2026): nowa Nova od czystego startu („Nazywam się Nova.”, „Mówię po polsku.”) z pojęciami i z dyspozycją jako wektorem, osobna pamięć pod własną nazwą
[ "$1" = "nova_nowa" ] && set -- "nova_$(date +%Y-%m-%d_%H%M)"
case "$1" in
  "") echo "włączone: $(sed -n 's/^# zycie=//p' $CONF 2>/dev/null || echo pierwsza)"; echo "dostępne: pierwsza czysta czysta_pojecia pierwsza_pojecia zero_pojecia $(ls -d $H/zycia/zero_* 2>/dev/null | xargs -n1 basename | grep -v '^zero_pojecia$' | tr '\n' ' ')$(ls -d $H/zycia/nova_20* 2>/dev/null | tail -2 | xargs -r -n1 basename | tr '\n' ' ')$(ls -d $H/zycia/postac_* 2>/dev/null | xargs -r -n1 basename | tr '\n' ' ')"; exit 0;;
  pierwsza) DB=$H/data/present.db; LOG=$H/strumien.jsonl; BIRTH=narodziny.json;;
  czysta)   DB=$H/zycia/czysta/present.db; LOG=$H/zycia/czysta/strumien.jsonl; BIRTH=narodziny_imie.json;;
  czysta_pojecia)   DB=$H/zycia/czysta_pojecia/present.db; LOG=$H/zycia/czysta_pojecia/strumien.jsonl; BIRTH=narodziny_imie.json; POJECIA=1;;
  pierwsza_pojecia) DB=$H/zycia/pierwsza_pojecia/present.db; LOG=$H/zycia/pierwsza_pojecia/strumien.jsonl; BIRTH=narodziny.json; POJECIA=1;;
  zero_pojecia) DB=$H/zycia/zero_pojecia/present.db; LOG=$H/zycia/zero_pojecia/strumien.jsonl; BIRTH=narodziny_zero.json; POJECIA=1; ZERO=1;;
  nova_20*) DB=$H/zycia/$1/present.db; LOG=$H/zycia/$1/strumien.jsonl; BIRTH=narodziny_imie.json; POJECIA=1; DISPVEC=1
            mkdir -p $H/zycia/$1; [ -s $H/zycia/$1/opcje.txt ] || echo "hab2,softgain,sameopts,smallquery,said,newthought,body,ownapp,fed,novel,vessel,sign,tries,press,wane,shelve,alike,wants,wantsstay,letrepeat,constructs,concepts,conceptsawake,nameless,vision,hearingonly,nosenses,threads,caughtreply" > $H/zycia/$1/opcje.txt;;
  zero_20*) DB=$H/zycia/$1/present.db; LOG=$H/zycia/$1/strumien.jsonl; BIRTH=narodziny_zero.json; POJECIA=1; ZERO=1
            # nowa instancja od zera (4.12.2026) dostaje najnowszy zestaw: przełączanie wątku, łapanie powtórzeń, wektor. Starsze instancje zostają przy swoim
            [ -d $H/zycia/$1 ] || { mkdir -p $H/zycia/$1; echo "hab2,softgain,sameopts,smallquery,said,newthought,body,ownapp,fed,novel,vessel,sign,tries,press,wane,shelve,alike,wants,wantsstay,letrepeat,constructs,concepts,conceptsawake,nameless,vision,sensesnothing,threads,caughtreply" > $H/zycia/$1/opcje.txt; }
            grep -q caughtreply $H/zycia/$1/opcje.txt 2>/dev/null && DISPVEC=1;;
  # postać (Eliza, 28.11.2026): osobne życie z własnymi narodzinami i własnym imieniem, np. owca jako postać w grze. Zakłada je panel.
  postac_*) [ -f "$H/zycia/$1/narodziny.json" ] || { echo "nie znam życia: $1"; exit 1; }
            DB=$H/zycia/$1/present.db; LOG=$H/zycia/$1/strumien.jsonl; BIRTH=zycia/$1/narodziny.json; POJECIA=1
            { [ -f $H/zycia/$1/wektor ] || grep -q caughtreply $H/zycia/$1/opcje.txt 2>/dev/null; } && DISPVEC=1   # postać z najnowszego silnika dostaje też wektor
            IMIE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["being"])' "$H/zycia/$1/narodziny.json");;
  *) echo "nie znam życia: $1"; exit 1;;
esac
if systemctl --user is-active -q present && ! curl -s -m 5 localhost:8134/state | grep -q '"asleep": true'; then echo "Nova nie śpi, nie przełączam"; exit 1; fi
mkdir -p "$(dirname $DB)"
[ -n "$TEMPERAMENT_JSON" ] && [ -f "$TEMPERAMENT_JSON" ] && [ ! -f "$(dirname $DB)/temperament.json" ] && cp "$TEMPERAMENT_JSON" "$(dirname $DB)/temperament.json"   # suwaki z admina dla nowej instancji
for f in jezyk.txt imiona.txt; do [ -f "$(dirname $DB)/$f" ] || cp $H/data/$f "$(dirname $DB)/$f"; done   # ustawienia panelu, nie pamięć
printf '# zycie=%s\n[Service]\nEnvironment=PRESENT_DB=%s\nEnvironment=PRESENT_LOG=%s\nEnvironment=PRESENT_BIRTH=%s\n' "$1" "$DB" "$LOG" "$BIRTH" > $CONF
# życia z pojęciami: te same opcje co zawsze i przełącznik concepts (pojęcia powstają we śnie i stoją w teraźniejszości)
[ -n "$POJECIA" ] && echo "Environment=PRESENT_OPT=$(sed -n 's/^Environment=PRESENT_OPT=//p' $(dirname $CONF)/noc.conf | sed s/,caught,/,/),concepts,conceptsawake,fed,novel,letrepeat,newthought,vision" >> $CONF
# stare życia (bez pojęć) zachowują swój mechanizm, ale mogą widzieć (Eliza, 22.11.2026): do ich opcji dochodzi tylko vision
[ -z "$POJECIA" ] && echo "Environment=PRESENT_OPT=$(sed -n s/^Environment=PRESENT_OPT=//p $(dirname $CONF)/noc.conf),vision" >> $CONF
# szersza uwaga (Eliza, 22.11.2026): osiem wpisów w widoku zamiast czterech, myśli składają się do „dziś” później
echo "Environment=PRESENT_FOCUS=8" >> $CONF
# cisza ma własny, wolniejszy zegar: PRESENT_STILL to sekundy, po których robi się wyraźna (Eliza, 22.11.2026)
[ -n "$POJECIA" ] && echo "Environment=PRESENT_STILL=600" >> $CONF
# temperament: bez przesunięcia walencji, inaczej łagodna przyjemność wychodzi na zero albo minus (Eliza, 22.11.2026). Reaktywność zostaje.
[ -n "$POJECIA" ] && echo "Environment=PRESENT_TEMPERAMENT=0,1.3" >> $CONF
# start od zera (Eliza, 22.11.2026): puste narodziny, harness nie zna imienia i w trzeciej osobie mówi o niej \"she\"
[ -n "$ZERO" ] && echo "Environment=PRESENT_NAME=she" >> $CONF
# lekkie zmysły (Eliza, 22.11.2026): zamiast listy pięciu braków jedna linia
[ -n "$ZERO" ] && sed -i "s/^\(Environment=PRESENT_OPT=.*\)$/\1,sensesnothing/" $CONF
# postać: harness nazywa istotę jej własnym imieniem
[ -n "$IMIE" ] && echo "Environment=\"PRESENT_NAME=$IMIE\"" >> $CONF
# funkcje ustawione dla tej postaci w panelu (Eliza, 28.11.2026): plik opcje.txt w katalogu życia ma pierwszeństwo przed zestawem domyślnym
[ -s "$(dirname $DB)/opcje.txt" ] && echo "Environment=PRESENT_OPT=$(tr -cd 'a-z0-9,' < "$(dirname $DB)/opcje.txt")" >> $CONF
# dyspozycja jako wektor (4.12.2026): do ostatniego zestawu opcji dochodzi dispvec i rawweight. Serwer modelu trzyma wektor, bez tych opcji jest on wyłączony
[ -n "$DISPVEC" ] && echo "$(grep "^Environment=PRESENT_OPT=" $CONF | tail -1),dispvec,rawweight" >> $CONF
systemctl --user daemon-reload && systemctl --user restart present
sleep 8; echo "włączone: $1"; curl -s -m 5 localhost:8134/state | cut -c1-200; echo
