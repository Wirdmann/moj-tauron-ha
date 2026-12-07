# Mój TAURON HA – v0.4.2 (eksperymentalna)

Nieoficjalna integracja Mój TAURON dla Home Assistant. Projekt niezależny od TAURON, przeznaczony wyłącznie do odczytu danych. Wersja testowa. Logowanie, nadpłatę i podstawową historię zweryfikowano na HA. Nowe zestawienia miesięczne i zużycie wymagają testu na rzeczywistym koncie. Minimalna deklarowana wersja HA: 2026.12.0.

## Instalacja testowa przez HACS / Marketplace

1. Dodaj https://github.com/Wirdmann/moj-tauron-ha jako niestandardowe repozytorium integracji.
2. Pobierz integrację Mój TAURON HA z gałęzi main (do czasu opublikowania wersjonowanych wydań).
3. Zrestartuj Home Assistant.
4. W Ustawienia → Urządzenia i usługi → Dodaj integrację wybierz Mój TAURON HA.
5. Podaj dane wyłącznie w lokalnym interfejsie HA. Przed logowaniem zalecane jest szyfrowanie kopii zapasowych: hasło może znaleźć się w nieszyfrowanych backupach.
6. Porównaj wszystkie kwoty i daty z oficjalnym portalem. Nie podejmuj decyzji o płatnościach na podstawie niezweryfikowanych encji.

## Instalacja ręczna (alternatywnie)

Skopiuj wyłącznie katalog custom_components/moj_tauron do katalogu custom_components w konfiguracji HA, zrestartuj HA i dodaj integrację przez interfejs. Nie zastępuj całego katalogu custom_components.

## Zakres wersji 0.4.2

- Saldo portalu, bieżące należności, zaległości, kwota do zapłaty i nadpłata (na podstawie znaków należności, not odsetkowych i oznaczeń salda).
- Najbliższa płatność, termin, dni do terminu.
- Wybór płatnika energii elektrycznej przy wielu umowach.
- Aktualizacja co 6 godzin; ręczne odświeżanie z limitem 60 s.
- Konfiguracja i ponowne uwierzytelnienie przez UI.

Brak danych nie jest zamieniany na zero. Encja nadpłaty jest domyślnie włączona dla nowych instalacji. W istniejących instalacjach może wymagać ręcznego włączenia. Niespójne lub niejednoznaczne dane rozliczeniowe skutkują niedostępnymi encjami zamiast niepotwierdzonego zadłużenia. Saldo zachowuje wartość liczbową portalu; do rozróżnienia zadłużenia i nadpłaty służą osobne encje. Nowe funkcje historii wymagają weryfikacji na rzeczywistym koncie. PDF, powiadomienia, statystyki kosztów zużycia, MFA i CAPTCHA nadal nie są obsługiwane.

## Historia (nowe w v0.2.0)

- Taryfa, rodzaj umowy i faktury, czas ostatniej synchronizacji salda.
- Faktury zwykłe i wpłaty od 1 stycznia poprzedniego roku do dnia synchronizacji; historia odświeżana co 24 godziny podczas aktualizacji salda (przy błędzie ponawiana przy kolejnej aktualizacji).
- Ostatnia kwota i data, status ostatniej faktury, liczba pozycji, suma za bieżący i poprzedni rok. Ostatnie 12 pozycji dostępne w atrybutach sensorów liczby faktur/wpłat, bez numerów dokumentów i adresów.
- Sumy faktur bez korekt według dat wystawienia, wpłaty według dat wpłat bez zwrotów i odpisów. Nie są to koszty przypisane do okresu zużycia ani pełny bilans rozliczeń.
- Błędy opcjonalnej historii nie blokują odczytu salda. Brak lub niespójność danych oznacza niedostępne encje historii. Limit 1000 pozycji na źródło.

## Zestawienia miesięczne (v0.3.0)

- Status rozliczenia, sumy faktur bez korekt i wpłat za bieżący oraz poprzedni miesiąc; średnie za zakończone miesiące bieżącego roku (w tym miesiące bez dokumentów).
- Miesięczne zestawienia w atrybutach sensorów liczby faktur i wpłat, przygotowane do wykresów.
- Opcjonalny odczyt miesięcznego zużycia z portalu TAURON, z sumami dostępnych odczytów i liczbą miesięcy. Brak miesiąca nie jest zamieniany na 0 kWh. Nie zastępuje istniejącej integracji AMIplus.
- Nie są to jeszcze statystyki długoterminowe HA, koszty przypisane do okresu zużycia ani pełne sumy z korektami. Nie obliczamy ceny kWh z niedopasowanych okresów.
- Historia i zużycie aktualizowane nie częściej niż co 24 godziny przy udanym odczycie, niezależnie od salda.

## v0.3.1

- Normalizacja wyłącznie znanych ścieżek GET historii zużycia (bez rozszerzania listy dozwolonych żądań), obsługa linków względnych i fragmentów.
- Diagnostyka etapu pobierania zużycia bez logowania parametrów, identyfikatorów i ciasteczek. Przyczyna blokady z v0.3.0 nadal wymaga potwierdzenia na rzeczywistym HA.

