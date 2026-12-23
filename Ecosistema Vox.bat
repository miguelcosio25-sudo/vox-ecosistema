@echo off
chcp 65001 >nul
title Ecosistema Vox
echo ============================================================
echo  ECOSISTEMA VOX - gratis, local, beta controlada
echo  Antes de abrir, Vox analiza tu PC: Python, Windows, CPU,
echo  RAM, audio, librerias, modelos y permisos. Explica que
echo  revisa, repara solo lo que falta y audita al terminar.
echo  Despues eliges: Populus, Populi Lite o Vita (solo una).
echo  No desactives Control Inteligente. No necesitas administrador.
echo ============================================================
echo.
rem Auditoria 23 dic 2026 punto 2: si este .bat viene en un ZIP nuevo
rem (junto al instalador y la carpeta app), primero ACTUALIZA la
rem instalacion de %LOCALAPPDATA%\VoxEcosistema con respaldo y sin
rem borrar datos, y recien despues abre el launcher. Antes ejecutaba
rem la copia vieja instalada aunque se abriera desde un ZIP nuevo.
if exist "%~dp0instalar_vox_ecosistema.py" if exist "%~dp0app\launcher_ecosistema.py" (
  echo Paquete Vox detectado: instalando/actualizando antes de abrir...
  echo Se conserva tu configuracion, sesiones, glosario y modelos.
  call "%~dp0Instalar-Vox-Ecosistema.bat"
  goto :fin
)
set "VOX_PREFLIGHT=%LOCALAPPDATA%\VoxEcosistema\vox_preflight.py"
if exist "%VOX_PREFLIGHT%" (
  py -3.12-64 "%VOX_PREFLIGHT%" --reparar --abrir
  if not errorlevel 1 goto :fin
  py -3.12 "%VOX_PREFLIGHT%" --reparar --abrir
  if not errorlevel 1 goto :fin
  python "%VOX_PREFLIGHT%" --reparar --abrir
  if not errorlevel 1 goto :fin
  echo.
  echo El analisis encontro un problema. Revisa el reporte
  echo vox_preflight_log.txt y mandalo al grupo TUTORIAL.
  pause
  goto :fin
)
echo Vox todavia no esta instalado en esta PC y no encontre el
echo instalador junto a este archivo. Extrae el ZIP completo y
echo abre "Ecosistema Vox.bat" desde la carpeta extraida.
pause
:fin
