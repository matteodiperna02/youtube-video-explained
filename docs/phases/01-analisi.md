# Fase 1: Analisi dei requisiti

**Stato: completata.** Tag git: `v0.1`.

## 1. Obiettivo

Definire che cosa deve fare l'applicazione, con quali limiti, come deve reagire ai casi problematici e com'è fatto un buon report, prima di progettare il sistema (Fase 2).

## 2. Checklist

- [x] 1.1 Problema dal punto di vista dell'utente e user story (sezione 3).
- [x] 1.2 Requisiti funzionali: input, output del report, storico, account (sezione 4).
- [x] 1.3 Requisiti non funzionali, con tempi e costi misurati (sezione 5).
- [x] 1.4 Casi limite, provati dove possibile (sezione 6).
- [x] 1.5 Due video riassunti a mano e formato del report fissato (sezione 7 e [01-riassunti-manuali.md](01-riassunti-manuali.md)).
- [x] 1.6 Stack confermato; decisi database, lingua dei riassunti e durata massima (sezione 8).

Criterio di uscita: `docs/phases/01-analisi.md` con requisiti, casi limite e formato del report approvati.

## 3. Problema e user story (1.1)

**Problema.** Molti video YouTube utili (lezioni, conferenze, podcast) durano da 20 minuti a 3 ore. Per capire se un video vale il tempo, o per ricordarne il contenuto dopo averlo visto, serve un riassunto affidabile e strutturato. La descrizione del video di solito non basta e i riassunti fatti al volo con un chatbot si perdono.

**Utente tipo.** Uno studente o un professionista che usa YouTube per imparare: incolla un link, vuole capire in un minuto di che cosa parla il video e in quali punti, e ritrovare i riassunti in seguito.

| ID | User story | Priorità |
| --- | --- | --- |
| US-1 | Come utente voglio incollare il link di un video e ricevere un riassunto chiaro, per decidere se guardarlo. | MVP |
| US-2 | Come utente voglio sezioni con timestamp, per saltare direttamente alla parte che mi interessa. | MVP |
| US-3 | Come utente voglio scegliere se il riassunto è in italiano o in inglese, indipendentemente dalla lingua del video. | MVP |
| US-4 | Come utente voglio ritrovare nel mio storico i video già analizzati e riaprirli senza aspettare. | MVP |
| US-5 | Come utente voglio un messaggio chiaro quando un video non si può riassumere (privato, senza sottotitoli, troppo lungo), per sapere che cosa fare. | MVP |
| US-6 | Come utente voglio copiare o esportare il riassunto in Markdown, per incollarlo nei miei appunti. | Dopo l'MVP (Fase 7.6) |

## 4. Requisiti funzionali (1.2)

### Input

| ID | Requisito |
| --- | --- |
| RF-1 | Il sistema accetta un URL YouTube nei formati `youtube.com/watch?v=`, `youtu.be/`, `youtube.com/shorts/`, `youtube.com/embed/`, `youtube.com/live/` (video live già concluso), anche da `m.youtube.com` e con parametri aggiuntivi (`&t=`, `?si=`). |
| RF-2 | Il dominio deve essere di YouTube (`youtube.com`, `m.youtube.com`, `youtu.be`, `www.youtube-nocookie.com`). Con un'espressione regolare sul solo `v=` passerebbe anche `vimeo.com/watch?v=...`: la validazione controlla il dominio. |
| RF-3 | Da CLI è accettato anche il solo ID di 11 caratteri. Le playlist (`playlist?list=`) sono rifiutate con un messaggio dedicato. |
| RF-4 | L'utente sceglie la lingua del riassunto, `it` o `en`; default `it`. |

### Output: il report

| ID | Requisito |
| --- | --- |
| RF-5 | Il report contiene: anteprima (thumbnail e player incorporato), titolo, canale, durata, data di pubblicazione, descrizione originale del video e riassunto. |
| RF-6 | Il riassunto ha 4 parti: sintesi (3-5 frasi), punti chiave (5-7), sezioni per argomento con timestamp, conclusioni (formato nella sezione 7). |
| RF-7 | Ogni timestamp è un link al punto del video (`&t=<secondi>s`). |
| RF-8 | Il report è disponibile in JSON (formato canonico, salvato nel database) e reso in Markdown e HTML. |
| RF-9 | Il report riporta la lingua del transcript usato e se i sottotitoli erano generati automaticamente. |

