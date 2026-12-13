# Worklog

## Fase 0 - Preparazione e studio di PocketFlow (completata)

**Analisi iniziale**

- Letta la roadmap in `docs/complete-roadmap.md` e controllato lo stato della repo: solo `README.md`, `docs/` e `worklog.md` vuoto.
- Verificato l'ambiente: Python di sistema 3.9.6, `uv` disponibile, nessuna chiave LLM nell'ambiente.

**0.1 - Studio di PocketFlow**

- Clonati in `reference/`, cartella esclusa da git: il tutorial `PocketFlow-Tutorial-Youtube-Made-Simple` e il sorgente di `PocketFlow`.
- Letto `pocketflow/__init__.py` (99 righe) e i file del tutorial: `flow.py`, `main.py`, `utils/youtube_processor.py`, `utils/call_llm.py`, `requirements.txt`.
- Scritti gli appunti in `docs/phases/00-setup.md` (sezione 5): ciclo `prep → exec → post`, retry ed `exec_fallback`, azioni e rami, copia dei nodi nel Flow, shared store e params, Batch, Async, struttura del tutorial.

**0.4 - Preparazione della repo**

- Creato `pyproject.toml` (Python >=3.12) con le dipendenze `pocketflow==0.0.3`, `youtube-transcript-api` 1.x, `python-dotenv` e `pyyaml`; nei gruppi `dev` (`pytest`, `ruff`) e `tutorial` (`requests`, `beautifulsoup4`); configurazione di Ruff e pytest.
- Installato Python 3.12 con `uv python install 3.12`, creato `.python-version`, eseguito `uv sync`: ambiente `.venv` e `uv.lock` creati.
- Creata la struttura delle cartelle: `app/core`, `app/utils`, `app/db`, `app/cli`, `app/web`, `tests/`, `experiments/`, `docs/phases/`.
- Creati `.gitignore` (con `.env`, `.env.*`, `reference/`, `output.html`, `*.log`), `.env.example` e `LICENSE` (MIT).
- Aggiornato `README.md`: stato del progetto, tabella delle 11 fasi, avvio rapido con `uv`, struttura della repo, licenza.

**0.2 - Tutorial aggiornato e provato**

- Verificate le versioni installate (`pocketflow` 0.0.3, `youtube-transcript-api` 1.2.6) ed esaminata la nuova API (`YouTubeTranscriptApi().fetch()`, `list()`, eccezioni).
- Riscritto `reference/tutorial/utils/youtube_processor.py`:
  - `fetch()` al posto di `get_transcript()`, rimossa nella 1.0;
  - lingua preferita `en`/`it`, poi qualsiasi lingua disponibile;
  - titolo da oEmbed invece dello scraping del tag `<title>`;
  - URL passabile da riga di comando.
- Provata l'utility su 5 video, tutti riusciti: Lex Fridman #459 (320.843 caratteri di transcript), Karpathy "Let's build GPT" (110.755), 3Blue1Brown "But what is a neural network?" (18.430), Simon Sinek TED (16.778), Rick Astley (2.089).
- Sostituito `reference/tutorial/utils/call_llm.py` (era AnthropicVertex) con un rimando alla `call_llm` del progetto.
- Fatto girare il flow completo del tutorial (`main.py`) su 3 video: Rick Astley (26 s), 3Blue1Brown (24 s), Simon Sinek (28 s). Ogni report ha 5 argomenti e 15 domande; HTML salvati in `reference/outputs/` e controllati.
- Salvate le modifiche al tutorial in `experiments/tutorial-phase0.patch`, riapplicabili con `git apply`.

**0.3 - Esercizio con ramo condizionale**

- Scritto `experiments/branching_flow.py`: un Flow `ValidateURL` con ramo `valid` verso `ExtractInfo` (retry e `exec_fallback`) e ramo `invalid` verso `ReportError`.
- Scritti 5 test in `tests/test_branching_flow.py`: 3 formati di URL validi, URL non valido, fallback dopo retry esauriti. Tutti verdi; Ruff pulito.

**0.5 - Provider LLM**

