# How Parallel works

[Rayan Ali](https://github.com/rayanali2) · [Hamzah Ali](https://github.com/Humza1423)

## Two separate kinds of learning

**Retrieval** changes what the model reads before generating each message. On import, Parallel reconstructs each side of the conversation. When you run it, the program rebuilds a profile and indexes exchanges from the allowed prefix. It looks for past incoming messages similar to the current situation, then extracts how that speaker replied. The current implementation uses samples of that wording alongside a statistical description of the speaker. It doesn't tell the model to repeat the old events.

**Fine-tuning** changes parameters the model uses to write. Each training example ends just before one real response. The input is the earlier dialogue. The label is what the selected person actually wrote. Predicting the target response gives a loss. MLX computes gradients for small matrices attached to the last eight layers, while the original model stays frozen. Inference can later load those matrices for the corresponding speaker. The matrix file is a private derivative of the training data.

More remembered details can improve a reply while extra training hurts it. Parallel tests the difference by holding out whole later sessions. [Training guide](docs/training.md)

## Runtime

```mermaid
flowchart LR
    A[Instagram JSON pages] --> B[RAM preview]
    B --> C[Approved, filtered thread]
    C --> D[(SQLCipher)]
    D --> E[Prefix through selected message]
    E --> F[Two speaker profiles and exchange indices]
    F --> G[Versioned run]
    G --> H[Nonchalant ↔ partner A]
    G --> I[Kind and outgoing ↔ partner B]
    G --> J[Direct ↔ partner C]
    H --> K[Snapshot stream]
    I --> K
    J --> K
    K --> L[Compare and fork]
```

- **Import.** Archive paths are inspected without extracting files. JSON is normalized and deduplicated. Same-speaker bubbles within 90 seconds form a burst. Six hours separates sessions. Unsupported media is represented by a placeholder. The app never fetches an attachment.
- **Memory.** Each response is linked to its preceding exchange or a valid reply reference. The index scores incoming contexts using inverse-frequency token overlap and local multilingual E5 cosine similarity. A bounded candidate pool keeps long archives practical. A lexical search over the entire prefix contributes additional candidates. Each input passage is capped at 96 embedding tokens. This can miss distant or subtle matches.
- **Profiles.** Measurements include message lengths, burst structure, common words, turn-taking and conditional observations. Some contextual patterns use English expressions. The nearest examples influence typical length and the chance of writing multiple bubbles, smoothed with the speaker's overall habits. These are hints for the model. An agent can depart from them.
- **Simulation.** A single GPU worker alternates the two roles, batching ready lanes together. The partner never sees the style label, new-topic instruction or another lane's draft. Only the first lane consumes a manually written opener. Each lane has a separate transcript. The last 12 history bubbles plus recent simulated turns are bounded by the prompt budget. No tools or network actions are available to the agents.
- **Validation.** Reject malformed responses, normalized quotations and repeated turns. Retry an affected lane once. Omit retrieved examples when retrying a quotation. A closing marker, mutual farewell, agreement heuristic, repetition guard, cancellation or turn cap can stop a branch. These checks cannot detect every hallucination. Comparisons count observable differences and attach existing transcript IDs.
- **Persistence.** The server saves a revision number, anchor, selected styles, active adapter IDs, generated turns, retrieval references, progress and usage. Reconnecting retrieves the latest snapshot. Forks copy only the selected prefix in the changed lane. If the history or active adapters changed, start a fresh run.
- **Training.** Training and evaluation share the queue with generation. Opting out removes stored weights, training jobs and blind reviews. Removing messages invalidates dependent simulations. Older starting points omit full-history corrections and adapters. Training never uses simulation output.

## Backtesting

The same single GPU worker can run an independent three-mode backtest without training. It samples new completions using a prefix-only memory and common seeds, then evaluates hidden response log loss in a separate forward pass. A fourth condition loads a verified trained adapter on the retrieval prompt. Pairs, votes and scores are encrypted. Sampling repeats never add independent votes. [Measured outcomes](docs/studio/held-out.md)

## Engineering boundaries

A process-local queue fits a single trusted user. A Mac restart interrupts inference. Transcript recovery is durable, resuming GPU state is unsupported. Voice controls are soft instructions. Long comparisons and masks can overfit an individual's specific vocabulary. The model cannot infer unexpressed thoughts. Texts written to different people may sound different, so profiles stay specific to a conversation.

This is a local simulation environment. Enabling a public multi-user service would require separate isolation, authentication, consent, usage and privacy work.

[Verification notes](docs/studio/verification.md) · [Access](docs/access.md)
