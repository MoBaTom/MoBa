@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

set "SRC=%USERPROFILE%\Downloads"
set "DST=C:\Users\thoma\Documents\GitHub\MoBa"

if not exist "%DST%" mkdir "%DST%"

echo Suche nach neuen Dateien der letzten 10 Minuten...
powershell -NoProfile -Command "$limit = (Get-Date).AddMinutes(-10); Get-ChildItem -Path '%SRC%' -File | Where-Object { $_.LastWriteTime -ge $limit -and $_.Extension -notin @('.crdownload','.tmp','.part','.opdownload') } | ForEach-Object { Write-Host ('Verschiebe: ' + $_.Name); Move-Item -Path $_.FullName -Destination '%DST%' -Force }"

echo Fertig!
timeout /t 2 >nul