- Prima versione di `app/utils/call_llm.py` scritta per Claude (SDK `anthropic`); la chiave non c'era ancora.
- Cambiato provider in OpenAI su scelta dell'autore:
  - rimosso `anthropic`, aggiunto `openai` (3.68.0) con `uv remove` / `uv add`;
  - elencati i modelli disponibili con la chiave (94);
  - scelto `gpt-5.4-mini` come default.
- Riscritto `app/utils/call_llm.py` con la Responses API di OpenAI:
  - modello (`LLM_MODEL`) ed effort di ragionamento (`LLM_REASONING_EFFORT`) letti da `.env`;
  - `system` passato come `instructions`; `max_output_tokens=16000`;
  - `LLMError` se la risposta è incompleta o vuota, così i retry di PocketFlow scattano.
- Aggiornato `.env.example`: `OPENAI_API_KEY`, `LLM_MODEL=gpt-5.4-mini`, `LLM_REASONING_EFFORT=low`.
- Corretto `.env`: la chiave OpenAI era sotto `ANTHROPIC_API_KEY`, rinominata in `OPENAI_API_KEY` (valore invariato); aggiornati modello ed effort; permessi `600`; confermato escluso da git.
- Chiamata di prova `uv run python -m app.utils.call_llm` riuscita con `gpt-5.4-mini`.

**Documentazione e chiusura**

- Aggiornata `docs/complete-roadmap.md`: riga LLM dello stack (OpenAI, `gpt-5.4-mini`) e checklist della Fase 0 spuntata.
- Aggiornato `README.md`: Fase 0 completata, `OPENAI_API_KEY` nell'avvio rapido.
- Riscritto `docs/phases/00-setup.md`:
  - checklist completa e decisioni prese (incluso il passaggio a OpenAI);
  - problemi incontrati e bozza di "Cosa ho imparato";
  - comandi per provare e tabelle con i risultati sui video.
- Verifica finale: 5 test verdi, `ruff check` e `ruff format` puliti.

**Resta all'autore**

- Rileggere e riscrivere con parole proprie "Cosa ho imparato" in `docs/phases/00-setup.md`.
- Commit e tag git `v0.0`.

## Fase 1 - Analisi dei requisiti (completata)

**Decisioni dell'autore (1.6)**

- Chieste e registrate 3 decisioni:
  - riassunto in italiano o inglese, a scelta dell'utente;
  - database MySQL 8;
  - durata massima dei video di 3 ore.

**1.4 - Casi limite provati**

- Scritto `experiments/probe_edge_cases.py` (solo rete, nessun LLM): prova 9 formati di URL e 4 video campione.
- Risultati sugli URL:
  - riconosciuti `watch`, `youtu.be` con `?si=`, `shorts`, `embed`, `live`, `m.youtube.com` con `&t=`;
  - nessun ID estratto da playlist, `vimeo.com` e ID senza URL;
  - scoperto che la regex del tutorial accetterebbe domini non YouTube: serve la validazione del dominio.
- Risultati sui video:
  - ID inesistente → oEmbed `400` e `VideoUnavailable`;
  - live 24/7 → `VideoUnplayable`;
  - video normale con sottotitoli in molte lingue → elenco disponibile;
  - durata ricavabile dall'ultimo snippet del transcript (116 min per Karpathy).
- Ristretta l'eccezione catturata a `YouTubeTranscriptApiException` su indicazione di Ruff (BLE001).

**1.3 - Tempi e costi misurati**

- Recuperato dalla documentazione ufficiale OpenAI il prezzo di `gpt-5.4-mini`: $0,75 / 1M token in input, $4,50 / 1M in output; limite di 272k token in input e 128k in output.
- Scritto `experiments/measure_summary_cost.py`: scarica il transcript con timestamp, chiama il modello con un prompt di riassunto e stampa tempo, token e costo; output in `experiments/output/`, aggiunta al `.gitignore`.
- Misurato:
  - 3Blue1Brown (18 min): 3.977 token in input, 2.141 in output, 12,8 s, $0,013;
  - Karpathy (1 h 56 min): 24.016 in input, 1.549 in output, 10,9 s, $0,025;
  - stima per 3 h: circa $0,04 e circa 15 s.
