@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

set "SRC=%USERPROFILE%\Downloads"
set "DST=C:\Users\thoma\Documents\GitHub\MoBa"

if not exist "%DST%" mkdir "%DST%"

echo Suche nach neuen Dateien und ZIP-Archiven der letzten 10 Minuten...
powershell -NoProfile -Command "$limit = (Get-Date).AddMinutes(-10); Get-ChildItem -Path '%SRC%' -File | Where-Object { $_.LastWriteTime -ge $limit -and $_.Extension -notin @('.crdownload','.tmp','.part','.opdownload') } | ForEach-Object { if ($_.Extension -eq '.zip') { Write-Host ('Entpacke ZIP: ' + $_.Name); Expand-Archive -Path $_.FullName -DestinationPath '%DST%' -Force; Remove-Item -Path $_.FullName -Force } else { Write-Host ('Verschiebe: ' + $_.Name); Move-Item -Path $_.FullName -Destination '%DST%' -Force } }"

echo Fertig! Versuche leeren Browser-Tab zu schliessen...
powershell -NoProfile -Command "$wshell = New-Object -ComObject wscript.shell; if ($wshell.AppActivate('Opera')) { Start-Sleep -Milliseconds 250; $wshell.SendKeys('^w') }"

timeout /t 2 >nul
