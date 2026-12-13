# Architettura

Strati, dipendenze e schema dei dati. Il flow PocketFlow e i suoi nodi sono descritti in [design.md](design.md).

## 1. Strati

```mermaid
flowchart TB
    subgraph interfaces [Interfacce]
        cli["CLI<br/>app/cli"]
        web["API e pagine web<br/>app/web (FastAPI, Jinja2, HTMX)"]
    end

    subgraph services [Servizi]
        analysis["analyze(url, language, user)<br/>app/services/analysis.py"]
        accounts["register, login, history<br/>app/services/accounts.py"]
    end

    subgraph core [Core PocketFlow]
        flow["create_flow()<br/>app/core/flow.py"]
        nodes["nodi, prompt, schemi, errori<br/>app/core"]
    end

    subgraph utils [Utility]
        u["call_llm, youtube, chunking,<br/>language, render<br/>app/utils"]
    end

    subgraph persistence [Persistenza]
        stores["TranscriptStore, ReportStore<br/>repository utenti e storico<br/>app/db"]
    end

    subgraph external [Servizi esterni]
        openai[(OpenAI)]
        yt[(YouTube Data API<br/>e transcript)]
        mysql[(MySQL 8)]
    end

    cli --> analysis
    cli --> accounts
    web --> analysis
    web --> accounts
    analysis --> flow
    accounts --> stores
    flow --> nodes
    nodes --> u
    nodes --> stores
    u --> openai
    u --> yt
    stores --> mysql
```

| Strato | Cartella | Responsabilità | Può usare |
| --- | --- | --- | --- |
| Interfacce | `app/cli`, `app/web` | Leggere l'input, mostrare l'output e i messaggi d'errore | Servizi |
| Servizi | `app/services` | Un caso d'uso completo: prepara lo shared store, crea il flow con gli store giusti, lo esegue e traduce gli errori | Core, persistenza |
| Core | `app/core` | Flow, nodi, prompt, schemi Pydantic, errori di dominio | Utility, interfacce degli store |
| Utility | `app/utils` | Una funzione per ogni servizio esterno o calcolo | Librerie esterne |
| Persistenza | `app/db` | Store e repository; modelli SQLAlchemy e migrazioni Alembic (Fase 5) | MySQL |

**Regole di dipendenza**

1. Le dipendenze vanno solo verso il basso: il core non importa FastAPI né la CLI; le utility non importano PocketFlow.
2. CLI e web chiamano gli stessi servizi: nessuna logica duplicata (roadmap, punto 6.1).
3. I nodi non creano connessioni: ricevono gli store nel costruttore. Nella Fase 3 lo store è su file, nella Fase 5 è MySQL; nei test è in memoria.
4. La configurazione si legge in un solo punto (`app/config.py`) dalle variabili d'ambiente (RNF-8, RNF-9).

**Struttura delle cartelle prevista**

```
app/
├── config.py              # impostazioni da .env (Fase 3)
├── core/
│   ├── flow.py            # create_flow(report_store, transcript_store)
│   ├── nodes.py
│   ├── prompts.py         # PROMPT_VERSION e testi dei prompt
│   ├── schemas.py         # VideoInfo, Transcript, Chunk, Summary, Report...
│   └── errors.py          # AnalysisError e codici
├── utils/
│   ├── call_llm.py        # esiste (Fase 0)
│   ├── youtube.py
│   ├── chunking.py
│   ├── language.py
│   ├── render.py
│   └── templates/         # report.md.j2, report.html.j2
├── db/
│   ├── stores.py          # interfacce + store su file (Fase 3)
│   ├── models.py          # SQLAlchemy (Fase 5)
│   ├── repositories.py    # (Fase 5)
│   └── migrations/        # Alembic (Fase 5)
├── services/
│   ├── analysis.py
│   └── accounts.py        # (Fase 5)
├── cli/
│   └── main.py            # analyze, history, show, register, login
└── web/                   # (Fasi 6-7)
```

## 2. Sequenze principali

### 2.1 Analisi da CLI (Fasi 3-5)

```mermaid
sequenceDiagram
    actor U as Utente
    participant C as CLI
    participant S as analysis.analyze
    participant F as Flow
    participant Y as YouTube
    participant L as OpenAI
    participant D as Store

    U->>C: analyze --url ... --lang it
    C->>S: analyze(url, "it", user)
    S->>F: run(shared)
    F->>D: CheckCache
    alt report in cache
        D-->>F: report
    else nuovo
        F->>Y: metadati (Data API)
        F->>D: transcript salvato?
        opt non salvato
            F->>Y: transcript (una sola richiesta)
            F->>D: salva transcript
        end
        F->>L: riassunto (1 chiamata, o N+1 nel ramo multi)
        F->>D: salva report
    end
    F->>D: voce di storico (Fase 5)
    F-->>S: shared["output"]
    S-->>C: report reso, oppure AnalysisError
    C-->>U: file Markdown, HTML o JSON, oppure messaggio d'errore
```

