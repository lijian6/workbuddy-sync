[CmdletBinding()]
param(
    [switch]$Windowed
)

$ErrorActionPreference = 'SilentlyContinue'
$MinimumVersion = [version]'3.11'
$candidates = @()

function Add-Candidate {
    param(
        [string]$Path,
        [int]$Priority = 0
    )
    if (-not $Path) { return }
    $clean = $Path.Trim().Trim('"')
    if (Test-Path -LiteralPath $clean -PathType Leaf) {
        $script:candidates += [pscustomobject]@{
            Path = $clean
            Priority = $Priority
        }
    }
}

# An explicit override wins when it points to a supported final Python release.
Add-Candidate $env:WB_SYNC_PYTHON -Priority 100

# WorkBuddy bundles Python under this directory. Version objects, not folder
# names, are used for ordering so 3.15 correctly sorts above 3.9.
$versionsRoot = Join-Path $env:USERPROFILE '.workbuddy\binaries\python\versions'
if (Test-Path -LiteralPath $versionsRoot -PathType Container) {
    Get-ChildItem -LiteralPath $versionsRoot -Directory | ForEach-Object {
        Add-Candidate (Join-Path $_.FullName 'python.exe')
    }
}

# Also consider a normal Python installation.
$pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
if ($pythonCommand) { Add-Candidate $pythonCommand.Source }

# Resolve the Python launcher to real interpreter paths. This avoids treating
# py.exe itself as the runtime and also handles the WindowsApps python alias.
$launcher = Get-Command py.exe -ErrorAction SilentlyContinue
if ($launcher) {
    foreach ($selector in @('-3.15', '-3')) {
        $resolved = @(& $launcher.Source $selector -c "import sys; print(sys.executable)" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $resolved) {
            Add-Candidate $resolved[-1]
        }
    }
}

$validated = foreach ($candidate in $candidates) {
    $raw = @(& $candidate.Path -c "import sys; v=sys.version_info; print('{}.{}.{}|{}'.format(v.major,v.minor,v.micro,v.releaselevel))" 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $raw) { continue }
    $parts = $raw[-1].Trim().Split('|')
    if ($parts.Count -ne 2 -or $parts[1] -ne 'final') { continue }
    try { $version = [version]$parts[0] } catch { continue }
    if ($version -lt $MinimumVersion) { continue }
    [pscustomobject]@{
        Path = $candidate.Path
        Version = $version
        Priority = $candidate.Priority
    }
}

$selected = $validated |
    Sort-Object -Property @{Expression = 'Priority'; Descending = $true},
                          @{Expression = 'Version'; Descending = $true} |
    Select-Object -First 1

if (-not $selected) { exit 1 }

$selectedPath = $selected.Path
if ($Windowed) {
    $windowedPath = Join-Path (Split-Path -Parent $selectedPath) 'pythonw.exe'
    if (Test-Path -LiteralPath $windowedPath -PathType Leaf) {
        $selectedPath = $windowedPath
    }
}

$selectedPath
exit 0
