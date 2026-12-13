# Roadmap: YouTube Video Analyzer con PocketFlow

_Ultimo aggiornamento: 13 dicembre 2026_

## Contesto: la repo di riferimento

Il tutorial [PocketFlow-Tutorial-Youtube-Made-Simple](https://github.com/The-Pocket/PocketFlow-Tutorial-Youtube-Made-Simple) è una CLI Python che, dato un URL YouTube, produce un file `output.html` con argomenti, domande e risposte "spiegate a un bambino di 5 anni". Non ha database, account né interfaccia web: è il punto di partenza, non il prodotto finale.

**Come è fatto (4 nodi in sequenza, in `flow.py`):**

1. `ProcessYouTubeURL` (Node): estrae video\_id, titolo, transcript e thumbnail.
2. `ExtractTopicsAndQuestions` (Node): una chiamata LLM che restituisce fino a 5 argomenti con 3 domande ciascuno, in YAML.
3. `ProcessContent` (BatchNode): per ogni argomento riformula titolo e domande e genera risposte semplici.
4. `GenerateHTML` (Node): compone l'HTML finale con `utils/html_generator.py`.

**Cosa insegna di [PocketFlow](https://github.com/The-Pocket/PocketFlow)** (framework di circa 100 righe, versione 0.0.3 su PyPI):

- Il ciclo `prep → exec → post` di ogni Node, con retry automatici (`max_retries`, `wait`).
- Lo **shared store**: un dizionario che fa da contratto dati tra i nodi.
- `Flow` e l'operatore `>>` per collegare i nodi; le azioni restituite da `post` per creare rami.
- `BatchNode` per elaborare liste di elementi (pattern Map-Reduce).
- Il metodo "Agentic Coding" della [guida ufficiale](https://the-pocket.github.io/PocketFlow/guide.html): requisiti, flow, utility, dati, nodi, implementazione, ottimizzazione, affidabilità, con un `docs/design.md` scritto prima del codice.

**Limiti da correggere nel tuo progetto:**

- `youtube_processor.py` usa `YouTubeTranscriptApi.get_transcript()`, rimossa dalla versione 1.0 della libreria (oggi alla 1.2.6): va riscritta con la nuova API `fetch()`.
- Il titolo è preso facendo scraping del tag `<title>`; non c'è la descrizione del video, che a te serve.
- Il transcript intero va in un unico prompt: sui video lunghi supera i limiti di contesto. Serve un chunking (Map-Reduce).
- L'output è un riassunto "ELI5" a domande; tu vuoi un riassunto completo e chiaro, quindi i prompt vanno riprogettati.
- `call_llm.py` è legato ad Anthropic su Vertex: va reso configurabile con variabili d'ambiente.

## Obiettivi del progetto

L'obiettivo è un'applicazione che, dato un URL YouTube, genera un report completo (anteprima, titolo, descrizione, riassunto) e lo conserva nello storico dell'utente, costruita con PocketFlow e documentata fase per fase.

**Obiettivi funzionali (MVP)**

1. Inserito un URL YouTube, il sistema restituisce un report con: anteprima del video (thumbnail e player incorporato), titolo, descrizione originale, riassunto completo e chiaro.
2. Il riassunto è strutturato: sintesi breve (3-5 righe), punti chiave, sezioni per argomento con eventuali timestamp, conclusioni.
3. L'utente ha un account (registrazione e login) e trova nello storico tutti i video che ha analizzato, con la possibilità di riaprire un report senza rielaborarlo.
4. Lo stesso video già elaborato non viene rielaborato: il report si recupera dal database (cache).
5. L'app funziona prima da riga di comando, poi da un'interfaccia web semplice con una sola funzionalità.

**Obiettivi di apprendimento**

- Padroneggiare le astrazioni di PocketFlow: Node, BatchNode, Flow, shared store, azioni e retry.
- Applicare il metodo "Agentic Coding": design doc prima del codice, poi implementazione.
- Gestire testi lunghi con il pattern Map-Reduce.
- Progettare un database relazionale MySQL e integrarlo con un'app Python.
- Costruire una piccola API web, autenticazione, test automatici, Docker e CI.

**Obiettivi da CV**

- Una repo pubblica leggibile che mostri il percorso: ogni fase ha un tag git, una cartella di documentazione e una checklist completata.
- Una demo online raggiungibile da un link, con screenshot o GIF nel README.
- Test automatici e CI verdi, badge nel README.

**Fuori scope (per ora)**

- Chat con il video, domande libere sul contenuto (RAG).
- Playlist o canali interi, video senza sottotitoli (trascrizione audio con Whisper).
- Condivisione pubblica dei report, pagamenti, ruoli admin.
- App mobile.

## Stack tecnologico proposto

Tutto in Python, per restare vicini al tutorial e concentrare lo sforzo su PocketFlow. Stack confermato nella Fase 1 ([01-analisi.md](phases/01-analisi.md)): MySQL 8, riassunti in italiano o inglese a scelta dell'utente, video fino a 3 ore.

| Livello | Scelta proposta | Perché |
| --- | --- | --- |
| Linguaggio | Python 3.12 | Lo stesso del tutorial e di PocketFlow |
| Orchestrazione LLM | PocketFlow 0.0.3 | È l'obiettivo di apprendimento |
| LLM | OpenAI (Responses API, default `gpt-5.4-mini`) tramite `call_llm()` configurabile | Scelto nella Fase 0; modello ed effort si cambiano da `.env` senza toccare i nodi |
| Transcript | `youtube-transcript-api` 1.x | Gratuito, niente API key |
| Metadati (titolo, descrizione, durata) | YouTube Data API v3 (in alternativa `yt-dlp`) | Dati ufficiali, inclusa la descrizione |
| CLI | `argparse` o Typer | Semplice, già nel tutorial |
| Database | MySQL 8 in Docker | Richiesto da te, molto presente negli annunci |
| Accesso DB | SQLAlchemy 2 + Alembic per le migrazioni | ORM standard, schema versionato |
| API web | FastAPI | Tipizzata, docs OpenAPI automatiche |
| Frontend | Template Jinja2 + HTMX + Pico.css | Niente build JS, coerente con "molto semplice" |
| Autenticazione | Sessione con cookie, password con Argon2 | Sufficiente per un MVP |
| Test | pytest, con LLM e YouTube simulati (mock) | Test veloci e senza costi |
| Qualità | Ruff, pre-commit | Stile uniforme |
| Infrastruttura | Docker Compose, GitHub Actions | Avvio in un comando, CI a ogni push |

Rischio noto: YouTube spesso blocca le richieste di transcript provenienti da IP di cloud provider. In locale funziona; per il deploy va previsto un proxy o un fallback (Fase 9).

## Roadmap

La roadmap ha 11 fasi in sequenza: il backend da riga di comando è completo e testato (Fasi 3-5) prima di iniziare API e frontend (Fasi 6-7). Ogni fase si chiude con un criterio di uscita, un file in `docs/phases/` e un tag git (`v0.N`).

### Fase 0: Preparazione e studio di PocketFlow

- [x] 0.1 Leggere il codice di PocketFlow (`pocketflow/__init__.py`, circa 100 righe) e la [documentazione](https://the-pocket.github.io/PocketFlow/): Node, Flow, shared store, Batch, Async.
- [x] 0.2 Clonare il tutorial, aggiornare `youtube_processor.py` alla nuova API di `youtube-transcript-api` e farlo girare su 2-3 video.
- [x] 0.3 Scrivere un mini-esercizio: un Flow con 2 nodi e un ramo condizionale (azione diversa da `default`).
- [x] 0.4 Preparare la repo: `README.md` iniziale, licenza MIT, `.gitignore`, `.env.example`, struttura delle cartelle, ambiente virtuale.
- [x] 0.5 Scegliere il provider LLM e verificare `call_llm()` con una chiamata di prova.

Criterio di uscita: il tutorial originale gira in locale e sai spiegare il ciclo `prep → exec → post`.

### Fase 1: Analisi dei requisiti

- [x] 1.1 Scrivere il problema dal punto di vista dell'utente e 3-5 user story (es. "come utente voglio ritrovare un riassunto già fatto").
- [x] 1.2 Requisiti funzionali: input (URL nei vari formati: watch, youtu.be, shorts), output del report, storico, account.
- [x] 1.3 Requisiti non funzionali: tempo massimo di elaborazione, costo per video, lingue supportate, lunghezza massima del video.
- [x] 1.4 Casi limite: video senza sottotitoli, privati, con restrizioni di età, live, molto lunghi (oltre 3 ore), URL non validi.
- [x] 1.5 Riassumere a mano 2 video (uno breve, uno lungo) per capire che cosa rende "buono" un riassunto e fissare il formato del report.
- [x] 1.6 Confermare lo stack e decidere: MySQL o alternativa, lingua dei riassunti (italiano, lingua del video o scelta dell'utente).

Criterio di uscita: `docs/phases/01-analisi.md` con requisiti, casi limite e formato del report approvati.

### Fase 2: Design del sistema

- [x] 2.1 Scrivere `docs/design.md` seguendo la guida "Agentic Coding" di PocketFlow.
- [x] 2.2 Disegnare il flow in Mermaid: `ValidateURL → FetchMetadata → FetchTranscript → ChunkTranscript → SummarizeChunks (BatchNode) → CombineSummary → RenderReport`, con il ramo `cached` che salta l'elaborazione.
- [x] 2.3 Definire lo shared store (chiavi, tipi, chi le scrive e chi le legge).
- [x] 2.4 Elencare le utility con input, output e motivo: `call_llm`, `get_video_metadata`, `get_transcript`, `chunk_text`, `render_report`.
- [x] 2.5 Progettare ogni nodo: tipo, `prep`, `exec`, `post`, retry e fallback.
- [x] 2.6 Bozza dello schema dati (utenti, video, report, richieste) e del formato JSON del report.
- [x] 2.7 Disegno dell'architettura a strati: core (PocketFlow), persistenza, CLI, API, web.

Criterio di uscita: design doc completo; nessun codice applicativo ancora scritto.

Risultato: [design.md](design.md), [architecture.md](architecture.md), [phases/02-design.md](phases/02-design.md). Il flow finale differisce da quello del punto 2.2 (cache prima dei metadati, rami `single`/`multi`, `BuildReport` e `SaveReport`): motivi in [design.md, sezione 2.2](design.md#22-differenze-rispetto-alla-roadmap).

### Fase 3: Backend core da riga di comando

- [x] 3.1 Utility: `call_llm` configurabile da `.env`, con test manuale nel blocco `__main__`.
- [x] 3.2 Utility YouTube: estrazione del video\_id, metadati (titolo, descrizione, canale, durata, thumbnail), transcript con lingua preferita e fallback.
- [x] 3.3 Nodi base: `ValidateURL`, `FetchMetadata`, `FetchTranscript`.
- [x] 3.4 Nodo `Summarize` in versione semplice (un solo prompt), per avere subito un flusso end-to-end.
- [x] 3.5 Nodo `RenderReport`: output in Markdown e JSON (e HTML statico come nel tutorial).
- [x] 3.6 `flow.py` e `main.py`: comando `analyze --url <URL> --format md|json|html --lang it`.
- [x] 3.7 Logging e messaggi d'errore chiari per i casi limite della Fase 1.

Criterio di uscita: `python main.py analyze --url ...` produce un report completo per un video di 10-20 minuti.

Stato: implementata e testata ([phases/03-backend-cli.md](phases/03-backend-cli.md)); manca la prova su un video reale, rimandata finché YouTube blocca l'IP. Punto aperto: chiave della YouTube Data API (metadati per ora da oEmbed, senza descrizione).

### Fase 4: Qualità del riassunto e affidabilità del flow

- [x] 4.1 Chunking del transcript per numero di token, con sovrapposizione tra blocchi.
- [x] 4.2 Map-Reduce: `SummarizeChunks` come BatchNode (poi `AsyncParallelBatchNode` per velocità) e `CombineSummary` per la sintesi finale.
- [x] 4.3 Prompt engineering: struttura fissa (sintesi breve, punti chiave, sezioni, conclusioni), output in YAML o JSON validato.
- [x] 4.4 Validazione dell'output in `exec` e retry se il formato non è valido; `exec_fallback` per errori definitivi.
- [x] 4.5 Timestamp per sezione, ricavati dagli offset del transcript.
- [ ] 4.6 Confronto su 5 video di riferimento (brevi, lunghi, lingue diverse) e annotazione di tempi e costi.

Criterio di uscita: un video di 2-3 ore viene riassunto senza errori di contesto; i 5 video di riferimento hanno un riassunto giudicato buono.

Stato: 4.1-4.5 implementati e testati ([phases/04-qualita-map-reduce.md](phases/04-qualita-map-reduce.md)). Un transcript di 3 ore viene riassunto senza errori di contesto (7 blocchi, 29,5 s, $0,082). Il punto 4.6, il confronto sui 5 video di riferimento, aspetta che YouTube sblocchi l'IP.

### Fase 5: Database MySQL, account e storico (ancora da CLI)

- [ ] 5.1 MySQL 8 in Docker Compose con volume persistente e utente applicativo dedicato.
- [ ] 5.2 Schema finale: `users`, `videos` (dati YouTube, unico per video\_id), `reports` (riassunto, modello, lingua, versione del prompt), `user_reports` (storico per utente, data, preferiti).
- [ ] 5.3 Modelli SQLAlchemy e prima migrazione Alembic.
- [ ] 5.4 Livello repository: funzioni per salvare e leggere utenti, video, report e storico.
- [ ] 5.5 Nodi di persistenza nel flow: `CheckCache` all'inizio (azione `cached` o `new`) e `SaveReport` alla fine.
- [ ] 5.6 Comandi CLI: `register`, `login`, `history`, `show <id>`, `analyze` legato all'utente.
- [ ] 5.7 Password con Argon2, configurazione solo da variabili d'ambiente.

Criterio di uscita: da CLI un utente analizza un video, lo ritrova in `history` e lo riapre senza nuove chiamate LLM.

### Fase 6: API web (backend per il frontend)

- [ ] 6.1 Applicazione FastAPI che riusa il core e il livello repository senza duplicare logica.
- [ ] 6.2 Autenticazione: registrazione, login, logout con cookie di sessione; protezione CSRF.
- [ ] 6.3 Endpoint: `POST /analyses`, `GET /analyses/{id}` (stato e report), `GET /history`.
- [ ] 6.4 Elaborazione in background: l'analisi dura minuti, quindi si crea un job con stato (in coda, in corso, completato, errore) e il client lo interroga.
- [ ] 6.5 Limiti: numero di analisi al giorno per utente, durata massima del video.
- [ ] 6.6 Documentazione OpenAPI generata e verificata.

Criterio di uscita: tutto il flusso funziona via API, provato con la pagina `/docs` di FastAPI.

### Fase 7: Frontend web e UX

- [ ] 7.1 Wireframe di 4 pagine: login/registrazione, home con campo URL, report, storico.
- [ ] 7.2 Layout base con Jinja2 e Pico.css, responsive.
- [ ] 7.3 Pagina report: player incorporato o thumbnail, titolo, descrizione espandibile, riassunto con sezioni e timestamp cliccabili.
- [ ] 7.4 Stato di avanzamento durante l'elaborazione (polling con HTMX), messaggi d'errore comprensibili.
- [ ] 7.5 Storico: elenco con thumbnail, titolo, data, ricerca per titolo, apertura del report salvato.
- [ ] 7.6 Rifinitura UX: stati vuoti, caricamento, accessibilità di base (contrasto, label, navigazione da tastiera), copia ed export del riassunto in Markdown.

Criterio di uscita: un utente nuovo si registra, analizza un video e lo ritrova nello storico senza istruzioni.

### Fase 8: Test e qualità

- [ ] 8.1 Unit test delle utility (parsing URL, chunking) e dei nodi, con LLM e YouTube simulati.
- [ ] 8.2 Test d'integrazione del flow completo con risposte LLM registrate.
- [ ] 8.3 Test del database con un MySQL di test in Docker.
- [ ] 8.4 Test delle API (client di FastAPI) e un test end-to-end del frontend (Playwright, facoltativo).
- [ ] 8.5 Ruff, pre-commit, copertura misurata, GitHub Actions a ogni push e pull request.

Criterio di uscita: CI verde, copertura del core sopra il 70%.

### Fase 9: Deploy

- [ ] 9.1 Dockerfile dell'app e `docker-compose.yml` completo (app + MySQL).
- [ ] 9.2 Scelta dell'hosting (es. Render, Railway o una VPS) e di un MySQL gestito.
- [ ] 9.3 Segreti e configurazione di produzione; HTTPS.
- [ ] 9.4 Gestione del blocco di YouTube sugli IP cloud: proxy per il transcript o fallback documentato.
- [ ] 9.5 Monitoraggio minimo: log, healthcheck, limite di spesa sul provider LLM.

Criterio di uscita: demo pubblica raggiungibile da un link nel README.

### Fase 10: Documentazione finale e presentazione

- [ ] 10.1 README finale: cosa fa, GIF della demo, architettura, come avviarlo in locale, link alle fasi.
- [ ] 10.2 Completare `docs/phases/` con decisioni prese, problemi incontrati e cosa hai imparato.
- [ ] 10.3 Release `v1.0` su GitHub con changelog.
- [ ] 10.4 Descrizione del progetto per CV e LinkedIn (3 righe con stack e risultati misurabili).
- [ ] 10.5 Lista dei possibili sviluppi futuri (vedi Fuori scope).

## Struttura della repo come guida alle fasi

La repo racconta il percorso: il README rimanda a una pagina per fase, ogni fase ha un tag git e una milestone GitHub con le sue issue (una per sottofase).

```
youtube-video-analyzer/
├── README.md               # cosa fa, demo, avvio rapido, tabella delle fasi con link
├── docs/
│   ├── design.md           # design doc in stile PocketFlow (Fase 2)
│   ├── architecture.md     # strati e diagrammi Mermaid
│   └── phases/
│       ├── 00-setup.md
│       ├── 01-analisi.md
│       ├── ...
│       └── 10-release.md
├── app/
│   ├── core/               # nodes.py, flow.py (PocketFlow)
│   ├── utils/              # call_llm, youtube, chunking, render
│   ├── db/                 # modelli, repository, migrazioni Alembic
│   ├── cli/                # comandi analyze, history, show, register, login
│   └── web/                # FastAPI, template Jinja2, static
├── tests/
├── docker-compose.yml
├── Dockerfile
├── .env.example
└── pyproject.toml
```

Ogni file `docs/phases/NN-*.md` segue lo stesso schema:

1. Obiettivo della fase.
2. Checklist delle sottofasi (copiata da questa roadmap).
3. Decisioni prese e alternative scartate.
4. Problemi incontrati e come sono stati risolti.
5. Cosa ho imparato (in particolare su PocketFlow).
6. Come provare il risultato (comandi) e tag git di riferimento.

## Descrizione della repo GitHub

Il campo "About" di GitHub accetta al massimo 350 caratteri. Versione in inglese, consigliata per un progetto da CV:

> Turn any YouTube video into a clear, structured report: preview, title, description and full summary. Built step by step with PocketFlow (LLM workflows), Python, MySQL and FastAPI. Users keep a history of analyzed videos. The repo documents every phase, from analysis to deploy.

Versione in italiano:

> Trasforma un video YouTube in un report chiaro: anteprima, titolo, descrizione e riassunto completo. Costruito passo dopo passo con PocketFlow, Python, MySQL e FastAPI, con storico dei video per ogni utente. La repo documenta ogni fase, dall'analisi al deploy.

Topic suggeriti: `pocketflow`, `llm`, `youtube`, `summarization`, `python`, `fastapi`, `mysql`, `portfolio-project`.
