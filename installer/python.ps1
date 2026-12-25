# Finds a Python on this PC that can run CharacterAnimator.

$Probe = 'import sys, sysconfig; print(sys.version.split()[0], sysconfig.get_platform())'

function Get-OldestPython([string]$Project) {
    $file = Join-Path $Project 'pyproject.toml'
    $line = Select-String -LiteralPath $file -Pattern '^requires-python\s*=\s*">=(\d+\.\d+)"'
    if (-not $line) { throw 'pyproject.toml does not say which Python is needed.' }
    return [version]$line.Matches[0].Groups[1].Value
}

# The version of a Python, or nothing when it cannot run the app.
function Get-UsableVersion([string]$Program, [version]$Oldest) {
    # Windows PowerShell treats any warning a program prints as an error unless told otherwise.
    $ErrorActionPreference = 'Continue'
    try { $answer = & $Program -c $Probe 2>$null } catch { return }
    # The app's libraries are only published for ordinary 64-bit Intel and AMD Python.
    if ("$answer" -notmatch '^(\d+\.\d+\.\d+) win-amd64$') { return }
    $version = [version]$Matches[1]
    if ($version -ge $Oldest) { return $version }
}

function Get-PythonPrograms {
    foreach ($root in 'HKCU:\Software\Python', 'HKLM:\Software\Python') {
        Get-ItemProperty -Path "$root\*\*\InstallPath" -ErrorAction SilentlyContinue |
            Where-Object { $_.PSObject.Properties['ExecutablePath'] } |
            ForEach-Object { $_.ExecutablePath }
    }
    Get-Command python.exe -All -CommandType Application -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Source }
}

# The oldest version that is new enough: it is the one the app is tested with.
function Find-Python([version]$Oldest) {
    $found = foreach ($program in Get-PythonPrograms | Select-Object -Unique) {
        $version = Get-UsableVersion $program $Oldest
        if ($version) { [pscustomobject]@{ Program = $program; Version = $version } }
    }
    return $found |
        Sort-Object { $_.Version.Major }, { $_.Version.Minor }, { -$_.Version.Build } |
        Select-Object -First 1
}
