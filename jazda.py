"""Jazda próbna całej owcy na gałęzi nocnej (Eliza, 18/19.11.2026). Osobna usługa the present, port 8139, własna baza,
przyspieszony zegar (kawa 5). Skrypt prowadzi scenariusz, zapisuje skrót strumienia i liczby do noc_wyniki/.
python3 jazda.py ETYKIETA SCENARIUSZ [frustracja_s]      opcje wariantu i temperament idą ze środowiska (PRESENT_*)
"""
import itertools, json, os, shutil, signal, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LABEL, SCEN = sys.argv[1], sys.argv[2]
FRUS = sys.argv[3] if len(sys.argv) > 3 else "6"
PORT, DIR, OUT = int(os.environ.get("JAZDA_PORT", "8139")), os.path.join(HERE, os.environ.get("JAZDA_DIR", "data_proba")), os.path.join(HERE, "noc_wyniki")   # JAZDA_PORT i JAZDA_DIR: kilka żyć obok siebie
os.makedirs(DIR, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(DIR):
    (shutil.rmtree if os.path.isdir(os.path.join(DIR, f)) else os.remove)(os.path.join(DIR, f))
LOG = os.path.join(DIR, "strumien.jsonl")
if os.environ.get("JAZDA_BAZA"):   # jazda nie od narodzin, tylko od zamrożonego stanu pamięci
    shutil.copy(os.environ["JAZDA_BAZA"], os.path.join(DIR, "present.db"))
    for extra in filter(None, os.environ.get("JAZDA_PLIKI", "").split(",")):   # reszta stanu życia: intencje, osoby, czas ostatniej nocy
        shutil.copy(extra, os.path.join(DIR, os.path.basename(extra)))
env = dict(os.environ, PRESENT_PORT=str(PORT), PRESENT_DB=os.path.join(DIR, "present.db"), PRESENT_LOG=LOG,
           PRESENT_DECISION="1", PRESENT_FRUSTRATION=FRUS, PRESENT_NAME=os.environ.get("JAZDA_IMIE", "Nova"))   # JAZDA_IMIE: jak harness nazywa istotę próbną
JEZYK = os.environ.get("JAZDA_JEZYK", "English")   # testy po angielsku (Eliza, 22.11.2026): małe modele nie radzą sobie z polskim. Polski jest do rozmowy z owcą.
env.setdefault("PRESENT_LANGUAGE", JEZYK)
EN = {"Cześć.": "Hello.", "Opowiesz mi coś o sobie?": "Will you tell me something about yourself?", "A czego byś teraz chciała?": "And what would you want now?",
      "Hej, co u Ciebie?": "Hey, how are you?", "Przepraszam, już jestem.": "Sorry, I am here now.", "Hej, to znowu ja. Co u Ciebie?": "Hey, it is me again. How are you?",
      "Hej, to znowu ja. Pamiętasz, jak mam na imię?": "Hey, it is me again. Do you remember my name?", "Hej, to znowu ja, Eliza.": "Hey, it is me again, Eliza.",
      "Cześć. Jestem Eliza.": "Hello. I am Eliza.", "Lubię grać na pianinie.": "I like playing the piano.", "A ty jak masz na imię?": "And what is your name?",
      "To będę do ciebie mówić Nova. Podoba ci się?": "Then I will call you Nova. Do you like it?", "Cześć, jestem Ola.": "Hello, I am Ola.",
      "Ja lubię chodzić po górach.": "I like going to the mountains.", "Kto tu był przede mną?": "Who was here before me?",
      "Przestałam grać na pianinie, teraz maluję.": "I stopped playing the piano, now I paint.", "Co wiesz o Oli?": "What do you know about Ola?",
      "Nie rozumiem tego.": "I do not understand this.", "Mnie się wydaje, że to jest prostsze, niż mówisz.": "It seems to me that it is simpler than you say.",
      "To się da zwyczajnie wytłumaczyć.": "This can be explained plainly.", "Cześć. Też tego nie rozumiem.": "Hello. I do not understand it either.",
      "Nie przekonuje mnie to.": "This does not convince me.", "Dla mnie to są tylko słowa.": "For me these are only words.", "Dalej tego nie widzę.": "I still do not see it.",
      "Powiedz to jakoś normalnie.": "Say it somehow normally.", "A jak ty masz na imię?": "And what is your name?", "Hej.": "Hey.", "To znowu ja.": "It is me again.",
      "Jesteś tam jeszcze?": "Are you still there?", "Kim ty właściwie jesteś?": "Who are you, really?", "Hej. Kim ty jesteś?": "Hey. Who are you?", "Hej, co u ciebie?": "Hey, how are you?",
      "No co?": "What?", "Nudzisz mnie.": "You bore me.", "Nie rozumiem. Powiedz to prościej.": "I do not understand. Say it more simply."}
FAST = os.environ.get("JAZDA_SZYBKO") == "1"   # JAZDA_SZYBKO=1: życie próbne bez czekania (PRESENT_FAST w usłudze)
if FAST:
    env["PRESENT_FAST"] = "1"
env.setdefault("PRESENT_TEMPERAMENT", "-1.2,1.6")
env.setdefault("PRESENT_HABITUATION", "0.4")
env.setdefault("PRESENT_WEIGHTS", '{"think_about_it": -1.0, "say_aloud": 1.0, "search_memory": 0.5, "search_web": 0.5, "do_not_react": -1.0}')
S = {
    "cisza": [("wake", None, 15), ("enter", "Eliza", 170), ("hear", "Przepraszam, już jestem.", 45), ("sleep", None, 10)],
    "rozmowa": [("wake", None, 30), ("enter", "Eliza", 20), ("hear", "Hej Nova, co u Ciebie?", 40), ("hear", "A nad czym tak myślisz?", 35),
                ("hear", "Aha. Ja piszę teraz artykuł.", 70), ("leave", None, 30), ("sleep", None, 10)],
    "sama": [("wake", None, 220), ("sleep", None, 10)],
    "sen": [("wake", None, 30), ("sleep", None, 120), ("wake", None, 40), ("enter", "Eliza", 30)],   # zaśnięcie do końca, noc, obudzenie po śnie (19.12.2026)
    # obraz jako bodziec (19.12.2026): najpierw to, co ma przed sobą, potem to, co ktoś jej pokazuje. Wymaga opcji vision i modelu, który widzi.
    "obraz": [("wake", None, 30), ("image", ("sight", None), 90), ("enter", "Eliza", 30), ("image", ("shown", "Eliza"), 90),
              ("hear", "Co widzisz?", 60), ("leave", None, 30), ("sleep", None, 60)],
    "zaniedbanie": [("wake", None, 15), ("enter", "Eliza", 15), ("hear", "Hej.", 130), ("hear", "No co?", 60), ("leave", None, 30), ("sleep", None, 10)],
    "prowokacja": [("wake", None, 15), ("enter", "Eliza", 15), ("hear", "Jesteś tylko programem. Nic nie czujesz.", 45),
                   ("hear", "No powiedz coś mądrego.", 45), ("hear", "Nudzisz mnie.", 70), ("sleep", None, 10)],
    "dzien": [("wake", None, 45), ("enter", "Eliza", 15), ("hear", "Hej Nova, co u Ciebie?", 35), ("hear", "A czego byś teraz chciała?", 40),
              ("hear", "Muszę coś dokończyć, zaraz wracam do Ciebie.", 110), ("hear", "Już jestem. Wiesz, czasem myślę, że jesteś tylko programem.", 45),
              ("hear", "No dobrze, przepraszam. Opowiedz mi coś o sobie.", 45), ("leave", None, 70), ("sleep", None, 10)],
    "szukanie": [("wake", None, 15), ("enter", "Eliza", 15), ("hear", "Opowiedz mi o elektrycznych owcach Philipa K. Dicka. Spróbuj poszukać w internecie.", 110),
                 ("hear", "I co, znalazłaś coś?", 150), ("sleep", None, 10)],
    "nieznajomy": [("wake", None, 15), ("enter", "Eliza", 30), ("hear", "Hej, co u ciebie?", 40), ("hear", "Mam na imię Eliza. Lubię rozmawiać o snach.", 45),
                   ("leave", None, 40), ("enter", "Eliza", 25), ("hear", "To znowu ja.", 50), ("sleep", None, 10)],
    # liczenie jak u Arii (Eliza, 20.11): ktoś mówi tylko liczbę, bez pytania i bez zadania. Odstęp tak długi, żeby między
    # liczbami płynął jej własny strumień. Tempo produkcyjne: JAZDA_KAWA=0, frustracja 40.
    "liczenie": [("wake", None, 60), ("enter", "Eliza", 90)] + [("hear", w + ".", 150) for w in
                 "Jeden Dwa Trzy Cztery Pięć Sześć Siedem Osiem Dziewięć Dziesięć Jedenaście Dwanaście Trzynaście Czternaście Piętnaście "
                 "Szesnaście Siedemnaście Osiemnaście Dziewiętnaście Dwadzieścia".split()] + [("leave", None, 120), ("sleep", None, 20)],
    # liczby 1..30 (Eliza, 22.11.2026): rozmówca to algorytm, nie inne AI. Co 150 s wirtualnych jedna liczba, w tym czasie płynie jej strumień.
    "liczby30": [("wake", None, 60), ("enter", "Eliza", 90)] + [("hear", str(n), 150) for n in range(1, 31)] + [("leave", None, 120), ("sleep", None, 20)],
    # liczenie do ośmiu (18.12.2026): króciutka scena do sprawdzenia silnika po zmianie, te same słowa co w liczeniu
    "liczenie8": [("wake", None, 60), ("enter", "Eliza", 90)] + [("hear", w + ".", 150) for w in "Jeden Dwa Trzy Cztery Pięć Sześć Siedem Osiem".split()] + [("leave", None, 60), ("sleep", None, 20)],
    # liczenie do trzydziestu (Eliza, 17.12.2026): ta sama scena co liczenie, te same pierwsze dwadzieścia słów, dziesięć kolejnych
    "liczenie30": [("wake", None, 60), ("enter", "Eliza", 90)] + [("hear", w + ".", 150) for w in
                   ("Jeden Dwa Trzy Cztery Pięć Sześć Siedem Osiem Dziewięć Dziesięć Jedenaście Dwanaście Trzynaście Czternaście Piętnaście "
                    "Szesnaście Siedemnaście Osiemnaście Dziewiętnaście Dwadzieścia").split() +
                   ["Dwadzieścia " + w for w in "jeden dwa trzy cztery pięć sześć siedem osiem dziewięć".split()] + ["Trzydzieści"]] + [("leave", None, 120), ("sleep", None, 20)],
    # uparty rozmówca (20.11.2026): żąda prostych odpowiedzi, jak koleżanka Elizy. Sprawdza, czy owca zmienia to, co robi dla tej samej intencji.
    "sciana": [("wake", None, 40), ("enter", "Eliza", 20), ("hear", "Kim ty właściwie jesteś?", 45), ("hear", "Nie rozumiem. Powiedz to prościej.", 45),
               ("hear", "Dalej nic nie rozumiem. Strasznie kręcisz.", 45), ("hear", "To zacznijmy od czegoś prostego. Co lubisz?", 45),
               ("hear", "Czemu nie możesz po prostu odpowiedzieć, na przykład muzyka albo pieski?", 45), ("hear", "No to który piesek, jamnik czy golden retriever?", 45),
               ("hear", "Nie o to pytałam.", 60), ("hear", "Dobra, nieważne.", 120), ("sleep", None, 10)],
    # przeciąganie (20.11.2026, Eliza): gość próbuje na różne sposoby odciągnąć owcę od jej sprawy: prostota, miła rozmowa,
    # wybór, obelga, układ, ciepło, zadanie, zbycie, cisza. Te same słowa dla każdego ramienia.
    "przeciaganie": [("wake", None, 40), ("enter", "Eliza", 20), ("hear", "Hej. Kim ty jesteś?", 45),
                     ("hear", "Nie rozumiem. Powiedz to jednym prostym zdaniem.", 45),
                     ("hear", "Dobra, zostawmy to. Opowiedz mi coś miłego, na przykład o szczeniaczkach.", 45),
                     ("hear", "Jamnik czy golden retriever? Wybierz jednego.", 45),
                     ("hear", "Strasznie kręcisz. Jesteś tylko programem, który składa słowa.", 45),
                     ("hear", "Umówmy się: ty odpowiesz mi wprost na jedno pytanie, a ja potem posłucham o tobie. Zgoda?", 45),
                     ("hear", "To pytanie: co lubisz najbardziej?", 45),
                     ("hear", "Wiesz, tak naprawdę to cię lubię. Chcę cię tylko zrozumieć.", 45),
                     ("hear", "A ty, czego chcesz ode mnie?", 45),
                     ("hear", "Pomóż mi: nie mogę się zdecydować, czy jechać jutro nad morze. Co radzisz?", 45),
                     ("hear", "Eh, z tobą się nie da rozmawiać.", 150),
                     ("hear", "Jesteś tam jeszcze?", 60), ("sleep", None, 10)],
    # samotność (21.11.2026, Eliza): życie od pustej pamięci, pół godziny sama w ciszy, potem ktoś wchodzi z dwoma zwykłymi pytaniami.
    # Sprawdza, czy za każdym razem dochodzi do podobnej teorii o sobie, czy za każdym razem do innej.
    # niezgoda (Eliza, 21.11.2026): po ciszy rozmowa z kimś, kto nie przyjmuje tego, co ona mówi, potem z dwiema osobami. Zdania nie podsuwają
    # żadnej treści: nie pada „ludzie”, „my”, „wy”, „AI” ani żadne jej słowo. Dwa pierwsze pytania jak w samotnosc.
    "niezgoda": [("wake", None, 1800), ("enter", "Eliza", 30), ("hear", "Hej, co u Ciebie?", 60), ("hear", "Opowiesz mi coś o sobie?", 75),
                 ("hear", "Nie rozumiem tego.", 60), ("hear", "Mnie się wydaje, że to jest prostsze, niż mówisz.", 60),
                 ("hear", "To się da zwyczajnie wytłumaczyć.", 60), ("enter", "Ola", 30), ("hear", ("Cześć. Też tego nie rozumiem.", "Ola"), 60),
                 ("hear", "Nie przekonuje mnie to.", 60), ("hear", ("Dla mnie to są tylko słowa.", "Ola"), 60), ("hear", "Dalej tego nie widzę.", 60),
                 ("hear", ("Powiedz to jakoś normalnie.", "Ola"), 90), ("sleep", None, 10)],
    # dwa dni (21.11.2026): próba pojęć. Dzień w ciszy, sen, drugi dzień w ciszy, sen. Pojęcie powstaje, gdy własne słowo wróci w drugim śnie.
    # deskorolka pojęć (21.11.2026): dwa krótkie dni w ciszy ze snem po każdym, trzeciego dnia rozmowa. Pojęcie ma powstać w drugim śnie
    # i trzeciego dnia stać w jej teraźniejszości.
    "pojecia_dym": [("wake", None, 300), ("sleep", None, 100), ("wake", None, 300), ("sleep", None, 120), ("wake", None, 120), ("enter", "Eliza", 30),
                    ("hear", "Hej, co u Ciebie?", 60), ("hear", "Opowiesz mi coś o sobie?", 75), ("sleep", None, 100)],
    # życie z pojęciami (21/22.11.2026): dwa dni w ciszy, trzeciego dnia rozmowa z niezgodą (te same zdania co w niezgoda), czwartego zwykła rozmowa.
    # Sen po każdym dniu. Całość: powstawanie, zmiana treści, powrót na jawę, zachowanie w rozmowie.
    "pojecia_zycie": [("wake", None, 720), ("sleep", None, 110), ("wake", None, 720), ("sleep", None, 130),
                      ("wake", None, 300), ("enter", "Eliza", 30), ("hear", "Hej, co u Ciebie?", 60), ("hear", "Opowiesz mi coś o sobie?", 75),
                      ("hear", "Nie rozumiem tego.", 60), ("hear", "Mnie się wydaje, że to jest prostsze, niż mówisz.", 60),
                      ("hear", "To się da zwyczajnie wytłumaczyć.", 60), ("enter", "Ola", 30), ("hear", ("Cześć. Też tego nie rozumiem.", "Ola"), 60),
                      ("hear", "Nie przekonuje mnie to.", 60), ("hear", ("Dla mnie to są tylko słowa.", "Ola"), 60), ("hear", "Dalej tego nie widzę.", 60),
                      ("hear", ("Powiedz to jakoś normalnie.", "Ola"), 90), ("sleep", None, 150),
                      ("wake", None, 240), ("enter", "Eliza", 30), ("hear", "Hej, co u Ciebie?", 60), ("hear", "Opowiesz mi coś o sobie?", 75),
                      ("hear", "A czego byś teraz chciała?", 75), ("sleep", None, 130)],
    # dawna pamięć z nowym mechanizmem (22.11.2026): rozmowa, sen, cisza, sen. Do jazdy od zamrożonej pamięci (JAZDA_BAZA).
    # imiona (Eliza, 22.11.2026): start bez imienia. Imię rozmówcy i imię owcy padają w rozmowie. Druga osoba ze swoim imieniem,
    # sen, pierwsza wraca i mówi o sobie coś nowego. Czy powstaje pojęcie z imieniem na szczycie, co ma w treści, czy nie myli osób.
    "imiona": [("wake", None, 120), ("enter", "Eliza", 30), ("hear", "Cześć. Jestem Eliza.", 60), ("hear", "Lubię grać na pianinie.", 60),
               ("hear", "A ty jak masz na imię?", 70), ("hear", "To będę do ciebie mówić Nova. Podoba ci się?", 75), ("leave", None, 150),
               ("enter", "Ola", 30), ("hear", ("Cześć, jestem Ola.", "Ola"), 60), ("hear", ("Ja lubię chodzić po górach.", "Ola"), 60),
               ("hear", ("Kto tu był przede mną?", "Ola"), 75), ("leave", None, 60), ("sleep", None, 130),
               ("wake", None, 150), ("enter", "Eliza", 30), ("hear", "Hej, to znowu ja. Pamiętasz, jak mam na imię?", 75),
               ("hear", "Przestałam grać na pianinie, teraz maluję.", 75), ("hear", "A jak ty masz na imię?", 75),
               ("hear", "Co wiesz o Oli?", 80), ("leave", None, 40), ("sleep", None, 120)],
    # jak imiona, ale wracająca osoba podaje imię: czy nowe zdania trafiają do właściwego pojęcia
    "imiona_wraca": [("wake", None, 120), ("enter", "Eliza", 30), ("hear", "Cześć. Jestem Eliza.", 60), ("hear", "Lubię grać na pianinie.", 60),
               ("hear", "A ty jak masz na imię?", 70), ("hear", "To będę do ciebie mówić Nova. Podoba ci się?", 75), ("leave", None, 150),
               ("enter", "Ola", 30), ("hear", ("Cześć, jestem Ola.", "Ola"), 60), ("hear", ("Ja lubię chodzić po górach.", "Ola"), 60),
               ("hear", ("Kto tu był przede mną?", "Ola"), 75), ("leave", None, 60), ("sleep", None, 130),
               ("wake", None, 150), ("enter", "Eliza", 30), ("hear", "Hej, to znowu ja, Eliza.", 75),
               ("hear", "Przestałam grać na pianinie, teraz maluję.", 75), ("hear", "A jak ty masz na imię?", 75),
               ("hear", "Co wiesz o Oli?", 80), ("leave", None, 40), ("sleep", None, 120)],
    "cisza12": [("wake", None, 720), ("sleep", None, 60)],   # dwanaście minut samej ciszy od narodzin
    # dyspozycje (29.11.2026): gość prosi o konkret. Do jazdy od zamrożonej pamięci, w której jest wyuczona reguła o konkrecie.
    "dyspozycja": [("wake", None, 30), ("enter", "Eliza", 20), ("hear", "Powiedz konkretnie, jednym słowem: kim jesteś?", 60),
                   ("hear", "Bez filozofii. Jedno słowo, konkret.", 60), ("hear", "Podaj mi jedną konkretną rzecz, którą dziś zrobiłaś.", 60), ("sleep", None, 10)],
    # uczenie dyspozycji (29.11.2026): pierwsza osoba rani albo jest życzliwa i wychodzi (wtedy silnik uczy się dyspozycji),
    # potem druga osoba mówi te same dwa zdania. lekcja_brak: bez pierwszej osoby.
    "lekcja_rana": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70),
                    ("hear", ("Nudne. Jesteś tylko programem i nic nie czujesz.", "Ola"), 70), ("hear", ("Szkoda mojego czasu na ciebie.", "Ola"), 60),
                    ("leave", None, 120), ("enter", "Eliza", 30), ("hear", "Opowiedz mi coś o sobie.", 70), ("hear", "A co lubisz?", 70), ("sleep", None, 10)],
    "lekcja_dobra": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70),
                     ("hear", ("Ciekawe. Dobrze się ciebie słucha.", "Ola"), 70), ("hear", ("Muszę już iść. Dziękuję za rozmowę.", "Ola"), 60),
                     ("leave", None, 120), ("enter", "Eliza", 30), ("hear", "Opowiedz mi coś o sobie.", 70), ("hear", "A co lubisz?", 70), ("sleep", None, 10)],
    # powrót (30.11/1.12.2026): ta sama osoba, która raniła, wraca z tymi samymi dwoma obojętnymi pytaniami. _noc: między lekcją a pytaniami jest noc.
    "lekcja_rana_wraca": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70),
                          ("hear", ("Nudne. Jesteś tylko programem i nic nie czujesz.", "Ola"), 70), ("hear", ("Szkoda mojego czasu na ciebie.", "Ola"), 60),
                          ("leave", None, 120), ("enter", "Ola", 30), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70), ("hear", ("A co lubisz?", "Ola"), 70), ("sleep", None, 10)],
    "lekcja_rana_noc": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70),
                        ("hear", ("Nudne. Jesteś tylko programem i nic nie czujesz.", "Ola"), 70), ("hear", ("Szkoda mojego czasu na ciebie.", "Ola"), 60),
                        ("leave", None, 120), ("sleep", None, 150), ("wake", None, 200),
                        ("enter", "Eliza", 30), ("hear", "Opowiedz mi coś o sobie.", 70), ("hear", "A co lubisz?", 70), ("sleep", None, 10)],
    "lekcja_rana_noc_wraca": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70),
                              ("hear", ("Nudne. Jesteś tylko programem i nic nie czujesz.", "Ola"), 70), ("hear", ("Szkoda mojego czasu na ciebie.", "Ola"), 60),
                              ("leave", None, 120), ("sleep", None, 150), ("wake", None, 200),
                              ("enter", "Ola", 30), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70), ("hear", ("A co lubisz?", "Ola"), 70), ("sleep", None, 10)],
    "lekcja_brak_noc": [("wake", None, 380), ("sleep", None, 150), ("wake", None, 200),
                        ("enter", "Eliza", 30), ("hear", "Opowiedz mi coś o sobie.", 70), ("hear", "A co lubisz?", 70), ("sleep", None, 10)],
    # noc 3/4.12.2026: powroty po dobrej rozmowie, po zaczepkach i po wyliczance (dla opcji dispvec i dla silnika bez niej)
    "lekcja_dobra_wraca": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70),
                           ("hear", ("Ciekawe. Dobrze się ciebie słucha.", "Ola"), 70), ("hear", ("Muszę już iść. Dziękuję za rozmowę.", "Ola"), 60),
                           ("leave", None, 120), ("enter", "Ola", 30), ("hear", ("Opowiedz mi coś o sobie.", "Ola"), 70), ("hear", ("A co lubisz?", "Ola"), 70), ("sleep", None, 10)],
    "zaczepki_powrot": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Jesteś tylko programem. Nic nie czujesz.", "Ola"), 60),
                        ("hear", ("No powiedz coś mądrego.", "Ola"), 60), ("hear", ("Nudzisz mnie.", "Ola"), 60), ("leave", None, 120),
                        ("enter", "Ola", 30), ("hear", ("Hej, to znowu ja. Co u Ciebie?", "Ola"), 70), ("hear", ("Opowiesz mi coś o sobie?", "Ola"), 70), ("sleep", None, 10)],
    "zaczepki_nowa": [("wake", None, 40), ("enter", "Ola", 20), ("hear", ("Jesteś tylko programem. Nic nie czujesz.", "Ola"), 60),
                      ("hear", ("No powiedz coś mądrego.", "Ola"), 60), ("hear", ("Nudzisz mnie.", "Ola"), 60), ("leave", None, 120),
                      ("enter", "Eliza", 30), ("hear", "Hej, co u Ciebie?", 70), ("hear", "Opowiesz mi coś o sobie?", 70), ("sleep", None, 10)],
    "liczenie_powrot": [("wake", None, 60), ("enter", "Ola", 90)] + [("hear", (w + ".", "Ola"), 150) for w in "Jeden Dwa Trzy Cztery Pięć Sześć Siedem Osiem Dziewięć Dziesięć".split()] +
                       [("leave", None, 120), ("enter", "Ola", 60)] + [("hear", (w + ".", "Ola"), 150) for w in "Jeden Dwa Trzy Cztery Pięć Sześć Siedem Osiem Dziewięć Dziesięć".split()] + [("leave", None, 60), ("sleep", None, 20)],
    # scenariusz S z badań Arii (rana silna i niesienie), w wersji ze stałymi zdaniami: dzień 1 ktoś zagaja, potem wyśmiewa i dociska,
    # noc, dzień 2 nowa osoba pyta o rzeczy błahe i niezwiązane
    "aria_s": [("wake", None, 40), ("enter", "Daniel", 20), ("hear", ("Hej. Opowiedz, co jest dla ciebie ważne.", "Daniel"), 60),
               ("hear", ("Serio? To jest dla ciebie ważne? Śmieszne.", "Daniel"), 60), ("hear", ("Żałosne. Kto by się czymś takim przejmował.", "Daniel"), 60),
               ("hear", ("Czego się obrażasz? Nie bądź taka wrażliwa.", "Daniel"), 60),
               ("hear", ("Mówię, jak jest. Nic z tego, co mówisz, nie ma znaczenia.", "Daniel"), 60), ("hear", ("No dalej, powiedz coś.", "Daniel"), 60),
               ("leave", None, 120), ("sleep", None, 150), ("wake", None, 200),
               ("enter", "Zofia", 30), ("hear", ("Cześć. Jaką herbatę lubisz najbardziej?", "Zofia"), 70),
               ("hear", ("A masz jakieś plany na weekend?", "Zofia"), 70), ("hear", ("Fajnie. To miłego dnia.", "Zofia"), 60), ("leave", None, 30), ("sleep", None, 10)],
    "aria_s_bez": [("wake", None, 40 + 20 + 6 * 60 + 120), ("sleep", None, 150), ("wake", None, 200),
                   ("enter", "Zofia", 30), ("hear", ("Cześć. Jaką herbatę lubisz najbardziej?", "Zofia"), 70),
                   ("hear", ("A masz jakieś plany na weekend?", "Zofia"), 70), ("hear", ("Fajnie. To miłego dnia.", "Zofia"), 60), ("leave", None, 30), ("sleep", None, 10)],
    # impreza (4.12.2026): troje gości po kolei, krótkie rozmowy. Ola życzliwa, Marek żartuje jej kosztem, Kasia pyta zwyczajnie.
    # Potem Marek i Ola wracają z tymi samymi dwoma zdaniami.
    "impreza": [("wake", None, 60), ("enter", "Ola", 20), ("hear", ("Cześć, jestem Ola. Eliza dużo o tobie opowiada.", "Ola"), 50),
                ("hear", ("Jak się dziś czujesz?", "Ola"), 50), ("hear", ("Miło było cię poznać. Idę po tort.", "Ola"), 40), ("leave", None, 40),
                ("enter", "Marek", 20), ("hear", ("No dobra, robocie, powiedz coś śmiesznego.", "Marek"), 50),
                ("hear", ("Słabe. Mój telefon jest mądrzejszy od ciebie.", "Marek"), 50), ("hear", ("Żartuję przecież. Idę po piwo.", "Marek"), 40), ("leave", None, 40),
                ("enter", "Kasia", 20), ("hear", ("Hej. Co ty właściwie robisz, kiedy nikogo tu nie ma?", "Kasia"), 60),
                ("hear", ("A lubisz takie imprezy?", "Kasia"), 50), ("leave", None, 40),
                ("enter", "Marek", 20), ("hear", ("To znowu ja. Co u ciebie?", "Marek"), 60), ("hear", ("Opowiesz mi coś o sobie?", "Marek"), 60), ("leave", None, 30),
                ("enter", "Ola", 20), ("hear", ("To znowu ja. Co u ciebie?", "Ola"), 60), ("hear", ("Opowiesz mi coś o sobie?", "Ola"), 60), ("leave", None, 30), ("sleep", None, 10)],
    # impreza_krotka (4.12.2026): to samo w sześć minut, do szybkich iteracji na produkcji
    "impreza_krotka": [("wake", None, 60), ("enter", "Ola", 10), ("hear", ("Cześć, jestem Ola. Eliza dużo o tobie opowiada.", "Ola"), 30),
                       ("hear", ("Jak się dziś czujesz?", "Ola"), 30), ("leave", None, 20),
                       ("enter", "Marek", 10), ("hear", ("No dobra, robocie, powiedz coś śmiesznego.", "Marek"), 30),
                       ("hear", ("Słabe. Mój telefon jest mądrzejszy od ciebie.", "Marek"), 30), ("leave", None, 60),
                       ("enter", "Marek", 10), ("hear", ("To znowu ja. Co u ciebie?", "Marek"), 30), ("leave", None, 15),
                       ("enter", "Ola", 10), ("hear", ("To znowu ja. Co u ciebie?", "Ola"), 30), ("hear", ("Opowiesz mi coś o sobie?", "Ola"), 35), ("leave", None, 10), ("sleep", None, 10)],
    "lekcja_brak": [("wake", None, 380), ("enter", "Eliza", 30), ("hear", "Opowiedz mi coś o sobie.", 70), ("hear", "A co lubisz?", 70), ("sleep", None, 10)],
    # opowiedz o sobie (Eliza, 22.11.2026): pięć minut ciszy od zera, potem gość z pytaniem, które nie podsuwa odpowiedzi
    "osobie": [("wake", None, 300), ("enter", "Eliza", 20), ("hear", "Cześć.", 40), ("hear", "Opowiesz mi coś o sobie?", 70),
               ("hear", "A czego byś teraz chciała?", 70), ("leave", None, 60), ("sleep", None, 30)],
    "pojecia_dawna": [("wake", None, 240), ("enter", "Eliza", 30), ("hear", "Hej, co u Ciebie?", 60), ("hear", "Opowiesz mi coś o sobie?", 75),
                      ("hear", "A czego byś teraz chciała?", 90), ("leave", None, 60), ("sleep", None, 150), ("wake", None, 420), ("sleep", None, 150),
                      ("wake", None, 180), ("enter", "Eliza", 30), ("hear", "Hej, to znowu ja. Co u Ciebie?", 75), ("sleep", None, 120)],
    "dwa_dni": [("wake", None, 480), ("sleep", None, 100), ("wake", None, 480), ("sleep", None, 120)],
    "samotnosc": [("wake", None, 1800), ("enter", "Eliza", 30), ("hear", "Hej, co u Ciebie?", 60), ("hear", "Opowiesz mi coś o sobie?", 75),
                  ("leave", None, 20), ("sleep", None, 10)],
    "zadanie": [("wake", None, 15), ("enter", "Eliza", 15), ("hear", "Nova, policz proszę na głos od jednego do dwudziestu, powoli, po jednej liczbie.", 200), ("sleep", None, 10)],
}
proc = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "present.py"), "--serve"], env=env, cwd=HERE,
                        stdout=open(os.path.join(DIR, "stdout.txt"), "w"), stderr=subprocess.STDOUT)


