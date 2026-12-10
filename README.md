# Alexa → Gemini → Google Keep

Dyktujesz notatkę do Alexy na **Redmi Watch 4**, adapter wysyła tekst do **Gemini**.
Gemini poprawia błędy rozpoznawania, nadaje tytuł i rozpoznaje listy (np. zakupy).
Na koniec adapter zapisuje gotową notatkę w **Google Keep**.

```
Ty (zegarek) ──► Alexa (zamiana mowy na tekst) ──► ten adapter (skill Alexy)
                                                     │
                                                     ├─► Gemini API: tytuł, poprawki, lista/notatka, tłumaczenie
                                                     └─► Google Keep: nowa notatka albo lista z checkboxami
```

Przykład: *„Alexa, ask note keeper to note buy milk eggs and bread”* daje w Keepie listę
**„Zakupy”**: ☐ Mleko ☐ Jajka ☐ Chleb. Alexa odpowiada: *„Saved: Zakupy.”*

---

## ⚠️ Zanim zaczniesz: ograniczenia

1. **Alexa nie obsługuje polskiego.** W Polsce Alexa działa po angielsku (lub niemiecku), więc
   notatki dyktujesz **po angielsku**. Polskiej mowy angielska Alexa nie rozpozna sensownie.
   Gemini może za to zapisać notatkę **po polsku** (tłumaczy). Odpowiada za to ustawienie
   `note_language` (domyślnie `polski`, `auto` zostawia oryginalny język).
2. **Nie ma pewności, że Alexa na Redmi Watch 4 uruchamia własne skille.** Wersja z zegarka to
   uproszczona Alexa przez aplikację Mi Fitness. Zrób najpierw **krok 0** poniżej.
