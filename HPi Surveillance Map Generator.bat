@echo off
cd /d "%~dp0"
cmd /c "venv\Scripts\activate.bat && python surveillance_map_gui.py"
