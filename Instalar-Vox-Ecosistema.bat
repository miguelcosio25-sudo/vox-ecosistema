@echo off
chcp 65001 >nul
title Instalar Vox Ecosistema - sin EXE
echo ============================================================
echo  VOX ECOSISTEMA SIN EXE - Windows 11 Control Inteligente
echo  No desactives Control Inteligente. No necesitas administrador.
echo ============================================================
echo.
rem 1) Buscar Python 3.12 oficial (firmado por Python Software Foundation)
py -3.12 --version >nul 2>nul
if %errorlevel%==0 (
  echo Python 3.12 encontrado. Instalando Vox...
  py -3.12 "%~dp0instalar_vox_ecosistema.py"
  goto :fin
)
python --version 2>nul | findstr /C:"Python 3.12" >nul
if %errorlevel%==0 (
  echo Python 3.12 encontrado. Instalando Vox...
  python "%~dp0instalar_vox_ecosistema.py"
  goto :fin
)
echo No tienes Python 3.12 todavia.
echo Se abrira la pagina oficial de Python 3.12.8 (firmado).
echo Descarga "Windows installer (64-bit)", instalalo marcando:
echo   [x] Add python.exe to PATH
echo   [x] py launcher
echo Al terminar, vuelve a dar doble clic a este archivo.
start "" "https://www.python.org/downloads/release/python-3128/"
:fin
echo.
pause
