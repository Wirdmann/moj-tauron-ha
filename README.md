# Mój TAURON HA – v0.7.0 (eksperymentalna)

Nieoficjalna integracja Mój TAURON dla Home Assistant. Projekt niezależny od TAURON, wyłącznie do odczytu danych. Minimalna deklarowana wersja HA: 2026.12.0.

## Najnowsza wersja – v0.7.0

- Wybór kanału: panel HA, telefony lub oba; lista odbiorców wykrywana z dostępnych usług notify.mobile_app_*. Wysyłka na telefony domyślnie wyłączona, dotychczasowe opcje zachowane.
- Przycisk „Wyślij powiadomienie testowe” (46. encja), wyłącznie do wybranych kanałów. Test nie zawiera danych finansowych.
- Przypomnienia push mają tag per konfiguracja; kolejny próg zastępuje poprzedni alert. Po potwierdzonym rozliczeniu wysyłana jest komenda clear_notification tylko do wcześniej powiadamianych, nadal wybranych odbiorców. Nie ma gwarancji usunięcia na urządzeniu (ograniczenia Android/iOS).
- Aktualizacja częściowej wpłaty bez nowego progu nadal działa w panelu HA; na telefonach treść zmienia się przy kolejnym progu, aby nie odtwarzać ręcznie zamkniętego alertu.
- Obsługa nieosiągalnych odbiorców i sześć dodatkowych testów offline. Wymaga testu rzeczywistej aplikacji Companion i interfejsu HA.

## Konfiguracja powiadomień

Ustawienia → Urządzenia i usługi → Mój TAURON HA → Konfiguruj. Wybierz panel HA i/lub powiadomienia na telefony oraz konkretne urządzenia z zarejestrowaną aplikacją Companion. Push jest domyślnie wyłączony. Włącz rodzaje alertów i zapisz. Przycisk testowy w urządzeniu integracji wysyła neutralny komunikat do wybranych kanałów, bez zmiany historii i progów przypomnień. Pomyślne wywołanie usługi nie gwarantuje dostarczenia na urządzenie.