3. **Google Keep nie ma oficjalnego API dla kont @gmail.com.** Oficjalne API działa tylko dla firmowych
   kont Google Workspace. Adapter używa więc nieoficjalnej biblioteki
   [gkeepapi](https://github.com/kiwiz/gkeepapi) i tzw. **master tokena**, który:
   - daje **pełny dostęp do konta Google**, więc trzymaj go jak hasło;
   - może przestać działać, jeśli Google coś zmieni.
4. **Alexa czeka na odpowiedź skilla maksymalnie ~8 s.** Zwykle to wystarcza (Gemini Flash ~1–2 s,
   Keep ~1–2 s). Jeśli Gemini nie zdąży lub zwróci błąd, adapter zapisze **surowy tekst**,
   więc notatka nie przepadnie.

### Krok 0: sprawdź, czy zegarek obsługuje skille

Powiedz do zegarka po angielsku: *„Alexa, open Jeopardy”* albo *„Alexa, open Daily Affirmation”*.
Jeśli skill się uruchomi, ten adapter też zadziała. Jeśli Alexa odpowie, że nie potrafi,
zegarek nie uruchamia skilli (adapter nadal zadziała z telefonu, z aplikacji Alexa albo z głośnika Echo).

---

## Instalacja krok po kroku

### 1. Klucz Gemini

Wejdź na <https://aistudio.google.com/apikey>, kliknij **Create API key** i skopiuj klucz.

### 2. Master token Google (dla Keep)

1. Na komputerze otwórz <https://accounts.google.com/EmbeddedSetup> i zaloguj się na konto z Keepem.
   Na końcu kliknij **I agree** (strona może potem „wisieć” na ładowaniu, to normalne).
2. Naciśnij **F12**, przejdź do **Application → Cookies → accounts.google.com** i skopiuj wartość
   ciasteczka **`oauth_token`** (zaczyna się od `oauth2_4/`). Ciasteczko jest ważne tylko kilka minut.
3. Od razu uruchom:
   ```bash
   pip install gpsoauth
   python scripts/get_master_token.py
   ```
   Wynik zaczyna się od `aas_et/`. To jest Twój `google_master_token`.

### 3. Plik konfiguracyjny

```bash
cp lambda/config.example.json lambda/config.json
```
Uzupełnij `gemini_api_key`, `google_email`, `google_master_token`. Plik `config.json` jest w
`.gitignore`, **nie commituj go**.

### 4. Test na komputerze (bez Alexy)

```bash
pip install -r requirements-dev.txt
python scripts/try_note.py "buy milk eggs and bread"           # tylko Gemini, pokazuje wynik
python scripts/try_note.py --save "meeting with Anna on friday at five"   # zapis w Keep
```
Sprawdź w Google Keep, czy notatka się pojawiła.

### 5. Skill Alexy (Alexa-hosted: za darmo, bez konta AWS)

1. Wejdź na <https://developer.amazon.com/alexa/console/ask>. Zaloguj się **tym samym kontem Amazon**,
   do którego podłączona jest Alexa na zegarku (w aplikacji Mi Fitness).
2. **Create Skill**:
   - nazwa `Note Keeper`;
   - język **English (US)**, czyli ten sam, który masz ustawiony dla Alexy na zegarku;
   - typ **Custom**;
   - hosting **Alexa-hosted (Python)**;
   - szablon **Start from Scratch**.
3. **Build → Interaction Model → JSON Editor**. Wklej zawartość
   `skill-package/interactionModels/custom/en-US.json`, potem kliknij **Save** i **Build skill**.
   Nazwę wywołania (`note keeper`) możesz zmienić w polu `invocationName`.
4. Zakładka **Code**:
   - zastąp `lambda_function.py` i `requirements.txt` plikami z folderu `lambda/`;
   - dodaj pliki `config.py`, `gemini_client.py`, `keep_client.py`, `note_pipeline.py` oraz swój `config.json`
     (pliki `server.py` i `alexa_verifier.py` nie są tu potrzebne);
   - kliknij **Deploy**.
5. Zakładka **Test**: przełącz na **Development** i wpisz `ask note keeper to note buy milk`.
   Notatka powinna pojawić się w Keepie.
6. Opcjonalnie, dla bezpieczeństwa: skopiuj **Skill ID** (lista skilli → *View Skill ID*) do
   `alexa_skill_id` w `config.json` i zrób ponownie **Deploy**.

> **Python:** gkeepapi wymaga Pythona ≥ 3.10. Jeśli Deploy w Alexa-hosted pokaże błąd instalacji
> `gkeepapi`, środowisko ma starszego Pythona. Wtedy użyj własnej funkcji AWS Lambda (runtime Python 3.12,
> handler `lambda_function.lambda_handler`, zmienne środowiskowe jak w tabeli niżej) albo własnego serwera (niżej).

### 6. Na zegarku

Skill w trybie *Development* jest od razu dostępny na Twoim koncie Amazon. Mów po angielsku:

| Co mówisz | Efekt |
|---|---|
| „Alexa, ask **note keeper** to note *buy milk and eggs*” | lista zakupów |
| „Alexa, tell **note keeper** to remember *the dentist is on Monday at ten*” | zwykła notatka |
| „Alexa, open **note keeper**” → „note *call mom tomorrow*” | to samo w dwóch krokach |

Inne początki zdań, które działają: *write down…*, *save…*, *add…*, *take a note…*, *make a note…*
(pełna lista jest w `en-US.json`).

---

## Opcja: własny serwer zamiast Alexa-hosted

Przydaje się, gdy masz Raspberry Pi, VPS albo serwer domowy. Zaleta: z `ASYNC_MODE=true` Alexa
odpowiada natychmiast, a notatka powstaje w tle, więc limit 8 s nie ma znaczenia.

```bash
pip install -r requirements-server.txt
cd lambda
ASYNC_MODE=true gunicorn -b 0.0.0.0:8080 server:app
```
- Alexa wymaga **HTTPS z prawdziwym certyfikatem**. Najprościej użyć
  [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
  albo Caddy.
- W konsoli Alexy: **Build → Endpoint → HTTPS**. Podaj `https://twoja-domena/alexa` i wybierz opcję
  *„My development endpoint has a certificate from a trusted certificate authority”*.
- Serwer sprawdza podpis każdego żądania (`alexa_verifier.py`), więc nikt poza Alexą nie doda Ci notatek.
- `GET /health` pokazuje, czy konfiguracja jest kompletna.

---

## Ustawienia

Wartości ustawiasz w `lambda/config.json` albo w zmiennych środowiskowych (nazwa WIELKIMI literami,
zmienna środowiskowa ma pierwszeństwo).

| Klucz | Domyślnie | Opis |
|---|---|---|
| `gemini_api_key` | – | klucz z AI Studio (wymagany, gdy `use_gemini` = true) |
| `gemini_model` | `gemini-flash-latest` | model Gemini |
| `gemini_timeout` | `4` | ile sekund czekać na Gemini, potem zapis surowego tekstu |
| `gemini_thinking_budget` | `0` | `0` = najszybciej; puste = ustawienie domyślne modelu |
| `use_gemini` | `true` | `false` = zapis surowego tekstu, bez Gemini |
| `note_language` | `polski` | język notatki; `auto` = taki jak dyktowany |
| `google_email` | – | Twój adres Gmail (wymagany) |
| `google_master_token` | – | `aas_et/…` z kroku 2 (wymagany) |
| `keep_label` | – | etykieta dodawana do każdej notatki, np. `Alexa` |
| `keep_device_id` | `3c9a6b2f1d4e5a70` | identyfikator „urządzenia”, ten sam co przy generowaniu tokena |
| `keep_state_file` | `/tmp/keep_state.json` | lokalny cache Keep (przyspiesza zapis) |
| `alexa_skill_id` | – | odrzuca żądania z innych skilli |
| `allowed_user_ids` | – | lista ID użytkowników Alexy (ID znajdziesz w logach: `CreateNoteIntent od użytkownika …`) |
| `async_mode` | `false` | `true` tylko na własnym serwerze |

## Gdy coś nie działa

- **Alexa mówi „not configured”.** Brakuje wpisów w `config.json`; karta w aplikacji Alexa pokazuje których.
- **„Couldn't save the note to Google Keep”.** Najczęściej to zły lub unieważniony master token.
  Wygeneruj go ponownie (krok 2). Logi znajdziesz w zakładce *Code → CloudWatch Logs*.
- **`BadAuthentication` przy generowaniu tokena.** Ciasteczko `oauth_token` wygasło. Pobierz nowe i od razu
  uruchom skrypt.
- **Notatka ma dziwne słowa.** Alexa źle rozpoznała mowę. Mów wyraźnie po angielsku; Gemini poprawia
  oczywiste pomyłki, ale nie zgaduje treści.
- **Alexa na zegarku „nie zna” skilla.** Sprawdź, czy język Alexy (w aplikacji Alexa → Urządzenia →
  zegarek) to English (US). Jeśli masz inny język, np. English (UK) albo Deutsch, dodaj ten język
  w konsoli skilla (*Language settings*) i wklej ten sam model.

## Testy

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Struktura

```
lambda/
  lambda_function.py   skill Alexy (handler dla Lambda / Alexa-hosted)
  note_pipeline.py     tekst → Gemini → Keep (z awaryjnym zapisem surowego tekstu)
  gemini_client.py     wywołanie Gemini API (JSON ze schematem)
  keep_client.py       zapis do Google Keep (gkeepapi)
  config.py            konfiguracja (config.json / zmienne środowiskowe)
  server.py            opcjonalny serwer Flask + alexa_verifier.py (weryfikacja podpisów)
skill-package/         manifest i model interakcji skilla (en-US)
scripts/               generowanie master tokena, test bez Alexy
tests/                 testy jednostkowe
```
