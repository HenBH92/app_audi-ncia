[CmdletBinding()]
param(
    [string]$PythonExe = 'build\venv-atual\Scripts\python.exe',
    [string]$OutputRoot,
    [string]$ChaveGoogle = 'google-service-account.json',
    [switch]$Teste
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $PSScriptRoot
$cacheAnterior = $env:PYINSTALLER_CONFIG_DIR
try {
    $python = (Resolve-Path -LiteralPath $PythonExe).Path
    $chave = (Resolve-Path -LiteralPath $ChaveGoogle).Path
    if ((Split-Path -Leaf $chave) -ne 'google-service-account.json') { throw 'Use um arquivo google-service-account.json.' }
    & $python -c 'import sys; from google_calendar import ler_chave; ler_chave(sys.argv[1])' $chave
    if ($LASTEXITCODE -ne 0) { throw 'A chave da conta de servico esta invalida.' }
    $app = & $python -c 'import json; from app_info import APP_ID, APP_NOME, APP_VERSAO; print(json.dumps([APP_ID, APP_NOME, APP_VERSAO]))' | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $app[2] -notmatch '^\d+\.\d+\.\d+$') { throw 'Versao do aplicativo invalida.' }
    if (-not $OutputRoot) {
        $OutputRoot = if ($Teste) { 'build\instalador-teste' } else { 'build\instalador' }
    }
    $saida = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath((Join-Path $OutputRoot $app[2]))
    if (Test-Path -LiteralPath $saida) { throw "Destino ja existe: $saida. Escolha outro OutputRoot." }

    $vpk = Join-Path $env:USERPROFILE '.nuget\packages\vpk\1.2.0\tools\net8.0\any\vpk.dll'
    if (-not (Test-Path -LiteralPath $vpk -PathType Leaf)) { throw 'CLI vpk 1.2.0 indisponivel no cache NuGet.' }
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Inconsistencia nas dependencias do build.' }

    $env:PYINSTALLER_CONFIG_DIR = Join-Path $saida 'cache'

    & $python -m PyInstaller --noconfirm --clean --distpath (Join-Path $saida 'app') --workpath (Join-Path $saida 'pyinstaller') AgendaAudiencias.spec
    if ($LASTEXITCODE -ne 0) { throw 'Falha no PyInstaller.' }

    $releases = Join-Path $saida 'Releases'
    & dotnet $vpk --skip-updates pack --packId $app[0] --packVersion $app[2] --packDir (Join-Path $saida 'app\AgendaAudiencias') --mainExe 'AgendaAudiencias.exe' --packTitle $app[1] --packAuthors 'VLF Advogados' --runtime win-x64 --channel win --delta None --noPortable --icon (Join-Path $PSScriptRoot 'vlf_icon.ico') --releaseNotes (Join-Path $PSScriptRoot 'notas-versao.md') --outputDir $releases
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar instalador Velopack.' }

    & $python verificar_release.py $releases
    if ($LASTEXITCODE -ne 0) { throw 'O pacote nao passou pela verificacao.' }

    $atualizacao = Join-Path $saida 'Atualizacao'
    New-Item -ItemType Directory -Path $atualizacao | Out-Null
    foreach ($nome in @('releases.win.json', "$($app[0])-$($app[2])-full.nupkg")) {
        Copy-Item -LiteralPath (Join-Path $releases $nome) -Destination $atualizacao
    }

    $velosetup = Join-Path $releases "$($app[0])-win-Setup.exe"
    $privado = Join-Path $saida 'Interno'
    & $python -m PyInstaller --noconfirm --onefile --windowed --name 'AgendaAudiencias_VLF_Setup' --icon (Join-Path $PSScriptRoot 'vlf_icon.ico') --specpath $privado --distpath $privado --workpath (Join-Path $privado 'obj') --add-data "$velosetup;." --add-data "$chave;." instalar_interno.py
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o instalador interno.' }

    if (-not $Teste) {
        $dist = Join-Path $PSScriptRoot 'dist\instalador'
        New-Item -ItemType Directory -Force -Path $dist | Out-Null
        $setup = 'AgendaAudiencias_VLF_Setup.exe'
        & $python -c 'import sys; from pathlib import Path; from verificar_release import copiar_setup; copiar_setup(*map(Path, sys.argv[1:]))' (Join-Path $privado $setup) (Join-Path $dist $setup)
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao copiar o instalador interno.' }
    }
    Write-Host "Instalador interno: $privado"
    Write-Host "Pacote e manifesto para o GitHub: $atualizacao"
}
finally {
    $env:PYINSTALLER_CONFIG_DIR = $cacheAnterior
    Pop-Location
}
