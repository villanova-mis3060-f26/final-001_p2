# <Project title>
MIS3060 Business Intelligence with AI · Final Group Project · Fall 2026

**Team:** <name (role)>, <name (role)>, <name (role)>
**Dashboard:** <Streamlit Community Cloud URL> *or* <file name of the .pbix>

## Business user and decision
<Who the user is, the decision they face, and why it matters.>

## Business questions
1. <...>
2. <...>
3. <...>

## Data sources
| # | Source (publisher) | Link | Access method | Date retrieved | Rows |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |

## How to run
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS: source .venv/bin/activate
pip install -r requirements.txt
python pipeline/01_acquire.py
python pipeline/02_clean.py
python pipeline/03_build_model.py
python pipeline/04_validate.py
python pipeline/05_audit_numbers.py
```

## Required files (see Section 7 of the instructions)
- [ ] `proposal.pdf`
- [ ] `data_quality_log.md`
- [ ] `model_design.md` (with star schema image)
- [ ] `kpi_dictionary.md`
- [ ] KPI tests (`tests/`) or `kpi_reconciliation.md`
- [ ] Dashboard (app code + URL, or `.pbix` + `dashboard.pdf`)
- [ ] `memo.pdf` and `audit.md`
- [ ] `ai_log.md`
- [ ] `slides.pdf`
