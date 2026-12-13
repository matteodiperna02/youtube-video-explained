# Fase 1.5: riassunti scritti a mano

Due riassunti fatti leggendo il transcript, senza LLM, per capire che cosa rende "buono" un riassunto e fissare il formato del report (vedi [01-analisi.md](01-analisi.md), sezione 7). In fondo il confronto con il riassunto prodotto da `gpt-5.4-mini` con un prompt semplice.

---

## Video breve: "But what is a neural network?" (3Blue1Brown, 18 min)

https://www.youtube.com/watch?v=aircAruvnKk · lingua del transcript: inglese (manuale)

### Sintesi

Il video spiega che cos'è una rete neurale, guardando solo alla sua struttura e non ancora a come impara. L'esempio è una rete che riconosce cifre scritte a mano in immagini di 28x28 pixel. La rete è presentata come una grande funzione matematica: 784 numeri in ingresso, 10 in uscita, circa 13.000 parametri (pesi e bias) da regolare. L'apprendimento sarà l'argomento del video successivo.

### Punti chiave

- Un "neurone" è solo un contenitore di un numero tra 0 e 1, la sua attivazione.
- La rete d'esempio ha 784 neuroni di input (uno per pixel), due strati nascosti da 16 neuroni e 10 neuroni di output (uno per cifra).
- L'idea degli strati: i primi riconoscono piccoli bordi, i successivi forme (cerchi, linee), l'ultimo le cifre.
- Ogni neurone calcola una somma pesata delle attivazioni precedenti, aggiunge un bias e la "schiaccia" tra 0 e 1 con la sigmoide.
- In totale circa 13.000 pesi e bias: "imparare" significa trovare valori giusti per tutti questi numeri.
- In notazione matriciale il passaggio tra strati è σ(Wa + b), per questo l'algebra lineare è centrale nel machine learning.
- Le reti moderne usano poco la sigmoide e preferiscono ReLU, più facile da addestrare.

### Sezioni

**[0:00] Perché riconoscere una cifra è difficile.** Il cervello riconosce un "3" scritto male senza sforzo, anche se i pixel cambiano da un'immagine all'altra. Scrivere un programma che faccia lo stesso è invece difficilissimo. Il video si limita alla struttura della rete; l'apprendimento è nel video successivo.

**[2:00] Neuroni e strati.** Un neurone contiene un numero tra 0 e 1. Lo strato di input ha 784 neuroni, uno per pixel, con la luminosità del pixel; quello di output ne ha 10, uno per cifra. In mezzo, due strati nascosti da 16 neuroni (una scelta arbitraria). Le attivazioni di uno strato determinano quelle dello strato successivo, e la cifra scelta è il neurone di output più acceso.

**[5:00] Perché proprio una struttura a strati.** Riconosciamo le cifre per componenti: un 9 è un cerchio in alto più una linea a destra. La speranza è che il penultimo strato riconosca queste componenti e il secondo strato i piccoli bordi che le compongono. Lo stesso schema a livelli di astrazione vale per altri compiti, come il riconoscimento del parlato.

**[8:00] Pesi, bias e sigmoide.** Ogni connessione ha un peso: il neurone calcola la somma pesata delle attivazioni dello strato precedente. Con pesi positivi in una zona e negativi intorno, il neurone si accende in presenza di un bordo in quella zona. La sigmoide porta il risultato tra 0 e 1 e il bias decide quanto alta deve essere la somma perché il neurone si attivi.

**[11:00] 13.000 parametri e il significato di "imparare".** Solo tra input e primo strato nascosto ci sono 784 × 16 pesi e 16 bias; in tutta la rete circa 13.000 parametri. Imparare significa trovare valori adatti per tutti. Capire che cosa rappresentano i pesi aiuta a non trattare la rete come una scatola nera.

**[13:00] Notazione con matrici.** Le attivazioni di uno strato diventano un vettore, i pesi una matrice, i bias un altro vettore: il passaggio tra strati si scrive σ(Wa + b). È più compatto e più veloce da calcolare, perché le librerie ottimizzano il prodotto tra matrici. Tutta la rete è quindi una funzione da 784 numeri a 10 numeri.

