# CPHFW Street Style — Trend Data Pipeline

Data pipeline that turns street style photos from Copenhagen Fashion Week (CPHFW)
into trend numbers: what piece, color, texture and silhouette show up across how many
looks, which attributes co-occur, and how the palette evolves day by day.

An AI vision model reads each photo against a closed vocabulary (no open-ended
guessing), a whitelist step normalizes spelling variants into one canonical value per
attribute, and the analysis stage turns that into trend scores, color palettes,
co-occurrence (lift) and day-by-day evolution — all as aggregated counts and
percentages, never raw images.

Resumo em português: [README.pt-BR.md](README.pt-BR.md).

## Project layout

```
coleta/              scripts that call the vision model on photos and save one
                      spreadsheet per day of the event
limpeza/              consolidates the per-day spreadsheets into one base, normalizes
                      text (accents, plural, spelling) against a whitelist, and
                      diagnoses rows the model couldn't identify
analise/              trend score, color palette, co-occurrence (lift), day-by-day
                      evolution, style clustering, charts
dados_processados/    aggregated outputs only — counts, percentages, spreadsheets,
                      charts. No photos. This is what gets committed.
notebooks/            exploratory notebook over dados_processados/
docs/                 the collection template (streetstyle_template_por_sessao.xlsx),
                      with the closed-vocabulary whitelist
tests/                pytest checks that encode the data-quality rules below
run_pipeline.py       single command that runs limpeza + analise end to end
```

Raw photos (`cphfw/`) are never committed — see "Data & privacy" below.

## Data-quality rules this pipeline enforces

These were real mistakes found and fixed in earlier runs. They're now code, not
tribal knowledge, and `tests/test_validacao.py` checks all three:

1. **Closed vocabulary.** `coleta/coletar_dados.py` only accepts `CAMADA` and
   `POSICAO` values from a fixed list — a line where the model echoed the prompt or
   leaked its reasoning instead of answering is discarded, not saved as garbage.
2. **Spelling normalization.** `limpeza/consolidar_dados.py` strips accents, case,
   hyphens and simple plurals before matching against the whitelist, so "Off-White",
   "off white" and "OFF_WHITE" all collapse into the same value.
3. **Accessories out of the clothing palette.** Bags, shoes and accessories have
   their own color/material palette (metal, leather, rhinestone) that skews the
   "roupas" (clothing-only) numbers if left in. `analise/calcular_paleta_cor.py`
   exposes this as `filtrar_apenas_roupas()` / `--apenas-roupas`, and
   `analise/etapa_4_2_analise_dados.py` applies it before every clothing report.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your real key:

```
OPENROUTER_API_KEY=your_key_here
```

Get a free key at https://openrouter.ai/keys (no card needed for `:free` models).
**Never commit `.env`** — it's already in `.gitignore`.

## Running the pipeline

**Collection** (needs the event photos under `cphfw/dia 1/`, `cphfw/dia 2/`, ... and
calls a rate-limited external API — not part of the single command below):

```
cd coleta
python processar_todos_os_dias.py --base ../cphfw
```

**Cleanup + analysis**, from data already collected under
`dados_processados/coleta_bruta/` — the single reproducible command:

```
python run_pipeline.py
```

This runs consolidation + normalization, the overall color palette, the
clothing-only report and style clustering, and writes everything to
`dados_processados/analise/`. Co-occurrence, day-by-day evolution and charts need an
attribute pair or editorial judgment call, so they're listed as follow-up commands at
the end of the run instead of baked into it — see the scripts in `analise/` for their
`--help`.

## Tests

```
pip install -r requirements.txt
pytest
```

## Data & privacy

- No API key ever lives in code — both scripts read `OPENROUTER_API_KEY` from the
  environment via `.env` (see Setup).
- Raw photos (`cphfw/`) and anything under `_archive/` are excluded by
  `.gitignore` and never committed. Only aggregated spreadsheets and charts under
  `dados_processados/` are published.
