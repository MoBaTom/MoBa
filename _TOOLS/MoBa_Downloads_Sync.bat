@echo off
setlocal
chcp 65001 >nul

set "SRC=%USERPROFILE%\Downloads"
set "DST=C:\Users\thoma\Documents\GitHub\MoBa"
set "MINUTES=10"

echo ========================================================
echo  MoBa Download-Sync (Dateien der letzten %MINUTES% Minuten)
echo  Quelle: %SRC%
echo  Ziel:   %DST%
echo ========================================================
echo.

if not exist "%DST%" (
    echo [FEHLER] Zielordner nicht gefunden: %DST%
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$src = '%SRC%'; $dst = '%DST%'; $limit = (Get-Date).AddMinutes(-%MINUTES%); " ^
  "$files = Get-ChildItem -Path $src -File | Where-Object { $_.LastWriteTime -ge $limit -and $_.Extension -notin @('.crdownload','.tmp','.part') -and $_.Name -ne '%~nx0' }; " ^
  "if (-not $files) { Write-Host 'Keine neuen Downloads in den letzten %MINUTES% Minuten gefunden.' -ForegroundColor Yellow } else { " ^
  "  foreach ($f in $files) { " ^
  "    $target = Join-Path $dst $f.Name; " ^
  "    Move-Item -LiteralPath $f.FullName -Destination $target -Force; " ^
  "    Write-Host ('[OK] Verschoben: ' + $f.Name) -ForegroundColor Green " ^
  "  } " ^
  "}"

echo.
pause