- Conclusione: un video di 3 ore entra in una sola chiamata. Il Map-Reduce della Fase 4 non serve per il contesto, ma va valutato per la qualità.
- Corretto un problema di `load_dotenv()` quando lo script arriva da stdin: percorso del `.env` esplicito.

**1.5 - Riassunti a mano e formato del report**

- Scaricati i transcript con timestamp di 3Blue1Brown (raggruppati per minuto) e Karpathy (ogni 2 minuti) e letti per intero.
- Scritti a mano i due riassunti in `docs/phases/01-riassunti-manuali.md`: sintesi, punti chiave, 7 e 9 sezioni per argomento con timestamp allineati al transcript, conclusioni.
- Confrontati con il riassunto di `gpt-5.4-mini`. Problemi trovati:
  - una sezione per minuto invece che per argomento;
  - timestamp `[102:00]`;
  - numeri concreti persi;
  - parti promozionali incluse;
  - grassetti casuali.
- Fissate 5 regole per un buon riassunto e la struttura JSON canonica del report (`video`, `summary`, `meta`), con Markdown e HTML generati dal JSON.

**Documentazione**

- Scritto `docs/phases/01-analisi.md`:
  - problema e 6 user story;
  - 14 requisiti funzionali (input, report, storico, cache, account);
  - 10 requisiti non funzionali con le misure;
  - 14 casi limite con verifica, comportamento e messaggio;
  - formato del report, decisioni, problemi, bozza di "Cosa ho imparato", comandi per provare.
- Aggiornata `docs/complete-roadmap.md`: checklist della Fase 1 spuntata, stack segnato come confermato.
- Aggiornato `README.md`: Fase 1 completata, link al documento.
- Verifica finale: 5 test verdi, `ruff check` e `ruff format` puliti.

**Integrazioni dopo il blocco di YouTube**

