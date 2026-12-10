# Installa (o aggiorna) Sosia su Windows 10/11, senza diritti di amministratore.
# Install or update Sosia on Windows 10/11, no administrator rights needed.
#
#   irm https://raw.githubusercontent.com/andreagentili96-code/sosia/main/scripts/installa-windows.ps1 | iex
#
# - uv (https://docs.astral.sh/uv/) scarica Python, se manca, e tiene Sosia in un ambiente separato;
# - Sosia arriva dall'ultima release di GitHub;
# - menu "Invia a" di Esplora file: "Sosia - nascondi i dati" e "Sosia - rimetti i dati";
# - comando "claude-sosia": Claude Code attraverso il proxy locale.
# Per togliere tutto:  & ([scriptblock]::Create((irm <indirizzo qui sopra>))) -Rimuovi
# (Testo senza lettere accentate: Windows PowerShell 5.1 le leggerebbe male.)
param(
    [string]$Pacchetto,                                                   # file .whl locale, per le prove
    [string]$InviaA = [Environment]::GetFolderPath('SendTo'),
    [switch]$SenzaPath,                                                   # non tocca il PATH, per le prove
    [switch]$Rimuovi
)

function Install-Sosia {
    param([string]$Pacchetto, [string]$InviaA, [switch]$SenzaPath, [switch]$Rimuovi)
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $repo = 'andreagentili96-code/sosia'
    $nascondi = Join-Path $InviaA 'Sosia - nascondi i dati.lnk'
    $rimetti = Join-Path $InviaA 'Sosia - rimetti i dati.lnk'

    $uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
    if (-not $uv) {
        $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
        if (-not (Test-Path $uv)) {
            if ($Rimuovi) { throw 'uv non trovato: Sosia non risulta installato con questo script.' }
            Write-Host 'Installo uv...'
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex' | Out-Host
            if (-not (Test-Path $uv)) { throw 'Installazione di uv non riuscita.' }
        }
    }
    $bin = (& $uv tool dir --bin | Select-Object -First 1).Trim()
    $claudeSosia = Join-Path $bin 'claude-sosia.cmd'
    $suiFile = Join-Path $bin 'sosia-file.ps1'

    if ($Rimuovi) {
        foreach ($f in $nascondi, $rimetti, $claudeSosia, $suiFile) { if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f } }
        & $uv tool uninstall sosia-pii
        Write-Host 'Sosia rimosso. Le mappe cifrate restano in %LOCALAPPDATA%\sosia.'
        return
    }

    if (-not $Pacchetto) {
        $r = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers @{ 'User-Agent' = 'sosia-installer' }
        $Pacchetto = ($r.assets | Where-Object { $_.name -like '*.whl' } | Select-Object -First 1).browser_download_url
        if (-not $Pacchetto) { throw 'Nessun pacchetto nella release di GitHub.' }
    } else {
        $Pacchetto = ([Uri](Resolve-Path -LiteralPath $Pacchetto).ProviderPath).AbsoluteUri
    }
    Write-Host "Installo Sosia da $Pacchetto"
    & $uv tool install --force --python 3.12 "sosia-pii[proxy,pdf,xlsx] @ $Pacchetto"
    if ($LASTEXITCODE -ne 0) { throw 'Installazione di Sosia non riuscita. Se la finestra del proxy (sosia.exe) e'' aperta, chiudila e riprova.' }
    if (-not $SenzaPath) { & $uv tool update-shell }
    $sosia = Join-Path $bin 'sosia.exe'
    if (-not (Test-Path $sosia)) { throw "Comando non trovato: $sosia" }

    # Menu "Invia a": la mappa "invia-a" resta su questo PC per 30 giorni.
    # Un collegamento a PowerShell, non un .cmd: cosi' vanno bene anche i nomi di file con parentesi, "&" e virgole.
    @'
param([string]$Azione, [Parameter(ValueFromRemainingArguments = $true)][string[]]$File)
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$env:PYTHONUTF8 = '1'
$opzioni = @('--sessione', 'invia-a')
if ($Azione -eq 'pseudonimizza') { $opzioni += '--scadenza-ore', '720' }
$errori = 0
foreach ($f in $File) {
    Write-Host "`n== $f"
    & (Join-Path $PSScriptRoot 'sosia.exe') $Azione $f @opzioni
    if ($LASTEXITCODE -ne 0) { $errori++; Write-Host 'NON RIUSCITO: non usare questo file.' -ForegroundColor Red }
}
if (-not $env:SOSIA_SENZA_PAUSA) { Read-Host "`nPremi Invio per chiudere" | Out-Null }
exit $errori
'@ | Out-File -LiteralPath $suiFile -Encoding ascii
    New-Item -ItemType Directory -Force $InviaA | Out-Null
    $shell = New-Object -ComObject WScript.Shell
    foreach ($v in @($nascondi, 'pseudonimizza'), @($rimetti, 'ripristina')) {
        $l = $shell.CreateShortcut($v[0])
        $l.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $l.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$suiFile`" $($v[1])"
        $l.Save()
    }

    # Claude Code attraverso il proxy. Se il proxy non parte ci si ferma: mai in chiaro.
    @'
@echo off
setlocal
set PORTA=8941
curl -s -m 2 http://127.0.0.1:%PORTA%/salute | "%SystemRoot%\System32\find.exe" "sosia" >nul && goto pronto
rem Start-Process e non "start": il proxy resta acceso e non deve tenere aperta l'uscita di questo comando.
set "SOSIA_EXE=%~dp0sosia.exe"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "Start-Process -WindowStyle Minimized -FilePath $env:SOSIA_EXE -ArgumentList 'proxy --porta %PORTA%'"
for /l %%i in (1,1,30) do (
  curl -s -m 1 http://127.0.0.1:%PORTA%/salute | "%SystemRoot%\System32\find.exe" "sosia" >nul && goto pronto
  ping -n 2 127.0.0.1 >nul
)
echo Sosia non risponde: Claude non viene avviato, per non inviare dati in chiaro.
exit /b 1
:pronto
set ANTHROPIC_BASE_URL=http://127.0.0.1:%PORTA%
if exist "%USERPROFILE%\.local\bin\claude.exe" goto diretto
call claude %*
exit /b %ERRORLEVEL%
:diretto
"%USERPROFILE%\.local\bin\claude.exe" %*
exit /b %ERRORLEVEL%
'@ -replace "`r?`n", "`r`n" | Out-File -LiteralPath $claudeSosia -Encoding ascii

    Write-Host ''
    Write-Host 'Fatto. Apri una finestra nuova del terminale per usare i comandi "sosia" e "claude-sosia".'
    Write-Host 'Sui file: tasto destro > Invia a > Sosia - nascondi i dati (oppure: rimetti i dati).'
}

Install-Sosia -Pacchetto $Pacchetto -InviaA $InviaA -SenzaPath:$SenzaPath -Rimuovi:$Rimuovi
