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
