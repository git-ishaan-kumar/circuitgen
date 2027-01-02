param(
    [Parameter(Mandatory)]
    [ValidateSet('x64', 'arm64')]
    [string]$Architecture,
    [string]$InstallerPath,
    [switch]$WithDesktop
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

function Invoke-SetupProcess($Executable, $Arguments) {
    $process = Start-Process -FilePath $Executable -ArgumentList $Arguments -Wait -PassThru
    if ($process.ExitCode -ne 0) {
        throw "$Executable exited with code $($process.ExitCode)."
    }
}

$version = python -c 'from circuitgen import __version__; print(__version__)'
$buildScripts = python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
$bundleName = "circuitgen-$version-windows-$Architecture"
$artifactName = if ($WithDesktop) { "$bundleName-desktop" } else { $bundleName }
$work = Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString())
$packages = Join-Path $work 'packages'
$installDir = Join-Path $work 'CircuitGen CLI'
$uninstaller = Join-Path $installDir 'unins000.exe'
$cliShortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'CircuitGen CLI.lnk'
$desktopExe = Join-Path $installDir 'desktop/circuitgen-desktop.exe'
$originalConfig = $env:CIRCUITGEN_CONFIG_DIR
$source = (Resolve-Path -LiteralPath "examples/led.json").Path
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'CircuitGen.lnk'
$originalPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$originalProcessPath = $env:Path

if ($InstallerPath) {
    $installer = (Resolve-Path -LiteralPath $InstallerPath).Path
    if ([IO.Path]::GetFileName($installer) -ne "$artifactName-setup.exe") {
        throw "Installer filename does not match $bundleName."
    }
} else {
    $compiler = foreach ($root in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, "$env:LOCALAPPDATA\Programs")) {
        if ($root) {
            Get-Item -Path "$root\Inno Setup *\ISCC.exe" -ErrorAction SilentlyContinue
        }
    }
    $compiler = $compiler | Sort-Object { $_.VersionInfo.FileVersionRaw } -Descending | Select-Object -First 1
    if (!$compiler) {
        throw 'Inno Setup compiler was not found.'
    }
    python packaging/standalone/windows.py "standalone-build/dist/$bundleName" $packages --iscc $compiler.FullName
    $installer = Join-Path $packages "$artifactName-setup.exe"
}
$installArgs = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$installDir`""

try {
    foreach ($attempt in @('install', 'reinstall')) {
        Write-Host "Testing $attempt"
        Invoke-SetupProcess $installer $installArgs
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (@($userPath -split ';' | Where-Object { $_ -eq $installDir }).Count -ne 1) {
            throw "Expected one installer-owned PATH entry after $attempt."
        }
        if (!(Test-Path -LiteralPath $shortcut)) {
            throw 'The Start menu shortcut was not created.'
        }

        if ($WithDesktop) {
            $shell = New-Object -ComObject WScript.Shell
            if (($shell.CreateShortcut($shortcut)).TargetPath -ne $desktopExe) {
                throw 'The CircuitGen shortcut does not target the graphical launcher.'
            }
            if (!(Test-Path -LiteralPath $cliShortcut) -or
                    ($shell.CreateShortcut($cliShortcut)).TargetPath -ne (Join-Path $installDir 'circuit.exe')) {
                throw 'The separate CLI shortcut was not registered.'
            }
            $env:CIRCUITGEN_CONFIG_DIR = Join-Path $work 'config'
            $marker = Join-Path $work "desktop-$attempt.json"
            $process = Start-Process -FilePath $desktopExe -WindowStyle Hidden -PassThru -ArgumentList @(
                '--bundle-smoke', ('"' + $marker + '"'), ('"' + $source + '"')
            )
            if (!$process.WaitForExit(60000)) {
                $process.Kill()
                throw 'The installed desktop launcher timed out.'
            }
            if ($process.ExitCode -ne 0 -or !(Test-Path -LiteralPath $marker)) {
                throw 'The installed desktop launcher failed its Qt and offline rendering smoke check.'
            }
            $report = Get-Content -Raw -LiteralPath $marker | ConvertFrom-Json
            if ($report.version -ne $version -or $report.platform -ne 'windows') {
                throw 'The installed desktop launcher reported an unexpected version or Qt platform.'
            }
        }

        # The build's pip installation can also appear in the runner's registered PATH.
        $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $env:Path = ("$machinePath;$userPath" -split ';' | Where-Object {
            $_.Trim().Trim('"').TrimEnd('\', '/') -ne $buildScripts.TrimEnd('\', '/')
        }) -join ';'
        $env:CIRCUITGEN_TEST_EXE = Join-Path $installDir 'circuit.exe'
        $env:CIRCUITGEN_TEST_VERSION = "CircuitGen $version"
        if (!(Test-Path -LiteralPath $env:CIRCUITGEN_TEST_EXE -PathType Leaf)) {
            throw "Setup did not install the executable at $env:CIRCUITGEN_TEST_EXE."
        }
        & (Join-Path $PSHOME 'pwsh.exe') -NoProfile -Command {
            $ErrorActionPreference = 'Stop'
            $candidates = @(Get-Command circuit.exe -CommandType Application -All)
            $resolved = $candidates[0].Path
            if ($resolved -ne $env:CIRCUITGEN_TEST_EXE) {
                throw "Expected circuit.exe at '$env:CIRCUITGEN_TEST_EXE'. Found: $($candidates.Path -join ', ')"
            }
            Write-Host "Resolved circuit.exe to $resolved"
            $installedVersion = & $resolved --version
            if ($LASTEXITCODE -ne 0 -or $installedVersion -ne $env:CIRCUITGEN_TEST_VERSION) {
                throw "Installed circuit returned an unexpected version: $installedVersion"
            }
        }
        $env:Path = $originalProcessPath
    }
} finally {
    $env:CIRCUITGEN_CONFIG_DIR = $originalConfig
    $env:Path = $originalProcessPath
    if (Test-Path -LiteralPath $uninstaller) {
        Invoke-SetupProcess $uninstaller '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
    }
}

if ((Test-Path -LiteralPath (Join-Path $installDir 'circuit.exe')) -or
    (Test-Path -LiteralPath $shortcut)) {
    throw 'Uninstall left the executable or Start menu shortcut in place.'
}
if ($WithDesktop -and ((Test-Path -LiteralPath $desktopExe) -or (Test-Path -LiteralPath $cliShortcut))) {
    throw 'Uninstall left the desktop executable or CLI shortcut in place.'
}
if ([Environment]::GetEnvironmentVariable('Path', 'User') -cne $originalPath) {
    throw 'Uninstall did not restore the original user PATH.'
}
Write-Host "Windows $Architecture installer checks passed."
