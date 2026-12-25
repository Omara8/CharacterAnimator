# Sets up CharacterAnimator in its own folder. Running it again repairs or updates it.
param(
    [string]$Project = (Split-Path -Parent $PSScriptRoot),
    [string[]]$ShortcutFolders = @(
        [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop')),
    [switch]$DryRun,  # only say what would be done
    [switch]$Yes      # do not ask
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'shared.ps1')
. (Join-Path $PSScriptRoot 'python.ps1')

$DownloadMegabytes = 230
$DiskMegabytes = 900
$PythonPage = 'https://www.python.org/downloads/windows/'

function Invoke-Checked([string]$Program, [string[]]$Arguments, [string]$Failure) {
    $ErrorActionPreference = 'Continue'
    & $Program @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw $Failure }
}

function Get-EnvironmentState([string]$Folder, [version]$Oldest) {
    if (-not (Test-Path -LiteralPath $Folder)) { return 'missing' }
    if (-not (Test-IsEnvironment $Folder)) {
        throw "$Folder exists but was not made by a Python setup. Move it away, then run this again."
    }
    $python = Join-Path $Folder 'Scripts\python.exe'
    if (Get-UsableVersion $python $Oldest) { return 'ready' }
    return 'broken'
}

function Stop-WithoutPython([version]$Oldest) {
    Write-Host "Python $Oldest (64-bit) is needed and was not found on this PC."
    Write-Host "Get it from $PythonPage, install it, then run this again."
    if (-not $DryRun -and -not $Yes -and (Confirm-Yes 'Open that page now?')) {
        Start-Process $PythonPage
    }
    exit 1
}

function Install-Libraries([string]$Environment) {
    $python = Join-Path $Environment 'Scripts\python.exe'
    if (-not (Test-Path -LiteralPath (Join-Path $Environment 'Lib\site-packages\pip'))) {
        Invoke-Checked $python @('-m', 'ensurepip') 'The downloader (pip) could not be prepared.'
    }
    # Editable: the app keeps its characters, settings and videos next to its own code.
    $arguments = '-m', 'pip', 'install', '--disable-pip-version-check',
        '--only-binary', ':all:', '--editable', "${Project}[window]"
    Invoke-Checked $python $arguments (
        'The libraries could not be installed. The lines above say why. Check the internet ' +
        'connection, close CharacterAnimator if it is open, then run this again.')
}

function New-Program([string]$Environment) {
    $python = Join-Path $Environment 'Scripts\python.exe'
    Invoke-Checked $python @('-m', 'characteranimator.programs') (
        'CharacterAnimator.exe could not be made. The lines above say why.')
}

function Add-Shortcuts([string]$Program) {
    $shell = New-Object -ComObject WScript.Shell
    foreach ($folder in $ShortcutFolders) {
        try {
            $shortcut = $shell.CreateShortcut((Join-Path $folder $ShortcutName))
            $shortcut.TargetPath = $Program
            $shortcut.WorkingDirectory = $Project
            $shortcut.IconLocation = Join-Path $PSScriptRoot 'characteranimator.ico'
            $shortcut.Description = 'Make videos with your own character'
            $shortcut.Save()
        } catch {
            Write-Host "No shortcut could be made in $folder. Start the app with $Program"
        }
    }
}

function Install-App {
    Assert-IsProject $Project
    $environment = Join-Path $Project '.venv'
    $oldest = Get-OldestPython $Project
    $state = Get-EnvironmentState $environment $oldest
    $python = $null
    if ($state -ne 'ready') {
        $python = Find-Python $oldest
        if (-not $python) { Stop-WithoutPython $oldest }
    }

    Write-Host "CharacterAnimator setup for $Project"
    switch ($state) {
        'missing' { Write-Step "Make the app's own Python folder, with Python $($python.Version)" }
        'broken' { Write-Step "Empty and rebuild $environment, which no longer works" }
        'ready' { Write-Step 'Keep the Python folder that is already there' }
    }
    Write-Step ("Download the libraries that are missing: up to about $DownloadMegabytes MB, " +
        "about $DiskMegabytes MB on disk")
    Write-Step 'Make CharacterAnimator.exe from the Python on this PC'
    foreach ($folder in $ShortcutFolders) { Write-Step "Put a shortcut in $folder" }
    Write-Host 'No voice, speech or 3D model is downloaded.'
    if ($DryRun) { Write-Host 'This was a trial. Nothing was changed.'; return }
    if (-not $Yes -and -not (Confirm-Yes 'Go ahead?')) { Write-Host 'Nothing was changed.'; return }

    Assert-NotRunning $environment
    if ($state -ne 'ready') {
        Invoke-Checked $python.Program @('-m', 'venv', '--clear', $environment) (
            "The Python folder could not be made in $Project.")
    }
    Install-Libraries $environment
    New-Program $environment
    Add-Shortcuts (Get-AppProgram $Project)
    Write-Host 'Done. Open CharacterAnimator from the Start menu or the desktop.'
    Write-Host 'On its first start it shows what else this PC needs, and where to get it.'
}

try { Install-App } catch { Write-Host "Setup stopped. $($_.Exception.Message)"; exit 1 }
