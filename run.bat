@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Ex-BF Dog
set "PYTHONUTF8=1"
python -B -m src.ex_bf_dog.banner
python -B main.py
if errorlevel 1 pause
