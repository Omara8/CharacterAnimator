# What the install and uninstall scripts have in common. Works in the PowerShell that Windows has.

$ShortcutName = 'CharacterAnimator.lnk'

function Write-Step([string]$Words) { Write-Host "  $Words" }

function Confirm-Yes([string]$Question) {
    return (Read-Host "$Question (y/n)") -match '^\s*y(es)?\s*$'
}

function Get-AppProgram([string]$Project) {
    return Join-Path $Project '.venv\program\CharacterAnimator.exe'
}

# Also finds a live character that was started without the app.
function Assert-NotRunning([string]$Environment) {
    $inside = "$Environment\"
    $running = Get-Process | Where-Object {
        $_.Path -and $_.Path.StartsWith($inside, [StringComparison]::OrdinalIgnoreCase)
    }
    if ($running) {
        throw ('CharacterAnimator is open, or its live character is. Nothing was changed. ' +
            'Close both, then run this again.')
    }
}

function Test-IsEnvironment([string]$Folder) {
    return Test-Path -LiteralPath (Join-Path $Folder 'pyvenv.cfg') -PathType Leaf
}

function Assert-IsProject([string]$Project) {
    $file = Join-Path $Project 'pyproject.toml'
    $isOurs = (Test-Path -LiteralPath $file) -and
        (Select-String -LiteralPath $file -Pattern '^name\s*=\s*"characteranimator"' -Quiet)
    if (-not $isOurs) {
        throw "$Project is not the CharacterAnimator folder. Keep the 'installer' folder inside it."
    }
}