Powiadomienia o płatności mogą zawierać kwotę należności i termin; mogą pojawiać się na ekranie blokady i przechodzić przez infrastrukturę powiadomień aplikacji Companion. Wybieraj tylko zaufane urządzenia. Automatyczne usuwanie działa przez [tag i clear_notification](https://companion.home-assistant.io/docs/notifications/notifications-basic/#clearing); może wymagać niedawnego użycia aplikacji. Nie usuwamy innych alertów ani alertów z urządzeń już odznaczonych. Nieudana komenda usunięcia jest ponawiana przy kolejnej poprawnej synchronizacji, jeżeli odbiorca nadal jest wybrany. Po wyłączeniu telefonu stare powiadomienia usuń ręcznie. Powiadomienia o nowych fakturach pozostają do ręcznego zamknięcia. Faktury archiwalne odświeżane są co 24 godziny. Nie włączaj równocześnie własnego alertu i wbudowanego dla tego samego źródła.

## Instalacja przez HACS / Marketplace

1. Dodaj `https://github.com/Wirdmann/moj-tauron-ha` jako niestandardowe repozytorium integracji.
2. Wybierz sprawdzone, numerowane wydanie z [Releases](https://github.com/Wirdmann/moj-tauron-ha/releases).
3. Zrestartuj Home Assistant.
4. W Ustawienia → Urządzenia i usługi → Dodaj integrację wybierz Mój TAURON HA.
5. Podaj dane wyłącznie w lokalnym interfejsie HA. Przed logowaniem zalecane jest szyfrowanie kopii zapasowych: hasło może znaleźć się w nieszyfrowanych backupach.
6. Porównaj wszystkie kwoty i daty z oficjalnym portalem. Nie podejmuj decyzji o płatnościach na podstawie niezweryfikowanych encji.

**Uwaga dotycząca wydań:** wcześniej utworzony tag v0.4.0 błędnie wskazuje kod v0.4.1, który nie zaliczył wszystkich testów. Nie instaluj tego wydania. Wydanie [v0.4.2](https://github.com/Wirdmann/moj-tauron-ha/releases/tag/v0.4.2) zostało opublikowane automatycznie po testach i potwierdzono odczyt pustej listy bieżących faktur na rzeczywistym koncie.

## Funkcje

- Saldo, nadpłata, zaległości, należności bieżące, kwota i termin płatności.
- Historia faktur i wpłat, ostatnia faktura i wpłata oraz zestawienia miesięczne i roczne.
- Zużycie energii w kWh według miesięcy wykazanych przez portal; nie zastępuje AMIplus.
- Pięć sensorów pozycji faktur do zapłaty, w tym suma, najwcześniejszy termin i liczba przeterminowanych pozycji.
- Zdarzenia HA do automatyzacji powiadomień o nowych dokumentach.
- Wybór płatnika energii elektrycznej przy wielu umowach, konfiguracja i ponowne uwierzytelnienie przez UI.
- Aktualizacja salda co 6 godzin; ręczne odświeżanie z limitem 60 s. Historia i zużycie odświeżane co 24 godziny przy udanym odczycie.

## Historia zmian (od najnowszej)

### v0.7.0

- Wybór kanału: panel HA, telefony lub oba; lista odbiorców wykrywana z dostępnych usług notify.mobile_app_*. Wysyłka na telefony domyślnie wyłączona, dotychczasowe opcje zachowane.
- Przycisk „Wyślij powiadomienie testowe” (46. encja), wyłącznie do wybranych kanałów. Test nie zawiera danych finansowych.
- Przypomnienia push mają tag per konfiguracja; kolejny próg zastępuje poprzedni alert. Po potwierdzonym rozliczeniu wysyłana jest komenda clear_notification tylko do wcześniej powiadamianych, nadal wybranych odbiorców. Nie ma gwarancji usunięcia na urządzeniu (ograniczenia Android/iOS).
- Aktualizacja częściowej wpłaty bez nowego progu nadal działa w panelu HA; na telefonach treść zmienia się przy kolejnym progu, aby nie odtwarzać ręcznie zamkniętego alertu.
- Obsługa nieosiągalnych odbiorców i sześć dodatkowych testów offline. Wymaga testu rzeczywistej aplikacji Companion i interfejsu HA.

### v0.6.0

- Automatyczne usuwanie własnego przypomnienia o płatności po świeżym, spójnym odczycie zerowych należności, zaległości i pustej listy pozycji do zapłaty (również przy nadpłacie).
- Aktualizacja istniejącego przypomnienia przy częściowej spłacie: aktualna kwota do zapłaty, liczba pozycji i najwcześniejszy termin. Ręcznie zamknięte przypomnienie nie wraca bez nowego progu.
- Przy braku danych, nieaktualnej synchronizacji lub sprzecznych informacjach przypomnienie pozostaje bez zmian. Powiadomienia o nowych fakturach są niezależne.
- Aktualizacja istniejącego powiadomienia korzysta z dostępnego w HA wewnętrznego odczytu powiadomień; jeżeli przyszła wersja HA go zmieni, odświeżanie istniejącego alertu może nie działać. Usuwanie po ID i nowe alerty korzystają z publicznych usług.
- Siedem dodatkowych testów offline. Wymaga weryfikacji faktycznego zachowania panelu HA oraz rzeczywistej spłaty. Powiadomienia push pozostają poza zakresem.

### v0.5.0

- Opcjonalne powiadomienia w panelu HA o nowych zwykłych fakturach z historii (sprawdzanej co 24 godziny), bez powiadomień przy pierwszym odczycie źródła.
- Przypomnienia o pozycjach faktur w ciągu 7, 3 i 1 dnia oraz po terminie, tylko przy świeżych danych i potwierdzonym dodatnim saldzie do zapłaty; zaległości wymagają dodatkowo potwierdzonej kwoty przeterminowanej.
- Konfiguracja przełącznikami w opcjach integracji, domyślnie wyłączona. Bez YAML i bez wysyłki na telefony.
- Lokalna pamięć przypomnień i grupowanie alertów, bez powtarzania tego samego progu po restarcie. Po dłuższej przerwie wybierany jest najpilniejszy włączony próg; zapis przed wysłaniem oznacza możliwość pominięcia alertu przy awarii między tymi operacjami.
- Zachowane dotychczasowe sensory i zdarzenia. Wymaga testu interfejsu HA i rzeczywistej nowej faktury.

### v0.4.2

- Naprawa sprawdzania typu totalCount w odczycie bieżących faktur (parametr type przesłaniał funkcję wbudowaną). Wartości logiczne nadal odrzucane.
- Dodatkowe testy dodatniej kwoty, niepełnej odpowiedzi i nieprawidłowego licznika. Odczyt rzeczywistego konta wymaga potwierdzenia.

### v0.4.1

- Rozpoznawanie jednoznacznego komunikatu „Brak faktur” w tabeli wybranego płatnika, gdy portal nie udostępnia kontekstu API faktur. Brak kontekstu bez takiego komunikatu nadal jest błędem.
- Obsługa odpowiedzi API z potwierdzonym totalCount=0 i pustym polem HTML.
- Diagnostyka etapów odczytu bez danych konta. Wymaga potwierdzenia na rzeczywistym koncie.

### v0.4.0 – faktury do zapłaty i zdarzenia

- Pięć nowych sensorów: liczba pozycji faktur do zapłaty, suma pozycji, najwcześniejszy termin, liczba przeterminowanych pozycji oraz synchronizacja. Pozycje mogą obejmować raty; suma nie musi być równa saldu po rozliczeniu nadpłaty.
- Zdarzenia HA `moj_tauron_new_open_invoice` oraz `moj_tauron_new_archive_invoice` (oddzielne źródła, nie należy traktować ich jako jednego deduplikowanego strumienia). Pierwszy udany odczyt każdego źródła ustanawia punkt odniesienia, nie generuje alertów za stare faktury. Skróty identyfikatorów przechowywane lokalnie per konfiguracja; zdarzenia emitowane po zapisie, więc awaria między zapisem a emisją może pominąć alert. Kwota w zdarzeniu archiwalnym to kwota brutto; w zdarzeniu bieżącym null, ponieważ pozycja może być ratą.
- Nie wysyła automatycznie powiadomień. Użytkownik może skonfigurować automatyzację wyzwalaną wybranym zdarzeniem albo codziennie sprawdzać termin i dodatnią kwotę do zapłaty, z kontrolą dostępności i świeżości danych. Historia archiwalna odświeżana co 24 godziny, bieżące pozycje przy odczycie salda.
- Wymaga testu na rzeczywistym koncie z nieopłaconą fakturą. Korekty i przypomnienia skonfigurowane na urządzenia nadal poza zakresem.

### v0.3.2 – działający odczyt zużycia

- Miesięczne zużycie odczytywane bezpośrednio z potwierdzonego endpointu GET Monthly w trybie porównania rocznego, po zalogowaniu i sprawdzeniu płatnika energii elektrycznej. Nie wymaga parsowania pośredniego linku do szczegółów.
- Lista dozwolonych adresów pozostaje bez zmian. Odpowiedź spoza żądanego zakresu jest odrzucana. Działanie potwierdzono na rzeczywistym koncie w HA.

### v0.3.1

- Normalizacja wyłącznie znanych ścieżek GET historii zużycia (bez rozszerzania listy dozwolonych żądań), obsługa linków względnych i fragmentów.
- Diagnostyka etapu pobierania zużycia bez logowania parametrów, identyfikatorów i ciasteczek. Przyczyna blokady z v0.3.0 nadal wymaga potwierdzenia na rzeczywistym HA.

### v0.3.0 – zestawienia miesięczne

- Status rozliczenia, sumy faktur bez korekt i wpłat za bieżący oraz poprzedni miesiąc; średnie za zakończone miesiące bieżącego roku (w tym miesiące bez dokumentów).
- Miesięczne zestawienia w atrybutach sensorów liczby faktur i wpłat, przygotowane do wykresów.
- Opcjonalny odczyt miesięcznego zużycia z portalu TAURON, z sumami dostępnych odczytów i liczbą miesięcy. Brak miesiąca nie jest zamieniany na 0 kWh. Nie zastępuje istniejącej integracji AMIplus.
- Nie są to jeszcze statystyki długoterminowe HA, koszty przypisane do okresu zużycia ani pełne sumy z korektami. Nie obliczamy ceny kWh z niedopasowanych okresów.
- Historia i zużycie aktualizowane nie częściej niż co 24 godziny przy udanym odczycie, niezależnie od salda.

### v0.2.0 – historia

- Taryfa, rodzaj umowy i faktury, czas ostatniej synchronizacji salda.
- Faktury zwykłe i wpłaty od 1 stycznia poprzedniego roku do dnia synchronizacji; historia odświeżana co 24 godziny podczas aktualizacji salda (przy błędzie ponawiana przy kolejnej aktualizacji).
- Ostatnia kwota i data, status ostatniej faktury, liczba pozycji, suma za bieżący i poprzedni rok. Ostatnie 12 pozycji dostępne w atrybutach sensorów liczby faktur/wpłat, bez numerów dokumentów i adresów.
- Sumy faktur bez korekt według dat wystawienia, wpłaty według dat wpłat bez zwrotów i odpisów. Nie są to koszty przypisane do okresu zużycia ani pełny bilans rozliczeń.
- Błędy opcjonalnej historii nie blokują odczytu salda. Brak lub niespójność danych oznacza niedostępne encje historii. Limit 1000 pozycji na źródło.

### v0.1.x – podstawowe rozliczenia

- Saldo portalu, bieżące należności, zaległości, kwota do zapłaty i nadpłata (na podstawie znaków należności, not odsetkowych i oznaczeń salda).
- Najbliższa płatność, termin, dni do terminu.
- Wybór płatnika energii elektrycznej przy wielu umowach.
- Aktualizacja co 6 godzin; ręczne odświeżanie z limitem 60 s.
- Konfiguracja i ponowne uwierzytelnienie przez UI.

## Ograniczenia i interpretacja danych

Brak danych nie jest zamieniany na zero. Niespójne lub niejednoznaczne dane rozliczeniowe skutkują niedostępnymi encjami zamiast niepotwierdzonego zadłużenia. Saldo zachowuje wartość liczbową portalu; do rozróżnienia zadłużenia i nadpłaty służą osobne encje. Encja nadpłaty jest domyślnie włączona dla nowych instalacji; starsze instalacje mogą wymagać jej ręcznego włączenia. Sumy faktur nie obejmują korekt i nie są przypisane do okresu zużycia. Integracja nie wykonuje wpłat. Powiadomienia wymagają włączenia; push może zawierać dane finansowe i korzystać z infrastruktury Companion App. PDF, MFA, CAPTCHA i statystyki długoterminowe HA pozostają poza zakresem.

## Bezpieczeństwo i prywatność

HTTPS z weryfikacją TLS, jawna lista domen i ścieżek, blokowanie przekierowań ponawiających POST, brak plików cookies, ograniczenia pętli pobierania, synchronizacja operacji w wątku wykonawczym. Hasło jest zapisane w standardowym config entry HA, który nie jest szyfrowanym magazynem haseł. Integracja nie wykonuje wpłat. Ścisłe reguły mogą blokować legalne, nieznane przekierowania TAURON. Nie wyłączaj weryfikacji TLS ani nie rozszerzaj listy domen bez sprawdzenia.

Nie udostępniaj loginu, hasła, cookies, faktur ani surowych logów w zgłoszeniach. W razie błędu nie ponawiaj logowania wielokrotnie. Zgłaszaj jedynie zanonimizowane informacje.

## Instalacja ręczna (alternatywnie)

Skopiuj wyłącznie katalog custom_components/moj_tauron do katalogu custom_components w konfiguracji HA, zrestartuj HA i dodaj integrację przez interfejs. Nie zastępuj całego katalogu custom_components.

## Testy offline

Zainstaluj requests i beautifulsoup4 w osobnym środowisku testowym. Uruchom:

    PYTHONPATH=custom_components python -m unittest discover -s tests -v

Testy wykorzystują fikcyjny transport i przykładowe dane upstream (nie dane użytkownika). Nie obejmują działania HA Core, rzeczywistej sieci ani konta.

## Odinstalowanie

Usuń wpis integracji w HA, następnie usuń integrację przez HACS/Marketplace i zrestartuj HA. Przy instalacji ręcznej usuń jedynie katalog moj_tauron.

## Plan rozwoju

Weryfikacja rzeczywistej nieopłaconej faktury i powiadomień, korekty faktur, dalsza weryfikacja push, statystyki długoterminowe oraz panel rozliczeń. Zachowanie zgodności z istniejącymi integracjami energetycznymi.

## Źródła i licencja

Licencja MIT. Wykorzystano bibliotekę [tauron-api 0.1.0](https://github.com/grelade/tauron-api), autor Jacek Grela, MIT. Oryginalna licencja w custom_components/moj_tauron/vendor_tauron/LICENSE. Zmiany lokalne w parsers.py i client.py, ograniczony transport w secure_client.py. [Energa24HA](https://github.com/kolegainformatyk/energa24HA) jako wzorzec architektury; nie kopiowano jego kodu.
