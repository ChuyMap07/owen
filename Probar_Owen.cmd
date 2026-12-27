@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not defined OWEN_PYTHON_QGIS (
    for /d %%Q in ("%ProgramFiles%\QGIS *") do if exist "%%Q\bin\python-qgis.bat" set "OWEN_PYTHON_QGIS=%%Q\bin\python-qgis.bat"
)
if not exist "%OWEN_PYTHON_QGIS%" (
    echo No encontre QGIS. Indica la ruta de python-qgis.bat en OWEN_PYTHON_QGIS.
    set "rc=1"
    goto fin
)
echo Owen - Pruebas locales con datos simulados
echo No se instala nada ni se abre tu proyecto.
call "%OWEN_PYTHON_QGIS%" scripts\probar_owen.py
set "rc=%errorlevel%"
:fin
popd
if /i not "%~1"=="--auto" pause
exit /b %rc%
