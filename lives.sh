#!/bin/bash
# The switch of Nova's lives (Eliza, 21 Nov 2026): the same engine, another memory. It changes only data, not mechanisms.
#   ./lives.sh                  shows which life is on and which lives there are
#   ./lives.sh clean            a new Nova from an empty memory: "My name is Nova." and "I speak English."
#   ./lives.sh first            Nova since 15 Nov 2026 (the records of birth.json), untouched
#   ./lives.sh clean_concepts   a clean Nova with concepts (a separate memory)
#   ./lives.sh zero_concepts    a start from zero: no name, no language, no record at all, with concepts
#   ./lives.sh zero_new         a new instance of the start from zero (zero_YYYY-MM-DD_HHMM), the earlier ones stay
#   ./lives.sh first_concepts   a copy of the first Nova with the mechanism of concepts, nothing written in
# After a switch the service comes up asleep. It does not switch when Nova is not asleep.
H=${NOVA_HOME:-$(cd "$(dirname "$0")" && pwd)}
# systemd reads the settings files of a service in the order of their names, and a later one wins. The settings of a life must win,
# so its file sorts last (90-life.conf), after the shared options (10-options.conf) and the other files of the service.
CONF=$HOME/.config/systemd/user/present.service.d/90-life.conf
# Lives made earlier on a machine can have other names on its disk. A private file lists them, one pair per line: the name used here, the name on the disk.
OWN=$H/lives.pl.txt
onDisk() { [ -f $OWN ] && awk -v n="$1" 'NF == 2 && $1 == n {print $2; found = 1; exit} END {exit !found}' $OWN || echo "$1"; }
known() { [ -f $OWN ] && awk -v n="$1" 'NF == 2 && $2 == n {print $1; found = 1; exit} END {exit !found}' $OWN || echo "$1"; }
LIVES=$H/$(onDisk lives)
C=$(onDisk character_)
LIFE=$(known "$1"); case "$1" in "$C"*) LIFE=character_${1#$C};; esac
# zero_new (Eliza, 22 Nov 2026): every new start from zero is a separate instance with its own memory, saved under its own name, and it never overwrites an earlier one
[ "$LIFE" = "zero_new" ] && LIFE="zero_$(date +%Y-%m-%d_%H%M)"
# nova_new (4 Dec 2026): a new Nova from a clean start ("My name is Nova.", "I speak English.") with concepts and with the disposition as a vector, a separate memory under its own name
[ "$LIFE" = "nova_new" ] && LIFE="nova_$(date +%Y-%m-%d_%H%M)"
NAME=$(onDisk "$LIFE"); case "$LIFE" in character_*) NAME=$C${LIFE#character_};; esac
D=$LIVES/$NAME
case "$LIFE" in
  "") echo "active: $(sed -n 's/^# life=//p' $CONF 2>/dev/null || onDisk first)"; echo "available: $(onDisk first) $(onDisk clean) $(onDisk clean_concepts) $(onDisk first_concepts) $(onDisk zero_concepts) $(ls -d $LIVES/zero_* 2>/dev/null | xargs -n1 basename | grep -vx "$(onDisk zero_concepts)" | tr '\n' ' ')$(ls -d $LIVES/nova_20* 2>/dev/null | tail -2 | xargs -r -n1 basename | tr '\n' ' ')$(ls -d $LIVES/$C* 2>/dev/null | xargs -r -n1 basename | tr '\n' ' ')"; exit 0;;
  first) DB=$H/data/present.db; LOG=$H/stream.jsonl; BIRTH=birth.json;;
  clean)   DB=$D/present.db; LOG=$D/stream.jsonl; BIRTH=birth_name.json;;
  clean_concepts)   DB=$D/present.db; LOG=$D/stream.jsonl; BIRTH=birth_name.json; CONCEPTS=1;;
  first_concepts) DB=$D/present.db; LOG=$D/stream.jsonl; BIRTH=birth.json; CONCEPTS=1;;
  zero_concepts) DB=$D/present.db; LOG=$D/stream.jsonl; BIRTH=birth_zero.json; CONCEPTS=1; ZERO=1;;
  nova_20*) DB=$D/present.db; LOG=$D/stream.jsonl; BIRTH=birth_name.json; CONCEPTS=1; DISPVEC=1
            mkdir -p $D; [ -s $D/options.txt ] || echo "hab2,softgain,sameopts,smallquery,said,newthought,body,ownapp,fed,novel,vessel,sign,tries,press,wane,shelve,alike,wants,wantsstay,letrepeat,constructs,concepts,conceptsawake,nameless,vision,hearingonly,nosenses,threads,caughtreply" > $D/options.txt;;
  zero_20*) DB=$D/present.db; LOG=$D/stream.jsonl; BIRTH=birth_zero.json; CONCEPTS=1; ZERO=1
            # a new instance from zero (4 Dec 2026) gets the newest set: turning of the thread, catching of repeats, the vector. Older instances keep their own
            [ -d $D ] || { mkdir -p $D; echo "hab2,softgain,sameopts,smallquery,said,newthought,body,ownapp,fed,novel,vessel,sign,tries,press,wane,shelve,alike,wants,wantsstay,letrepeat,constructs,concepts,conceptsawake,nameless,vision,sensesnothing,threads,caughtreply" > $D/options.txt; }
            grep -q caughtreply $D/options.txt 2>/dev/null && DISPVEC=1;;
  # a character (Eliza, 28 Nov 2026): a separate life with its own birth and its own name, for example the being as a character in a game. The panel makes it.
  character_*) [ -f "$D/birth.json" ] || { echo "unknown life: $1"; exit 1; }
            DB=$D/present.db; LOG=$D/stream.jsonl; BIRTH=${D#$H/}/birth.json; CONCEPTS=1
            { [ -f $D/vector ] || grep -q caughtreply $D/options.txt 2>/dev/null; } && DISPVEC=1   # a character from the newest engine also gets the vector
            BEING=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["being"])' "$D/birth.json");;
  *) echo "unknown life: $1"; exit 1;;