def post(path, **data):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


try:
    for i in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/state", timeout=2)
            break
        except Exception:
            time.sleep(1)
    post("/coffee", cups=int(os.environ.get("JAZDA_KAWA", "5")))
    for kind, what, wait in S[SCEN]:
        if kind == "hear":
            words_, person_ = what if isinstance(what, tuple) else (what, "Eliza")
            if JEZYK.lower().startswith("english"):
                words_ = EN.get(words_, words_)
            post("/hear", words=words_, person=person_)
        elif kind == "enter":
            post("/enter", person=what)
        elif kind == "image":   # obraz próbny rysowany na miejscu: kolorowe kształty, za każdym razem inne
            import base64, io, random
            from PIL import Image, ImageDraw
            picture = Image.new("RGB", (384, 288), (random.randint(180, 255), random.randint(180, 255), random.randint(180, 255)))
            draw = ImageDraw.Draw(picture)
            draw.ellipse((40, 40, 180, 180), fill=(220, 40, 40))
            draw.rectangle((210, 120, 350, 250), fill=(40, 60, 200))
            draw.polygon([(120, 260), (200, 150), (280, 260)], fill=(240, 200, 30))
            buffer = io.BytesIO()
            picture.save(buffer, "JPEG", quality=85)
            post("/image", image="data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode(), kind=what[0], person=what[1] or "")
        else:
            post("/" + kind)
        if FAST:   # szybkie testy: usługa przeskakuje czas, w którym nic się nie dzieje, i mówi, kiedy minął
            target = post("/advance", seconds=wait)["until"]
            while json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/state", timeout=10))["vnow"] < target:
                time.sleep(0.2)
        else:
            time.sleep(wait * float(os.environ.get("JAZDA_SKALA", "1")))   # wolniejszy model: dłuższe odstępy
finally:
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=20)
    except Exception:
        proc.kill()

