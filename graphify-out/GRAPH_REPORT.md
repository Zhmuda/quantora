# Graph Report - trade_agentic_platform  (2026-12-26)

## Corpus Check
- 66 files · ~42,108 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: (none) 4, .example 1, .css 1)

## Summary
- 810 nodes · 2361 edges · 31 communities (26 shown, 5 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 171 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ac4a078c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Analyst Debate and Coordination
- web.py
- tinvest.py
- Market Data and Contracts
- OpenRouterClient
- feed.py
- Run Workers and Notifications
- ForecastMemory
- Quantora Research Roadmap
- Frontend Dependencies
- PriceChart
- Research and Setup UI
- Asset Dashboard and Rankings
- Ideas and Manual Runs
- Application and Report Views
- Paper Trading UI
- Backtest Results UI
- json
- laboratory.py
- Local Startup Script
- Quantora Package
- volumes
- DataDesk.jsx
- get
- events.py
- LabTests
- anomalies.py
- execute
- Graphify knowledge graph
- NeoNewsTests

## God Nodes (most connected - your core abstractions)
1. `TInvestMarketDataAdapter` - 54 edges
2. `ForecastMemory` - 31 edges
3. `MarketSnapshot` - 28 edges
4. `neo()` - 27 edges
5. `post()` - 27 edges
6. `OpenRouterClient` - 26 edges
7. `Quantora project map` - 25 edges
8. `today()` - 24 edges
9. `database()` - 23 edges
10. `now()` - 22 edges

## Surprising Connections (you probably didn't know these)
- `InvestmentConclusion` --references--> `InvestmentConclusion`  [EXTRACTED]
  README.md → src/investment_analyst/models.py
- `Bull and Bear debates` --references--> `LLMCoordinator`  [EXTRACTED]
  README.md → src/investment_analyst/llm.py
- `fetch_source()` --indirect_call--> `response()`  [INFERRED]
  src/investment_analyst/feed.py → tests/test_llm.py
- `bar()` --uses--> `Candle`  [INFERRED]
  tests/test_backtest.py → src/investment_analyst/market.py
- `WebTests` --uses--> `Candle`  [INFERRED]
  tests/test_web.py → src/investment_analyst/market.py

## Import Cycles
- 2-file cycle: `src/investment_analyst/manual.py -> src/investment_analyst/paper.py -> src/investment_analyst/manual.py`

## Hyperedges (group relationships)
- **Independent analyst panel** — readme_technicalanalyst, readme_newsanalyst, readme_fundamentalanalyst [EXTRACTED 1.00]

## Communities (31 total, 5 thin omitted)

### Community 0 - "Analyst Debate and Coordination"
Cohesion: 0.11
Nodes (25): Coordinator, CriticAgent, FundamentalAnalyst, InvestmentConclusion, MarketSnapshot, NewsAnalyst, TechnicalAnalyst, Analyst (+17 more)

### Community 1 - "web.py"
Cohesion: 0.09
Nodes (25): authorize(), autolab(), Backtest, Candidate, Collector, Estimate, estimate(), fact() (+17 more)

### Community 2 - "tinvest.py"
Cohesion: 0.06
Nodes (32): Quantora project map, backtest(), portfolio(), settle_bar(), signals(), simulate(), _load(), load_news_env() (+24 more)

### Community 3 - "Market Data and Contracts"
Cohesion: 0.05
Nodes (24): Candle, MarketReport, prepare(), research(), selected_news(), SelectionExpired, chart(), quotation() (+16 more)

### Community 4 - "OpenRouterClient"
Cohesion: 0.06
Nodes (16): demo_snapshot(), DebateManager, LLMCoordinator, main(), OpenRouterClient, OpenRouterModels, futures_interest(), load() (+8 more)

### Community 5 - "feed.py"
Cohesion: 0.07
Nodes (37): probe(), load(), quota(), archive(), category(), channels(), client(), default_channels() (+29 more)

### Community 6 - "Run Workers and Notifications"
Cohesion: 0.10
Nodes (37): create(), interrupted(), reconcile(), report(), run_item(), notify(), runs(), setup() (+29 more)

### Community 7 - "ForecastMemory"
Cohesion: 0.14
Nodes (11): check_price(), ForecastMemory, main(), InvestmentConclusion, lifespan(), monitor(), reconcile(), history() (+3 more)

### Community 8 - "Quantora Research Roadmap"
Cohesion: 0.09
Nodes (35): Quantora asset analysis, crypto-news-zscore, Daily sentiment Z-score, Held-out strategy comparison, Paused six-month experiment, Point-in-time headline scores, Proposed neoasset simulation, Proposed news anomaly study (+27 more)

### Community 9 - "Frontend Dependencies"
Cohesion: 0.13
Nodes (18): dependencies, @fontsource-variable/manrope@^5.2.5, react@^19.1.0, react-dom@^19.1.0, devDependencies, vite@^6.3.5, vite-plugin-singlefile@^2.2.0, name (+10 more)

### Community 10 - "PriceChart"
Cohesion: 0.20
Nodes (17): ema(), indicators(), mean(), rolling(), clamp(), compact, date(), paint (+9 more)

### Community 11 - "Research and Setup UI"
Cohesion: 0.20
Nodes (16): context(), headline(), Research(), agents, api(), fields, Journal(), record() (+8 more)

### Community 12 - "Asset Dashboard and Rankings"
Cohesion: 0.21
Nodes (13): Assets(), Gauge(), risks, signals, Company(), Consensus(), Dashboard(), fmt() (+5 more)

### Community 13 - "Ideas and Manual Runs"
Cohesion: 0.19
Nodes (13): lucide-react@0.511.0, Horizon(), Ideas(), active(), draft(), empty, Manual(), add() (+5 more)

### Community 14 - "Application and Report Views"
Cohesion: 0.21
Nodes (10): App(), levels, percent(), Report(), roles, signals, Turn(), Wave() (+2 more)

### Community 15 - "Paper Trading UI"
Cohesion: 0.24
Nodes (9): Paper(), pct(), price(), reasons, states, status(), steps, strategies (+1 more)

### Community 16 - "Backtest Results UI"
Cohesion: 0.36
Nodes (7): Backtest(), Curve(), past(), pct(), reasons, Results(), tone()

### Community 17 - "json"
Cohesion: 0.20
Nodes (20): score(), archive(), candidates(), evaluate(), forward(), run(), tick(), assess() (+12 more)

### Community 18 - "laboratory.py"
Cohesion: 0.12
Nodes (27): audit(), compare(), matches(), review_errors(), suggest(), record(), today(), metrics() (+19 more)

### Community 21 - "volumes"
Cohesion: 0.10
Nodes (21): build, user, volumes, create_host_path, context, target, API_TARGET, CHOKIDAR_USEPOLLING (+13 more)

### Community 22 - "DataDesk.jsx"
Cohesion: 0.12
Nodes (22): Estimates(), Expectations(), Flow(), Grid(), Health(), Instruments(), show(), Simulator() (+14 more)

### Community 23 - "get"
Cohesion: 0.11
Nodes (14): groups(), ranking(), hypotheses(), chart(), config(), contracts(), experiment_symbols(), index() (+6 more)

### Community 24 - "events.py"
Cohesion: 0.28
Nodes (14): providers(), summary(), monitor(), research_tick(), send_digest(), settings(), sync(), tick() (+6 more)

### Community 26 - "anomalies.py"
Cohesion: 0.35
Nodes (9): compare_sectors(), daily(), features(), rank(), regime(), returns(), scan(), load() (+1 more)

### Community 27 - "execute"
Cohesion: 0.31
Nodes (10): index_context(), batch(), checked_snapshot(), execute(), observe(), progress(), prepare(), run_contract() (+2 more)

### Community 28 - "Graphify knowledge graph"
Cohesion: 0.50
Nodes (4): Graphify knowledge graph, Graphify query, Graphify update, Codex development workflow

## Knowledge Gaps
- **12 isolated node(s):** `PYTHONPATH`, `quantora`, `Graphify query`, `Graphify update`, `crypto-news-zscore` (+7 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 179 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Quantora project map` connect `tinvest.py` to `web.py`, `Market Data and Contracts`, `feed.py`, `Run Workers and Notifications`, `ForecastMemory`, `Quantora Research Roadmap`, `events.py`, `Graphify knowledge graph`?**
  _High betweenness centrality (0.333) - this node is a cross-community bridge._
- **Are the 8 inferred relationships involving `TInvestMarketDataAdapter` (e.g. with `Candle` and `MarketReport`) actually correct?**
  _`TInvestMarketDataAdapter` has 8 INFERRED edges - model-reasoned connections that need verification._
- **What connects `PYTHONPATH`, `quantora`, `Graphify query` to the rest of the system?**
  _12 weakly-connected nodes found - possible missing edges._
- **Should `Analyst Debate and Coordination` be split into smaller, more focused modules?**
  _Cohesion score 0.1138763197586727 - nodes in this community are weakly interconnected._
- **Why does `React dashboard` connect `Quantora Research Roadmap` to `tinvest.py`?**
  _High betweenness centrality (0.317) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `ForecastMemory` (e.g. with `InvestmentConclusion` and `IdeaTests`) actually correct?**
  _`ForecastMemory` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `web.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09446693657219973 - nodes in this community are weakly interconnected._