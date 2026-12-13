# Design doc: YouTube-video-explained

Struttura secondo la guida ["Agentic Coding"](https://the-pocket.github.io/PocketFlow/guide.html) di PocketFlow: requisiti, flow, utility, dati, nodi. Scritto nella Fase 2, prima del codice applicativo. L'architettura a strati e lo schema del database sono in [architecture.md](architecture.md).

## 1. Requisiti

Dettaglio completo in [phases/01-analisi.md](phases/01-analisi.md). In sintesi:

- **Input**: URL di un video YouTube (watch, youtu.be, shorts, live, embed, anche da mobile) e lingua del riassunto, `it` (default) o `en`.
- **Output**: un report JSON canonico con metadati del video (titolo, canale, durata, data, descrizione, thumbnail) e riassunto (sintesi, punti chiave, sezioni con timestamp reali, conclusioni), reso in Markdown o HTML.
- **Vincoli**:
  - video fino a 3 ore;
  - al massimo $0,10 e 3 minuti per un video di 3 ore, e al massimo 60 secondi per un video di 20 minuti;
  - una sola richiesta di transcript a YouTube per video, poi il transcript si salva (RNF-11);
  - output interamente nella lingua scelta (RNF-12).
- **Cache**: un report è identificato da `(video_id, lingua, versione del prompt)` e non si rielabora.
- **Errori**: ogni caso limite produce un messaggio comprensibile, mai un traceback.

**Perché un flow e non un agente.** I passi sono sempre gli stessi e in ordine noto, quindi un flow deterministico è più economico, prevedibile e testabile di un agente che decide da solo. L'LLM serve solo a riassumere.

## 2. Flow

### 2.1 Diagramma

```mermaid
flowchart TD
    validate[ValidateURL] --> cache{CheckCache}
    cache -- cached --> save[SaveReport]
    cache -- new --> meta[FetchMetadata]
    meta --> transcript[FetchTranscript]
    transcript --> chunk{ChunkTranscript}
    chunk -- single --> whole[SummarizeWhole]
    chunk -- multi --> map

    subgraph map [Map-Reduce]
        chunks["SummarizeChunks<br/>(BatchNode, poi AsyncParallelBatchNode)"] --> combine[CombineSummary]
    end

    whole --> build[BuildReport]
    combine --> build
    build --> save
    save --> render[RenderReport]
```

Le azioni restituite da `post` decidono i rami:

- `CheckCache` restituisce `cached` se il report esiste già (nessuna chiamata a YouTube né all'LLM), altrimenti `new`.
- `ChunkTranscript` restituisce `single` se il transcript sta in un solo blocco (video fino a circa 28 minuti con i parametri di default), altrimenti `multi`.

Tutti gli altri passaggi usano l'azione `default`. Gli errori definitivi non sono rami del flow, ma eccezioni (sezione 6).

### 2.2 Differenze rispetto alla roadmap

La roadmap (punto 2.2) proponeva `ValidateURL → FetchMetadata → FetchTranscript → ChunkTranscript → SummarizeChunks → CombineSummary → RenderReport` con un ramo `cached`. Le modifiche:

| Modifica | Motivo |
| --- | --- |
| `CheckCache` subito dopo `ValidateURL`, prima dei metadati | Un report in cache non deve costare né richieste a YouTube (RNF-11) né tempo (RNF-2: ≤ 1 s). |
| Ramo `single` con `SummarizeWhole` | Con `gpt-5.4-mini` un video breve sta in un'unica chiamata: il Map-Reduce aggiungerebbe una seconda chiamata inutile. È anche il nodo "Summarize semplice" della Fase 3.4: la Fase 3 implementa solo questo ramo, la Fase 4 aggiunge `multi`. |
| `BuildReport` separato da `RenderReport` | Il JSON canonico si costruisce una volta e si salva; Markdown e HTML si generano dal JSON, anche per i report in cache. |
| `SaveReport` presente fin dal design | Nella Fase 3 salva su file, nella Fase 5 su MySQL: il flow non cambia, cambia lo store passato al nodo. |

### 2.3 Cosa si implementa in quale fase

| Fase | Nodi e rami |
| --- | --- |
| 3 | `ValidateURL`, `CheckCache` e `SaveReport` con store su file JSON, `FetchMetadata`, `FetchTranscript`, `ChunkTranscript` (restituisce sempre `single`), `SummarizeWhole`, `BuildReport`, `RenderReport` |
| 4 | Ramo `multi`: `ChunkTranscript` completo, `SummarizeChunks` (prima `BatchNode`, poi `AsyncParallelBatchNode`), `CombineSummary`; validazione e retry dell'output |
| 5 | Store MySQL al posto di quello su file; `SaveReport` registra anche lo storico dell'utente |
| 6 | Il flow gira in un job in background, avviato dall'API |

## 3. Utility

Funzioni esterne al framework, ognuna con un compito e testabile da sola. I nodi le chiamano solo da `exec`, tranne gli store, che si leggono in `prep` e si scrivono in `post`.

| Utility | File | Input → output | Perché |
| --- | --- | --- | --- |
| `call_llm(prompt, system=None)` | `app/utils/call_llm.py` (esiste) | testo → testo | Chiamata semplice, test manuali |
| `call_llm_structured(prompt, schema, system=None)` | `app/utils/call_llm.py` | testo + modello Pydantic → `(oggetto validato, Usage)` | Output strutturato con `responses.parse(text_format=...)`: niente parsing di YAML. Restituisce token e costo per i metadati del report (RNF-3) |
| `parse_video_url(url)` | `app/utils/youtube.py` | URL → `video_id` | Controlla dominio e ID (RF-1, RF-2, RF-3). Solleva `InvalidURL` o `UnsupportedURL` |
| `get_video_metadata(video_id)` | `app/utils/youtube.py` | `video_id` → `VideoInfo` | YouTube Data API v3, `videos.list` con `snippet`, `contentDetails`, `status`. Una sola chiamata dà descrizione, durata, canale, data, stato live e restrizioni di età: i controlli avvengono **prima** di chiedere il transcript |
| `fetch_transcript(video_id, preferred=("it", "en"))` | `app/utils/youtube.py` | `video_id` → `Transcript` (segmenti con `start`, `duration`, `text`) | `youtube-transcript-api` 1.x. La lingua parlata è quella della traccia generata automaticamente: si prende la traccia manuale in quella lingua, altrimenti quella generata; senza traccia generata, si sceglie per lingua preferita (Fase 4: una traccia manuale in `it` può essere una traduzione della community) |
| `estimate_tokens(text)` | `app/utils/chunking.py` | testo → int | Stima con 4,8 caratteri per token (misurato nella Fase 1); nessuna dipendenza da tokenizer |
| `chunk_transcript(segments, max_tokens, overlap_seconds)` | `app/utils/chunking.py` | segmenti → `list[Chunk]` | Divide ai confini dei segmenti, mai a metà frase; ogni blocco conosce i suoi secondi di inizio e fine |
| `format_for_llm(segments)` | `app/utils/chunking.py` | segmenti → testo con marcatori `[m:ss]` | Inserisce un marcatore circa ogni 30 secondi: il modello cita un marcatore invece di inventare un tempo |
| `format_timestamp(seconds)` | `app/utils/chunking.py` | int → `"m:ss"` o `"h:mm:ss"` | Il modello aveva scritto `[102:00]`: la formattazione dei tempi la fa il codice |
| `has_foreign_script(text)` | `app/utils/language.py` | testo → bool | Controllo di RNF-12: trova caratteri cirillici, greci, CJK e simili in un testo che dovrebbe essere in italiano o inglese |
| `render_report(report, fmt)` | `app/utils/render.py` | report + `md` o `html` → stringa | Template Jinja2, riusati poi dal frontend (Fase 7) |
| `TranscriptStore`, `ReportStore` | `app/db/stores.py` | interfacce `get`/`save` | Fase 3: file JSON in `data/`; Fase 5: MySQL. I nodi ricevono lo store nel costruttore, così nei test si passa uno store finto |

**Metadati: YouTube Data API v3 invece di `yt-dlp`.** Decisione aperta nella Fase 1, presa qui.

> **Punto aperto (Fase 3).** La chiave `YOUTUBE_API_KEY` verrà creata in futuro. Fino ad allora l'app usa solo la modalità ridotta: titolo, canale e thumbnail da oEmbed, durata dal transcript e nessuna descrizione. Il controllo della durata avviene quindi dopo aver scaricato il transcript, non prima. Quando arriverà la chiave basterà aggiungere la Data API in `get_video_metadata`: il flow non cambia.


| Criterio | YouTube Data API v3 | `yt-dlp` |
| --- | --- | --- |
| Descrizione, durata, canale, data | Sì | Sì |
| Stato live, restrizioni di età | Sì (`liveBroadcastContent`, `contentRating.ytRating`) | Sì, ma in formati meno stabili |
| Blocco degli IP cloud | No: è un'API ufficiale con chiave | Sì: fa scraping come il transcript, quindi ha lo stesso rischio della Fase 9 |
| Costo | Gratis: 10.000 unità al giorno, `videos.list` costa 1 unità | Gratis |
| Svantaggi | Serve una chiave Google Cloud (`YOUTUBE_API_KEY`) | Dipendenza pesante, aggiornata spesso, più lenta |

Si sceglie la Data API. Un video privato o inesistente non compare nella risposta (`items` vuoto): i due casi non si distinguono, quindi il messaggio è unico. Se la chiave manca, `get_video_metadata` ripiega su oEmbed (titolo, canale, thumbnail) e la durata si ricava dal transcript: è una modalità ridotta per lo sviluppo, senza descrizione.

## 4. Dati

### 4.1 Shared store

Il dizionario `shared` è il contratto tra i nodi. Ogni chiave ha un solo nodo che la scrive.

```python
shared = {
    # Input, dalla CLI o dal servizio web
    "request": {"url": str, "language": "it" | "en", "user_id": int | None,
                "format": "md" | "html" | "json"},
    # ValidateURL
    "video_id": str,
    # CheckCache
    "from_cache": bool,
    # FetchMetadata: id, url, title, channel, description, duration_seconds,
    # published_at, thumbnail_url
    "video": VideoInfo,
    # FetchTranscript: video_id, language_code, is_generated, segments=[{start, duration, text}]
    "transcript": Transcript,
    # ChunkTranscript: index, start_seconds, end_seconds, text, markers, tokens
    "chunks": list[Chunk],
    # SummarizeChunks (solo ramo multi)
    "chunk_notes": list[ChunkNotes],
    # SummarizeWhole o CombineSummary
    "summary": Summary,
    # sommato dai nodi LLM: calls, input_tokens, output_tokens, cost_usd
    "usage": Usage,
    # BuildReport, oppure CheckCache se in cache: JSON canonico
    "report": dict,
    # SaveReport
    "report_id": str,
    # RenderReport: Markdown, HTML o JSON serializzato
    "output": str,
}
```

| Chiave | Scritta da | Letta da |
| --- | --- | --- |
| `request` | chiamante | `ValidateURL`, `CheckCache`, `SummarizeWhole`, `SummarizeChunks`, `CombineSummary`, `BuildReport`, `SaveReport`, `RenderReport` |
| `video_id` | `ValidateURL` | `CheckCache`, `FetchMetadata`, `FetchTranscript` |
| `from_cache` | `CheckCache` | `SaveReport` |
| `video` | `FetchMetadata` | `FetchTranscript` (durata, se manca nei metadati), `SummarizeWhole`, `SummarizeChunks`, `CombineSummary` (titolo come contesto), `BuildReport` |
| `transcript` | `FetchTranscript` | `ChunkTranscript`, `BuildReport` (lingua, sottotitoli automatici) |
| `chunks` | `ChunkTranscript` | `SummarizeWhole`, `SummarizeChunks` |
| `chunk_notes` | `SummarizeChunks` | `CombineSummary` |
| `summary` | `SummarizeWhole`, `CombineSummary` | `BuildReport` |
| `usage` | nodi LLM (sommano) | `BuildReport` |
| `report` | `BuildReport`, `CheckCache` | `SaveReport`, `RenderReport` |
| `report_id` | `SaveReport` | chiamante (storico, URL del report) |
| `output` | `RenderReport` | chiamante |

I tipi (`VideoInfo`, `Transcript`, `Chunk`, `ChunkNotes`, `Summary`, `Usage`) sono modelli Pydantic in `app/core/schemas.py`: gli stessi modelli validano l'output dell'LLM e generano il JSON del report.

### 4.2 Output dell'LLM

L'LLM restituisce solo il contenuto; dati del video, tempi formattati e link li aggiunge il codice.

```python
class Section(BaseModel):
    title: str
    start_seconds: int  # uno dei marcatori [m:ss] presenti nel testo ricevuto
    content: str  # 2-5 frasi


class ChunkNotes(BaseModel):  # ramo multi, un blocco
    sections: list[Section]  # 1-3 per blocco
    key_facts: list[str]  # numeri, nomi, risultati del blocco


class Summary(BaseModel):  # SummarizeWhole e CombineSummary
    tldr: str  # 3-5 frasi
    key_points: list[str]  # 5-7 (fino a 10 sopra l'ora)
    sections: list[Section]  # circa 1 ogni 5-10 minuti, massimo 15
    conclusions: str  # 2-3 frasi
```

### 4.3 Report (JSON canonico)

Formato fissato nella [Fase 1](phases/01-analisi.md#7-formato-del-report-15), senza cambiamenti:
- `video` contiene i metadati;
- `summary` contiene la lingua più il modello `Summary`;
- `meta` contiene la lingua e il tipo del transcript, il modello, `prompt_version`, i token, il costo e `created_at`.

### 4.4 Parametri (da `.env`, con default)

| Variabile | Default | Uso |
| --- | --- | --- |
| `LLM_MODEL` | `gpt-5.4-mini` | Modello |
| `LLM_REASONING_EFFORT` | `low` | Effort di ragionamento |
| `YOUTUBE_API_KEY` | nessuno | Data API; senza chiave, modalità ridotta |
| `MAX_VIDEO_SECONDS` | `10800` | Durata massima, 3 ore (RNF-4) |
| `CHUNK_MAX_TOKENS` | `6000` | Circa 28 minuti di parlato per blocco |
| `CHUNK_OVERLAP_SECONDS` | `30` | Sovrapposizione tra blocchi, per non tagliare un argomento |
| `MAP_CONCURRENCY` | `4` | Blocchi riassunti in parallelo; `1` = `BatchNode` sequenziale |
| `DATA_DIR` | `data/` | Store su file della Fase 3 (escluso da git) |

**Stima per un video di 3 ore.** Circa 38.000 token, quindi 7 blocchi:

- map: 7 chiamate, circa 45.000 token in input e circa 4.000 in output;
- reduce: 1 chiamata, circa 6.000 token in input e circa 2.000 in output;
- totale: circa $0,07 con i prezzi di `gpt-5.4-mini`, sotto il limite di $0,10 (RNF-3).

Con le 7 chiamate in parallelo, il tempo resta vicino a quello di una chiamata singola più quello della riduzione, cioè sotto il minuto (RNF-1).

**Misura reale (Fase 4).** Transcript sintetico di 3 ore (183.702 caratteri): 7 blocchi, 52.486 token in input e 9.423 in output, $0,082, 29,5 secondi con `MAP_CONCURRENCY=4`. La stima era corretta per i token; il costo è un po' più alto perché l'output delle note è più lungo del previsto.

## 5. Nodi

| Nodo | Tipo | `prep` legge | `exec` fa | `post` scrive e restituisce | Retry | Fallback |
| --- | --- | --- | --- | --- | --- | --- |
| `ValidateURL` | Node | `request.url` | `parse_video_url` | `video_id` → `default` | nessuno (`max_retries=1`): l'errore è definitivo | eccezione `InvalidURL` o `UnsupportedURL` |
| `CheckCache` | Node | `video_id`, `request.language`, `PROMPT_VERSION` | `report_store.get(...)` | se trovato: `report`, `from_cache=True` → `cached`; altrimenti `from_cache=False` → `new` | 2 tentativi, `wait=1` | se lo store non risponde: `new` (si rielabora, non si blocca l'utente) |
| `FetchMetadata` | Node | `video_id` | `get_video_metadata`; gli errori definitivi tornano come valore (vedi 6.2) | `video` → `default`; solleva `VideoNotFound`, `LiveInProgress`, `AgeRestricted`, `VideoTooLong` | 3 tentativi, `wait=2` (rete) | `YouTubeUnavailable` |
| `FetchTranscript` | Node | `video_id`; transcript già salvato da `transcript_store` | se c'è nello store lo restituisce senza rete; altrimenti `fetch_transcript` | `transcript` (e salvataggio nello store se nuovo); controlla la durata se i metadati non l'avevano → `default`; solleva `NoTranscript`, `YouTubeBlocked`, `VideoTooLong` | 2 tentativi, `wait=5`, **solo** per errori di rete: `IpBlocked`/`RequestBlocked` tornano come valore, senza retry (RNF-11) | `YouTubeUnavailable` |
| `ChunkTranscript` | Node | `transcript.segments`, parametri dei blocchi | `chunk_transcript` + `format_for_llm` | `chunks` → `single` se 1 blocco, `multi` se di più | nessuno (codice puro) | nessuno |
| `SummarizeWhole` | Node | `chunks[0]`, `video` (titolo, canale), `request.language` | `call_llm_structured(..., Summary)`, poi validazione: numeri di punti e sezioni, `start_seconds` tra i marcatori presenti (altrimenti si arrotonda al più vicino), `has_foreign_script` | `summary`, somma `usage` → `default` | 3 tentativi, `wait=5`: un output non valido solleva un'eccezione e si riprova | `SummaryFailed`: nessun report parziale |
| `SummarizeChunks` / `SummarizeChunksParallel` | BatchNode se `MAP_CONCURRENCY=1`, altrimenti AsyncParallelBatchNode con un semaforo | una voce per blocco: prompt con parte, intervallo, titolo; lingua | `call_llm_structured` / `acall_llm_structured(..., ChunkNotes)` + `validate_notes`: 1-6 sezioni, niente campi vuoti, alfabeto, `start_seconds` portato sui marcatori del blocco | `chunk_notes` in ordine di blocco, somma `usage` → `default` | 3 tentativi per blocco, `wait=5` | `SummaryFailed` |
| `CombineSummary` | Node | `chunks`, `chunk_notes`, `video`, `request.language`, durata | `call_llm_structured(..., Summary)`: unisce le sezioni vicine sullo stesso argomento e scrive sintesi, punti chiave e conclusioni; `validate_summary` con i marcatori = inizi delle sezioni delle note, poi `check_coverage`: almeno una sezione in ogni blocco | `summary`, somma `usage` → `default` | 3 tentativi, `wait=5` | `SummaryFailed` |
| `BuildReport` | Node | `video`, `transcript`, `summary`, `usage`, `request.language` | compone il JSON canonico e lo valida con Pydantic | `report` → `default` | nessuno | nessuno |
| `SaveReport` | Node | `report`, `from_cache`, `request.user_id` | se nuovo: `report_store.save`; poi, se c'è un utente, voce di storico (Fase 5) | `report_id` → `default` | 2 tentativi, `wait=1` | registra l'errore e continua: l'utente riceve comunque il report |
| `RenderReport` | Node | `report`, `request.format` | `render_report` | `output` → fine del flow | nessuno | nessuno |

**Prompt.** Stanno in `app/core/prompts.py` con una costante `PROMPT_VERSION` (`v1`, `v2`, ...). La costante entra nella chiave della cache: migliorare un prompt crea nuovi report senza cancellare i vecchi. Le regole sono quelle della [Fase 1](phases/01-analisi.md#7-formato-del-report-15):
- sezioni per argomento;
- dati concreti;
- niente parti promozionali;
- fedeltà al transcript;
- lingua richiesta, con i termini tecnici nella forma originale.

Il testo dei prompt (Fase 4.3): `SYSTEM`, `SUMMARIZE_WHOLE`, `SUMMARIZE_LOW_SPEECH`, `SUMMARIZE_CHUNK` e `COMBINE`, versione `v2`.

## 6. Errori e affidabilità

### 6.1 Errori definitivi e temporanei

| Tipo | Esempi | Strategia in PocketFlow |
| --- | --- | --- |
| **Temporaneo** | timeout di rete, errore 5xx, risposta LLM incompleta o non valida | eccezione in `exec`: PocketFlow riprova (`max_retries`, `wait`); dopo l'ultimo tentativo `exec_fallback` solleva un errore di dominio "riprova più tardi" |
| **Definitivo** | URL non valido, video privato, live, troppo lungo, senza sottotitoli, IP bloccato | nessun retry: `exec` restituisce il problema come valore (`Failure(code)`) e `post` solleva l'errore di dominio |

Il punto delicato: PocketFlow ritenta **qualsiasi** eccezione sollevata in `exec`. Se `FetchTranscript` sollevasse `IpBlocked` dentro `exec`, il nodo rifarebbe la richiesta a YouTube, cioè proprio ciò che RNF-11 vieta. Per questo gli errori definitivi escono da `exec` come valore, non come eccezione.

### 6.2 Errori di dominio

Gerarchia in `app/core/errors.py`: `AnalysisError(code, retryable)`, con un messaggio in italiano e uno in inglese per ogni codice. La CLI e l'API mostrano il messaggio nella lingua della richiesta, senza traceback (RNF-6).

| Codice | Quando | Rilevato da | Messaggio (it) |
| --- | --- | --- | --- |
| `invalid_url` | dominio non YouTube, ID assente o malformato | `parse_video_url` | "Il link non sembra un video YouTube." |
| `unsupported_url` | playlist, canale | `parse_video_url` | "Le playlist e i canali non sono supportati: incolla il link di un singolo video." |
| `video_not_found` | Data API: `items` vuoto; transcript: `VideoUnavailable` | `FetchMetadata`, `FetchTranscript` | "Video non trovato: potrebbe essere stato rimosso o essere privato." |
| `video_unplayable` | `liveBroadcastContent` = `live` o `upcoming` (Data API); transcript: `VideoUnplayable` | `FetchMetadata`, `FetchTranscript` | "Il video non è riproducibile (per esempio una diretta in corso): riprova più tardi." Nella Fase 3 il codice si chiamava `live_in_progress`: rinominato perché `VideoUnplayable` copre anche altri casi oltre alle dirette. |
| `age_restricted` | `contentRating.ytRating` = `ytAgeRestricted`; transcript: `AgeRestricted` | `FetchMetadata`, `FetchTranscript` | "Il video ha restrizioni di età e non è accessibile." |
| `video_too_long` | durata > `MAX_VIDEO_SECONDS` | `FetchMetadata` (o `FetchTranscript` in modalità ridotta) | "Il video dura più di 3 ore, il limite attuale." |
| `no_transcript` | `TranscriptsDisabled`, nessun transcript in nessuna lingua | `FetchTranscript` | "Il video non ha sottotitoli, quindi non si può riassumere." |
| `youtube_blocked` | `IpBlocked`, `RequestBlocked` | `FetchTranscript` | "YouTube non risponde in questo momento, riprova tra qualche minuto." |
| `youtube_unavailable` | errori di rete dopo i retry | `exec_fallback` dei nodi YouTube | "YouTube non è raggiungibile, riprova più tardi." |
| `summary_failed` | output dell'LLM non valido o errori dell'API dopo i retry | `exec_fallback` dei nodi LLM | "Il riassunto non è riuscito, riprova." |

Gli altri casi limite della [Fase 1](phases/01-analisi.md#6-casi-limite-14) non sono errori:

| Caso | Gestione |
| --- | --- |
| Sottotitoli solo in un'altra lingua | `fetch_transcript` usa il primo transcript disponibile; il riassunto resta nella lingua richiesta. |
| Solo sottotitoli automatici | Accettati; `BuildReport` riporta `transcript_auto_generated: true` e il report mostra un avviso. |
| Poco parlato (meno di 150 parole) | `SummarizeWhole` chiede solo la sintesi; il report riporta un avviso. |
| Parole in un'altra lingua nel riassunto | `has_foreign_script` fallisce la validazione in `exec`: il nodo ritenta; dopo l'ultimo tentativo si arriva a `summary_failed`. |
| Stesso video chiesto due volte in contemporanea | Fuori dal flow: il servizio web, prima di creare un job, cerca un job `queued` o `running` con lo stesso `(youtube_id, language)` e restituisce quello ([architecture.md, sezione 2.2](architecture.md#22-analisi-via-web-fase-6)). |

### 6.3 Test senza rete

Ogni utility esterna (`call_llm_structured`, `get_video_metadata`, `fetch_transcript`) ha un sostituto finto nei test. I transcript di prova sono file JSON salvati, così test e sviluppo non fanno richieste a YouTube (RNF-10, RNF-11). Gli store si passano ai nodi nel costruttore (`create_flow(report_store=..., transcript_store=...)`), quindi nei test si usano store in memoria.

## 7. Differenze tra design e implementazione (Fase 3)

| Punto | Design | Implementazione | Motivo |
| --- | --- | --- | --- |
| Metadati | YouTube Data API v3 | Solo oEmbed (modalità ridotta) | Chiave non ancora creata: punto aperto |
| Codice d'errore per i video non riproducibili | `live_in_progress` | `video_unplayable` | `VideoUnplayable` non riguarda solo le dirette |
| Posizione di schemi ed errori | `app/core` | `app/core/schemas.py` e `app/core/errors.py`, importati anche dalle utility | Sono modelli di dati senza PocketFlow: tenerli in un solo posto evita duplicati. La regola "le utility non importano PocketFlow" resta rispettata |
| Modelli per l'output dell'LLM | vincoli sul numero di elementi nello schema | nessun vincolo nello schema; controlli in `validate_summary` | Lo schema strutturato di OpenAI non accetta tutti i vincoli di Pydantic; un controllo nel codice produce un errore leggibile e un retry |
| Funzioni per i timestamp | `format_for_llm` restituisce il testo | restituisce testo **e** secondi dei marcatori; in più `snap_to_marker` | Servono a validare e correggere `start_seconds` |

## 8. Differenze tra design e implementazione (Fase 4)

| Punto | Design | Implementazione | Motivo |
| --- | --- | --- | --- |
| Tipo di flow | `Flow` | `AsyncFlow`; il servizio ha `analyze_async`, e `analyze` lo avvolge con `asyncio.run` | `AsyncParallelBatchNode` gira solo dentro un `AsyncFlow`. I nodi sincroni restano uguali: `AsyncFlow` li esegue così come sono. FastAPI (Fase 6) chiamerà direttamente `analyze_async` |
| Map | prima `BatchNode`, poi `AsyncParallelBatchNode` | entrambi, scelti da `MAP_CONCURRENCY` | Il nodo sequenziale resta utile per confronto e per limiti di rate bassi. Con 6 blocchi il Map passa da circa 53 a circa 12 secondi |
| Concorrenza | nessun limite | `asyncio.Semaphore(MAP_CONCURRENCY)` creato in `prep_async` | `asyncio.gather` lancerebbe tutte le chiamate insieme; il semaforo appartiene al loop in esecuzione, quindi si crea a ogni run |
| Numero di sezioni chiesto | fino a 15 | il prompt chiede al massimo 12, il validatore accetta fino a 15 | Chiedendo "15" il modello ne ha scritte 17: con margine non serve un retry |
| Note per blocco | 1-4 sezioni | il prompt chiede 1-4, il validatore accetta 1-6 | Le note sono un passaggio intermedio: un retry per 5 sezioni costa senza migliorare il report |
| Copertura del video | non prevista | `check_coverage`: ogni blocco deve contenere l'inizio di almeno una sezione | In una prova reale l'ultima sezione iniziava a 1:47:45 di un video di 2:30:00: l'ultima parte era sparita dal report |
| Scelta del transcript | preferisce le tracce manuali | lingua parlata = lingua della traccia generata | Un video inglese con sottotitoli `it` della community veniva riassunto dalla traduzione |
| Sovrapposizione | 30 secondi fissi | circa 30 secondi, al massimo un quarto del limite di token | Il numero di blocchi tiene conto della sovrapposizione, così i blocchi sono bilanciati e non resta una coda minuscola |