**[17:00] Sigmoide o ReLU (con Lisha Li).** La sigmoide veniva dall'analogia con i neuroni biologici, attivi o inattivi. Oggi si usa soprattutto ReLU, max(0, a), perché rende molto più facile addestrare reti profonde.

### Conclusioni

Una rete neurale non è magia: è una funzione con molti parametri, organizzata in strati che passano da pixel a bordi, forme e cifre. Capire struttura e notazione è la base per il prossimo passo, cioè come la rete trova da sola i valori dei parametri.

---

## Video lungo: "Let's build GPT: from scratch, in code, spelled out." (Andrej Karpathy, 1 h 56 min)

https://www.youtube.com/watch?v=kCc8FmEb1nY · lingua del transcript: inglese (manuale)

### Sintesi

Karpathy costruisce da zero, in PyTorch, un piccolo modello linguistico basato sul Transformer, la stessa architettura di ChatGPT. Il modello lavora carattere per carattere e viene addestrato su Tiny Shakespeare, circa un milione di caratteri. Partendo da un modello bigram (loss di validazione circa 2,5), aggiunge self-attention, multi-head attention, feed-forward, connessioni residue, layer norm e dropout, fino a circa 1,48 con un modello da circa 10 milioni di parametri. Chiude spiegando che cosa manca per arrivare a ChatGPT: pre-training su scala enorme e fine-tuning per renderlo un assistente.

### Punti chiave

- ChatGPT è un modello linguistico: completa una sequenza di token, in modo probabilistico.
- L'architettura è il Transformer del paper "Attention Is All You Need" (2017); il codice completo è nella repo nanoGPT.
- Tokenizzazione a caratteri: 65 simboli (GPT-2 usa invece circa 50.000 token con BPE); dati divisi 90% training, 10% validazione.
- Self-attention: ogni token emette query, key e value; le affinità query·key, con maschera causale, softmax e scala 1/√head_size, decidono quanta informazione raccogliere dai token precedenti.
- Ogni aggiunta riduce la loss di validazione: bigram 2,5 → una testa di attenzione 2,4 → multi-head 2,28 → feed-forward 2,24 → connessioni residue 2,08 → layer norm 2,06 → modello scalato 1,48.
- Il modello finale (6 strati, 6 teste, embedding 384, contesto 256, dropout 0,2) richiede circa 15 minuti su una GPU A100.
- Per arrivare a ChatGPT servono pre-training (GPT-3: 175 miliardi di parametri, 300 miliardi di token) e fine-tuning in più passi: esempi domanda-risposta, modello di reward, PPO.

### Sezioni

**[0:00] Che cos'è ChatGPT e obiettivo della lezione.** ChatGPT genera testo un token alla volta e dà risposte diverse allo stesso prompt: è un modello linguistico probabilistico. Sotto c'è il Transformer, nato nel 2017 per la traduzione automatica. L'obiettivo è scrivere da zero un Transformer a livello di carattere su Tiny Shakespeare; il risultato finito è nanoGPT, due file da circa 300 righe che riproducono GPT-2 da 124 milioni di parametri.

**[8:00] Dati e tokenizzazione.** Il dataset ha circa un milione di caratteri e 65 caratteri distinti, che formano il vocabolario. Encoder e decoder trasformano caratteri in interi e viceversa. Il confronto con SentencePiece e tiktoken mostra il compromesso: vocabolario piccolo significa sequenze lunghe. Il 90% dei dati va al training, il 10% alla validazione per misurare l'overfitting.

**[14:00] Blocchi di contesto e batch.** Il modello vede blocchi di lunghezza fissa (`block_size`, qui 8). Un blocco di 9 caratteri contiene 8 esempi di "prossimo carattere", con contesti da 1 a 8. I blocchi sono impilati in batch (4 × 8 = 32 esempi indipendenti) per tenere occupata la GPU.

**[22:00] Il modello di partenza: bigram.** Una tabella di embedding prevede il carattere successivo guardando solo quello attuale. La loss iniziale è 4,87, contro i circa 4,17 attesi da un modello casuale uniforme. Dopo l'addestramento con AdamW la loss scende a circa 2,5 e il testo generato è ancora quasi casuale. Il codice viene poi riorganizzato in uno script con supporto GPU e una stima della loss più stabile.