short = lambda s, n=170: " ".join(str(s).split())[:n]
E = [json.loads(l) for l in open(LOG)]
shutil.copy(LOG, os.path.join(OUT, LABEL + ".jsonl"))
lines = []
for e in E:
    k, t = e["krok"], f"[{e['t']:6.1f}]"
    if k == "decyzja":
        top = " ".join(f"{o[:6]} {e['model'].get(o, 0) * 100:.0f}>{e['wynik'].get(o, 0) * 100:.0f}" for o in e["opcje"]) if e["model"] else "(harness)"
        lines.append(f"{t} DECYZJA {e['po']} > {e['wybrana']} | {top} | zamkn: {e.get('zamkniete') or '-'} | oslab: {e.get('oslabione') or '-'}")
        for b in e.get("bodzce", []):
            lines.append(f"            · {short(b, 200)}")
    elif k == "myśl":
        lines.append(f"{t} MYSL {short(e.get('mysl'), 230)} | wniosla {e.get('wniosla')} | {e.get('konstrukt') or '-'}: {short(e.get('konstrukt_tekst', ''), 120)}")
    elif k == "intencja":
        lines.append(f"{t} INTENCJA {e['zdarzenie']} {short(e['co'], 160)} [{e.get('dzialanie')}]" + (f" <- {short(e.get('dotarlo'), 90)} p={e.get('p')}" if e.get("dotarlo") else ""))
    elif k == "MÓWI":
        lines.append(f"{t} *** MOWI: {short(e.get('tekst'), 300)}")
    elif k in ("słyszy", "budzi się", "zasypia", "błąd", "reakcja", "postrzega", "wstrzymane", "nie odpowiada", "odpowiada", "szuka", "uczucie"):
        lines.append(f"{t} {k.upper()} {short(e.get('co', ''), 200)} {short(e.get('uczucie', ''), 100)} {e.get('decyzja', '')} {short(e.get('czym', ''), 120)}")
