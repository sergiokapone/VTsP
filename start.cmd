@echo off
set PYTHONIOENCODING=utf-8
REM Квартальний звіт: python generate_report.py report_N_2026.yaml  -> копія у docs\vcp\
for %%q in (1 2 3 4) do if exist report_%%q_2026.yaml (
  python generate_report.py report_%%q_2026.yaml
  copy /y report_%%q_2026.html docs\vcp\ >nul
)
python generate_annual_report.py
copy /y report_2026.html docs\annual\ >nul
