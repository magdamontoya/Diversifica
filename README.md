Diversifica

Quantitative trading infrastructure built in Python. A live CFD trading dashboard and a collection of analysis, backtesting and monitoring scripts connected to MetaTrader 5 via Pepperstone.

What this repo contains
/dashboard — Live Trading Dashboard (Streamlit)

A real-time dashboard running on a dedicated server that monitors 6 CFD instruments. ~5,000 lines of Python across 18 modules.

Modules:

- app.py:	Main entry point, authentication, layout and navigation
- rendimiento.py:	Portfolio performance: Sharpe ratio, drawdown, attribution, cost analysis
- riesgo.py	Risk: management: effective exposure, VaR, scenario analysis, margin distance
- oportunidades.py:	Opportunity monitor with hit-rate scoring
- noticias.py:	News aggregator from 10 sources with FinBERT sentiment scoring
- niveles.py:	Volume profiling by price level, support and resistance detection
- ejecucion.py:	Execution quality analysis: spread, slippage, fill rates
- operativa.py:	Trade compliance tracker and rule validation
- diagnostico.py:	Strategy diagnostics and pattern recognition
- analisis.py:	Technical analysis: squeeze, RSI, buyer/seller flow, ranges
- planes.py:	Daily trade plans: direction, entries, stops, targets, lot sizing
- giros.py:	Reversal detection and trend-change signals
- entradas.py:	Entry validation against backtested strategies
- calculadora.py:	Position sizing and risk calculators
- informes.py	Report generation and data export
- informe_pdf.py:	PDF report builder (ReportLab)
- contexto.py:	Market context and cross-instrument correlation

Key findings from the dashboard:

- Limit orders at key volume nodes consistently outperformed market entries
- A compliance module revealed that 97% of losing trades violated at least one pre-defined entry or risk rule
- Execution cost analysis on 396 trades found that spread and slippage consumed 20.6% of total gains, none of which appeared in broker reporting


Root — Analysis and Automation Scripts

- analisis_*.py	Instrument-specific analysis (NAS100, Gold, Brent, etc.)
- bot.py / bot_simular.py	Trading bot and simulation engine
- finbert_news.py	FinBERT NLP sentiment analysis on financial news
- checklist*.py	Pre-trade checklist automation
- monitor_*.py	Real-time monitors (opportunities, news, ETH)
- flujo.py	Order flow analysis
- calendario.py	Economic calendar integration (Finnhub)
- exportar_backtest.py	Multi-timeframe data export for backtesting
- simulador_bot*.py	Bot simulation with different market conditions
- auditar_narrativa.py	Trade narrative auditing and journaling


Tech stack
- Python — core language across all modules
- Streamlit — dashboard UI, auto-refreshing every few seconds
- MetaTrader 5 — broker connection, real-time data and trade history
- Plotly — interactive charts and visualizations
- FinBERT (ProsusAI) — NLP sentiment scoring on financial headlines
- ReportLab — automated PDF report generation
- Pandas / NumPy / scikit-learn — data processing, statistics, validation
- Finnhub / NewsAPI — market data and news feeds


Architecture
MetaTrader 5 (Pepperstone)
        |
   Python MT5 API
        |
   +-----------+------------------+
   |           |                  |
Dashboard   Monitors          Bots
(Streamlit) (background)    (automated)
   |           |                  |
   +-----+----+------+-----------+
         |           |
     FinBERT     Finnhub/NewsAPI
    sentiment    calendar + news

The dashboard is read-only: it does not open or close trades. All modules connect to the same MT5 instance and share market data.

Setup
bash
pip install -r dashboard/requirements.txt
python -m streamlit run dashboard/app.py

Requires MetaTrader 5 installed and connected to a broker account.

Related
execution-analysis — Measuring what trading execution actually costs, tick by tick
