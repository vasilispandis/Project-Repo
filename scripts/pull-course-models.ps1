$ErrorActionPreference = 'Stop'
$env:OLLAMA_HOST = 'http://127.0.0.1:11435'
$ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'

& (Join-Path $PSScriptRoot 'start-ollama-d.ps1')
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) {
    throw 'Could not start the D: Ollama server.'
}

$models = @(
    'qwen3:4b-instruct',
    'qwen2.5:7b',
    'nomic-embed-text:latest',
    'qwen3-vl:4b'
)

foreach ($model in $models) {
    Write-Output "Pulling $model into the D: model store..."
    & $ollama pull $model
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to pull $model. Re-run this script to resume."
    }
}

Write-Output 'All course models are ready on the D: Ollama server.'
