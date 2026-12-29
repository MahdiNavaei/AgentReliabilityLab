# GitHub discoverability and distribution

Goal: help relevant AI platform engineers and researchers discover a real, useful open-source project. Avoid keyword stuffing, fabricated users, artificial stars or unsupported claims.

## Repository metadata proposal
- Name: Karnamag (کارنامگ); inspired by the Middle Persian record of deeds. Subtitle: AI Agent Replay & Regression Testing. Formerly AgentReliabilityLab; retain the `arl` CLI and existing API/schema identifiers.
- Description: Local-first AI agent trace replay, debugging, recorded tool-call policy validation and CI regression testing. No live calls during replay.
- Topics: ai-agents, agentic-ai, llm, agent-evaluation, agent-testing, agent-debugging, deterministic-replay, regression-testing, ai-observability, devtools, mlops, python, local-first, ci-cd, ai-safety.
- Public README front matter: first paragraph answers problem, audience, intended workflow, status and quick link. Use natural language. Do not claim shipped features until shipped.

GitHub indexes repository names, descriptions, topics and README search; [GitHub topics](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/classifying-your-repository-with-topics) and [repository search](https://docs.github.com/en/search-github/searching-on-github/searching-for-repositories) describe this. Topics are public; use only relevant terms. Indexing and ranking are not guaranteed.

## Launch assets after implementation
- One accurate 60-90 second GIF/video: failing agent -> first divergence -> offline replay -> CI gate. Record a running synthetic demo.
- Quickstart tested in clean environment, minimal permissions, plain examples; Python/PyPI and npm packages only when actual release ready and names available.
- Versioned documentation with title/description, canonical pages, meaningful filenames, useful examples and relative links; publish GitHub Pages only if actually deployable, with sitemap and social preview if site available.
- Polished social preview (1200x630) and concise README diagram. Compatible screenshot alt text and descriptive headings, no text-only badge spam.
- GitHub Releases notes for users; meaningful labels/good-first-issue, issue templates, contribution docs, security policy.
- Maintain existing ReproAgent cross-link as companion once integration proven and authorized; no duplicate repository claims.
- Share material releases with engineering communities or relevant maintainers only when useful and with owner approval; no spam. Do not buy followers/stars.

## Measurement
Use owner-authorized GitHub traffic and release downloads where available. Track unique contributors, issues resolved, reproducible user reports and downloads separately; compare snapshots by time, no attribution without evidence. Use actual benchmark and references for international portfolio, not popularity theater.
