# Graph Report - trade_agentic_platform  (2026-12-26)

## Corpus Check
- 66 files · ~42,108 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: (none) 4, .example 1, .css 1)

## Summary
- 799 nodes · 2346 edges · 28 communities (26 shown, 2 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 176 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c4acf681`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- llm.py
- Fields
- json
- TInvestMarketDataAdapter
- valid_symbols
- feed.py
- paper.py
- ForecastMemory
- Bull and Bear debates
- react
- PriceChart
- Workspace.jsx
- Insights.jsx
- Manual
- main.jsx
- Paper.jsx
- Backtest.jsx
- post
- run_local.sh
- quantora
- volumes
- DataDesk.jsx
- web.py
- Request
- Candle
- neo
- Graphify knowledge graph
- tinvest.py

## God Nodes (most connected - your core abstractions)
1. `TInvestMarketDataAdapter` - 54 edges
2. `LLMCoordinator` - 33 edges
3. `ForecastMemory` - 31 edges
4. `MarketSnapshot` - 30 edges
5. `OpenRouterClient` - 28 edges
6. `neo()` - 27 edges
7. `post()` - 27 edges
8. `Candle` - 25 edges
9. `today()` - 24 edges
10. `database()` - 23 edges

## Surprising Connections (you probably didn't know these)
- `Bull and Bear debates` --references--> `LLMCoordinator`  [EXTRACTED]
  README.md → src/investment_analyst/llm.py
- `InvestmentConclusion` --references--> `InvestmentConclusion`  [EXTRACTED]
  README.md → src/investment_analyst/models.py
- `TechnicalAnalyst` --references--> `TechnicalAnalyst`  [EXTRACTED]
  README.md → src/investment_analyst/agents.py
- `NewsAnalyst` --references--> `NewsAnalyst`  [EXTRACTED]
  README.md → src/investment_analyst/agents.py
- `FundamentalAnalyst` --references--> `FundamentalAnalyst`  [EXTRACTED]
  README.md → src/investment_analyst/agents.py

## Import Cycles
- 2-file cycle: `src/investment_analyst/manual.py -> src/investment_analyst/paper.py -> src/investment_analyst/manual.py`

## Hyperedges (group relationships)
- **Independent analyst panel** — readme_technicalanalyst, readme_newsanalyst, readme_fundamentalanalyst [EXTRACTED 1.00]

## Communities (28 total, 2 thin omitted)

### Community 0 - "llm.py"
Cohesion: 0.06
Nodes (38): Analyst error weighting, Coordinator, CriticAgent, FundamentalAnalyst, InvestmentConclusion, MarketSnapshot, NewsAnalyst, TechnicalAnalyst (+30 more)

### Community 1 - "Fields"
Cohesion: 0.12
Nodes (16): Candidate, Collector, Estimate, Fact, Fields, lab(), launch_experiment(), ManualPick (+8 more)

### Community 2 - "json"
Cohesion: 0.05
Nodes (45): compare_sectors(), daily(), features(), rank(), regime(), returns(), scan(), load() (+37 more)

### Community 3 - "TInvestMarketDataAdapter"
Cohesion: 0.10
Nodes (17): rsi14(), prepare(), research(), selected_news(), SelectionExpired, chart(), quotation(), timestamp() (+9 more)

### Community 4 - "valid_symbols"
Cohesion: 0.21
Nodes (11): ranking(), assess(), chart(), flow(), reaction(), stories(), strategies(), sync() (+3 more)

### Community 5 - "feed.py"
Cohesion: 0.06
Nodes (62): score(), probe(), load(), providers(), quota(), summary(), candidates(), run() (+54 more)

### Community 6 - "paper.py"
Cohesion: 0.11
Nodes (34): create(), interrupted(), reconcile(), report(), run_item(), notify(), runs(), setup() (+26 more)

### Community 7 - "ForecastMemory"
Cohesion: 0.09
Nodes (12): demo_snapshot(), MarketReport, ForecastMemory, lifespan(), monitor(), reconcile(), report(), IdeaTests (+4 more)

### Community 8 - "Bull and Bear debates"
Cohesion: 0.11
Nodes (27): Quantora asset analysis, Bull and Bear debates, Debate queue, Event-triggered debates, events.sqlite3, forecasts.sqlite3, Gemini grouped sentiment, HOLD fallback (+19 more)

### Community 9 - "react"
Cohesion: 0.13
Nodes (18): dependencies, @fontsource-variable/manrope@^5.2.5, react@^19.1.0, react-dom@^19.1.0, devDependencies, vite@^6.3.5, vite-plugin-singlefile@^2.2.0, name (+10 more)

### Community 10 - "PriceChart"
Cohesion: 0.20
Nodes (17): ema(), indicators(), mean(), rolling(), clamp(), compact, date(), paint (+9 more)

### Community 11 - "Workspace.jsx"
Cohesion: 0.20
Nodes (16): context(), headline(), Research(), agents, api(), fields, Journal(), record() (+8 more)

### Community 12 - "Insights.jsx"
Cohesion: 0.22
Nodes (12): Assets(), Gauge(), risks, signals, Company(), Dashboard(), fmt(), lastCheck (+4 more)

### Community 13 - "Manual"
Cohesion: 0.19
Nodes (13): lucide-react@0.511.0, Horizon(), Ideas(), active(), draft(), empty, Manual(), add() (+5 more)

### Community 14 - "main.jsx"
Cohesion: 0.20
Nodes (11): Consensus(), App(), levels, percent(), Report(), roles, signals, Turn() (+3 more)

### Community 15 - "Paper.jsx"
Cohesion: 0.24
Nodes (9): Paper(), pct(), price(), reasons, states, status(), steps, strategies (+1 more)

### Community 16 - "Backtest.jsx"
Cohesion: 0.36
Nodes (7): Backtest(), Curve(), past(), pct(), reasons, Results(), tone()

### Community 18 - "post"
Cohesion: 0.18
Nodes (14): review_errors(), suggest(), record(), audit(), Backtest, connections(), make_scan(), price_paths() (+6 more)

### Community 21 - "volumes"
Cohesion: 0.10
Nodes (21): build, user, volumes, create_host_path, context, target, API_TARGET, CHOKIDAR_USEPOLLING (+13 more)

### Community 22 - "DataDesk.jsx"
Cohesion: 0.12
Nodes (22): Estimates(), Expectations(), Flow(), Grid(), Health(), Instruments(), show(), Simulator() (+14 more)

### Community 23 - "web.py"
Cohesion: 0.11
Nodes (14): liquid(), config(), contracts(), experiment_symbols(), history(), ideas(), index(), paper_detail() (+6 more)

### Community 24 - "Request"
Cohesion: 0.26
Nodes (11): authorize(), autolab(), collector(), estimate(), fact(), health(), local_only(), manage_sources() (+3 more)

### Community 25 - "Candle"
Cohesion: 0.05
Nodes (7): Candle, DataDesk, DashboardTests, Integration, LabTests, PaperTests, bar()

### Community 27 - "neo"
Cohesion: 0.20
Nodes (14): candidate(), neo(), UnknownTicker, batch(), checked_snapshot(), execute(), observe(), progress() (+6 more)

### Community 28 - "Graphify knowledge graph"
Cohesion: 0.67
Nodes (3): Graphify knowledge graph, Graphify query, Graphify update

### Community 29 - "tinvest.py"
Cohesion: 0.14
Nodes (8): _load(), load_news_env(), load_sandbox_env(), MarketDataProvider, analyze(), main(), NeoNewsTests, answer()

## Knowledge Gaps
- **11 isolated node(s):** `quantora`, `PYTHONPATH`, `Graphify query`, `Graphify update`, `Gemini grouped sentiment` (+6 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 177 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **2 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Quantora asset analysis` connect `Bull and Bear debates` to `main.jsx`?**
  _High betweenness centrality (0.315) - this node is a cross-community bridge._
- **Are the 8 inferred relationships involving `TInvestMarketDataAdapter` (e.g. with `Candle` and `MarketReport`) actually correct?**
  _`TInvestMarketDataAdapter` has 8 INFERRED edges - model-reasoned connections that need verification._
- **What connects `quantora`, `PYTHONPATH`, `Graphify query` to the rest of the system?**
  _11 weakly-connected nodes found - possible missing edges._
- **Should `llm.py` be split into smaller, more focused modules?**
  _Cohesion score 0.056806227645697455 - nodes in this community are weakly interconnected._
- **Why does `forecasts.sqlite3` connect `Bull and Bear debates` to `llm.py`, `json`?**
  _High betweenness centrality (0.230) - this node is a cross-community bridge._
- **Are the 13 inferred relationships involving `LLMCoordinator` (e.g. with `AgentOpinion` and `Conflict`) actually correct?**
  _`LLMCoordinator` has 13 INFERRED edges - model-reasoned connections that need verification._
- **Should `Fields` be split into smaller, more focused modules?**
  _Cohesion score 0.125 - nodes in this community are weakly interconnected._