### Storico, cache e account

| ID | Requisito |
| --- | --- |
| RF-10 | Registrazione e login con email e password; logout. |
| RF-11 | Ogni analisi richiesta da un utente finisce nel suo storico (data, titolo, thumbnail, lingua); da lì il report si riapre senza nuove chiamate LLM. |
| RF-12 | Cache: un report è identificato da `(video_id, lingua del riassunto, versione del prompt)`. Se esiste già, viene restituito senza rielaborare, anche se l'aveva chiesto un altro utente. |
| RF-13 | Nello storico si cerca per titolo e si eliminano voci (si elimina la voce dallo storico, non il report in cache). |
| RF-14 | Ordine di sviluppo: prima tutto da CLI (`analyze`, `history`, `show`, `register`, `login`), poi via web con le stesse funzioni. |

## 5. Requisiti non funzionali (1.3)

### Misure di partenza

Riassunto in un'unica chiamata a `gpt-5.4-mini` (effort `low`) del transcript con timestamp; script [`experiments/measure_summary_cost.py`](../../experiments/measure_summary_cost.py). Prezzi standard di `gpt-5.4-mini`: $0,75 per 1M token di input, $4,50 per 1M di output ([pagina del modello](https://developers.openai.com/api/docs/models/gpt-5.4-mini), dicembre 2026).

| Video | Durata | Token input | Token output | Tempo LLM | Costo |
| --- | --- | --- | --- | --- | --- |
| 3Blue1Brown, "But what is a neural network?" | 18 min | 3.977 | 2.141 | 12,8 s | $0,013 |
| Karpathy, "Let's build GPT" | 1 h 56 min | 24.016 | 1.549 | 10,9 s | $0,025 |
| Stima per un video di 3 ore | 3 h | circa 37.000 | circa 2.500 | circa 15 s | circa $0,04 |

Osservazioni:

- Il costo è basso e dipende poco dalla durata: con video brevi pesa soprattutto l'output, con video lunghi l'input.
- Il tempo della chiamata LLM resta sotto i 15 s; il tempo totale include anche transcript e metadati, circa 1-3 s.
- Il limite di input di `gpt-5.4-mini` è 272.000 token: un video di 3 ore (circa 37k token) ci sta per intero. Persino il podcast di Lex Fridman #459, circa 5 ore e 80k token, ci starebbe. Il Map-Reduce della Fase 4 quindi **non serve per i limiti di contesto** con questo modello; resta utile per qualità e timestamp sui video lunghi, per parallelizzare e per non dipendere da un modello con contesto ampio. Va rivalutato nella Fase 4 confrontando le due strategie.

### Requisiti

| ID | Requisito | Valore |
| --- | --- | --- |
| RNF-1 | Tempo di elaborazione (nuovo video, escluse le code) | ≤ 60 s per video fino a 20 min; ≤ 3 min fino a 3 h |
| RNF-2 | Tempo per un report già in cache | ≤ 1 s, nessuna chiamata LLM |
| RNF-3 | Costo LLM per video | ≤ $0,10 per un video di 3 h; obiettivo medio ≤ $0,03. Costo e token salvati nei metadati del report |
| RNF-4 | Durata massima del video | 3 ore; oltre, rifiuto prima di qualsiasi chiamata LLM |
| RNF-5 | Lingue | Transcript in qualsiasi lingua disponibile; riassunto in italiano o inglese |
| RNF-6 | Affidabilità | Retry automatici (PocketFlow `max_retries`) su errori di rete e LLM; un errore definitivo produce un messaggio comprensibile, mai un traceback all'utente |
| RNF-7 | Limiti d'uso | Massimo di analisi nuove al giorno per utente (default 20, configurabile); i report in cache non contano |
| RNF-8 | Sicurezza | Chiavi e segreti solo in variabili d'ambiente; password con Argon2; nessun dato personale oltre a email e storico |
| RNF-9 | Configurabilità | Modello, effort e limiti si cambiano da `.env` senza modificare il codice |
| RNF-10 | Testabilità | Utility e nodi testabili senza rete né LLM (mock); copertura del core ≥ 70% (Fase 8) |
| RNF-11 | Richieste a YouTube | Il transcript di un video si scarica una sola volta e si salva (riusato per altre lingue e versioni del prompt); una sola richiesta di transcript per analisi; nessun retry immediato su `IpBlocked`/`RequestBlocked`; test e sviluppo usano transcript salvati, non YouTube |
| RNF-12 | Lingua dell'output | Il riassunto è interamente nella lingua richiesta: il controllo è automatico (es. assenza di caratteri di alfabeti diversi dal latino) e, se fallisce, si fa un retry |

