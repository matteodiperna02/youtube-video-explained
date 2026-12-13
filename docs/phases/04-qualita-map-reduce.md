# Fase 4: Qualità del riassunto e affidabilità del flow

**Stato: implementata; manca il confronto sui 5 video di riferimento (4.6).** Un transcript di 3 ore viene riassunto senza errori di contesto. Il confronto sui video reali aspetta che YouTube sblocchi l'IP (sezione 6). Tag git: `v0.4`, dopo quella prova.

## 1. Obiettivo

Riassumere anche i video lunghi, fino alle 3 ore del limite (RNF-4), senza superare il contesto del modello e senza perdere parti del video. Il ramo `multi` del [design](../design.md#21-diagramma):

```
ChunkTranscript - "multi" >> SummarizeChunks(Parallel) >> CombineSummary >> BuildReport
```

È un Map-Reduce. Il transcript si divide in blocchi; ogni blocco produce delle note (Map); una chiamata finale unisce le note nel riassunto (Reduce).

## 2. Checklist

- [x] 4.1 `chunk_transcript` ([app/utils/chunking.py](../../app/utils/chunking.py)):
  - blocchi di al massimo `CHUNK_MAX_TOKENS` (6000), bilanciati;
  - circa 30 secondi di sovrapposizione;
  - niente coda minuscola alla fine.
- [x] 4.2 Map-Reduce ([app/core/nodes.py](../../app/core/nodes.py), [app/core/flow.py](../../app/core/flow.py)):
  - `SummarizeChunks` (`BatchNode`, sequenziale);
  - `SummarizeChunksParallel` (`AsyncParallelBatchNode` con un semaforo);
  - `CombineSummary`;
  - il flow è un `AsyncFlow`.
- [x] 4.3 Prompt `SUMMARIZE_CHUNK` e `COMBINE` ([app/core/prompts.py](../../app/core/prompts.py)), output JSON validato con Pydantic (`ChunkNotes`, `Summary`), `PROMPT_VERSION = "v2"`.
- [x] 4.4 Validazione in `exec` con retry:
  - `validate_notes` per ogni blocco;
  - `validate_summary` e `check_coverage` per il riassunto finale;
  - `exec_fallback` → `summary_failed`.
- [x] 4.5 Timestamp:
  - quelli delle note sono portati sui marcatori del proprio blocco;
  - quelli del riassunto sugli inizi delle sezioni delle note.
- [ ] 4.6 Confronto su 5 video di riferimento: **da fare** quando YouTube risponde.

Criterio di uscita:
- un video di 2-3 ore viene riassunto senza errori di contesto: **verificato** con un transcript sintetico di 3 ore;
- i 5 video di riferimento hanno un riassunto giudicato buono: **da verificare**.

## 3. Decisioni prese

| Decisione | Alternative scartate | Motivo |
| --- | --- | --- |
| Numero di blocchi calcolato prima, poi blocchi della stessa dimensione | Riempire ogni blocco fino al limite | Con il riempimento l'ultimo blocco poteva avere poche frasi, oppure superare il limite (6841 token in una prova). Ora un video di 25 minuti dà 2 blocchi da circa 4000 token |
| Sovrapposizione di circa 30 secondi, contata nel numero di blocchi | Nessuna sovrapposizione | Un argomento tagliato a metà resta leggibile in entrambi i blocchi; il prompt di combine sa che le parti si sovrappongono |
| Note per blocco (`ChunkNotes`: sezioni + fatti), non un riassunto completo | Un `Summary` per blocco | Il combine ha bisogno di materiale, non di sintesi e conclusioni ripetute 7 volte. I fatti concreti alimentano i punti chiave |
| Due nodi di Map, scelti da `MAP_CONCURRENCY` | Solo il nodo parallelo | Il nodo sequenziale serve per il confronto dei tempi e per account con limiti di rate bassi |
| `asyncio.Semaphore` creato in `prep_async` | Semaforo nel costruttore | Un semaforo appartiene al loop in cui viene usato; ogni `asyncio.run` crea un loop nuovo |
| `AsyncFlow` per tutto il flow, `analyze` sincrono come wrapper | Un flow sincrono con un sotto-flow asincrono | PocketFlow esegue i nodi sincroni dentro un `AsyncFlow` senza modifiche. La CLI chiama `analyze`, FastAPI chiamerà `analyze_async` |
| Marcatori del combine = inizi delle sezioni delle note | Tutti i marcatori del video | Le note hanno già timestamp verificati; il combine sceglie tra quelli |
| `check_coverage`: almeno una sezione in ogni blocco | Fidarsi del prompt | In una prova l'ultima mezz'ora era sparita dal report (sezione 4) |
| Target con margine: il prompt chiede ≤12 sezioni (il validatore ne accetta 15) e 1-4 sezioni per nota (il validatore 6) | Chiedere esattamente il massimo accettato | Il modello supera spesso di poco il numero chiesto: senza margine ogni superamento è un retry pagato |
| Log del motivo prima di ogni retry | Solo "attempt 2" | Senza il motivo non si capiva perché il combine veniva ripetuto (sezione 4) |

## 4. Problemi incontrati

- **Ultimo blocco troppo grande e coda minuscola.** La prima versione del chunking riempiva i blocchi fino al limite: l'ultimo arrivava a 6841 token, oppure restava un blocco di poche frasi. Risolto calcolando prima il numero di blocchi, con la sovrapposizione inclusa, e unendo la coda solo se resta sotto il limite.
- **Sottotitoli tradotti scelti come originali (bug della Fase 3).** Un video in inglese con sottotitoli manuali `it` aggiunti dalla community veniva riassunto dalla traduzione. Ora la lingua parlata è quella della traccia generata automaticamente da YouTube, con 3 test.
- **Combine ripetuto due volte senza motivo visibile.** La prova sequenziale ha fatto 2 retry del combine, ma nel log c'era solo "Combine attempt 2". Aggiunto un warning con il motivo. La prova successiva lo ha mostrato: "17 sections (expected 1-15)", perché per 2,5 ore il prompt chiedeva esattamente 15 sezioni. Il target ora è al massimo 12.
- **Parte finale del video persa.** Dopo la correzione, un riassunto di 2:30:00 aveva l'ultima sezione a 1:47:45: la sesta parte non compariva. Aggiunti una regola nel prompt di combine e `check_coverage`. Nella prova a 3 ore ci sono 13 sezioni, l'ultima a 2:34:10, e tutte le 7 parti sono coperte.
- **YouTube blocca ancora l'IP.** Alle 18:55 `list()` funzionava ma `fetch()` dava `IpBlocked`. Per questo le prove reali usano un testo di pubblico dominio come transcript e non fanno richieste a YouTube.

## 5. Cosa ho imparato

_Bozza da rivedere e riscrivere con parole tue._

- Il Map-Reduce non è solo "dividere e riunire": la parte difficile è il Reduce. Il modello tende a concentrarsi sulle prime parti, e serve un controllo nel codice (`check_coverage`) per accorgersene.
- Il parallelismo con `AsyncParallelBatchNode` è quasi gratuito. Stesso costo, e il Map passa da circa 53 a circa 12 secondi con 6 blocchi. Un semaforo evita di lanciare troppe chiamate insieme.
- I limiti chiesti nel prompt devono essere più stretti di quelli controllati dal validatore, altrimenti ogni piccolo sforamento costa un retry.
- Un retry senza motivo nel log è un costo nascosto: va sempre registrato perché l'output è stato rifiutato.
- Si può provare un flow su un video lungo senza video: un libro di pubblico dominio diviso in segmenti da 5 secondi è un transcript realistico.

## 6. Come provare

```bash
uv run pytest                      # 60 test, nessuna richiesta di rete
uv run ruff check .

# Transcript sintetico di 3 ore, LLM reale, nessuna richiesta a YouTube (~$0,08)
curl -sL https://www.gutenberg.org/cache/epub/5827/pg5827.txt -o /tmp/book.txt
uv run python experiments/long_transcript_run.py /tmp/book.txt --minutes 180 --concurrency 4
uv run python experiments/long_transcript_run.py /tmp/book.txt --minutes 150 --concurrency 1   # sequenziale

# 4.6, quando YouTube risponde: 5 video di riferimento (brevi, lunghi, lingue diverse)
uv run python main.py -v analyze --url "<url>" --lang it --format html
```

**Prove già fatte** (transcript da *The Problems of Philosophy*, Project Gutenberg #5827, circa 1000 caratteri al minuto, `gpt-5.4-mini`, output in italiano)

| Prova | Blocchi | Tempo | Token (in + out) | Costo | Esito |
| --- | --- | --- | --- | --- | --- |
| 150 min, sequenziale (`MAP_CONCURRENCY=1`) | 6 | 116,6 s (Map circa 53 s) | 44.062 + 8.614 | $0,0718 | 1 retry su un blocco, 2 retry del combine (motivo non registrato: da qui il nuovo log) |
| 150 min, parallelo (4) | 6 | 48,5 s (Map circa 12 s) | 43.605 + 8.245 | $0,0698 | 1 retry del combine: 17 sezioni |
| 150 min, parallelo, target ≤12 sezioni | 6 | 28,6 s | 43.842 + 8.325 | $0,0703 | nessun retry, ma ultima sezione a 1:47:45: sesta parte persa |
| 150 min, parallelo, con `check_coverage` | 6 | 36,6 s | 44.052 + 9.026 | $0,0737 | tutte le parti coperte (14 sezioni); 1 retry di un blocco con 5 sezioni, poi accettate fino a 6 |
| **180 min, parallelo** (criterio di uscita) | 7 | **29,5 s** | 52.486 + 9.423 | **$0,0818** | nessun retry, 13 sezioni, ultima a 2:34:10, 10 punti chiave |
| Test automatici | | 0,3 s | | | 60 superati: ramo `multi` sequenziale e parallelo, concorrenza massima rispettata, retry delle note, fallimento di un blocco → `summary_failed` senza report salvato, parte mancante → retry del combine, chunking su 25-180 minuti |

Il costo per un video di 3 ore resta sotto il limite di $0,10 (RNF-3) e il tempo sotto il minuto (RNF-1).
