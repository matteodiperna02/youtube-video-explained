# Fase 0: Preparazione e studio di PocketFlow

**Stato: completata.** Tag git: `v0.0`.

## 1. Obiettivo

Far girare il tutorial originale in locale, capire le astrazioni di PocketFlow e preparare la repo per le fasi successive.

## 2. Checklist

- [x] 0.1 Leggere il codice di PocketFlow (`pocketflow/__init__.py`, 99 righe) e la [documentazione](https://the-pocket.github.io/PocketFlow/): Node, Flow, shared store, Batch, Async. Appunti nella sezione 5.
- [x] 0.2 Clonare il tutorial, aggiornare `youtube_processor.py` alla nuova API di `youtube-transcript-api` e farlo girare su 2-3 video. Utility provata su 5 video, flow completo su 3 (sezione 6).
- [x] 0.3 Mini-esercizio: [`experiments/branching_flow.py`](../../experiments/branching_flow.py), con test in [`tests/test_branching_flow.py`](../../tests/test_branching_flow.py).
- [x] 0.4 Repo: README, licenza MIT, `.gitignore`, `.env.example`, struttura delle cartelle, ambiente virtuale (`uv`, Python 3.12).
- [x] 0.5 Provider LLM: OpenAI, modello `gpt-5.4-mini`; chiamata di prova riuscita con [`app/utils/call_llm.py`](../../app/utils/call_llm.py).

Criterio di uscita: il tutorial originale gira in locale e sai spiegare il ciclo `prep → exec → post`.

## 3. Decisioni prese

| Decisione | Alternativa scartata | Motivo |
| --- | --- | --- |
| `uv` per Python 3.12, ambiente e dipendenze (`pyproject.toml` + `uv.lock`) | `venv` + `pip` + `requirements.txt` | Il Python di sistema è 3.9; `uv` installa 3.12 e blocca le versioni in un lockfile |
| Tutorial e sorgente di PocketFlow in `reference/`, fuori da git; le modifiche al tutorial salvate in [`experiments/tutorial-phase0.patch`](../../experiments/tutorial-phase0.patch) | Fork del tutorial dentro la repo | Materiale di studio, non codice del progetto; la repo resta pulita ma le modifiche sono riproducibili |
| Titolo da oEmbed (`youtube.com/oembed`) | Scraping del tag `<title>` | Endpoint pubblico, JSON stabile, niente BeautifulSoup. La descrizione non c'è: arriverà con la YouTube Data API o `yt-dlp` (Fase 3) |
| Transcript: prima `en`/`it`, poi qualsiasi lingua disponibile | Solo inglese | I video italiani non fallirebbero più |
| LLM: OpenAI con la Responses API (SDK `openai`) | Claude (SDK `anthropic`), Anthropic su Vertex come nel tutorial | Scelta dell'autore: chiave OpenAI già disponibile; basta una API key, niente progetto Google Cloud |
| Modello di default `gpt-5.4-mini`, effort di ragionamento `low` | `gpt-5.5` o altri modelli più grandi | Economico e veloce, sufficiente per riassunti; si cambia da `.env` (`LLM_MODEL`, `LLM_REASONING_EFFORT`) senza toccare i nodi |
| `call_llm` solleva `LLMError` se la risposta è incompleta o vuota | Restituire testo parziale | Così i retry di PocketFlow (`max_retries`) scattano davvero |

## 4. Problemi incontrati

- **`YouTubeTranscriptApi.get_transcript()` non esiste più** (rimossa nella 1.0, installata la 1.2.6). Ora si crea un'istanza e si chiama `fetch(video_id, languages=...)`, che restituisce un `FetchedTranscript` iterabile di snippet con `.text`, `.start`, `.duration`. Per i video senza la lingua richiesta: `api.list(video_id)` e poi `transcript.fetch()`.
- **Transcript molto lunghi**: il podcast di Lex Fridman (#459) produce circa 320.000 caratteri, circa 80.000 token. Nel tutorial il transcript intero va in ogni chiamata (1 + 5 per gli argomenti): costa e rende il riassunto meno preciso. Il chunking della Fase 4 serve.
- **`max_tokens=1024` nel tutorial**: con i modelli che ragionano prima di rispondere, il ragionamento consuma parte del limite ed è facile troncare l'output. In `call_llm` il default è `max_output_tokens=16000`.
- **Chiave nel posto sbagliato**: la chiave OpenAI era stata messa in `ANTHROPIC_API_KEY` (dal vecchio `.env.example`). Rinominata in `OPENAI_API_KEY`, che è la variabile letta da `OpenAI()`.

## 5. Appunti su PocketFlow (0.1)

Tutto il framework sta in [`pocketflow/__init__.py`](https://github.com/The-Pocket/PocketFlow/blob/main/pocketflow/__init__.py). Le idee principali:

**Il ciclo di un nodo.** `BaseNode._run(shared)` fa esattamente:

```python
p = self.prep(shared)  # legge dallo shared store
e = self._exec(p)  # lavoro "puro": LLM, rete, calcolo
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

_Bozza da rivedere e riscrivere con parole tue._

- Un nodo PocketFlow separa la lettura (`prep`), il lavoro (`exec`) e la scrittura (`post`). Tenere `exec` senza accesso allo shared store lo rende testabile da solo e sicuro da ritentare.
- Il controllo del flusso non sta nel Flow ma nei nodi: è `post` a scegliere il ramo, restituendo un'azione. Un ramo non previsto termina il flow senza errori, quindi conviene coprire tutte le azioni con dei test.
- I retry valgono solo per `exec`. Perché funzionino, le funzioni chiamate da `exec` devono sollevare un'eccezione quando falliscono, non restituire un valore "di errore": per questo `call_llm` solleva `LLMError`.
- Il tutorial manda il transcript intero in ogni chiamata LLM. Va bene per video di 15-20 minuti (circa 25 secondi e 6 chiamate per video), non per un podcast di 3 ore: serve il Map-Reduce con `BatchNode`.
- Le librerie che usano servizi esterni cambiano in fretta (`youtube-transcript-api` 1.0 ha rotto il tutorial): versioni bloccate nel lockfile e una utility isolata limitano i danni.

## 6. Come provare

```bash
uv sync
cp .env.example .env                                       # poi inserisci OPENAI_API_KEY
uv run pytest                                              # 5 test dell'esercizio 0.3
uv run python experiments/branching_flow.py "https://youtu.be/dQw4w9WgXcQ"
uv run python experiments/branching_flow.py "non-un-url"   # ramo "invalid"
uv run python -m app.utils.call_llm                        # 0.5: chiamata di prova

# 0.2: tutorial con le modifiche della Fase 0
git clone https://github.com/The-Pocket/PocketFlow-Tutorial-Youtube-Made-Simple reference/tutorial
git -C reference/tutorial apply ../../experiments/tutorial-phase0.patch
cd reference/tutorial
uv run --project ../.. python utils/youtube_processor.py "https://www.youtube.com/watch?v=kCc8FmEb1nY"
uv run --project ../.. python main.py --url "https://www.youtube.com/watch?v=aircAruvnKk"   # crea output.html
```

Utility YouTube (0.2), solo metadati e transcript:

| Video | Lingua | Caratteri del transcript |
| --- | --- | --- |
| Lex Fridman Podcast #459 (DeepSeek, China, OpenAI...) | en | 320.843 |
| Andrej Karpathy, "Let's build GPT: from scratch" | en | 110.755 |
| 3Blue1Brown, "But what is a neural network?" | en | 18.430 |
| Simon Sinek, "How Great Leaders Inspire Action" (TED) | en | 16.778 |
| Rick Astley, "Never Gonna Give You Up" | en | 2.089 |

Flow completo del tutorial con `gpt-5.4-mini` (5 argomenti e 15 domande per video, HTML generato senza errori):

| Video | Tempo totale |
| --- | --- |
| Rick Astley, "Never Gonna Give You Up" | 26 s |
| 3Blue1Brown, "But what is a neural network?" | 24 s |
| Simon Sinek, "How Great Leaders Inspire Action" | 28 s |
