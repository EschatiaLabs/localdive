$ErrorActionPreference = 'Stop'

$wheels = @(Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'localdive-*-py3-none-any.whl' -File)

if ($wheels.Count -ne 1) {
    Write-Error 'Expected exactly one LocalDive release wheel.'
    exit 1
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error 'uv is required to run localdive.'
    exit 1
}

$wheelUri = [System.Uri]::new($wheels[0].FullName).AbsoluteUri

& uv tool run --python ">=3.11" --from "localdive[all] @ $wheelUri" localdive @args

exit $LASTEXITCODE
