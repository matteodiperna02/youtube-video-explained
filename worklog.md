# Worklog

## Fase 0 - Preparazione e studio di PocketFlow (in corso)

- Letta la roadmap in `docs/complete-roadmap.md` e controllato lo stato della repo: solo `README.md`, `docs/` e `worklog.md` vuoto.
- Verificato l'ambiente: Python di sistema 3.9.6, `uv` disponibile, nessuna chiave LLM (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`) nell'ambiente.
- Clonati in `reference/`, cartella esclusa da git: il tutorial `PocketFlow-Tutorial-Youtube-Made-Simple` e il sorgente di `PocketFlow`.
- Letto `pocketflow/__init__.py` (99 righe) e i file del tutorial: `flow.py`, `main.py`, `utils/youtube_processor.py`, `utils/call_llm.py`, `requirements.txt`.
- Creato `pyproject.toml` (Python >=3.12) con le dipendenze `pocketflow==0.0.3`, `youtube-transcript-api` 1.x, `anthropic`, `python-dotenv` e `pyyaml`; nei gruppi `dev` (`pytest`, `ruff`) e `tutorial` (`requests`, `beautifulsoup4`); configurazione di Ruff e pytest.
- Installato Python 3.12 con `uv python install 3.12`, creato `.python-version`, eseguito `uv sync`: ambiente `.venv` e `uv.lock` creati.
- Verificate le versioni installate: `anthropic` 2.20.0, `pocketflow` 0.0.3, `youtube-transcript-api` 1.2.6; esaminata la nuova API (`YouTubeTranscriptApi().fetch()`, `list()`, eccezioni).
- Riscritto `reference/tutorial/utils/youtube_processor.py`:
  - `fetch()` al posto di `get_transcript()`, rimossa nella 1.0;
  - lingua preferita `en`/`it`, poi qualsiasi lingua disponibile;
  - titolo da oEmbed invece dello scraping del tag `<title>`;
  - URL passabile da riga di comando.
- Provata l'utility su 3 video: Lex Fridman #459 (320.843 caratteri di transcript), Karpathy "Let's build GPT" (110.755), Rick Astley (2.089). Tutti riusciti.
- Creata la struttura delle cartelle: `app/core`, `app/utils`, `app/db`, `app/cli`, `app/web`, `tests/`, `experiments/`, `docs/phases/`.
- Scritto `app/utils/call_llm.py`:
  - modello (`LLM_MODEL`, default `claude-opus-5-5`) ed effort (`LLM_EFFORT`, default `medium`) letti da `.env`;
  - fallback lato server in caso di rifiuto;
  - `LLMError` su rifiuto o output troncato;
  - test manuale nel blocco `__main__`.
- Sostituito `reference/tutorial/utils/call_llm.py` (era AnthropicVertex) con un rimando alla `call_llm` del progetto; verificato che `flow.py` del tutorial si importa.
- Scritto l'esercizio `experiments/branching_flow.py`: un Flow `ValidateURL` con ramo `valid` verso `ExtractInfo` (retry e `exec_fallback`) e ramo `invalid` verso `ReportError`.
- Scritti 5 test in `tests/test_branching_flow.py`: 3 formati di URL validi, URL non valido, fallback dopo retry esauriti. Tutti verdi; Ruff pulito.
- Creati `.gitignore`, `.env.example` (`ANTHROPIC_API_KEY`, `LLM_MODEL`, `LLM_EFFORT`) e `LICENSE` (MIT).
- Aggiornato `README.md`: stato del progetto, tabella delle 11 fasi, avvio rapido con `uv`, struttura della repo, licenza.
- Scritto `docs/phases/00-setup.md`: obiettivo, checklist, decisioni e alternative scartate, problemi incontrati, appunti su PocketFlow, come provare.
- Salvate le modifiche al tutorial in `experiments/tutorial-phase0.patch`, riapplicabili con `git apply`.
- Provata `python -m app.utils.call_llm`: fallisce solo per mancanza di credenziali, come previsto.

**Da completare per chiudere la fase:**

- Inserire `ANTHROPIC_API_KEY` in `.env` e ripetere la chiamata di prova (0.5).
- Far girare il flow completo del tutorial con `main.py` (0.2).
- Studio personale di PocketFlow (0.1) e sezione "Cosa ho imparato" in `docs/phases/00-setup.md`.
- Tag git `v0.0`.
