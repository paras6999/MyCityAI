# Packs everything the server needs into deploy\out (docs/Deploy.md, step 3):
#   mycityai.tar  - the code at the current commit (commit first!)
#   models.tar    - the AI model files (*.pt are not in git)
#   cameras.tar   - the police demo camera clips (not in git)
#   db.dump + media.tar - only with -WithData: the local database and complaint photos
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File deploy\pack.ps1 [-WithData]
param([switch]$WithData)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$out = Join-Path $PSScriptRoot 'out'
New-Item -ItemType Directory -Force $out | Out-Null
Push-Location $root
try {
    if (git status --porcelain) { Write-Warning 'You have uncommitted changes - they are NOT in the package.' }
    git archive --format=tar -o "$out\mycityai.tar" HEAD
    if ($LASTEXITCODE) { throw 'git archive failed' }
    tar -cf "$out\models.tar" municipal/backend/models
    if ($LASTEXITCODE) { throw 'packing the models failed' }
    # police models (COCO + trained accident model, not in git)
    if (Test-Path police/backend/models) {
        tar -cf "$out\police-models.tar" police/backend/models
    }
    # police demo cameras (free Pexels clips, not in git)
    if (Test-Path police/backend/sample_cameras) {
        tar -cf "$out\cameras.tar" police/backend/sample_cameras
    }

    if ($WithData) {
        # -f writes the dump inside the container; PowerShell's > would corrupt the binary file
        docker exec mycityai-db pg_dump -U mycity -Fc -f /tmp/db.dump mycity_municipal
        if ($LASTEXITCODE) { throw 'pg_dump failed - is Docker / mycityai-db running?' }
        docker cp mycityai-db:/tmp/db.dump "$out\db.dump"
        tar -cf "$out\media.tar" -C municipal/backend/media .
    }
} finally {
    Pop-Location
}
Get-ChildItem $out | Select-Object Name, @{ n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }
