# AI Message Router PoC — System Kategoryzacji i Routingu Wiadomości

Proof of Concept (PoC) aplikacji mikroserwisowej pełniącej rolę inteligentnego routera wiadomości. Serwis przyjmuje zgłoszenia użytkowników przez REST API, analizuje ich treść za pomocą lokalnego modelu językowego uruchomionego w **Ollama** i przy użyciu koncepcji **AI Agenta (tool/function calling)** automatycznie wysyła wiadomość e-mail na właściwy adres działowy z zachowanym nagłówkiem `Reply-To`.

---

## Architektura Rozwiązania

Środowisko składa się z czterech kontenerów zdefiniowanych w `docker-compose.yml`:

| Usługa | Obraz / Technologia | Rola w systemie | Porty |
| :--- | :--- | :--- | :--- |
| **`api`** | `python:3.11-slim` + FastAPI + Pydantic AI | Wystawia endpoint `POST /api/v1/route` oraz dokumentację Swagger `/api/v1/docs`. Uruchamia Agenta AI z narzędziem `send_department_email`. | `8000:8000` |
| **`ollama`** | `ollama/ollama:latest` | Lokalny serwer LLM obsługujący API kompatybilne z OpenAI (`/v1/chat/completions`) oraz natywne wywołania narzędzi (tool calling). | `11434:11434` |
| **`ollama-init`** | `ollama/ollama:latest` | Kontener inicjalizujący — po starcie Ollamy automatycznie pobiera wagi modelu (`qwen2.5:3b`) do wolumenu `ollama_data`, zanim uruchomi się API. | — |
| **`mailhog`** | `mailhog/mailhog:latest` | Lokalny serwer SMTP przechwytujący wszystkie wysłane wiadomości oraz panel webowy do ich podglądu. | `1025` (SMTP), `8025` (Web UI) |

### Kluczowe decyzje architektoniczne

1. **FastAPI + Pydantic AI (`pydantic-ai`)**:
   - Zapewnia silne typowanie (Pydantic v2), automatyczną walidację adresu e-mail nadawcy (`EmailStr`) oraz gotową specyfikację OpenAPI/Swagger pod `/api/v1/docs`.
   - Agent AI korzysta z `OllamaProvider` i rejestruje dedykowane narzędzie `@agent.tool send_department_email`.
2. **Bezpieczne wymuszenie `Reply-To` i listy odbiorców**:
   - Model LLM wybiera adres docelowy wyłącznie z dozwolonej puli (`human-resources@example.com`, `help-desk@example.com`, `it@example.com`, `kadry@example.com`, `other@example.com`) wraz z walidacją i fallbackiem do `other@example.com`.
   - Nagłówek `Reply-To` wstrzykiwany jest po stronie kodu narzędzia bezpośrednio z zwalidowanego żądania HTTP (`RouterDeps.sender_email`), dzięki czemu model nie może go pominąć ani zmodyfikować.
3. **Automatyczna gotowość po `docker compose up -d`**:
   - Kontener `ollama-init` czeka na `service_healthy` serwisu `ollama`, pobiera model `qwen2.5:3b` (domyślnie działa na CPU, z opcjonalną sekcją GPU w `docker-compose.yml`), a serwis `api` startuje dopiero po jego pomyślnym zakończeniu (`service_completed_successfully`).
4. **Wybór modelu `qwen2.5:3b`**:
   - Lekki lokalny model (~1.9 GB) dobrze radzący sobie zarówno z językiem polskim, jak i z natywnym function calling w Ollamie na samym CPU. Model można zmienić zmienną środowiskową `OLLAMA_MODEL`.

---

## Uruchomienie Środowiska

Wymagania: **Docker** oraz **Docker Compose v2**.

1. Sklonuj repozytorium i przejdź do katalogu projektu:
   ```bash
   git clone <URL_REPOZYTORIUM>
   cd <NAZWA_KATALOGU>
   ```

2. Uruchom całe środowisko jedną komendą:
   ```bash
   docker compose up -d
   ```

   > **Uwaga przy pierwszym uruchomieniu:** kontener `ollama-init` pobierze wagi modelu `qwen2.5:3b` (~1.9 GB). Postęp pobierania możesz podejrzeć poleceniem:
   > ```bash
   > docker compose logs -f ollama-init
   > ```
   >
   > **Opcjonalnie:** jeśli domyślne porty na hoście są zajęte (API `8000`, Ollama `11434`, SMTP `1025`, Web UI MailHog `8025`), skopiuj `.env.example` do `.env` i ustaw zmienne `API_PORT`, `OLLAMA_PORT`, `MAILHOG_SMTP_PORT`, `MAILHOG_WEB_PORT`.

3. Po zakończeniu inicjalizacji sprawdź status usług:
   ```bash
   docker compose ps
   ```

### Adresy usług

* **Swagger UI (Dokumentacja API):** [http://localhost:8000/api/v1/docs](http://localhost:8000/api/v1/docs)
* **Healthcheck API:** [http://localhost:8000/health](http://localhost:8000/health)
* **MailHog Web UI (przechwycone maile):** [http://localhost:8025](http://localhost:8025)
* **Ollama API:** [http://localhost:11434](http://localhost:11434)

---

## Przykładowe Zapytania (cURL)

### 1. Zgłoszenie problemu ze sprzętem (IT)
```bash
curl -X POST "http://localhost:8000/api/v1/route" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "jan.nowak@example.com",
    "message": "Nie działa mi komputer, po restarcie pojawia się czarny ekran i brak dostępu do sieci."
  }'
```

### 2. Zgłoszenie urlopu (Kadry)
```bash
curl -X POST "http://localhost:8000/api/v1/route" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "anna.kowalska@example.com",
    "message": "Chciałabym zgłosić urlop wypoczynkowy na jutro i zapytać o pasek płacowy."
  }'
```

### 3. Wsparcie Help Desk
```bash
curl -X POST "http://localhost:8000/api/v1/route" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "marek.zielinski@example.com",
    "message": "Zapomniałem hasła do konta firmowego i nie mogę połączyć się z VPN."
  }'
```

### 4. Rekrutacja / Benefity (Human Resources)
```bash
curl -X POST "http://localhost:8000/api/v1/route" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "katarzyna.wisniewska@example.com",
    "message": "Chciałabym polecić znajomego na stanowisko backend developera oraz zapytać o kartę Multisport."
  }'
```

### 5. Zgłoszenie nierozpoznane (Fallback → `other@example.com`)
```bash
curl -X POST "http://localhost:8000/api/v1/route" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "piotr.kaminski@example.com",
    "message": "Czy jutro w kantynie będzie dostępny obiad wegetariański?"
  }'
```

Po każdym wywołaniu otwórz [http://localhost:8025](http://localhost:8025) — zobaczysz przechwyconą wiadomość zaadresowaną do odpowiedniego działu z nagłówkiem `Reply-To` ustawionym na adres nadawcy z żądania.

---

## Testy Jednostkowe

Testy backendu Pythona można uruchomić bezpośrednio w kontenerze `api`:

```bash
docker compose exec api pytest -v
```
