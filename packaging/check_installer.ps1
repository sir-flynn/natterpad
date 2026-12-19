# Installs VibeKey silently, checks the installed app, upgrades it while running, and uninstalls it.
# For CI only: it removes the current user's VibeKey data.
param([Parameter(Mandatory)] [string] $Installer, [Parameter(Mandatory)] [string] $Words)
$ErrorActionPreference = 'Stop'
$app = "$env:LOCALAPPDATA\Programs\VibeKey"
$data = "$env:LOCALAPPDATA\VibeKey"
$log = "$data\logs\vibekey.log"
$stats = "$env:APPDATA\VibeKey\stats.json"
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'

function Assert($Condition, $Message) {
    if (-not $Condition) {
        if (Test-Path $log) { Get-Content $log | Out-Host }
        throw $Message
    }
    Write-Host "ok: $Message"
}
function Invoke-App($File, $Arguments, $Minutes = 10) {
    $process = Start-Process $File $Arguments -PassThru
    $null = $process.Handle  # keeps ExitCode readable
    if (-not $process.WaitForExit($Minutes * 60000)) { $process.Kill(); return 'timed out' }
    return $process.ExitCode
}
function Get-UserPath {
    (Get-Item HKCU:\Environment).GetValue('Path', '', 'DoNotExpandEnvironmentNames')
}

function Wait-Ready([int]$Times = 1) {
    foreach ($second in 1..180) {
        if ((Test-Path $log) -and @(Select-String -Path $log -Pattern 'dictation ready').Count -ge $Times) { return $true }
        Start-Sleep 1
    }
    return $false
}

$pathBefore = Get-UserPath
$setup = '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER'
Assert ((Invoke-App $Installer $setup) -eq 0) 'the installer succeeds without prompts'
Write-Host ('Installed size: {0:N0} MB' -f ((Get-ChildItem $app -Recurse | Measure-Object Length -Sum).Sum / 1MB))
Assert (Test-Path "$app\VibeKey.exe") 'the app is in the user''s own folder'
Assert ((Get-ItemPropertyValue $runKey VibeKey) -eq "`"$app\VibeKey.exe`"") 'the app starts at sign-in'

Assert ((Get-UserPath) -eq "$app\bin;$pathBefore") 'the command is on the PATH'

& "$PSScriptRoot\speech.ps1" -Path "$env:TEMP\speech.wav" -Words $Words
Assert ((Invoke-App "$app\VibeKey.exe" '--self-test', "`"$env:TEMP\speech.wav`"", "`"$Words`"") -eq 0) 'the self-test passes'
Get-Content $log | Out-Host
Remove-Item $log

$vibekey = "$app\bin\vibekey.cmd"
Assert ("$(& $vibekey stats)" -match 'No stats yet') 'the stats command runs'
New-Item (Split-Path $stats) -ItemType Directory -Force | Out-Null
'{"days": {"2026-12-19": {"phrases": 1, "typed": 1234}}, "hours": [1234' + (', 0' * 23) + ']}' | Set-Content $stats
Assert ("$(& $vibekey stats)" -match '1,234') 'the stats command shows saved counts'

Start-Process "$app\VibeKey.exe"
Assert (Wait-Ready) 'the app becomes ready'
Assert (-not (Select-String -Quiet -Path $log -Pattern 'ERROR|Traceback')) 'the log has no errors'
Assert ("$(& $vibekey battery 2>&1)" -match 'did not answer') 'the battery command runs, without a keypad'
& $vibekey settings set display popup | Out-Host
& $vibekey settings set talk-key F15 | Out-Host
Assert ("$(& $vibekey settings)" -match 'talk-key\s+F15') 'a key can be changed'
& $vibekey settings set talk-key A 2>&1 | Out-Host
Assert ($LASTEXITCODE -ne 0) 'a typing key is refused'
& $vibekey restart | Out-Host
Assert (($LASTEXITCODE -eq 0) -and (Wait-Ready 2)) 'the restart command works'
Assert ((Invoke-App $Installer ($setup + '/TASKS=startup')) -eq 0) 'the command can be left out'
Assert ((Get-UserPath) -eq $pathBefore) 'leaving the command out takes it off the PATH'
Remove-Item $log
Start-Process "$app\VibeKey.exe"
Assert (Wait-Ready) 'the app becomes ready once more'
Assert ((Invoke-App $Installer ($setup + '/TASKS=startup,commandline')) -eq 0) 'it can be upgraded while running'
Assert ((Get-UserPath) -eq "$app\bin;$pathBefore") 'an upgrade does not repeat the PATH entry'
Assert (-not (Get-Process VibeKey -ErrorAction SilentlyContinue)) 'the upgrade stopped the old copy'

Remove-Item $log
Start-Process "$app\VibeKey.exe"
Assert (Wait-Ready) 'the app becomes ready again'
Assert ((Invoke-App "$app\unins000.exe" '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -eq 0) 'the uninstaller succeeds'
foreach ($second in 1..30) { if (Test-Path $app) { Start-Sleep 1 } }
Assert (-not (Get-Process VibeKey -ErrorAction SilentlyContinue)) 'nothing is left running'
Assert (-not (Test-Path $app)) 'the app folder is gone'
Assert (-not (Test-Path $data)) 'the models and logs are gone'
Assert (Test-Path $stats) 'the stats are kept'
Assert ((Get-UserPath) -eq $pathBefore) 'the PATH is as it was'
Assert (-not (Get-ItemProperty $runKey).PSObject.Properties['VibeKey']) 'the sign-in entry is gone'
