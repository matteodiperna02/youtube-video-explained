# Fase 0: Preparazione e studio di PocketFlow

## 1. Obiettivo

Far girare il tutorial originale in locale, capire le astrazioni di PocketFlow e preparare la repo per le fasi successive.

## 2. Checklist

- [ ] 0.1 Leggere il codice di PocketFlow (`pocketflow/__init__.py`, 99 righe) e la [documentazione](https://the-pocket.github.io/PocketFlow/): Node, Flow, shared store, Batch, Async. Appunti nella sezione 5.
- [ ] 0.2 Clonare il tutorial, aggiornare `youtube_processor.py` alla nuova API di `youtube-transcript-api` e farlo girare su 2-3 video.
  - [x] Utility aggiornata e provata su 3 video (vedi sezione 6).
  - [ ] Flow completo del tutorial (`main.py`): richiede la chiave LLM della 0.5.
- [x] 0.3 Mini-esercizio: [`experiments/branching_flow.py`](../../experiments/branching_flow.py), con test in [`tests/test_branching_flow.py`](../../tests/test_branching_flow.py).
- [x] 0.4 Repo: README, licenza MIT, `.gitignore`, `.env.example`, struttura delle cartelle, ambiente virtuale (`uv`, Python 3.12).
- [ ] 0.5 Provider LLM: `app/utils/call_llm.py` scritto per Claude; manca la chiamata di prova con una chiave reale.

Criterio di uscita: il tutorial originale gira in locale e sai spiegare il ciclo `prep → exec → post`.

## 3. Decisioni prese

| Decisione | Alternativa scartata | Motivo |
| --- | --- | --- |
| `uv` per Python 3.12, ambiente e dipendenze (`pyproject.toml` + `uv.lock`) | `venv` + `pip` + `requirements.txt` | Il Python di sistema è 3.9; `uv` installa 3.12 e blocca le versioni in un lockfile |
| Tutorial e sorgente di PocketFlow in `reference/`, fuori da git; le modifiche al tutorial salvate in [`experiments/tutorial-phase0.patch`](../../experiments/tutorial-phase0.patch) | Fork del tutorial dentro la repo | Materiale di studio, non codice del progetto; la repo resta pulita ma le modifiche sono riproducibili |
| Titolo da oEmbed (`youtube.com/oembed`) | Scraping del tag `<title>` | Endpoint pubblico, JSON stabile, niente BeautifulSoup. La descrizione non c'è: arriverà con la YouTube Data API o `yt-dlp` (Fase 3) |
| Transcript: prima `en`/`it`, poi qualsiasi lingua disponibile | Solo inglese | I video italiani non fallirebbero più |
| LLM: Claude tramite SDK `anthropic`, modello ed effort da `.env` (`LLM_MODEL`, `LLM_EFFORT`) | Anthropic su Vertex come nel tutorial | Basta una API key; niente progetto Google Cloud |
| `call_llm` attiva il fallback lato server (`fallbacks="default"`) | Nessun fallback | Se un classificatore di sicurezza rifiuta la richiesta, l'API la ripete su un altro modello invece di fermarsi |
| `call_llm` solleva `LLMError` su rifiuto o output troncato | Restituire testo vuoto | Così i retry di PocketFlow (`max_retries`) scattano davvero |

## 4. Problemi incontrati

- **`YouTubeTranscriptApi.get_transcript()` non esiste più** (rimossa nella 1.0, installata la 1.2.6). Ora si crea un'istanza e si chiama `fetch(video_id, languages=...)`, che restituisce un `FetchedTranscript` iterabile di snippet con `.text`, `.start`, `.duration`. Per i video senza la lingua richiesta: `api.list(video_id)` e poi `transcript.fetch()`.
- **Transcript molto lunghi**: il podcast di Lex Fridman (#459) produce circa 320.000 caratteri, circa 80.000 token. Entra nel contesto di Claude (1M token), ma costa e rende il riassunto meno preciso: il chunking della Fase 4 resta utile.
- **`max_tokens=1024` nel tutorial**: con i modelli attuali che ragionano prima di rispondere, è facile troncare l'output. In `call_llm` il default è 16000.

## 5. Appunti su PocketFlow (0.1)

Tutto il framework sta in [`pocketflow/__init__.py`](https://github.com/The-Pocket/PocketFlow/blob/main/pocketflow/__init__.py). Le idee principali:

**Il ciclo di un nodo.** `BaseNode._run(shared)` fa esattamente:

```python
p = self.prep(shared)        # legge dallo shared store
e = self._exec(p)            # lavoro "puro": LLM, rete, calcolo
return self.post(shared, p, e)  # scrive nello shared store e restituisce l'azione
```

- `prep` e `post` sono gli unici che toccano `shared`; `exec` riceve solo ciò che `prep` gli passa. Questo rende `exec` facile da testare e da ritentare.
- Il valore restituito da `post` è l'**azione**. `None` vale `"default"`.

**Retry.** `Node(max_retries=3, wait=10)`: `_exec` richiama `exec` finché non riesce; all'ultimo tentativo fallito chiama `exec_fallback(prep_res, exc)`, che di default rilancia l'eccezione. Il numero del tentativo corrente è in `self.cur_retry`. Solo `exec` viene ritentato, non `prep` né `post`.

**Collegare i nodi.**

- `a >> b` equivale a `a.next(b, "default")`.
- `a - "azione" >> b` collega `b` solo quando `a.post` restituisce `"azione"`.
- I successori stanno in un dizionario `{azione: nodo}`: se l'azione restituita non c'è, il flow finisce (con un warning se il nodo aveva altri successori).

**Flow.** Un `Flow` è anch'esso un nodo: il suo `_orch` parte da `start_node`, esegue il nodo, legge l'azione e passa al successore, finché ce n'è uno. Ogni nodo viene **copiato** (`copy.copy`) prima di girare, quindi gli attributi impostati su `self` durante l'esecuzione non sopravvivono tra un'esecuzione e l'altra. Poiché un Flow è un nodo, si possono annidare flow dentro flow.

**Shared store e params.** `shared` è un dizionario condiviso da tutti i nodi: è il contratto dati del sistema (nella Fase 2 va documentato chiave per chiave). I `params` sono invece parametri per nodo, passati dal Flow padre; servono soprattutto ai `BatchFlow`.

**Batch.**

- `BatchNode`: `prep` restituisce una lista; `exec` viene chiamato una volta per elemento (ognuno con i suoi retry); `post` riceve la lista dei risultati. È la parte "Map" del Map-Reduce che useremo per i blocchi di transcript.
- `BatchFlow`: `prep` restituisce una lista di dizionari di `params`; l'intero sotto-flow gira una volta per ciascuno.

**Async.** `AsyncNode` usa `prep_async`/`exec_async`/`post_async` e va eseguito in un `AsyncFlow`. `AsyncParallelBatchNode` lancia gli `exec_async` di tutti gli elementi con `asyncio.gather`: è quello che servirà per riassumere i blocchi in parallelo (Fase 4.2).

**Il tutorial in una riga.** `ProcessYouTubeURL >> ExtractTopicsAndQuestions >> ProcessContent (BatchNode, un elemento per argomento) >> GenerateHTML`, tutti con `max_retries=2, wait=10`; l'output YAML dell'LLM viene estratto dal blocco ```` ```yaml ```` e caricato con `yaml.safe_load`.

### Cosa ho imparato

_Da completare a fine fase, con parole tue: è la parte che conta di più per la repo._

## 6. Come provare

```bash
uv sync
uv run pytest                                              # 5 test dell'esercizio 0.3
uv run python experiments/branching_flow.py "https://youtu.be/dQw4w9WgXcQ"
uv run python experiments/branching_flow.py "non-un-url"   # ramo "invalid"

# 0.2: utility YouTube del tutorial aggiornata (serve la cartella reference/)
git clone https://github.com/The-Pocket/PocketFlow-Tutorial-Youtube-Made-Simple reference/tutorial
git -C reference/tutorial apply ../../experiments/tutorial-phase0.patch   # le modifiche della Fase 0
cd reference/tutorial && uv run --project ../.. python utils/youtube_processor.py "https://www.youtube.com/watch?v=kCc8FmEb1nY"

# 0.5 e flow completo del tutorial: dopo aver messo ANTHROPIC_API_KEY in .env
uv run python -m app.utils.call_llm
cd reference/tutorial && uv run --project ../.. python main.py --url "https://youtu.be/dQw4w9WgXcQ"
```

Video provati per la 0.2:

| Video | Lingua | Caratteri del transcript |
| --- | --- | --- |
| Lex Fridman Podcast #459 (DeepSeek, China, OpenAI...) | en | 320.843 |
| Andrej Karpathy, "Let's build GPT: from scratch" | en | 110.755 |
| Rick Astley, "Never Gonna Give You Up" | en | 2.089 |

Tag git di riferimento: `v0.0` (da creare a fase completata).
