# Fase 3: Backend core da riga di comando

**Stato: implementata, manca la prova su un video reale.** Il criterio di uscita richiede un report completo per un video di 10-20 minuti. La prova si fa con un comando appena YouTube sblocca l'IP (sezione 6). Tag git: `v0.3`, dopo quella prova.

## 1. Obiettivo

Un primo flusso completo da riga di comando: URL → report in Markdown, JSON o HTML, con un riassunto in una sola chiamata LLM (ramo `single` del [design](../design.md#21-diagramma)), cache dei report, transcript salvati e messaggi d'errore chiari.

## 2. Checklist

- [x] 3.1 `call_llm` configurabile da `.env`, più `call_llm_structured`: output validato con Pydantic, token e costo ([app/utils/call_llm.py](../../app/utils/call_llm.py)).
- [x] 3.2 Utility YouTube ([app/utils/youtube.py](../../app/utils/youtube.py)):
  - `parse_video_url`, con controllo del dominio;
  - metadati da oEmbed (la YouTube Data API è un punto aperto);
  - `fetch_transcript`, che preferisce i sottotitoli manuali in it/en e traduce ogni eccezione in un codice d'errore.
- [x] 3.3 Nodi base `ValidateURL`, `FetchMetadata`, `FetchTranscript`, più `CheckCache` e `ChunkTranscript` ([app/core/nodes.py](../../app/core/nodes.py)).
- [x] 3.4 `SummarizeWhole`: un solo prompt, validazione dell'output e retry.
- [x] 3.5 `BuildReport`, `SaveReport` e `RenderReport`: JSON canonico, Markdown e HTML con player incorporato e timestamp cliccabili ([app/utils/templates/](../../app/utils/templates/)).
- [x] 3.6 [app/core/flow.py](../../app/core/flow.py), [app/services/analysis.py](../../app/services/analysis.py), [app/cli/main.py](../../app/cli/main.py) e [main.py](../../main.py): `python main.py analyze --url <URL> --format md|json|html --lang it|en`.
- [x] 3.7 Logging (`-v`) e 10 codici d'errore con messaggi in italiano e inglese ([app/core/errors.py](../../app/core/errors.py)).

Criterio di uscita: `python main.py analyze --url ...` produce un report completo per un video di 10-20 minuti. **Da verificare** (sezione 6).

## 3. Decisioni prese

| Decisione | Alternative scartate | Motivo |
| --- | --- | --- |
| Metadati solo da oEmbed, durata dal transcript | YouTube Data API subito | La chiave Google resta un punto aperto. Conseguenza: il limite di 3 ore si controlla dopo aver scaricato il transcript, e la descrizione non c'è. |
| Store su file JSON in `data/` (transcript e report) | Nessuna cache fino alla Fase 5 | RNF-11: dopo il blocco della Fase 1 serve subito non riscaricare i transcript. Gli store hanno la stessa interfaccia che avrà MySQL. |
| `responses.parse` con modelli Pydantic | YAML come nel tutorial | Output già tipizzato; un errore di formato diventa un'eccezione, quindi un retry. |
| Vincoli (numero di punti e sezioni, lingua) controllati nel codice | Vincoli nello schema JSON | Messaggi d'errore chiari nel log; lo schema di OpenAI non accetta tutti i vincoli. |
| Marcatori `[m:ss]` ogni 30 secondi e `snap_to_marker` | Timestamp liberi del modello | Il modello può sbagliare di qualche secondo: lo si porta sempre su un marcatore reale. |
| Prompt in inglese, output nella lingua scelta | Prompt in italiano | Un solo prompt per due lingue; la lingua d'uscita è un parametro (`SYSTEM`). |
| Prompt dedicato ai video con poco parlato (meno di 150 parole) | Stesso prompt per tutti | Nella Fase 0 il tutorial aveva inventato 5 argomenti per una canzone. |
| `exec_fallback` diversi per nodo: errore per YouTube e LLM, prosecuzione per cache e salvataggio | Errore ovunque | Se la cache non risponde si rielabora; se il salvataggio fallisce l'utente riceve comunque il report. |
| Retry: YouTube 2-3 tentativi, LLM 3, con `wait` configurabile (0 nei test) | Stessi valori ovunque | I test girano in 0,2 secondi; in uso reale si aspetta 5 secondi tra un tentativo e l'altro. |

## 4. Problemi incontrati

- **YouTube blocca ancora l'IP** alle 18:47, 24 minuti dopo il primo blocco. L'unica prova reale ha avuto l'esito previsto dal design: una sola richiesta, nessun retry, messaggio "YouTube non risponde in questo momento…" e uscita con codice 1. Per questo la catena completa è stata provata con un transcript salvato (sezione 6) e il criterio di uscita resta da verificare.
- **`ruff format` riformatta anche i blocchi di codice Python dentro i file Markdown** e aveva rovinato i commenti del blocco `shared` in `docs/design.md`. Blocco riscritto; i file `*.md` sono esclusi da Ruff in `pyproject.toml`.
- **`VideoUnplayable` non vuol dire solo "diretta"**: il codice `live_in_progress` del design è diventato `video_unplayable`, con un messaggio più generale.
- **Il logger HTTP dell'SDK si chiama `httpx2`**, non `httpx`, e riempiva l'output di `-v`: aggiunto all'elenco dei logger silenziati.

## 5. Cosa ho imparato

_Bozza da rivedere e riscrivere con parole tue._

- Il pattern "errori definitivi come valore" funziona davvero: il test `test_youtube_block_is_not_retried` dimostra che con `IpBlocked` il nodo fa una sola richiesta, anche se ha `max_retries=2`. La prova reale lo ha confermato.
- Passare gli store ai nodi nel costruttore rende i test semplici: lo stesso flow gira con file, con dizionari in memoria e, nella Fase 5, con MySQL.
- La validazione in `exec` trasforma un output "quasi giusto" del modello (una parola in cirillico, troppo pochi punti) in un retry automatico, senza codice di gestione dedicato.
- I test con YouTube e LLM finti (45 test in 0,2 secondi) permettono di lavorare anche quando YouTube blocca le richieste.

## 6. Come provare

```bash
uv run pytest                      # 45 test, nessuna richiesta di rete
uv run ruff check .

# Prova reale (criterio di uscita): un video di 10-20 minuti
uv run python main.py -v analyze --url "https://www.youtube.com/watch?v=aircAruvnKk" --lang it
uv run python main.py analyze --url "https://www.youtube.com/watch?v=aircAruvnKk" --lang it --format html
# il secondo comando deve dire "Report (cache)"; i file finiscono in output/
```

**Prove già fatte**

| Prova | Risultato |
| --- | --- |
| Test automatici | 45 superati in 0,2 s: URL, timestamp, marcatori, lingua, mappatura degli errori del transcript, flow completo (nuovo, cache, altra lingua, retry, fallback, blocco senza retry, video troppo lungo, URL non valido, poco parlato, sottotitoli automatici) |
| `call_llm_structured` reale con un transcript sintetico di 6 minuti | Riassunto in italiano; sezioni a 0:00, 2:00, 3:20, coincidenti con i marcatori; invito a iscriversi ignorato; 595+540 token, $0,0029 |
| CLI completa con OpenAI vero e un transcript sintetico già salvato (cartella temporanea) | Report HTML in 5 s, $0,0039, 4 sezioni con timestamp cliccabili; la seconda esecuzione in Markdown arriva dalla cache |
| CLI reale su `aircAruvnKk` (19 min) | `youtube_blocked` dopo una sola richiesta: IP ancora bloccato da YouTube |
