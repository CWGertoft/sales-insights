# Sales Insights

Ett eget projekt för AI-baserad försäljningsanalys med dashboard, naturliga språkfrågor och behörigheter per varumärke. Projektet utvecklas vidare med nya idéer och funktioner.

## Kom igång

Du behöver Docker med en aktuell version av Docker Compose. Kör från projektets rot och kopiera miljöfilerna vid första installationen:

```sh
cp .env.example .env
cp backend/.env.example backend/.env
```

Standardvärdena räcker för en ny lokal installation. Har du redan en databasvolym ska `POSTGRES_DB`, `POSTGRES_USER` och `POSTGRES_PASSWORD` i `.env` matcha den befintliga databasen; ändrade standardvärden döper inte om en befintlig databas. Ange din egen `GEMINI_API_KEY` i `backend/.env` för att aktivera AI; nyckeln används bara av backend. Utan nyckel fungerar inloggning och dashboard, men AI-frågor visar ett konfigurationsfel. Modellinställningar finns i `backend/.env.example`.

```sh
docker compose up -d --build --wait
docker compose exec backend alembic upgrade head
docker compose exec backend python -m scripts.import_data
docker compose exec backend python -m scripts.seed_demo_credentials
```

Kommandona startar tjänsterna, uppdaterar databasschemat, importerar CSV-filerna i `data/dataset/` och skapar demokontonas lösenordshashar. Import och lösenordsinitiering kan köras igen utan dubbletter; befintliga lösenord ersätts inte.
Öppna [applikationen](http://localhost:5173). Stoppa med `docker compose down`; databasen ligger kvar i en Docker-volym.
Efter ändringar i `backend/.env`, kör `docker compose up -d --force-recreate backend`.

## Testkonton och inloggning

Dessa är offentliga demouppgifter för syntetiska konton och ska aldrig återanvändas i en riktig miljö.

| Användare (e-post)                               | Roll i datasetet    | Åtkomst                                  | Demolösenord               |
| ------------------------------------------------ | ------------------- | ---------------------------------------- | -------------------------- |
| Anna Lindqvist (`anna.lindqvist@ncg.example.se`) | Produktchef         | Fjällkraft (B01)                         | `Demo-U01-Fjall!2026`      |
| Johan Berg (`johan.berg@ncg.example.se`)         | Key Account Manager | Fjällkraft, Averma, Polarglans (B01–B03) | `Demo-U02-Polarglans!2026` |
| Maria Holm (`maria.holm@helios.example.se`)      | Brand Manager       | Lumo, Vintra (B05–B06)                   | `Demo-U03-Lumo!2026`       |
| Erik Sandell (`erik.sandell@helios.example.se`)  | Försäljningschef    | Lumo, Vintra, Kastanj (B05–B07)          | `Demo-U04-Kastanj!2026`    |
| Sofia Ek (`sofia.ek@ncg.example.se`)             | Produktchef         | Averma (B02)                             | `Demo-U05-Averma!2026`     |

Jämför Anna och Johan för att testa ett respektive flera varumärken. Maria och Erik tillhör en annan leverantör. Anna ska exempelvis nekas uppgifter om Lumo. Åtkomst styrs av tilldelade varumärken, inte av roll eller företagstillhörighet i sig.

## Verksamhetsbehov och tekniska vägval

Leverantörer behöver följa försäljningen över tid, hitta starka och svaga produkter och jämföra varumärken, regioner och butiker. Dashboardens filter, trender och jämförelser gör detta möjligt, medan avvikelseanalys lyfter förändringar att undersöka. Frågor i naturligt språk och förklaringar av resultaten gör analysen tillgänglig även utan teknisk analyskunskap. Behörigheter per varumärke skyddar den kommersiella information som varje användare får se.

## AI-funktioner

- **AI-chatt:** ställ frågor om försäljning i naturligt språk. Svaren bygger på hämtade försäljningsdata och visar datum och avgränsningar. Följdfrågor kan återanvända tidigare verifierade resultat.
- **Analys:** backend räknar försäljning, sålda enheter, förändringar, produktrankningar och regelbaserade avvikelser. Periodjämförelser använder föregående lika långa tidsintervall. Resultat kan visas som tabeller, stapel-, linje- och cirkeldiagram.
- **Insikter:** Gemini tolkar beräknade resultat och föreslår vad användaren kan undersöka vidare. Observationer och mätvärden skiljs från hypoteser och rekommendationer. Saknad data, till exempel vinstmarginal, redovisas som otillgänglig.
- **Verktyg:** Gemini väljer bland sex fördefinierade funktionsanrop. Backend validerar anrop och behörigheter. Det begränsar AI till kända analyser och skyddar data; modellen har ingen fri databasåtkomst och får inte köra egengenererad SQL.
- **Dashboard:** filtrera datum, varumärke, produkt, region och butik; granska fyra valbara nyckeltal, trender, topprodukter och butiksjämförelser. Knappen ”Explain” förbereder en redigerbar AI-fråga med vald period och valda filter.

| AI-verktyg              | Analys och verksamhetsnytta                                                                                                   | Exempel på fråga                                                  |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| `get_sales_summary`     | Summerar omsättning och sålda enheter för en snabb försäljningsöverblick.                                                     | Hur mycket sålde Fjällkraft under perioden?                       |
| `get_sales_data`        | Filtrerar och grupperar försäljning för att granska produkter, varumärken, butiker och tidsförlopp, även inom en vald region. | Hur säljer en produkt i olika butiker i Svealand?                 |
| `calculate_metrics`     | Beräknar periodförändringar och genomsnittligt försäljningspris för att följa utvecklingen.                                   | Hur har omsättningen förändrats mot föregående lika långa period? |
| `compare_performance`   | Jämför produkter, varumärken, butiker eller perioder och rangordnar försäljning, ökningar och nedgångar för uppföljning.      | Vilka produkter bidrog mest till omsättningsnedgången?            |
| `detect_anomalies`      | Flaggar förändringar och butiksskillnader enligt fasta regler för att rikta vidare undersökning.                              | Vilka produkter har tydliga försäljningsavvikelser?               |
| `prepare_visualization` | Förbereder verifierade försäljningsdata som tabeller eller stapel-, linje- och cirkeldiagram för lättare jämförelser.         | Visa försäljningstrenden som ett linjediagram.                    |

Datasetets rapportperiod är januari 2025–juni 2026. Prova att fråga om Fjällkrafts försäljning under andra kvartalet 2026 och be sedan om en produktjämförelse eller ett diagram. Chattar sparas i webbläsarens minne och försvinner vid omladdning eller utloggning.

## Teknik och arkitektur

- **React + Vite + TypeScript:** interaktivt gränssnitt, snabb lokal utveckling och typade API-anrop.
- **Python + FastAPI:** API, validering och separat affärs- och analyslogik.
- **PostgreSQL:** beständig lagring av försäljningsdata, användare, behörigheter och sessioner.
- **Google Gemini via Google Gen AI SDK:** väljer analysverktyg och formulerar tolkningar av beräknade resultat.
- **Docker Compose:** startar frontend, backend och databas med gemensam lokal konfiguration.

```text
Webbläsare → Frontend (React + Vite) → Backend (FastAPI) → PostgreSQL
                                     ↕
                                   Gemini
```

## Viktiga tekniska val

**Autentisering:** Argon2id skyddar lagrade lösenord och en tidsbegränsad session i en HttpOnly-cookie håller användaren inloggad. Databasen lagrar en hash av sessionstoken; utloggning avslutar sessionen. SameSite, CSRF-token och ursprungskontroll motverkar anrop från andra webbplatser.

**Behörighetskontroll:** backend hämtar användaren från sessionen och begränsar varje datafråga, även AI-verktygens, till tilldelade varumärken. Det skyddar kommersiella data när flera användare delar systemet; gränssnittets filter kan kringgås. Samtalsunderlag är signerat och bundet till sessionen och aktuella varumärkesbehörigheter.

**Verktyg, analys och insikter:** verktygen styr vilka operationer AI får begära, analyslagret gör deterministiska beräkningar på behöriga data och insiktslagret tolkar verifierade resultat till rekommendationer. Uppdelningen förenklar testning och underhåll och håller behörighetskontroller och siffror utanför modellens bedömning. Datum, filter och stödjande mätvärden gör resultaten möjliga att följa tillbaka till data.

**Databaserade AI-svar:** backend beräknar siffrorna med parameteriserade, läsande frågor så att samma underlag ger samma beräkning. Strukturerade resultat ger tabeller, diagram och AI-förklaringar ett gemensamt faktaunderlag. Verifierade observationer skiljs från AI-tolkningar och hypoteser, så att en möjlig förklaring inte förväxlas med en belagd orsak.

**Containerbaserad körning:** Docker Compose ger en gemensam lokal miljö med samma tjänster och initieringssteg. Inställningarna är för lokal demo över HTTP; offentliga lösenord och avsaknad av inloggningsbegränsning gör lösningen olämplig för publik drift.

### AI-integration och felhantering

Google Gen AI SDK valdes för att koppla Geminis språkförståelse till de fördefinierade analysverktygen genom funktionsanrop. Gemini föreslår anrop som backend validerar och kör, utan direkt åtkomst till PostgreSQL. Kunden kan därmed fråga i naturligt språk medan beräkningarna görs kontrollerbart i backend.

Primärmodellen är som standard `gemini-3.1-flash-lite`; `GEMINI_PRIMARY_MODEL` har företräde framför `GEMINI_MODEL`. Vid tjänstefel 502, 503 eller 504 samt timeout och tillfälliga nätverksfel görs högst ett återförsök med primärmodellen. Därefter kan ett försök göras med en annan modell via `GEMINI_FALLBACK_MODEL`, inom en begränsad tidsram. Reservmodellen är valfri och tom i exempelfilen. Modellbytet använder samma Gemini-API och API-nyckel, inte en separat leverantör eller oberoende API. Det kan öka tillgängligheten vid modellfel. Kvotfel, konfigurationsfel och ogiltiga modellsvar utlöser inte modellbyte.

Om analysdata redan har beräknats men AI-tolkningen misslyckas används i stället en deterministisk reservtolkning: fördefinierade formuleringar kopplas till verifierade observationer och mätvärden och märks tydligt. Det kräver inget lyckat AI-svar för tolkningen och bevarar tillgången till beräknade fakta. Om verktygsvalet misslyckas visas ett fel utan påhittade analysresultat; dashboardens vanliga analyser fungerar oberoende av Gemini. Återförsök, modellbyte och reservtolkning är alltså tre skilda mekanismer.

## Verifiering

Testerna täcker autentisering, användarisolering, varumärkesåtkomst, beräkningar och AI-felhantering utan riktiga Gemini-anrop. Kör från projektets rot i den separata testmiljön med egen databas och egna portar:

```sh
verify() { docker compose -p sales-insights-verification -f compose.yaml -f docs/compose.verification.yaml "$@"; }
verify up -d --build --wait
verify exec -T backend sh -c 'alembic upgrade head && python -m scripts.import_data && python -m scripts.seed_demo_credentials && pip install -r requirements-dev.txt'
verify exec -T -e APP_ORIGIN=http://localhost:5173 -e SALES_INSIGHTS_VERIFY_POSTGRES=1 backend python -m pytest -q
verify exec -T frontend sh -c 'npm test && npm run lint && npm run build'
verify down
```