- Una sessione parallela ha segnalato che alle 18:23 YouTube ha restituito `IpBlocked` all'IP di casa dopo circa 25 richieste di transcript in circa un'ora; sospese le richieste a YouTube.
- Verificato offline che la regex del tutorial estrae un "ID" anche da `https://example.com/abcdefghijk`.
- Aggiornato `docs/phases/01-analisi.md`:
  - caso limite "Richiesta bloccata" segnato come verificato anche in locale;
  - aggiunti gli esempi "Me at the zoo" (19 s, 212 caratteri) e Lex Fridman #459 (306 min, oltre il limite);
  - aggiunto il caso "riassunto con parole in un'altra lingua" (parola russa in un riassunto italiano);
  - nuovi requisiti RNF-11 (transcript scaricato una volta e salvato, niente retry immediati su blocco, test su transcript salvati) e RNF-12 (controllo della lingua dell'output);
  - nuova decisione: salvare i transcript per `video_id`;
  - due nuovi problemi e un nuovo punto in "Cosa ho imparato".
- Aggiunto in `experiments/probe_edge_cases.py` l'avviso di eseguirlo con moderazione.

**Resta all'autore**

- Non eseguire per un po' script che scaricano transcript (`probe_edge_cases.py`, `measure_summary_cost.py`, tutorial).
- Rileggere e approvare requisiti, casi limite e formato del report (criterio di uscita).
- Rileggere "Cosa ho imparato" in `docs/phases/01-analisi.md`.
- Commit e tag git `v0.1`.

## Fase 2 - Design del sistema (completata)

**Preparazione**

- Verificato che nessun'altra sessione stesse lavorando sulla repo, per evitare sovrascritture come nella Fase 1.
- Riletti il modello di design doc del tutorial (`reference/tutorial/docs/design.md`) e i requisiti della Fase 1 (RNF-1…12, casi limite, formato del report).
- Verificati offline due presupposti tecnici:
  - l'SDK `openai` ha `responses.parse(text_format=...)` per l'output strutturato, e `pydantic` 2.14 è già installato;
  - i segmenti di `youtube-transcript-api` hanno `start` e `duration`, quindi i timestamp si calcolano dal codice.

**2.1-2.5 - `docs/design.md`** (struttura "Agentic Coding": requisiti, flow, utility, dati, nodi)

- Requisiti in sintesi e motivo per un flow deterministico invece di un agente.
- Flow in Mermaid con 11 nodi e due rami:
  - `CheckCache` → `cached`/`new`, subito dopo `ValidateURL`;
  - `ChunkTranscript` → `single` (`SummarizeWhole`) o `multi` (`SummarizeChunks` + `CombineSummary`).
- Tabella delle differenze rispetto al flow della roadmap e dei nodi da implementare in ciascuna fase (3, 4, 5, 6).
- 12 utility con file, input/output e motivo.
- Scelta motivata della YouTube Data API v3 invece di `yt-dlp` per i metadati, con modalità ridotta oEmbed se manca la chiave.
- Shared store: chiavi e tipi, tabella "scritta da / letta da", modelli Pydantic per l'output dell'LLM (`Section`, `ChunkNotes`, `Summary`), parametri da `.env` con default.
- Stima di costo e tempo per un video di 3 ore con il Map-Reduce: circa $0,07.
- Tabella dei nodi: tipo, `prep`, `exec`, `post` e azione, retry, fallback.
- Strategia sugli errori: errori temporanei come eccezioni (retry di PocketFlow), errori definitivi restituiti come valore da `exec`, così su `IpBlocked` non si ritenta (RNF-11).
- 10 codici di errore di dominio con nodo che li rileva e messaggio; gestione dei casi limite che non sono errori.
- Strategia di test senza rete: utility sostituibili, transcript salvati, store in memoria.

**2.6-2.7 - `docs/architecture.md`**

- Diagramma a strati (interfacce, servizi, core, utility, persistenza, servizi esterni), regole di dipendenza e struttura delle cartelle prevista.
- Diagrammi di sequenza: analisi da CLI e analisi via web con job in background e polling.
- Schema del database in Mermaid: `users`, `videos`, `transcripts`, `reports`, `user_reports`, `analysis_jobs`, con vincoli, indici e motivo del report salvato come JSON.

**Verifiche e documentazione**

- Confrontati i 15 casi limite della Fase 1 con il design. Uno mancava, la richiesta contemporanea dello stesso video; aggiunta la deduplicazione dei job in `design.md` e `architecture.md` (con un indice in `analysis_jobs`).
- Scritto `docs/phases/02-design.md`: checklist, 12 decisioni con alternative scartate, problemi, bozza di "Cosa ho imparato", come verificare.
- Aggiornata `docs/complete-roadmap.md`: checklist della Fase 2 spuntata e nota con i link ai documenti e alle differenze del flow.
- Aggiornato `README.md`: Fase 2 completata e link ai documenti.
- Controllati con uno script Python tutti i link relativi e le ancore dei documenti: nessun errore.
- Nessun file di codice modificato (criterio di uscita della fase).

**Resta all'autore**

- Rileggere e approvare `docs/design.md` e `docs/architecture.md`, in particolare la scelta della YouTube Data API.
- Creare una chiave della YouTube Data API v3 su Google Cloud prima della Fase 3. È gratuita (10.000 unità al giorno) e va inserita in `.env` come `YOUTUBE_API_KEY`.
- Rileggere "Cosa ho imparato" in `docs/phases/02-design.md`.
- Commit e tag git `v0.2`.

## Fase 3 - Backend core da riga di comando (implementata, manca la prova su un video reale)

**Premesse**

- Decisione dell'autore: la chiave della YouTube Data API resta un punto aperto. I metadati arrivano da oEmbed (titolo, canale, thumbnail), la durata dal transcript, e la descrizione non è disponibile.
- Vincolo: YouTube bloccava l'IP. Sviluppo e test sono stati fatti senza rete, con transcript sintetici, YouTube e LLM finti e store in memoria. Una sola prova reale, alla fine.

**Dipendenze e configurazione**

- Aggiunte `jinja2`, `requests` (spostata dal gruppo `tutorial`) e `pydantic` come dipendenze principali.
- `app/config.py`: `Settings` letti da `.env` (modello, effort, `YOUTUBE_API_KEY` facoltativa, `MAX_VIDEO_SECONDS`, `DATA_DIR`).
- `.env.example`: aggiunti `YOUTUBE_API_KEY` (commentata, punto aperto), `MAX_VIDEO_SECONDS` e `DATA_DIR`.
- `.gitignore`: aggiunti `output/` e `data/`.
- `pyproject.toml`: file `*.md` esclusi da Ruff.

**Core** (`app/core/`)

- `errors.py`: `AnalysisError(code, retryable)` con 10 codici e messaggi in italiano e inglese.
- `schemas.py`: modelli Pydantic `VideoInfo`, `Segment`, `Transcript`, `Chunk`, `Section`, `Summary`, `Usage`, `Report` (JSON canonico).
- `prompts.py`: `PROMPT_VERSION = "v1"`, prompt di sistema con le regole della Fase 1, prompt per il riassunto e per i video con poco parlato, numero di sezioni e punti in base alla durata.
- `nodes.py`:
  - 9 nodi: `ValidateURL`, `CheckCache`, `FetchMetadata`, `FetchTranscript`, `ChunkTranscript`, `SummarizeWhole`, `BuildReport`, `SaveReport`, `RenderReport`;
  - pattern `Failure`: gli errori definitivi sono restituiti da `exec` e sollevati in `post`, quindi non vengono ritentati;
  - `validate_summary`: controlla il numero di punti e sezioni e le parole in alfabeti non latini, e porta i timestamp sul marcatore più vicino.
- `flow.py`: `create_flow(...)` con i rami `cached`/`new` e `single`, con gli store passati nel costruttore.

**Utility, store, servizio e CLI**

- `app/utils/call_llm.py`: aggiunta `call_llm_structured` (`responses.parse` con Pydantic), con calcolo di token e costo da una tabella prezzi.
- `app/utils/youtube.py`:
  - `parse_video_url`, con controllo del dominio, rifiuto di playlist e canali e accettazione dell'ID semplice;
  - `get_video_metadata` via oEmbed;
  - `fetch_transcript`, che preferisce i sottotitoli manuali in it/en e mappa ogni eccezione su un codice d'errore.
- `app/utils/chunking.py`: stima dei token, `format_timestamp`, marcatori `[m:ss]` ogni 30 secondi, blocco unico, `snap_to_marker`.
- `app/utils/language.py`: rileva le parole in alfabeti non latini (RNF-12).
- `app/utils/render.py` e template Jinja2 `report.md.j2` / `report.html.j2`: report in Markdown e HTML con player incorporato, descrizione espandibile e timestamp cliccabili.
- `app/db/stores.py`: interfacce degli store, store su file (`data/transcripts`, `data/reports`) e store in memoria.
- `app/services/analysis.py`: `analyze(url, language, fmt)`, condiviso con la futura API web.
- `app/cli/main.py` e `main.py`: comando `analyze --url --lang it|en --format md|json|html --out`, opzione `-v` per i log e messaggi d'errore nella lingua scelta.

**Test e verifiche**

- `tests/conftest.py`: transcript e video sintetici, `FakeYouTube`, `FakeLLM`, fixture con store in memoria.
- `tests/test_utils.py`: 11 URL validi e 7 rifiutati, mappatura degli errori del transcript, timestamp, marcatori, blocco unico, rilevamento degli alfabeti.
- `tests/test_flow.py`: 12 scenari del flow:
  - report nuovo, cache, altra lingua con transcript riusato;
  - retry su output non valido, fallimento LLM senza report parziale;
  - blocco YouTube senza retry, errore di rete ritentato;
  - video troppo lungo da transcript e da metadati, URL non valido;
  - poco parlato, sottotitoli automatici.
- Totale: 45 test verdi in 0,2 s; `ruff check` e `ruff format` puliti.
- Prova reale di `call_llm_structured` su un transcript sintetico: riassunto in italiano, sezioni sui marcatori, $0,0029.
- Prova della CLI completa con OpenAI vero e un transcript sintetico salvato in una cartella temporanea (poi cancellata): HTML in 5 s, $0,0039; la seconda esecuzione arriva dalla cache.
- Prova reale su `aircAruvnKk` alle 18:47: `youtube_blocked` dopo una sola richiesta, senza retry, con messaggio chiaro. È il comportamento atteso, ma il criterio di uscita resta da verificare.

**Correzioni durante il lavoro**

- `ruff format` aveva riformattato i blocchi Python dentro `docs/design.md`: blocco `shared` riscritto e Markdown escluso da Ruff.
- Codice d'errore `live_in_progress` rinominato in `video_unplayable`.
- Silenziato il logger `httpx2` nell'output di `-v`.
- Il conteggio dei timestamp nell'HTML includeva il selettore JavaScript: corretto il dato nel documento (4 sezioni, non 5).

**Documentazione**

- `docs/design.md`: punto aperto sulla YouTube Data API, codice d'errore aggiornato, nuova sezione 7 "Differenze tra design e implementazione".
- Scritto `docs/phases/03-backend-cli.md`: checklist, 9 decisioni, problemi, bozza di "Cosa ho imparato", comandi e tabella delle prove fatte.
- `docs/complete-roadmap.md`: sottofasi 3.1-3.7 spuntate e nota sullo stato e sul punto aperto.
- `README.md`: stato della Fase 3, link alla pagina della fase, comando `analyze` nell'avvio rapido.

**Resta all'autore**

- Quando YouTube sblocca l'IP (di solito dopo qualche ora), lanciare la prova del criterio di uscita: `uv run python main.py -v analyze --url "https://www.youtube.com/watch?v=aircAruvnKk" --lang it`, poi lo stesso comando con `--format html`, che deve rispondere dalla cache.
- Punto aperto futuro: creare `YOUTUBE_API_KEY` per avere descrizione e controllo della durata prima del transcript.
- Rileggere "Cosa ho imparato" in `docs/phases/03-backend-cli.md`.
- Commit e, dopo la prova reale, tag git `v0.3`.

## Fase 4 - Qualità del riassunto e affidabilità del flow (implementata, manca il confronto sui 5 video reali)

**Premesse**

- YouTube blocca ancora l'IP. Alle 18:55 una seconda prova del criterio della Fase 3 ha dato `youtube_blocked`: `list()` funzionava, `fetch()` no. Tutte le prove reali della fase usano un transcript sintetico e non fanno richieste a YouTube.
- Testo di prova: *The Problems of Philosophy* (Project Gutenberg #5827), diviso in segmenti da 5 secondi a circa 1000 caratteri al minuto. Danno un transcript realistico di 2,5-3 ore.

**Correzione della Fase 3: scelta del transcript**

- `app/utils/youtube.py`, `_pick`: la lingua parlata è quella della traccia generata da YouTube. Si prende la traccia manuale in quella lingua, altrimenti quella generata; senza traccia generata, si sceglie per lingua preferita.
- Motivo: un video inglese con sottotitoli `it` della community veniva riassunto dalla traduzione.
- Aggiunti 3 test.

**Chunking (4.1)**

- `app/config.py`: nuovi parametri `CHUNK_MAX_TOKENS` (6000), `CHUNK_OVERLAP_SECONDS` (30) e `MAP_CONCURRENCY` (4); aggiunti anche a `.env.example`.
- `app/utils/chunking.py`, `chunk_transcript`:
  - un solo blocco se il testo sta nel limite;
  - altrimenti calcola prima il numero di blocchi, con la sovrapposizione inclusa, poi crea blocchi della stessa dimensione;
  - sovrapposizione di circa 30 secondi;
  - la coda si unisce al blocco precedente solo se resta sotto il limite.
- Verifiche: 25 min → 2 blocchi, 150 min → 6, 180 min → 7, tutti sotto i 6000 token e bilanciati.

**Map-Reduce (4.2) e prompt (4.3)**

- `app/core/schemas.py`: nuovo modello `ChunkNotes` (sezioni e fatti concreti di un blocco).
- `app/core/prompts.py`:
  - nuovi prompt `SUMMARIZE_CHUNK` e `COMBINE` (unione degli argomenti tra le parti, copertura di tutte le parti);
  - `PROMPT_VERSION = "v2"`;
  - `section_target` limitato a 12 sezioni.
- `app/utils/call_llm.py`: nuova `acall_llm_structured` con `AsyncOpenAI`, provata dal vivo ($0,0008).
- `app/core/nodes.py`:
  - `ChunkTranscript` usa `chunk_transcript` e restituisce `single` o `multi`;
  - `SummarizeChunks` (`BatchNode` sequenziale);
  - `SummarizeChunksParallel` (`AsyncParallelBatchNode`, semaforo creato in `prep_async`);
  - `CombineSummary`, con le note formattate per parte.
- `app/core/flow.py`: diventato `AsyncFlow`, con il ramo `chunk - "multi" >> map >> combine >> build`. Il nodo di Map si sceglie da `MAP_CONCURRENCY`.
- `app/services/analysis.py`: nuova `analyze_async` (per FastAPI); `analyze` la avvolge con `asyncio.run`, quindi la CLI non cambia.

**Validazione, retry e timestamp (4.4, 4.5)**

- `validate_notes`:
  - accetta 1-6 sezioni senza campi vuoti, controlla l'alfabeto;
  - porta i timestamp sui marcatori del proprio blocco.
- `CombineSummary`:
  - `validate_summary` con marcatori = inizi delle sezioni delle note;
  - `check_coverage`: almeno una sezione in ogni blocco, altrimenti retry.
- Warning nel log con il motivo prima di ogni retry, sia per le note sia per il riassunto.
- `exec_fallback` di tutti i nodi LLM → `summary_failed`, senza report parziale.

**Test**

- `tests/conftest.py`:
  - `FakeLLM` risponde in base allo schema (note o riassunto);
  - ha una versione asincrona con ritardo e misura la concorrenza massima;
  - nuova `make_notes`.
- `tests/test_flow.py`: 7 nuovi test:
  - ramo `multi` sequenziale e parallelo (6 chiamate di Map + 1 di combine, concorrenza ≤ limite e > 1 se parallelo);
  - video breve senza Map-Reduce;
  - retry di una nota non valida;
  - blocco sempre in errore → `summary_failed` senza report salvato (sequenziale e parallelo);
  - parte mancante → nuovo combine.
- `tests/test_utils.py`: chunking su 25, 60, 150 e 180 minuti (limite, sovrapposizione senza buchi, copertura, bilanciamento, marcatori nel blocco) e trascrizione breve in un blocco.
- Totale: 60 test verdi in 0,3 s; `ruff check` e `ruff format` puliti.

**Prove reali (LLM vero, transcript sintetico)**

- 150 min, sequenziale: 116,6 s, $0,0718. Ci sono stati 3 retry senza motivo nel log, da cui il nuovo warning.
- 150 min, parallelo: 48,5 s, $0,0698. Il Map passa da circa 53 a circa 12 s. Il combine ha scritto 17 sezioni su 15 chieste, da cui il target ≤12.
- 150 min, parallelo, target corretto: 28,6 s, ma l'ultima sezione era a 1:47:45 e la sesta parte era persa, da cui `check_coverage`.
- 150 min con `check_coverage`: tutte le parti coperte. Un retry per una nota con 5 sezioni, da cui il limite delle note portato a 6.
- **180 min (criterio di uscita):** 7 blocchi, 29,5 s, 52.486 + 9.423 token, $0,0818, nessun retry, 13 sezioni, l'ultima a 2:34:10.
- Lo script è salvato in `experiments/long_transcript_run.py` (parametri `--minutes` e `--concurrency`); i file temporanei sono stati cancellati.

**Documentazione**

- Scritto `docs/phases/04-qualita-map-reduce.md`: checklist, 10 decisioni, problemi, bozza di "Cosa ho imparato", comandi e tabella delle prove.
- `docs/design.md`:
  - regola di scelta del transcript;
  - righe di `SummarizeChunks` e `CombineSummary`;
  - prompt `v2`;
  - `MAP_CONCURRENCY`;
  - misura reale per 3 ore;
  - nuova sezione 8 "Differenze tra design e implementazione (Fase 4)".
- `docs/complete-roadmap.md`: 4.1-4.5 spuntati, nota sullo stato.
- `README.md`: stato della Fase 4 e link alla pagina.

**Resta all'autore**

- Quando YouTube sblocca l'IP:
  - prova del criterio della Fase 3 (`aircAruvnKk`, poi lo stesso in HTML dalla cache);
  - 4.6, confronto su 5 video di riferimento (brevi, lunghi, lingue diverse), annotando tempi e costi.
- Rileggere "Cosa ho imparato" in `docs/phases/04-qualita-map-reduce.md`.
- Commit e tag `v0.3`/`v0.4` dopo le prove reali.
