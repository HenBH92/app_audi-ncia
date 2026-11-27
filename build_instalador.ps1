[CmdletBinding()]
param(
    [string]$PythonExe = 'build\venv\Scripts\python.exe',
    [string]$OutputRoot,
    [switch]$Teste
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Push-Location $PSScriptRoot
$cacheAnterior = $env:PYINSTALLER_CONFIG_DIR
try {
    $python = (Resolve-Path -LiteralPath $PythonExe).Path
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

    if ($Teste) {
        & $python verificar_release.py $releases
    } else {
        $setupCompartilhado = Join-Path $PSScriptRoot 'dist\instalador\AgendaAudiencias_VLF_Setup.exe'
        & $python verificar_release.py $releases --copiar-setup $setupCompartilhado
    }
    if ($LASTEXITCODE -ne 0) { throw 'O pacote nao passou pela verificacao.' }
    Write-Host "Arquivos da versao $($app[2]): $releases"
}
finally {
    $env:PYINSTALLER_CONFIG_DIR = $cacheAnterior
    Pop-Location
}
