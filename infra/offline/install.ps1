<#
  Install or upgrade Prahari from this folder. Contacts no network.

  powershell -ExecutionPolicy Bypass -File .\install.ps1 [-Dir C:\prahari] [-Yes]
#>
param([string]$Dir = 'C:\prahari', [switch]$Yes)

# Docker writes progress to stderr, which must not count as an error here.
# Every command's exit code is checked instead.
$ErrorActionPreference = 'Continue'
$Kit = $PSScriptRoot
$Utf8 = New-Object System.Text.UTF8Encoding($false)

function Say([string]$Text) { Write-Host "`n==> $Text" -ForegroundColor Cyan }
function Stop-Install([string]$Text) { Write-Host "`nSTOPPED: $Text" -ForegroundColor Red; exit 1 }
function Assert-Ok([string]$Text) { if ($LASTEXITCODE -ne 0) { Stop-Install $Text } }

function Read-Setting([string]$Path, [string]$Key) {
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    $line = [IO.File]::ReadAllLines($Path) | Where-Object { $_.StartsWith("$Key=") } | Select-Object -Last 1
    if ($line) { return $line.Substring($Key.Length + 1).Trim() }
    return ''
}

function Set-Setting([string]$Key, [string]$Value) {
    $path = Join-Path $Dir '.env'
    $done = $false
    $lines = @(foreach ($line in [IO.File]::ReadAllLines($path)) {
        if ($line.StartsWith("$Key=")) { if (-not $done) { "$Key=$Value"; $done = $true } } else { $line }
    })
    if (-not $done) { $lines += "$Key=$Value" }
    [IO.File]::WriteAllText($path, (($lines -join "`n") + "`n"), $Utf8)
}

# Not named after its arguments' switches: PowerShell would take -T or -d itself.
function Get-Compose {
    $files = @('compose', '--project-directory', $Dir, '-f', (Join-Path $Dir 'docker-compose.yml'))
    $ports = Join-Path $Dir 'docker-compose.ports.yml'
    if (Test-Path -LiteralPath $ports) { $files += @('-f', $ports) }
    return $files
}

$KitEnv = Join-Path $Kit 'kit.env'
$Version = Read-Setting $KitEnv 'VERSION'
$Model = Read-Setting $KitEnv 'MODEL'
$KitProfile = Read-Setting $KitEnv 'PROFILE'
$Helper = Read-Setting $KitEnv 'HELPER_IMAGE'

Say 'Checking this computer'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Stop-Install 'Docker is not installed. Install Docker Desktop first.' }
docker info 2>$null | Out-Null
Assert-Ok 'Docker is not running. Start Docker Desktop, wait until it says it is running, and try again.'
docker compose version 2>$null | Out-Null
Assert-Ok "the 'docker compose' command is missing. Update Docker Desktop."
$platform = docker version --format '{{.Server.Os}}/{{.Server.Arch}}'
$wanted = Read-Setting $KitEnv 'PLATFORM'
if ($platform -ne $wanted) { Stop-Install "this kit is for $wanted and this computer is $platform." }
$memory = [long](docker info --format '{{.MemTotal}}')
if ($memory -lt 11000000000) {
    Write-Host ("    Docker has {0:N0} GB of memory. Prahari needs 12, or 8 with the Qwen3 model." -f ($memory / 1e9)) -ForegroundColor Yellow
}
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
if (-not (Test-Path -LiteralPath $Dir)) { Stop-Install "cannot create $Dir. Choose another folder with -Dir." }
$Dir = (Resolve-Path -LiteralPath $Dir).Path

Say 'Checking the files (a few minutes)'
$sums = Join-Path $Kit 'SHA256SUMS'
foreach ($line in [IO.File]::ReadAllLines($sums)) {
    $expected, $name = $line -split '  ', 2
    $file = Join-Path $Kit $name
    if (-not (Test-Path -LiteralPath $file)) { Stop-Install "$name is missing. Copy the kit again." }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $expected) {
        Stop-Install "$name is damaged or was changed. Copy the kit again."
    }
}
Write-Host "    Fingerprint: $((Get-FileHash -Algorithm SHA256 -LiteralPath $sums).Hash.ToLower())"
Write-Host '    It must match the one written down when the kit was built.'
if (-not $Yes -and (Read-Host '    Does it match? Type yes to continue') -ne 'yes') { Stop-Install 'nothing was installed.' }

Say 'Loading the programs (several minutes)'
docker load --input (Join-Path $Kit 'images.tar.gz') | Out-Null
Assert-Ok 'Docker could not load the images. Check that its disk has 30 GB free.'

