@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "Run CCV Calculator.bat" debug