## v0.3.2

- Miesięczne zużycie odczytywane bezpośrednio z potwierdzonego endpointu GET Monthly w trybie porównania rocznego, po zalogowaniu i sprawdzeniu płatnika energii elektrycznej. Nie wymaga parsowania pośredniego linku do szczegółów.
- Lista dozwolonych adresów pozostaje bez zmian. Odpowiedź spoza żądanego zakresu jest odrzucana. Działanie na rzeczywistym koncie wymaga potwierdzenia.

## v0.4.0 – faktury do zapłaty i zdarzenia

- Pięć nowych sensorów: liczba pozycji faktur do zapłaty, suma pozycji, najwcześniejszy termin, liczba przeterminowanych pozycji oraz synchronizacja. Pozycje mogą obejmować raty; suma nie musi być równa saldu po rozliczeniu nadpłaty.
- Zdarzenia HA `moj_tauron_new_open_invoice` oraz `moj_tauron_new_archive_invoice` (oddzielne źródła, nie należy traktować ich jako jednego deduplikowanego strumienia). Pierwszy udany odczyt każdego źródła ustanawia punkt odniesienia, nie generuje alertów za stare faktury. Skróty identyfikatorów przechowywane lokalnie per konfiguracja; zdarzenia emitowane po zapisie, więc awaria między zapisem a emisją może pominąć alert. Kwota w zdarzeniu archiwalnym to kwota brutto; w zdarzeniu bieżącym null, ponieważ pozycja może być ratą.
- Nie wysyła automatycznie powiadomień. Użytkownik może skonfigurować automatyzację wyzwalaną wybranym zdarzeniem albo codziennie sprawdzać termin i dodatnią kwotę do zapłaty, z kontrolą dostępności i świeżości danych. Historia archiwalna odświeżana co 24 godziny, bieżące pozycje przy odczycie salda.
- Wymaga testu na rzeczywistym koncie z nieopłaconą fakturą. Korekty i przypomnienia skonfigurowane na urządzenia nadal poza zakresem.

## v0.4.1

- Rozpoznawanie jednoznacznego komunikatu „Brak faktur” w tabeli wybranego płatnika, gdy portal nie udostępnia kontekstu API faktur. Brak kontekstu bez takiego komunikatu nadal jest błędem.
- Obsługa odpowiedzi API z potwierdzonym totalCount=0 i pustym polem HTML.
- Diagnostyka etapów odczytu bez danych konta. Wymaga potwierdzenia na rzeczywistym koncie.

## v0.4.2

- Naprawa sprawdzania typu totalCount w odczycie bieżących faktur (parametr type przesłaniał funkcję wbudowaną). Wartości logiczne nadal odrzucane.
- Dodatkowe testy dodatniej kwoty, niepełnej odpowiedzi i nieprawidłowego licznika. Odczyt rzeczywistego konta wymaga potwierdzenia.

## Bezpieczeństwo i prywatność

HTTPS z weryfikacją TLS, jawna lista domen i ścieżek, blokowanie przekierowań ponawiających POST, brak plików cookies, ograniczenia pętli pobierania, synchronizacja operacji w wątku wykonawczym. Hasło jest zapisane w standardowym config entry HA, który nie jest szyfrowanym magazynem haseł. Integracja nie wykonuje wpłat. Ścisłe reguły mogą blokować legalne, nieznane przekierowania TAURON. Nie wyłączaj weryfikacji TLS ani nie rozszerzaj listy domen bez sprawdzenia.

Nie udostępniaj loginu, hasła, cookies, faktur ani surowych logów w zgłoszeniach. W razie błędu nie ponawiaj logowania wielokrotnie. Zgłaszaj jedynie zanonimizowane informacje.

## Testy offline

Zainstaluj requests i beautifulsoup4 w osobnym środowisku testowym. Uruchom:

    PYTHONPATH=custom_components python -m unittest discover -s tests -v

Testy wykorzystują fikcyjny transport i przykładowe dane upstream (nie dane użytkownika). Nie obejmują działania HA Core, rzeczywistej sieci ani konta.

## Odinstalowanie

Usuń wpis integracji w HA, następnie usuń integrację przez HACS/Marketplace i zrestartuj HA. Przy instalacji ręcznej usuń jedynie katalog moj_tauron.

## Plan rozwoju

Faktury i historia wpłat, miesięczne i roczne koszty, statystyki, powiadomienia i przypomnienia. Funkcje zostaną dodane po weryfikacji podstawowego połączenia.

## Źródła i licencja

Licencja MIT. Wykorzystano bibliotekę [tauron-api 0.1.0](https://github.com/grelade/tauron-api), autor Jacek Grela, MIT. Oryginalna licencja w custom_components/moj_tauron/vendor_tauron/LICENSE. Zmiany lokalne w parsers.py i client.py, ograniczony transport w secure_client.py. [Energa24HA](https://github.com/kolegainformatyk/energa24HA) jako wzorzec architektury; nie kopiowano jego kodu.
