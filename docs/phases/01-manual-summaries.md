# Phase 1.5: summaries written by hand

Two summaries made by reading the transcript, without an LLM, to understand what makes a summary "good" and to fix the report format (see [01-analysis.md](01-analysis.md), section 7). At the end, the comparison with the summary produced by `gpt-5.4-mini` with a simple prompt.

---

## Short video: "But what is a neural network?" (3Blue1Brown, 18 min)

https://www.youtube.com/watch?v=aircAruvnKk · transcript language: English (manual)

### Overview

The video explains what a neural network is, looking only at its structure and not yet at how it learns. The example is a network that recognizes handwritten digits in 28x28 pixel images. The network is presented as one big mathematical function: 784 numbers in, 10 out, about 13,000 parameters (weights and biases) to tune. Learning will be the topic of the next video.

### Key points

- A "neuron" is just a container for a number between 0 and 1, its activation.
- The example network has 784 input neurons (one per pixel), two hidden layers of 16 neurons and 10 output neurons (one per digit).
- The idea behind the layers: the first ones recognize small edges, the next ones shapes (loops, lines), the last one the digits.
- Each neuron computes a weighted sum of the previous activations, adds a bias and "squishes" it between 0 and 1 with the sigmoid.
- About 13,000 weights and biases in total: "learning" means finding the right values for all these numbers.
- In matrix notation the step between layers is σ(Wa + b), which is why linear algebra is central to machine learning.
- Modern networks rarely use the sigmoid and prefer ReLU, which is easier to train.

### Sections

**[0:00] Why recognizing a digit is hard.** The brain recognizes a sloppy "3" effortlessly, even though the pixels change from one image to the next. Writing a program that does the same is extremely hard. The video covers only the structure of the network; learning is in the next video.

**[2:00] Neurons and layers.** A neuron holds a number between 0 and 1. The input layer has 784 neurons, one per pixel, holding the pixel's brightness; the output layer has 10, one per digit. In between, two hidden layers of 16 neurons (an arbitrary choice). The activations of one layer determine those of the next, and the chosen digit is the brightest output neuron.

**[5:00] Why a layered structure.** We recognize digits by their components: a 9 is a loop at the top plus a line on the right. The hope is that the second-to-last layer recognizes these components and the second layer the small edges that make them up. The same pattern of abstraction levels applies to other tasks, such as speech recognition.

**[8:00] Weights, biases and sigmoid.** Each connection has a weight: the neuron computes the weighted sum of the previous layer's activations. With positive weights in one area and negative ones around it, the neuron lights up when there is an edge in that area. The sigmoid brings the result between 0 and 1, and the bias decides how high the sum must be for the neuron to activate.

**[11:00] 13,000 parameters and what "learning" means.** Between the input and the first hidden layer alone there are 784 × 16 weights and 16 biases; about 13,000 parameters in the whole network. Learning means finding suitable values for all of them. Understanding what the weights represent helps avoid treating the network as a black box.

**[13:00] Matrix notation.** A layer's activations become a vector, the weights a matrix, the biases another vector: the step between layers is written σ(Wa + b). It is more compact and faster to compute, because libraries optimize matrix multiplication. The whole network is therefore a function from 784 numbers to 10 numbers.

**[17:00] Sigmoid or ReLU (with Lisha Li).** The sigmoid came from the analogy with biological neurons, either active or inactive. Today ReLU, max(0, a), is used most, because it makes deep networks much easier to train.

### Conclusions

A neural network is not magic: it is a function with many parameters, organized in layers that go from pixels to edges, shapes and digits. Understanding the structure and notation is the basis for the next step, namely how the network finds the parameter values on its own.

---

## Long video: "Let's build GPT: from scratch, in code, spelled out." (Andrej Karpathy, 1 h 56 min)

https://www.youtube.com/watch?v=kCc8FmEb1nY · transcript language: English (manual)

### Overview

Karpathy builds from scratch, in PyTorch, a small language model based on the Transformer, the same architecture as ChatGPT. The model works character by character and is trained on Tiny Shakespeare, about one million characters. Starting from a bigram model (validation loss about 2.5), he adds self-attention, multi-head attention, feed-forward, residual connections, layer norm and dropout, down to about 1.48 with a model of about 10 million parameters. He closes by explaining what is missing to get to ChatGPT: pre-training at huge scale and fine-tuning to make it an assistant.

### Key points

- ChatGPT is a language model: it completes a sequence of tokens, probabilistically.
- The architecture is the Transformer from the paper "Attention Is All You Need" (2017); the full code is in the nanoGPT repo.
- Character-level tokenization: 65 symbols (GPT-2 instead uses about 50,000 tokens with BPE); data split 90% training, 10% validation.
- Self-attention: each token emits a query, a key and a value; the query·key affinities, with a causal mask, softmax and 1/√head_size scaling, decide how much information to gather from the previous tokens.
- Each addition lowers the validation loss: bigram 2.5 → one attention head 2.4 → multi-head 2.28 → feed-forward 2.24 → residual connections 2.08 → layer norm 2.06 → scaled-up model 1.48.
- The final model (6 layers, 6 heads, embedding 384, context 256, dropout 0.2) takes about 15 minutes on an A100 GPU.
- Getting to ChatGPT requires pre-training (GPT-3: 175 billion parameters, 300 billion tokens) and multi-step fine-tuning: question-answer examples, a reward model, PPO.