## 6. Casi limite (1.4)

Provati con [`experiments/probe_edge_cases.py`](../../experiments/probe_edge_cases.py) dove esiste un video d'esempio; per gli altri, il comportamento atteso dalle eccezioni di `youtube-transcript-api` 1.2.6.

| Caso | Come si riconosce | Verificato | Comportamento del sistema | Messaggio all'utente (indicativo) |
| --- | --- | --- | --- | --- |
| URL non YouTube o malformato | Validazione di dominio e ID | Sì (`vimeo.com`, ID mancante; la regex del tutorial estrae un "ID" anche da `https://example.com/abcdefghijk`) | Rifiuto immediato, nessuna chiamata di rete | "Il link non sembra un video YouTube." |
| Playlist o canale | `list=` senza `v=`, percorsi `/@canale` | Sì (playlist → nessun ID) | Rifiuto immediato | "Le playlist e i canali non sono supportati: incolla il link di un singolo video." |
| Video inesistente o rimosso | oEmbed `400`, `VideoUnavailable` | Sì (`aaaaaaaaaaa`) | Errore definitivo, nessun retry | "Video non trovato: potrebbe essere stato rimosso." |
| Video privato | oEmbed `401`/`403`, `VideoUnavailable` | No (nessun video d'esempio) | Errore definitivo | "Il video è privato." |
| Restrizione di età | `AgeRestricted` | No | Errore definitivo; senza login YouTube non si aggira | "Il video ha restrizioni di età e non è accessibile." |
| Live in corso o première | `VideoUnplayable` | Sì (`jfKfPfyJRdk`, live 24/7) | Errore definitivo | "Il video è una diretta in corso: riprova quando è terminata." |
| Sottotitoli disattivati | `TranscriptsDisabled` | No | Errore definitivo; la trascrizione dell'audio (Whisper) è fuori scope | "Il video non ha sottotitoli, quindi non si può riassumere." |
| Sottotitoli solo in un'altra lingua | `list()` senza `en`/`it` | In parte: il fallback è scritto (Fase 0) ma non provato su un video senza `en`/`it` | Si usa il primo transcript disponibile; il riassunto resta in it/en | Nessuno; la lingua del transcript compare nel report |
| Solo sottotitoli automatici | `is_generated == True` | Sì (frequente) | Accettato; segnalato nel report (RF-9) | Nota: "Sottotitoli generati automaticamente, possibili imprecisioni." |
| Video oltre 3 ore | Durata dai metadati; in fallback, fine dell'ultimo snippet del transcript | Sì (durata ricavata dal transcript: 116 min per Karpathy; il podcast di Lex Fridman #459 dura 306 min e verrebbe rifiutato) | Rifiuto prima della chiamata LLM | "Il video dura più di 3 ore, il limite attuale." |
| Poco parlato (musica, video brevissimi) | Transcript sotto una soglia, es. 150 parole | Sì (Rick Astley: 2.089 caratteri, solo testo della canzone; "Me at the zoo" `jNQXAC9IVRw`: 19 s, 212 caratteri) | Report ridotto (solo sintesi) con un avviso | "Il video contiene poco parlato: il riassunto è breve." |
| Richiesta bloccata da YouTube (troppe richieste o IP cloud) | `RequestBlocked`, `IpBlocked` | Sì, anche in locale: `IpBlocked` alle 18:23 del 13/12 dopo circa 25 richieste di transcript in circa un'ora (due sessioni di lavoro in parallelo) | Nessun retry immediato: attesa lunga, poi errore temporaneo. Prevenzione con RNF-11; proxy in produzione (Fase 9) | "YouTube non risponde in questo momento, riprova tra qualche minuto." |
| Errore o risposta incompleta dell'LLM | `LLMError`, eccezioni dell'SDK OpenAI | Sì (gestito in `call_llm`) | Retry; poi errore temporaneo | "Il riassunto non è riuscito, riprova." |
| Riassunto con parole in un'altra lingua | Controllo della lingua dell'output (RNF-12) | Sì: in un riassunto in italiano di `kCc8FmEb1nY` il modello ha scritto la parola russa "обратно" | Validazione in `exec`; se fallisce, retry | Nessuno |
| Stesso video chiesto due volte in contemporanea | Job già in corso per la stessa chiave di cache | No (riguarda la Fase 6) | Il secondo attende il primo, nessuna doppia elaborazione | Nessuno |

## 7. Formato del report (1.5)

Deciso dopo aver riassunto a mano un video breve e uno lungo e averli confrontati con il modello: [01-riassunti-manuali.md](01-riassunti-manuali.md).

**Cosa rende buono un riassunto** (regole che diventano parte del prompt nella Fase 4):

1. Sezioni **per argomento**, non per minuto: circa 3-5 per video fino a 20 minuti, fino a circa 10 per 3 ore.
2. Numeri, nomi e risultati concreti; niente frasi generiche ("valori molto più bassi").
3. Solo il contenuto: niente sponsor, saluti, richieste di iscrizione o Patreon.
4. Fedeltà al transcript: nessuna informazione esterna.
5. Il modello restituisce dati strutturati; timestamp e formattazione li gestisce il codice (formato `m:ss` o `h:mm:ss`).

**Struttura del report (JSON canonico):**

```json
{
  "video": {
    "id": "kCc8FmEb1nY",
    "url": "https://www.youtube.com/watch?v=kCc8FmEb1nY",
    "title": "Let's build GPT: from scratch, in code, spelled out.",
    "channel": "Andrej Karpathy",
    "description": "testo originale della descrizione",
    "duration_seconds": 6960,
    "published_at": "2023-01-17",
    "thumbnail_url": "https://img.youtube.com/vi/kCc8FmEb1nY/maxresdefault.jpg"
  },
  "summary": {
    "language": "it",
    "tldr": "3-5 frasi",
    "key_points": ["5-7 punti"],
    "sections": [
      {"title": "Self-attention", "start_seconds": 3480, "content": "2-5 frasi"}
    ],
    "conclusions": "2-3 frasi"
  },
  "meta": {
    "transcript_language": "en",
    "transcript_auto_generated": false,
    "model": "gpt-5.4-mini",
    "prompt_version": "v1",
    "input_tokens": 24016,
    "output_tokens": 1549,
    "cost_usd": 0.025,
    "created_at": "2026-12-13T18:30:00Z"
  }
}
```

**Resa in Markdown/HTML:** titolo, anteprima e dati del video; la descrizione (espandibile nel web); poi Sintesi, Punti chiave, Sezioni (`[1:22:00] Titolo` con link al punto del video) e Conclusioni. Gli esempi in [01-riassunti-manuali.md](01-riassunti-manuali.md) mostrano il risultato atteso.

## 8. Stack confermato e decisioni (1.6)

Lo stack della [roadmap](../complete-roadmap.md#stack-tecnologico-proposto) è confermato. Decisioni prese in questa fase:

| Decisione | Alternative scartate | Motivo |
| --- | --- | --- |
| Database MySQL 8 in Docker | PostgreSQL, SQLite | Scelta dell'autore: molto presente negli annunci di lavoro; SQLAlchemy rende comunque possibile cambiarlo |
| Riassunto in italiano o inglese, a scelta dell'utente (default italiano) | Sempre italiano; lingua del video | Scelta dell'autore. Conseguenza: la lingua fa parte della chiave di cache (RF-12) |
| Durata massima 3 ore | 1 ora; nessun limite | Scelta dell'autore: copre conferenze e podcast; costo stimato circa $0,04 per video |
| JSON come formato canonico; Markdown e HTML generati dal JSON | Salvare direttamente Markdown o HTML | Un solo formato da validare e salvare; il rendering si può cambiare senza rielaborare i video |
| Timestamp calcolati dal codice a partire dai secondi | Timestamp formattati dal modello | Il modello ha scritto `[102:00]`; dai secondi si generano anche i link al video |
| Metadati (descrizione, canale, durata, data) dalla YouTube Data API v3, con `yt-dlp` come alternativa | Solo oEmbed | oEmbed non fornisce descrizione né durata (RF-5). La scelta definitiva tra le due va fatta nella Fase 2 |
| Chiave di cache `(video_id, lingua, versione del prompt)` | Solo `video_id` | Con due lingue e prompt che miglioreranno, servono report distinti |
| Salvare anche il transcript, una volta per `video_id` | Riscaricarlo a ogni analisi | YouTube ha bloccato l'IP locale dopo circa 25 richieste in un'ora (RNF-11); il transcript serve per altre lingue e versioni del prompt. Conseguenza per lo schema dati (Fasi 2 e 5) |

## 9. Problemi incontrati

- **La regex del tutorial accetta domini non YouTube**: `(?:v=|\/)([0-9A-Za-z_-]{11})` riconosce un ID anche in `vimeo.com/watch?v=...` o in percorsi qualsiasi. Da qui RF-2: validare il dominio.
- **YouTube blocca anche l'IP di casa**: dopo circa 25 richieste di transcript in circa un'ora, `IpBlocked` alle 18:23. Le prove sui transcript vanno sospese per un po' e in futuro fatte su transcript salvati. Da qui RNF-11 e il salvataggio dei transcript.
- **Il modello può cambiare lingua**: in un riassunto in italiano è comparsa la parola russa "обратно". Da qui RNF-12.
- **Non tutti i casi limite hanno un video d'esempio stabile** (video privati, con restrizioni di età, senza sottotitoli): sono documentati in base alle eccezioni della libreria e andranno coperti con test simulati (Fase 8).
- **Formato della risposta del modello**: con un prompt semplice le sezioni seguono il raggruppamento per minuto del transcript e i timestamp oltre l'ora diventano `[102:00]`. Da qui le regole della sezione 7.
- **`load_dotenv()` fallisce se lo script arriva da stdin** (`python - <<EOF`): `find_dotenv` cerca il file a partire dal frame chiamante. Negli script si passa il percorso esplicito.

## 10. Cosa ho imparato

_Bozza da rivedere e riscrivere con parole tue._

- Misurare prima di decidere: il Map-Reduce sembrava obbligatorio per i limiti di contesto, ma con `gpt-5.4-mini` (272k token in input) un video di 3 ore entra in una sola chiamata. Il motivo per farlo diventa la qualità, da verificare nella Fase 4.
- Scrivere a mano un riassunto mostra regole che non avrei scritto a priori: sezioni per argomento, numeri concreti, niente parti promozionali.
- Un requisito come la lingua a scelta ha conseguenze sul modello dei dati: la lingua entra nella chiave di cache.
- Il limite più vicino non è il costo dell'LLM ma YouTube: poche decine di richieste in un'ora bastano per un blocco. Salvare i dati esterni una volta sola è un requisito, non un'ottimizzazione.
- Per i casi limite conviene distinguere tra errori definitivi (video privato: nessun retry) ed errori temporanei (rete, LLM: retry). È la stessa distinzione che servirà tra `exec` ed `exec_fallback` in PocketFlow.

## 11. Come provare

```bash
uv run python experiments/probe_edge_cases.py                              # 1.4: URL e casi limite (solo rete)
uv run python experiments/measure_summary_cost.py aircAruvnKk kCc8FmEb1nY  # 1.3: tempi e costi (circa $0,04)
```

I riassunti generati finiscono in `experiments/output/`, esclusa da git.