$envFile = Join-Path $Dir '.env'
$Upgrade = Test-Path -LiteralPath $envFile
if ($Upgrade) {
    Say "Upgrading $Dir from $(Read-Setting $envFile 'PRAHARI_VERSION') to $Version"
    $compose = Get-Compose
    docker @compose up -d --pull never --no-build postgres 2>$null
    Assert-Ok 'the database did not start, so it was not backed up.'
    for ($i = 0; ; $i++) {
        docker @compose exec -T postgres pg_isready -h 127.0.0.1 -U prahari -d prahari 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        if ($i -ge 60) { Stop-Install 'the database did not answer, so it was not backed up.' }
        Start-Sleep -Seconds 2
    }
    $backups = Join-Path $Dir 'backups'
    New-Item -ItemType Directory -Force -Path $backups | Out-Null
    $dump = "before-$Version-$((Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')).sql"
    # Written inside the container and copied out: PowerShell's `>` changes the text.
    docker @compose exec -T postgres pg_dump -U prahari -d prahari -f /tmp/prahari.sql
    Assert-Ok 'the database backup failed. Nothing was changed.'
    docker @compose cp postgres:/tmp/prahari.sql (Join-Path $backups $dump) 2>$null
    Assert-Ok 'the database backup could not be saved. Nothing was changed.'
    docker @compose exec -T postgres rm /tmp/prahari.sql
    Copy-Item -LiteralPath $envFile -Destination (Join-Path $backups "$dump.env")
    Write-Host "    Database and settings saved in $backups"
}

Say "Copying Prahari to $Dir"
# Unpacked and configured by Prahari's own image, so Windows needs neither tar nor Python.
docker run --rm --network none -v "${Kit}:/kit:ro" -v "${Dir}:/work" -w /work -e PRAHARI_REPO_ROOT=/work --user 0:0 --entrypoint sh $Helper -c 'tar -xzf /kit/prahari.tar.gz -C /work && cp /kit/data/*.json /work/infra/offline-data/ && python scripts/ensure_env.py'
Assert-Ok "the files could not be copied to $Dir. In Docker Desktop, check that this drive may be shared."
Set-Setting 'PRAHARI_VERSION' $Version
Set-Setting 'PRAHARI_PULL_POLICY' 'never'
Set-Setting 'PRAHARI_AIRGAPPED' 'true'
Set-Setting 'CISA_KEV_URL' 'file:///app/offline/known_exploited_vulnerabilities.json'
Set-Setting 'PRAHARI_ATTCK_DATA_PATH' '/app/offline/enterprise-attack.json'
# Everything Prahari can reach here is on this site's own network.
Set-Setting 'PRAHARI_SSRF_ALLOW_PRIVATE' '1'
if ($Model) { Set-Setting 'PRAHARI_LLM_LOCAL_MODEL' $Model }
if ($KitProfile) {
    Set-Setting 'COMPOSE_PROFILES' $KitProfile
    Set-Setting 'PRAHARI_LAKE_WRITER_ENABLED' 'true'
    Set-Setting 'PRAHARI_GRAPH_ENABLED' 'true'
}
$compose = Get-Compose

if ($Model) {
    Say 'Copying the AI model'
    docker @compose run --rm --no-deps -T --pull never -v "${Kit}:/kit:ro" --entrypoint tar ollama -C /root/.ollama -xf /kit/model.tar
    Assert-Ok 'the AI model could not be copied.'
}
if ($Upgrade) {
    Say 'Updating the database'
    docker @compose run --rm -T --pull never api python -m app.scripts.run_migrations
    Assert-Ok "the database update failed. The backup is $(Join-Path $backups $dump)"
}

Say 'Starting Prahari'
docker @compose up -d --pull never --no-build
Assert-Ok 'a service did not start. The message above says which.'
for ($i = 0; ; $i++) {
    $rows = @(docker @compose ps -a --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}' | ForEach-Object { , ($_ -split '\|') })
    $broken = @($rows | Where-Object { ($_[1] -eq 'exited' -and $_[3] -ne '0') -or $_[1] -eq 'dead' -or $_[2] -eq 'unhealthy' } | ForEach-Object { $_[0] })
    if ($broken) { Stop-Install "not running: $($broken -join ' '). See why with: cd $Dir; docker compose logs $($broken -join ' ')" }
    if (-not ($rows | Where-Object { $_[2] -eq 'starting' -or $_[1] -in 'created', 'restarting' })) { break }
    if ($i -ge 100) { Stop-Install "still starting after five minutes. Check with: cd $Dir; docker compose ps" }
    Start-Sleep -Seconds 3
}
docker @compose run --rm -T --pull never api python -m app.scripts.bootstrap_admin
Assert-Ok 'Prahari runs, but the administrator was not created.'

$console = Read-Setting $envFile 'PRAHARI_CONSOLE_URL'
if (-not $console) { $console = 'http://localhost:3000' }
Say "Prahari $Version is running at $console"
if ($Model) { Write-Host '    The AI model loads in the background; the first answers can take a few minutes.' }
Write-Host "    To open it from other computers, see $Dir\apps\docs\docs\operations\offline-install.md"
