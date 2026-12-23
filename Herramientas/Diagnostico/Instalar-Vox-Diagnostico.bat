@echo off
chcp 65001 >nul
title Instalar Vox Ecosistema - diagnostico sin EXE
echo ============================================================
echo  VOX ECOSISTEMA - DIAGNOSTICO SIN EXE
echo  Si lo abriste desde WinRAR, el diagnostico se copia solo
echo  a una carpeta persistente. No desactives Control
echo  Inteligente. No necesitas administrador.
echo ============================================================
echo.
rem Buscar Python: primero 3.12, si no cualquier Python para
rem que el diagnostico explique que falta y deje log.
py -3.12 --version >nul 2>nul
if %errorlevel%==0 (
  py -3.12 "%~dp0vox_diagnostico.py"
  goto :fin
)
python --version >nul 2>nul
if %errorlevel%==0 (
  python "%~dp0vox_diagnostico.py"
  goto :fin
)
py -3 --version >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0vox_diagnostico.py"
  goto :fin
)
echo No tienes Python todavia.
echo Se abrira la pagina oficial de Python 3.12.8 (firmado).
echo Descarga "Windows installer (64-bit)", instalalo marcando:
echo   [x] Add python.exe to PATH
echo   [x] py launcher
echo Al terminar, vuelve a dar doble clic a este archivo.
start "" "https://www.python.org/downloads/release/python-3128/"
:fin
echo.
pause