### 2.2 Analisi via web (Fase 6)

Un'analisi nuova dura da 10 secondi a circa un minuto, quindi l'API non tiene aperta la richiesta: crea un job e il browser ne interroga lo stato.

```mermaid
sequenceDiagram
    actor U as Browser
    participant A as FastAPI
    participant J as Worker in background
    participant S as analysis.analyze
    participant D as MySQL

    U->>A: POST /analyses {url, language}
    A->>D: report in cache?
    alt in cache
        A->>D: voce di storico
        A-->>U: 200, report_id
    else job già in corso per lo stesso video e lingua
        A-->>U: 202, job_id esistente
    else nuovo
        A->>D: crea job (queued), controlla il limite giornaliero (RNF-7)
        A-->>U: 202, job_id
        A->>J: avvia il job
        J->>S: analyze(...)
        S-->>J: report o errore
        J->>D: job done (report_id) o error (codice)
        loop polling HTMX ogni 2 secondi
            U->>A: GET /analyses/{job_id}
            A-->>U: stato, poi il report
        end
    end
```

Per l'MVP il worker è un `BackgroundTasks` di FastAPI nello stesso processo. Se servirà, nella Fase 9 si passerà a una coda vera (per esempio `arq` con Redis), senza cambiare i servizi.

## 3. Schema dei dati (bozza, Fase 2.6)

Diventa definitivo nella Fase 5, con modelli SQLAlchemy e una migrazione Alembic. Rispetto alla roadmap (punto 5.2) ci sono due tabelle in più:
- `transcripts`, per RNF-11: il transcript si scarica una volta e si riusa per altre lingue e versioni del prompt;
- `analysis_jobs`, per la Fase 6.

```mermaid
erDiagram
    users ||--o{ user_reports : "ha nello storico"
    reports ||--o{ user_reports : "compare in"
    videos ||--o{ transcripts : "ha"
    videos ||--o{ reports : "ha"
    users ||--o{ analysis_jobs : "avvia"
    reports |o--o{ analysis_jobs : "produce"

    users {
        bigint id PK
        varchar email UK
        varchar password_hash "Argon2"
        datetime created_at
    }
    videos {
        bigint id PK
        char youtube_id UK "11 caratteri"
        varchar title
        varchar channel
        text description
        int duration_seconds
        datetime published_at
        varchar thumbnail_url
        datetime fetched_at
    }
    transcripts {
        bigint id PK
        bigint video_id FK
        varchar language_code
        boolean is_generated
        json segments "start, duration, text"
        datetime fetched_at
    }
    reports {
        bigint id PK
        bigint video_id FK
        char language "it o en"
        varchar prompt_version
        varchar model
        json report "JSON canonico"
        int input_tokens
        int output_tokens
        decimal cost_usd
        datetime created_at
    }
    user_reports {
        bigint id PK
        bigint user_id FK
        bigint report_id FK
        datetime requested_at
        boolean is_favorite
    }
    analysis_jobs {
        char id PK "UUID"
        bigint user_id FK
        char youtube_id
        char language
        varchar status "queued, running, done, error"
        varchar error_code
        bigint report_id FK "nullable"
        datetime created_at
        datetime updated_at
    }
```

| Tabella | Vincoli e indici | Note |
| --- | --- | --- |
| `users` | `UNIQUE(email)` | Solo email e hash della password (RNF-8). |
| `videos` | `UNIQUE(youtube_id)` | Metadati della Data API, aggiornabili. |
| `transcripts` | `UNIQUE(video_id, language_code, is_generated)` | `segments` in JSON: il transcript serve solo intero, non si interroga riga per riga. |
| `reports` | `UNIQUE(video_id, language, prompt_version)` | È la chiave della cache (RF-12). Il report è un documento JSON; token e costo stanno anche in colonne per statistiche e limiti. |
| `user_reports` | `UNIQUE(user_id, report_id)`, indice `(user_id, requested_at)` | Una voce per coppia utente-report: una nuova richiesta aggiorna `requested_at`. Eliminare dallo storico (RF-13) cancella la voce, non il report. La ricerca per titolo passa da `reports` e `videos`. |
| `analysis_jobs` | indici `(user_id, created_at)` e `(youtube_id, language, status)` | Il limite giornaliero (RNF-7) conta i job nuovi dell'utente nelle ultime 24 ore; i report presi dalla cache non creano job. Il secondo indice trova un job già in corso per lo stesso video, così due richieste contemporanee non lo elaborano due volte. |

**Perché JSON nel database e non una tabella per sezione.** Il report si legge e si scrive sempre intero, e il suo formato cambierà con le versioni del prompt. MySQL 8 ha un tipo `JSON` nativo e validato. Le colonne interrogate davvero (lingua, versione, token, costo, date) restano colonne normali.
