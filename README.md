# WoW Forever LQT – Local Quest Tracker

Osobisty tracker questów do **World of Warcraft: Forever**. Składa się z dwóch części:

- **`wow-forever-tracker.html`**: jeden plik HTML, który działa offline i ma wbudowaną bazę questów.
- **Addon `ForeverQuestSync`**: lekki addon do gry, który zapisuje postęp postaci, żeby tracker mógł go wczytać.

> Nieoficjalny projekt fanowski, niezwiązany z Blizzard Entertainment. World of Warcraft i WoW są znakami
> towarowymi Blizzard Entertainment, Inc.

## Dlaczego ten projekt?
Wiem, że istnieją sprawdzone addony do questów. W moim przypadku nie dawały tego, czego potrzebowałem. Albo takiego
rozwiązania jeszcze nie ma, albo wsparcie dla WoW: Forever (np. w CurseForge) jest jeszcze niepełne. Postanowiłem więc
zrobić to sobie sam, z pomocą AI („vibe coding”).

Jeśli komuś się przyda, super. Jeśli nie, trudno. To projekt hobbystyczny, bez gwarancji i bez obietnicy wsparcia.

## Funkcje
- Baza ok. 4900 questów WoW: Forever, w tym nowa zawartość Forever (np. Zephras Isle).
- Postacie z rasą, klasą i poziomem. Filtr **„Dostępne teraz”** pokazuje questy, które postać może wziąć od razu.
- Statusy: w toku, ukończony, pominięty. Do tego notatki.
- **Łańcuchy questów** (⛓ krok/długość) z listą kroków i postępem.
- **Warianty** tego samego questa w wielu miejscach (📍) zwinięte do jednego wiersza.
- Widok **Strefy** z paskami postępu i własnym sortowaniem (poziom, nazwa, postęp, dostępne, do zrobienia).
- Zakładka **Daily** (! na niebiesko): questy dzienne i tygodniowe osobno. Status „ukończony” zeruje się po resecie.
- Reset każdego filtra osobno (↺) i przycisk „Resetuj wszystkie”. Reset przywraca stan „wszystko”.
- **Status** jako checkboxy z licznikami: Dostępne teraz, Zablokowane (brak wcześniejszych questów lub poziomu), W toku,
  Do oddania, Ukończone, Pominięte. Zaznaczone łączą się przez „lub”, a brak zaznaczenia oznacza wszystkie.
- **Nagroda** jako checkboxy: Przedmiot, XP, Pieniądze, Reputacja (z wyborem frakcji), Bez znanej nagrody. Do tego osobny
  checkbox „Tylko przedmioty dla mojej klasy”, który zawęża przedmioty także w filtrach rodzaju i slotu.
- **Nagrody** w każdym wierszu: XP przeliczone na poziom postaci, pieniądze (z gry), reputacja i małe ikony
  przedmiotów z dymkiem (typ, item level, wymagany poziom, czy pasuje do klasy). Filtr „Nagroda” (przedmiot dla mojej
  klasy, XP, pieniądze, reputacja z wyborem frakcji) i sortowanie „XP – najwięcej”.
- Filtr **„Rodzaj przedmiotu w nagrodzie”** jako checkboxy: broń biała, broń dystansowa, tkanina, skóra, kolczuga, płyta,
  tarcze, relikwie (libram, totem, idol), przedmioty do drugiej ręki („Held In Off-hand”, rozpoznawane po slocie z gry),
  biżuteria, mikstury i jedzenie, torby, materiały, przepisy, inne. Zaznaczone rodzaje łączą się przez
  „lub”. Razem z „Przedmiot dla mojej klasy” liczą się tylko przedmioty pasujące do klasy.
- Grupa **„Typ questa”** (checkboxy, łączone przez „lub”): Strefowe, Lochy, Rajdy, PvP, Klasowe, Profesje,
  Święta i wydarzenia, Specjalne. Lochy, rajdy i pola bitew rozpoznawane są po sekcjach stref w QuestieDB.
- **Wyszukiwarka** znajduje questy także po przedmiocie (nagroda, przedmiot rozpoczynający, przedmiot z zadania)
  i pokazuje w wierszu, który przedmiot pasuje.
- **Minimapa** po najechaniu na współrzędne w karcie questa: schemat strefy (0–100) z punktem oraz NPC startu
  i oddania w tej samej strefie, bez grafiki mapy.
- Filtr **„Slot / rodzaj broni”** (lista jednokrotnego wyboru): sloty ekwipunku (head … trinket, druga ręka) z gry
  przez addon oraz rodzaje broni z bazy. Łączy się z checkboxami rodzaju: przedmiot musi spełniać oba warunki naraz.
- Zakładka **Reputacja**: wszystkie frakcje z nagród questów i z gry, stan reputacji postaci (z addonu), grupy jak w grze
  (z przełącznikiem na płaską listę), sortowanie (A–Z, Z–A, postęp, najbliżej awansu, najwięcej do zebrania),
  ★ ulubione na górze, „ukryte” na dole (wyszarzone, do przywrócenia). Po rozwinięciu frakcji: nieukończone questy,
  z których można jeszcze zebrać reputację.
