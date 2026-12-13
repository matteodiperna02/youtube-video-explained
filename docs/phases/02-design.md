# Fase 2: Design del sistema

**Stato: completata.** Tag git: `v0.2`.

## 1. Obiettivo

Progettare flow, nodi, dati e architettura prima di scrivere codice applicativo, seguendo il metodo "Agentic Coding" di PocketFlow, così che le Fasi 3-7 siano solo implementazione.

## 2. Checklist

- [x] 2.1 Design doc in stile "Agentic Coding": [docs/design.md](../design.md).
- [x] 2.2 Flow in Mermaid con i rami `cached`/`new` e `single`/`multi`: [design.md, sezione 2](../design.md#2-flow).
- [x] 2.3 Shared store: chiavi, tipi, chi le scrive e chi le legge: [design.md, sezione 4.1](../design.md#41-shared-store).
- [x] 2.4 Utility con input, output e motivo: [design.md, sezione 3](../design.md#3-utility).
- [x] 2.5 Ogni nodo con tipo, `prep`, `exec`, `post`, retry e fallback: [design.md, sezione 5](../design.md#5-nodi), più la strategia sugli errori nella [sezione 6](../design.md#6-errori-e-affidabilità).
- [x] 2.6 Schema dei dati e formato JSON del report: [architecture.md, sezione 3](../architecture.md#3-schema-dei-dati-bozza-fase-26) e [design.md, sezione 4](../design.md#4-dati).
- [x] 2.7 Architettura a strati: [architecture.md, sezioni 1-2](../architecture.md#1-strati).

Criterio di uscita: design doc completo; nessun codice applicativo ancora scritto. In questa fase sono stati modificati solo file in `docs/`, `README.md` e `worklog.md`.

## 3. Decisioni prese

| Decisione | Alternative scartate | Motivo |
| --- | --- | --- |
| Flow deterministico, non un agente | Agente che sceglie i passi | I passi sono fissi: un flow costa meno, è prevedibile e testabile. |
| `CheckCache` subito dopo `ValidateURL` | Cache dopo i metadati | Un report in cache non fa richieste a YouTube (RNF-11) e risponde in meno di 1 s (RNF-2). |
| Ramo `single`/`multi` deciso da `ChunkTranscript` | Map-Reduce sempre | Fino a circa 28 minuti basta una chiamata; il Map-Reduce serve solo ai video lunghi. Il ramo `single` è anche il "Summarize semplice" della Fase 3. |
| Metadati da YouTube Data API v3 | `yt-dlp`, solo oEmbed | API ufficiale con chiave, non soggetta al blocco degli IP cloud. Dà descrizione, durata, stato live e restrizioni di età **prima** di chiedere il transcript. Senza chiave, modalità ridotta con oEmbed. |
| Output dell'LLM strutturato con Pydantic (`responses.parse`) | YAML da estrarre a mano come nel tutorial | Niente parsing fragile; validazione automatica; gli stessi modelli producono il JSON del report. |
| Marcatori `[m:ss]` nel testo inviato all'LLM; tempi formattati dal codice | Timestamp scritti liberamente dal modello | Nella Fase 1 il modello ha inventato tempi sbagliati di 10 minuti e scritto `[102:00]`. |
| Errori definitivi restituiti come valore da `exec`; errori temporanei come eccezione | Eccezioni ovunque | PocketFlow ritenta ogni eccezione di `exec`: con `IpBlocked` rifarebbe richieste a YouTube, contro RNF-11. |
| Store passati ai nodi nel costruttore | Connessione al database creata nei nodi | Lo stesso flow usa file (Fase 3), MySQL (Fase 5) e store in memoria (test). |
| Tabelle `transcripts` e `analysis_jobs` in più rispetto alla roadmap | Solo le 4 tabelle della roadmap | Transcript scaricato una volta sola (RNF-11); stato dei job per la Fase 6 e conteggio del limite giornaliero (RNF-7). |
| Report salvato come JSON in MySQL | Una tabella per sezioni e punti chiave | Si legge sempre intero e il formato cambierà con le versioni del prompt; le colonne usate nelle query restano colonne. |
| Job in background con `BackgroundTasks` di FastAPI | Coda con Redis fin da subito | Basta per l'MVP; i servizi non cambiano se in futuro si passa a una coda. |
| Stima dei token con 4,8 caratteri per token | `tiktoken` | Misura della Fase 1, nessuna dipendenza in più; per decidere i blocchi basta una stima. |

## 4. Problemi incontrati

- **Ritentare non è sempre sicuro.** Il meccanismo di retry di PocketFlow non distingue i tipi di errore. Per i nodi YouTube serve un pattern esplicito: gli errori definitivi escono da `exec` come valore e `post` li trasforma in errori di dominio ([design.md, sezione 6.1](../design.md#61-errori-definitivi-e-temporanei)).
- **La roadmap motivava il Map-Reduce con i limiti di contesto**, ma la Fase 1 ha mostrato che un video di 3 ore entra in una sola chiamata. Il design tiene entrambe le strade e la Fase 4 dovrà confrontarle sulla qualità.
- **Due sessioni di lavoro in parallelo** hanno scritto gli stessi file della Fase 1 e moltiplicato le richieste a YouTube fino al blocco dell'IP. D'ora in poi si lavora in una sessione alla volta, e la Fase 3 userà transcript salvati per lo sviluppo.

## 5. Cosa ho imparato

_Bozza da rivedere e riscrivere con parole tue._

- Il metodo "Agentic Coding" obbliga a decidere chi scrive ogni chiave dello shared store: la tabella "scritta da / letta da" ha fatto emergere che `report` arriva da due nodi diversi (`BuildReport` o `CheckCache`), e che quindi `RenderReport` deve funzionare in entrambi i casi.
- I rami del flow servono per le decisioni di business (`cached`/`new`, `single`/`multi`); gli errori conviene trattarli come eccezioni, altrimenti il diagramma si riempie di frecce verso nodi d'errore.
- Il punto in cui avviene un controllo conta quanto il controllo stesso: verificare durata, live e restrizioni con i metadati, prima del transcript, evita richieste a YouTube.
- Separare costruzione (`BuildReport`) e presentazione (`RenderReport`) permette di salvare un solo formato e generare gli altri.

## 6. Come verificare

Il risultato di questa fase è documentazione. I diagrammi Mermaid si vedono su GitHub o nell'anteprima Markdown dell'editor:

- [docs/design.md](../design.md): requisiti, flow, utility, dati, nodi, errori.
- [docs/architecture.md](../architecture.md): strati, sequenze CLI e web, schema del database.

Il test di questa fase è una domanda: ogni riga della tabella dei casi limite della Fase 1 corrisponde a un codice d'errore e a un nodo che lo rileva ([design.md, sezione 6.2](../design.md#62-errori-di-dominio))?