**[42:00] Il trucco matematico della self-attention.** Per far "parlare" i token con quelli precedenti, la cosa più semplice è fare la media dei vettori passati. Con una matrice triangolare inferiore e un prodotto tra matrici la media si calcola in un colpo solo. La versione con `masked_fill(-inf)` e softmax produce gli stessi pesi, ma permette di renderli dipendenti dai dati.

**[58:00] Self-attention.** Si aggiungono gli embedding di posizione, perché l'attenzione da sola non sa dove si trovano i token. Ogni token emette una query ("cosa cerco"), una key ("cosa contengo") e un value ("cosa comunico"). Le affinità query·key, mascherate verso il futuro e normalizzate con softmax, pesano i value. Il fattore 1/√head_size evita che la softmax diventi troppo "appuntita" all'inizio. Note: l'attenzione è comunicazione su un grafo, senza nozione di spazio; i batch non comunicano tra loro; senza maschera è un encoder; se le key vengono da un'altra sorgente è cross-attention. Con una testa la loss scende a 2,4.

**[1:22:00] Il blocco Transformer.** Più teste in parallelo (multi-head) portano la loss a 2,28; uno strato feed-forward per token, cioè la "riflessione" dopo la comunicazione, a 2,24. Comunicazione e calcolo diventano un blocco ripetuto. Per una rete profonda servono le connessioni residue, un'autostrada per il gradiente (2,08), e la layer norm nella variante pre-norm (2,06).

**[1:38:00] Scalare il modello.** Con dropout 0,2, batch 64, contesto 256, embedding 384, 6 teste e 6 strati, circa 15 minuti su una A100, la loss di validazione arriva a 1,48. Il testo generato ha la forma di Shakespeare ma non ha senso.

**[1:42:00] Decoder-only e nanoGPT.** Il modello costruito è un Transformer solo decoder: la maschera triangolare lo rende autoregressivo. Il paper originale aveva anche un encoder perché traduceva da francese a inglese, con cross-attention verso l'encoder. Il `model.py` di nanoGPT corrisponde quasi riga per riga a quanto scritto; cambiano le teste calcolate in batch e GELU al posto di ReLU.

**[1:48:00] Da qui a ChatGPT.** Il modello ha circa 10 milioni di parametri addestrati su circa 300.000 token; GPT-3 ne ha 175 miliardi su 300 miliardi di token. Il pre-training produce solo un "completatore di documenti". Per un assistente servono esempi domanda-risposta, un modello di reward addestrato su preferenze umane e l'ottimizzazione con PPO: dati per lo più non pubblici.

### Conclusioni

Il cuore di GPT è sorprendentemente piccolo: circa 200 righe di codice per un Transformer decoder-only che impara a prevedere il carattere successivo. La differenza con ChatGPT sta nella scala, cioè dati, parametri e GPU, e nelle fasi di fine-tuning che trasformano il modello in un assistente.

---

## Confronto con il riassunto di `gpt-5.4-mini`

Prompt semplice con il formato qui sopra, transcript raggruppato per minuto. Script: [`experiments/measure_summary_cost.py`](../../experiments/measure_summary_cost.py).

| Aspetto | Riassunto a mano | `gpt-5.4-mini`, prompt semplice | Regola per il report |
| --- | --- | --- | --- |
| Sezioni | 7 (18 min) e 9 (1 h 56 min), divise per argomento | 18 sezioni per 18 min, una al minuto: segue i timestamp del transcript, non gli argomenti | Sezioni per argomento, numero proporzionato alla durata (circa 3-10) |
| Timestamp | `h:mm:ss` oltre l'ora (`[1:22:00]`) | `[102:00]`, illeggibile | Il modello restituisce secondi interi; la formattazione la fa il codice |
| Numeri concreti | Tutti i valori della loss, numero di parametri, iperparametri | Ne riporta pochi ("valori molto più bassi") | Il prompt chiede numeri, nomi e risultati concreti |
| Parti non di contenuto | Escluse (iscrizione al canale, Patreon) | Incluse ("battuta sull'algoritmo di YouTube") | Il prompt chiede di ignorare sponsor, saluti e richieste di iscrizione |
| Formattazione | Uniforme | Grassetti sparsi, a caso | Output strutturato (JSON) e rendering fatto dal codice |
| Fedeltà | — | Nessun errore di contenuto trovato | Va mantenuta: "usa solo il transcript" |
