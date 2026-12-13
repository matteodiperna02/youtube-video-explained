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
