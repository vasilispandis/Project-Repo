$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$modelRoot = Join-Path $repoRoot '.ollama-models'
$logRoot = Join-Path $modelRoot 'logs'
$hostUrl = 'http://127.0.0.1:11435'

try {
    $version = Invoke-RestMethod "$hostUrl/api/version" -TimeoutSec 2
    Write-Output "Ollama is already running at $hostUrl (version $($version.version))."
    return
} catch {
    # Start the isolated course server below.
}

$ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (-not (Test-Path -LiteralPath $ollama)) {
    throw "Ollama executable not found at $ollama. Install Ollama first."
}

New-Item -ItemType Directory -Force -Path $logRoot | Out-Null
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_MODELS = $modelRoot
$env:OLLAMA_CONTEXT_LENGTH = '8192'
$env:OLLAMA_KEEP_ALIVE = '5m'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_NUM_PARALLEL = '1'

$null = Start-Process `
    -FilePath $ollama `
    -ArgumentList 'serve' `
    -WorkingDirectory $repoRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logRoot 'serve.out.log') `
    -RedirectStandardError (Join-Path $logRoot 'serve.err.log') `
    -PassThru

for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Seconds 1
    try {
        $version = Invoke-RestMethod "$hostUrl/api/version" -TimeoutSec 2
        Write-Output "Started Ollama at $hostUrl (version $($version.version))."
        Write-Output "Model files will be stored in $modelRoot."
        return
    } catch {
        # Keep waiting for the local server to bind.
    }
}

throw "Ollama did not start. Check $logRoot for its startup log."