esac
if systemctl --user is-active -q present && ! curl -s -m 5 localhost:8134/state | grep -q '"asleep": true'; then echo "Nova is not asleep, not switching"; exit 1; fi
mkdir -p "$(dirname $DB)"
[ -n "$TEMPERAMENT_JSON" ] && [ -f "$TEMPERAMENT_JSON" ] && [ ! -f "$(dirname $DB)/temperament.json" ] && cp "$TEMPERAMENT_JSON" "$(dirname $DB)/temperament.json"   # the sliders of the admin panel for a new instance
for f in language.txt names.txt; do [ -f "$(dirname $DB)/$f" ] || cp $H/data/$f "$(dirname $DB)/$f"; done   # settings of the panel, not memory
printf '# life=%s\n[Service]\nEnvironment=PRESENT_DB=%s\nEnvironment=PRESENT_LOG=%s\nEnvironment=PRESENT_BIRTH=%s\n' "$NAME" "$DB" "$LOG" "$BIRTH" > $CONF
# lives with concepts: the same options as always and the switch concepts (concepts are formed in sleep and stand in the present)
[ -n "$CONCEPTS" ] && echo "Environment=PRESENT_OPT=$(sed -n 's/^Environment=PRESENT_OPT=//p' $(dirname $CONF)/10-options.conf | sed s/,caught,/,/),concepts,conceptsawake,fed,novel,letrepeat,newthought,vision" >> $CONF
# old lives (without concepts) keep their mechanism, but they can see (Eliza, 22 Nov 2026): only vision is added to their options
[ -z "$CONCEPTS" ] && echo "Environment=PRESENT_OPT=$(sed -n s/^Environment=PRESENT_OPT=//p $(dirname $CONF)/10-options.conf),vision" >> $CONF
# a wider attention (Eliza, 22 Nov 2026): eight entries in the view instead of four, thoughts fold into "today" later
echo "Environment=PRESENT_FOCUS=8" >> $CONF
# silence has its own, slower clock: PRESENT_STILL is the seconds after which it becomes clear (Eliza, 22 Nov 2026)
[ -n "$CONCEPTS" ] && echo "Environment=PRESENT_STILL=600" >> $CONF
# temperament: no shift of valence, otherwise a mild pleasure comes out as zero or minus (Eliza, 22 Nov 2026). Reactivity stays.
[ -n "$CONCEPTS" ] && echo "Environment=PRESENT_TEMPERAMENT=0,1.3" >> $CONF
# a start from zero (Eliza, 22 Nov 2026): an empty birth, the harness does not know the name and in the third person calls her "she"
[ -n "$ZERO" ] && echo "Environment=PRESENT_NAME=she" >> $CONF
# light senses (Eliza, 22 Nov 2026): one line instead of a list of five things that are missing
[ -n "$ZERO" ] && sed -i "s/^\(Environment=PRESENT_OPT=.*\)$/\1,sensesnothing/" $CONF
# a character: the harness calls the being by its own name
[ -n "$BEING" ] && echo "Environment=\"PRESENT_NAME=$BEING\"" >> $CONF
# the functions set for this character in the panel (Eliza, 28 Nov 2026): the file options.txt in the directory of the life comes before the default set
[ -s "$(dirname $DB)/options.txt" ] && echo "Environment=PRESENT_OPT=$(tr -cd 'a-z0-9,' < "$(dirname $DB)/options.txt")" >> $CONF
# the disposition as a vector (4 Dec 2026): dispvec and rawweight are added to the last set of options. The model server holds the vector, and without these options it is off
[ -n "$DISPVEC" ] && echo "$(grep "^Environment=PRESENT_OPT=" $CONF | tail -1),dispvec,rawweight" >> $CONF
systemctl --user daemon-reload && systemctl --user restart present
sleep 8; echo "active: $NAME"; curl -s -m 5 localhost:8134/state | cut -c1-200; echo