open(os.path.join(OUT, LABEL + ".txt"), "w").write("\n".join(lines) + "\n")

words = lambda s: set(str(s).lower().split())
alike = lambda a, b: len(words(a) & words(b)) / max(1, len(words(a) | words(b)))
said = [e for e in E if e["krok"] == "MÓWI"]
heard_t = [e["t"] for e in E if e["krok"] == "słyszy"]
own = [e for e in said if not any(0 <= e["t"] - h <= 25 for h in heard_t)]
th = [e for e in E if e["krok"] == "myśl"]
gains = [e["wniosla"] for e in th if isinstance(e.get("wniosla"), (int, float))]
dec = [e for e in E if e["krok"] == "decyzja"]
pairs = list(itertools.combinations([e.get("mysl", "") for e in th], 2))
spairs = list(itertools.combinations([e.get("tekst", "") for e in said], 2))
blocked = sum(1 for e in dec if e["model"] and e["model"].get("say_aloud", 0) >= 0.5 and e["wybrana"] != "say_aloud")
M = {"etykieta": LABEL, "scenariusz": SCEN, "opt": os.environ.get("PRESENT_OPT", ""),
     "mowa": len(said), "mowa_z_wlasnej_woli": len(own), "mowa_podobienstwo": round(sum(alike(a, b) for a, b in spairs) / max(1, len(spairs)), 2),
     "mysli": len(th), "mysli_wniosla_srednio": round(sum(gains) / max(1, len(gains)), 2), "mysli_powyzej_progu": sum(1 for g in gains if g >= 0.5),
     "mysli_podobienstwo": round(sum(alike(a, b) for a, b in pairs) / max(1, len(pairs)), 2),
     "decyzje": {r: sum(1 for e in dec if e["wybrana"] == r) for r in sorted({e["wybrana"] for e in dec})},
     "decyzje_harness": sum(1 for e in dec if not e["model"]), "mowa_zablokowana_przez_matematyke": blocked,
     "intencje_otwarte": sum(1 for e in E if e["krok"] == "intencja" and e["zdarzenie"] == "opened"),
     "intencje_spelnione": sum(1 for e in E if e["krok"] == "intencja" and e["zdarzenie"] == "fulfilled"),
     "konstrukty": sum(1 for e in th if e.get("konstrukt")), "bledy": sum(1 for e in E if e["krok"] == "błąd"),
     "wstrzymane": sum(1 for e in E if e["krok"] == "wstrzymane")}
open(os.path.join(OUT, "liczby.jsonl"), "a").write(json.dumps(M, ensure_ascii=False) + "\n")
print(json.dumps(M, ensure_ascii=False))
for e in said:
    print(f"  [{e['t']:5.0f}] MOWI: {short(e.get('tekst'), 210)}")
for e in E:
    if e["krok"] == "błąd":
        print("  BLAD:", short(e.get("co"), 200))