- Zakładka **Plan** (osobny dla każdej postaci), z rozwijanymi grupami stref:
  - **★ Ulubione**: questy oznaczone gwiazdką ☆ (w liście, w karcie questa, klawisz `f`) i ulubione strefy
    (gwiazdka w widoku Strefy). Ulubiona strefa bez oznaczonych questów pokazuje wszystkie nieukończone questy.
  - **Trasa: XP**: nieukończone, niepowtarzalne questy strefowe w zakresie poziomów (domyślnie poziom postaci +5).
  - **Trasa: Gearing**: questy z bronią lub zbroją pasującą do klasy (domyślnie +10 poziomów) razem z brakującymi
    wcześniejszymi krokami łańcucha („→ wymagany do: …”).
  - **Trasa: Profesje**: questy wymagające profesji albo z jej kategorii. „Craftsman's Writ” są osobno, bo baza nie
    przypisuje im profesji.
  - **Trasa: Gold**: questy o znanej nagrodzie pieniężnej (uczy się z gry przez addon).
  Kolejność stref można ustawić ręcznie: przeciąganie ⠿ albo ↑↓, osobno dla każdego trybu i postaci, z powrotem do
  kolejności automatycznej. Bez ręcznej kolejności strefy są ułożone wg poziomu, a questy wg poziomu i kroków łańcucha. Sum XP celowo nie ma, bo XP
  maleje wraz z poziomem postaci.
- Opcjonalnie **ikony i dymki z Wowhead** (oficjalny skrypt podpowiedzi, ładowany w Twojej przeglądarce, wymaga internetu).
- **Synchronizacja z grą** przez addon: przyjęte, oddane, porzucone questy i „cele wykonane – do oddania”.
- Kopia zapasowa postępu (eksport i import JSON).

## Szybki start
1. Pobierz `wow-forever-tracker.html` i zapisz go w stałym miejscu. Postęp jest przypisany do ścieżki pliku.
2. Otwórz go w Chrome lub Edge. Inne przeglądarki też działają, ale bez automatycznego odświeżania.
3. Opcjonalnie: synchronizacja z grą, opisana poniżej.

