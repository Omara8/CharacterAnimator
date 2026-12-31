# Removes what install.ps1 made: the app's Python folder and its shortcuts, and what the app told
# Windows to start. Nothing else.
param(
    [string]$Project = (Split-Path -Parent $PSScriptRoot),
    [string[]]$ShortcutFolders = @(
        [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop')),
    # What Windows starts at every sign-in.
    [string]$StartKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run',
    [switch]$DryRun,  # only say what would be done
    [switch]$Yes      # do not ask
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'shared.ps1')

# Only shortcuts into this copy of the app: another copy may have its own.
function Get-OwnShortcuts([string]$Environment) {
    $inside = "$Environment\"
    $shell = New-Object -ComObject WScript.Shell
    foreach ($folder in $ShortcutFolders) {
        $file = Join-Path $folder $ShortcutName
        if ((Test-Path -LiteralPath $file) -and
            $shell.CreateShortcut($file).TargetPath.StartsWith(
                $inside, [StringComparison]::OrdinalIgnoreCase)) { $file }
    }
}

# Only what starts this copy of the app. A new Windows account may have no list at all.
function Remove-OwnStarts([string]$Environment) {
    if (-not (Test-Path -LiteralPath $StartKey)) { return }
    foreach ($name in 'CharacterAnimator Live', 'CharacterAnimator Hotkeys') {
        $command = (Get-Item -LiteralPath $StartKey).GetValue($name)
        if ($command -and $command.StartsWith(
                "`"$Environment\", [StringComparison]::OrdinalIgnoreCase)) {
            Remove-ItemProperty -LiteralPath $StartKey -Name $name
        }
    }
}

function Uninstall-App {
    Assert-IsProject $Project
    $environment = Join-Path $Project '.venv'
    $removable = @(Get-OwnShortcuts $environment)
    if (Test-IsEnvironment $environment) { $removable += $environment }
    if (-not $removable) { Write-Host 'There is nothing to remove.'; return }

    Write-Host 'This will be removed:'
    foreach ($item in $removable) { Write-Step $item }
    Write-Host 'Your videos, characters, settings and downloaded programs stay where they are.'
    if ($DryRun) { Write-Host 'This was a trial. Nothing was changed.'; return }
    if (-not $Yes -and -not (Confirm-Yes 'Go ahead?')) { Write-Host 'Nothing was changed.'; return }

    Assert-NotRunning $environment
    foreach ($item in $removable) {
        # Unlike Remove-Item, this never follows a link out of the folder.
        if (Test-Path -LiteralPath $item -PathType Container) { [IO.Directory]::Delete($item, $true) }
        else { [IO.File]::Delete($item) }
    }
    Remove-OwnStarts $environment
    Write-Host 'Done. Delete this folder too if you want nothing left of the app.'
}

try { Uninstall-App } catch { Write-Host "Removing stopped. $($_.Exception.Message)"; exit 1 }
