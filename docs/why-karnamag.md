# Why Karnamag? Choosing a tool for recorded AI-agent regression testing

> Scope: Karnamag **v0.1.0-preview**, Apache-2.0. Maintainer-authored selection guide, not an independent benchmark. Other tools' capabilities below are drawn from their public documentation as reviewed on 29 December 2026; those tools were not independently executed or benchmarked for this guide.

## The decision in one sentence

Choose Karnamag when you need to inspect and compare a **bounded sequence of recorded model/tool interactions**, reproduce its responses without invoking live tools, and check a small, explicit observed tool contract locally before shipping a change.

It is deliberately a complement to agent frameworks, production observability, and broader evaluation platforms. It is not a replacement for any of them.

## When this matters

- A tool may have committed a write even though the agent received an error. Re-running the action during debugging can create another effect.
- A model or tool change may alter the recorded request sequence. A successful final answer alone does not establish that the interaction followed the same path.
- A team may need portable regression evidence that can be inspected without access to the original provider account or service.

The [lost-acknowledgement experiment](case-studies/lost-ack/README.md) makes the first problem concrete. Three independent runs exercised actual local SQLite writes with a scripted controller and an injected post-commit timeout. The unsafe retry inserted duplicate ticket rows. Across 303 recorded-only replays, no additional rows were created and each database's bytes stayed unchanged. A destination-side idempotency fix prevented duplicates on a fresh execution. That last result is not functionality supplied by Karnamag.

## What you can use today

| Need | Karnamag mechanism | What it does not prove |
|---|---|---|
| Inspect recorded evidence | Local browser workbench and portable versioned JSON cases | Capture completeness or correctness of the original agent |
| Repeat evidence without executing the actions | Recorded-only replay verifies operation, normalized request and sequence count before returning saved responses | Autonomous agent re-execution, success under a new model, or global network isolation |
| Pinpoint a change | Deterministic step-level diff highlights changed, inserted or removed interactions | Whether every difference is an undesirable regression |
| Add a small CI contract | Observed tool allowlist, argument schema and maximum call count; machine-readable policy report and exit status | Runtime enforcement, destination state, or approval ordering. Unsupported evidence is reported as insufficient. |
| Keep the first use lightweight | Python 3.11+, no third-party runtime dependencies, CLI, local workbench, no account/API key for the fixture walkthrough | Production deployment, streaming capture, hosted collaboration or unrestricted provider integration |

[Reproduce a regression using the released wheel](11-reproduce-agent-regression.md) · [See the actual runtime walkthrough](https://github.com/MahdiNavaei/Karnamag/releases/download/v0.1.0-preview/Karnamag-v0.1.0-interactive-walkthrough.mp4)

## How it fits alongside other tools

The tools below overlap in purpose but solve different tasks. This is a choice guide, not a feature leaderboard. A feature not listed here should not be interpreted as absent.

| Project | Choose it for | How Karnamag fits |
|---|---|---|
| [Langfuse](https://langfuse.com/docs/evaluation/get-started/evaluate-experiments) | Production tracing, datasets, experiments and quality analysis | Use Karnamag for a small, standalone recorded-interaction contract and local evidence review. It does not provide production monitoring or Langfuse's dataset and evaluation platform. |
| [LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results) and [AgentEvals](https://docs.langchain.com/oss/python/langchain/test/evals) | Tracing, trajectory evaluation and experiment comparison across agent versions | Karnamag compares the saved interaction stream and returns recorded values only. It does not offer a hosted experiment service or semantic grading. |
| [Promptfoo](https://www.promptfoo.dev/docs/guides/trace-based-agent-evals/) | Declarative model/prompt testing, trace-based assertions, red teaming and CI; its [cache](https://www.promptfoo.dev/docs/configuration/caching/) can reuse successful API responses | Karnamag is a narrow alternative for inspecting saved evidence and testing exact recorded request matching. It is not a general model comparison or security scanner. Promptfoo's local/CI capabilities are real and should not be discounted. |
| [AgentReplay (ritankarsaha)](https://github.com/ritankarsaha/AgentReplay) | Automatic SDK instrumentation, local replay, classification and generated regression tests. Its documented quickstart uses an account/API key for the dashboard; the SDK/CLI are Apache-2.0 and hosted components have separate source-available terms. | Karnamag's released fixture/workbench use requires no signup or key. Its capture is explicit and narrower; it does not offer automatic broad SDK instrumentation or generated pytest tests. |
| [Agent Replay (agent-experience)](https://github.com/agent-experience/agent-replay) | Local trace analysis, ten documented deterministic failure detectors and language-neutral trace import | Both emphasize local recorded evidence and avoid invoking side-effectful tools during their replay/analysis path. Choose Karnamag for the deliberately small recorded request contract and its shipped workbench/policy workflow; choose the other when its broader detector and trace coverage is the priority. |
| [AgentCI](https://github.com/Jasvina/agentci) | Portable episodes, frozen tool outputs, step comparisons and experimental framework adapters | An immediate overlap, not evidence that Karnamag invented replay. Karnamag's release includes the local visual workbench, explicit recorded tool policies and a tested write/replay example. AgentCI's documented adapter integration is a reason to consider it. |
| [cassette](https://github.com/duskel/cassette) | Recording/replaying calls at supported SDK and tool boundaries for tests | Choose Karnamag if you want to inspect and compare standalone stored cases rather than instrument the running agent for its code-level test workflow. They overlap on recorded responses and mismatch checking. |

No relative speed, adoption, accuracy or security ranking is asserted. In particular, we do not claim that offline replay, local-first storage, deterministic matching, or CI contracts are unique to Karnamag.

## A practical selection workflow

1. Use your existing framework and observability system to understand real executions.
2. Select a bounded interaction where **repeating the side effect is undesirable**. Scrub and inspect data before retaining or sharing it.
3. Build or import a supported case with known provenance; replay the recorded responses and inspect the first changed interaction.
4. Use a CI contract for the aspects that are actually observable. Test destination-side idempotency, external state, authorization, semantic quality and live behavior separately.

The stronger claim is not “we do everything.” It is that the local preview performs this one debugging workflow with an explicit, inspectable scope, runnable evidence and documented limitations.

## Try it without trusting the claims

Install the wheel from the [release](https://github.com/MahdiNavaei/Karnamag/releases/tag/v0.1.0-preview), follow the two reproducible examples above, and inspect outputs. If the result differs, report the version, command and redacted synthetic fixture through the repository's issue tracker.

This guide was prepared with AI assistance, and the linked Karnamag experiments were executed against the released wheel. Third-party descriptions are documentation-based; independent comparison tests are future work.