### Sections

**[0:00] What ChatGPT is and the goal of the lecture.** ChatGPT generates text one token at a time and gives different answers to the same prompt: it is a probabilistic language model. Underneath is the Transformer, born in 2017 for machine translation. The goal is to write a character-level Transformer from scratch on Tiny Shakespeare; the finished result is nanoGPT, two files of about 300 lines that reproduce the 124-million-parameter GPT-2.

**[8:00] Data and tokenization.** The dataset has about one million characters and 65 distinct characters, which form the vocabulary. Encoder and decoder turn characters into integers and back. The comparison with SentencePiece and tiktoken shows the trade-off: a small vocabulary means long sequences. 90% of the data goes to training, 10% to validation to measure overfitting.

**[14:00] Context blocks and batches.** The model sees fixed-length blocks (`block_size`, 8 here). A block of 9 characters contains 8 "next character" examples, with contexts from 1 to 8. Blocks are stacked into batches (4 × 8 = 32 independent examples) to keep the GPU busy.

**[22:00] The starting model: bigram.** An embedding table predicts the next character by looking only at the current one. The initial loss is 4.87, against the about 4.17 expected from a uniform random model. After training with AdamW the loss drops to about 2.5 and the generated text is still almost random. The code is then reorganized into a script with GPU support and a more stable loss estimate.

**[42:00] The mathematical trick of self-attention.** To let tokens "talk" to the previous ones, the simplest thing is to average the past vectors. With a lower-triangular matrix and a matrix multiplication the average is computed in one go. The version with `masked_fill(-inf)` and softmax produces the same weights, but allows them to depend on the data.

**[58:00] Self-attention.** Position embeddings are added, because attention alone does not know where tokens are. Each token emits a query ("what I am looking for"), a key ("what I contain") and a value ("what I communicate"). The query·key affinities, masked toward the future and normalized with softmax, weight the values. The 1/√head_size factor keeps the softmax from becoming too "peaky" at the start. Notes: attention is communication over a graph, with no notion of space; batches do not communicate with each other; without the mask it is an encoder; if the keys come from another source it is cross-attention. With one head the loss drops to 2.4.

**[1:22:00] The Transformer block.** Several heads in parallel (multi-head) bring the loss to 2.28; a per-token feed-forward layer, i.e. the "thinking" after communication, to 2.24. Communication and computation become a repeated block. A deep network needs residual connections, a highway for the gradient (2.08), and layer norm in the pre-norm variant (2.06).

**[1:38:00] Scaling the model.** With dropout 0.2, batch 64, context 256, embedding 384, 6 heads and 6 layers, about 15 minutes on an A100, the validation loss reaches 1.48. The generated text has the shape of Shakespeare but makes no sense.

**[1:42:00] Decoder-only and nanoGPT.** The model built is a decoder-only Transformer: the triangular mask makes it autoregressive. The original paper also had an encoder because it translated from French to English, with cross-attention to the encoder. nanoGPT's `model.py` matches what was written almost line by line; the differences are heads computed in batch and GELU instead of ReLU.

**[1:48:00] From here to ChatGPT.** The model has about 10 million parameters trained on about 300,000 tokens; GPT-3 has 175 billion on 300 billion tokens. Pre-training only produces a "document completer". An assistant needs question-answer examples, a reward model trained on human preferences and optimization with PPO: data that is mostly not public.

### Conclusions

The heart of GPT is surprisingly small: about 200 lines of code for a decoder-only Transformer that learns to predict the next character. The difference from ChatGPT lies in scale, i.e. data, parameters and GPUs, and in the fine-tuning stages that turn the model into an assistant.

---

## Comparison with the `gpt-5.4-mini` summary

Simple prompt with the format above, transcript grouped by minute. Script: [`experiments/measure_summary_cost.py`](../../experiments/measure_summary_cost.py).

| Aspect | Hand-written summary | `gpt-5.4-mini`, simple prompt | Rule for the report |
| --- | --- | --- | --- |
| Sections | 7 (18 min) and 9 (1 h 56 min), split by topic | 18 sections for 18 min, one per minute: it follows the transcript timestamps, not the topics | Sections by topic, number proportional to duration (about 3-10) |
| Timestamps | `h:mm:ss` past one hour (`[1:22:00]`) | `[102:00]`, unreadable | The model returns integer seconds; the code does the formatting |
| Concrete numbers | All loss values, number of parameters, hyperparameters | Reports few of them ("much lower values") | The prompt asks for concrete numbers, names and results |
| Non-content parts | Excluded (channel subscription, Patreon) | Included ("joke about the YouTube algorithm") | The prompt asks to ignore sponsors, greetings and subscribe requests |
| Formatting | Consistent | Bold text scattered at random | Structured output (JSON) and rendering done by the code |
| Faithfulness | — | No content errors found | Must be kept: "use only the transcript" |