## Synchronizacja z grą (addon)
1. Skopiuj folder `addon/ForeverQuestSync` do `<folder WoW: Forever>\Interface\AddOns\`.
   Jeśli gra oznaczy addon jako nieaktualny, włącz „Load out of date AddOns”.
2. Graj normalnie. Addon nie ma komend ani okienek i nie obciąża gry. Działa tylko przy wejściu do gry, przyjęciu,
   oddaniu i usunięciu questa, awansie i wylogowaniu.
3. Gra zapisuje dane przy wylogowaniu, zmianie postaci, wyjściu z gry i przy `/reload` (komenda gry).
4. W trackerze kliknij **Gra → Połącz z plikiem** i wskaż
   `<folder WoW: Forever>\WTF\Account\<KONTO>\SavedVariables\ForeverQuestSync.lua`.
   W Chrome i Edge wybierz „Zezwalaj przy każdej wizycie”, żeby tracker sam odświeżał dane.

**Automatyczna kopia Twoich danych.** Tracker łączy się z całym folderem `SavedVariables` (wystarczy wskazać `WTF`,
właściwy folder znajdzie sam). Czyta z niego dane z gry i sam zapisuje tam plik `WoWForeverLQT-tracker.json`,
kilka sekund po każdej zmianie. W kopii są notatki, ręczne statusy, plan, ulubione i ukryte reputacje, ręcznie oznaczone
questy dzienne i ustawienia. Raz na godzinę poprzednia wersja trafia do `WoWForeverLQT-tracker.prev.json`.
Kopia przetrwa czyszczenie przeglądarki oraz aktualizacje trackera i addonu. Po wyczyszczeniu przeglądarki albo na
nowym komputerze wystarczy podłączyć folder: tracker sam ją odtworzy. Jeśli kopia jest nowsza niż dane w przeglądarce
(np. z innej przeglądarki), wygrywa kopia, a lokalne dane zapisują się obok jako `…before-restore-….json`.

**Podłączanie automatyczne.** Plik wskazujesz tylko raz. Chrome i Edge mają wspólną pamięć dla wszystkich plików HTML
otwieranych z dysku. Nowa wersja trackera łączy się więc sama, nawet zapisana w innym folderze albo pod inną nazwą.
Postęp też zostaje. Jeśli przeglądarka poprosi o ponowną zgodę (np. po restarcie), pokaże baner
„Połącz (1 klik)”. Zgodę da też pierwsze kliknięcie w dowolne miejsce strony. Warunek: ta sama przeglądarka
i ten sam profil, bez trybu incognito.

**Nagrody.** XP pochodzi z tabeli XP QuestieDB dla Forever i jest przeliczane na poziom postaci tak samo jak w Questie.
Przedmioty pochodzą z bazy przedmiotów QuestieDB, która nie rozróżnia nagród stałych i „do wyboru” ani nie zna jakości
przedmiotów. Pieniędzy nie ma w żadnej bazie: addon (od 1.3.0) odczytuje je z gry dla questów w dzienniku.

**Reputacja i sloty (addon 1.4.0).** Addon przy zapisie odczytuje stan reputacji po ID frakcji (bez rozwijania okna
reputacji w grze) oraz układ grup z okna reputacji. Raz po aktualizacji listy pyta klienta o slot każdego przedmiotu
z nagród (`GetItemInfoInstant`, bez zapytań do serwera). Przy oddaniu questa zapisuje dokładne XP i pieniądze oraz
zmiany reputacji z komunikatów gry (`CHAT_MSG_COMBAT_FACTION_CHANGE`) z okna 0,3 s przed do 1 s po oddaniu.
Takie wartości z gry mają pierwszeństwo przed bazą i obejmują bonus rasowy i limity. Lista frakcji i przedmiotów dla addonu
powstaje skryptem `tools/build_addon_data.py`.

**Questy dzienne i tygodniowe.** QuestieDB ich nie oznacza (vanilla ich nie miała), więc tracker uczy się ich z gry.
Addon zapisuje częstotliwość questów z dziennika (dzienny/tygodniowy) i godziny resetów. Quest można też oznaczyć
ręcznie w jego karcie („Typ”). Ukończenie questa dziennego liczy się do najbliższego resetu, potem quest jest znów dostępny.

Dane z gry mają pierwszeństwo przed bazą. Questy, które baza przypisuje innej rasie lub klasie (np. tylko Skyborne),
nie są usuwane, tylko ukrywane filtrem. Jeśli gra pokaże taki quest, tracker go uwzględni.

## Jak to działa
- **Dane:** `tools/build_db.py` czyta pliki Lua z [QuestieDB](https://github.com/Questie/QuestieDB) (wariant Forever)
  jako dane, bez wykonywania kodu. Składa je w kolejności: baza Era → poprawki → delta Forever → trace'y → poprawki Forever.
  Na koniec usuwa questy z czarnej listy [Questie](https://github.com/Questie/Questie).
- **Łańcuchy:** `tools/chains.py` łączy questy po wymaganiach i polu „następny w łańcuchu”. Warianty o tej samej nazwie
  liczą się jako jeden krok. Lista „ukończ dowolny quest startowy” to warunek, a nie ogniwo łańcucha.
- **Warianty:** questy o tej samej nazwie, które wzajemnie się wykluczają, są pokazywane jako jeden wiersz.
  Główny wariant to ten pasujący do rasy i poziomu postaci.

### Odświeżenie bazy
```bash
git clone --depth 1 https://github.com/Questie/QuestieDB qdb
git clone --depth 1 https://github.com/Questie/Questie questie
python3 -I tools/build_db.py qdb data/forever-db.json questie "$(git -C qdb log -1 --format='%h %cs')"
python3 tools/build_html.py        # uruchamia też tools/chains.py
python3 tools/build_addon_data.py  # lista frakcji i przedmiotów dla addonu
```

### Test addonu (symulowane API gry)
```bash
lua5.1 tools/test_addon.lua /tmp/ForeverQuestSync.lua
```

## Prywatność (dla osób rozwijających projekt)
Repo nie może zawierać danych gracza. Pilnują tego trzy warstwy:
1. `.gitignore` pomija pliki SavedVariables, folder `WTF`, kopie postępu (`wow-forever-postep-*.json`), zrzuty ekranu i archiwa.
2. Hak `pre-commit` (`tools/privacy_check.py`) blokuje commit, jeśli w zmianach jest adres e-mail, ścieżka z dysku,
   folder konta Battle.net, zawartość SavedVariables albo wzorzec z lokalnego pliku `.privacy-patterns.local`
   (jeden regex na linię; plik nie trafia do repo). Włączenie po sklonowaniu:
   ```bash
   git config core.hooksPath .githooks
   ```
3. Ręczne sprawdzenie całego repo: `python3 tools/privacy_check.py --all`.

Nie wrzucaj do zgłoszeń plików SavedVariables ani zrzutów ekranu z imieniem postaci.

## Licencja i źródła
- Kod projektu: [GPLv3](LICENSE.md).
- Dane questów pochodzą z [QuestieDB](https://github.com/Questie/QuestieDB) i [Questie](https://github.com/Questie/Questie),
  dzięki ich autorom i społeczności. Ich licencja obejmuje GPLv3 dla nowszego wkładu, a starsze dane mają status niejasny
  (szczegóły w `LICENSE.md` QuestieDB). Projekt jest niekomercyjny. Na prośbę autorów danych usunę je z repozytorium.
- Linki do questów prowadzą do [Wowhead](https://www.wowhead.com/forever).
