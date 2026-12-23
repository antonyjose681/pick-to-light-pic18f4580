<#
.SYNOPSIS
    Builds Pick-to-Light Server and Client PIC18F4580 firmware using Microchip XC8.
.PARAMETER Board
    Target hardware board layout for the Client 7-segment display and keypad:
      - emertxe   (default): Emertxe Pick-to-Light schematic (docs/pick-to-light.pdf)
      - picgenios : PICSimLab PICGenios simulation board (-DBOARD_PICGENIOS)
.PARAMETER Xc8Path
    Optional explicit path to xc8-cc.exe. Can also be set via $env:XC8_PATH.
.PARAMETER DfpPath
    Optional explicit path to PIC18Fxxxx_DFP xc8 directory (e.g., .../PIC18Fxxxx_DFP/1.7.171/xc8).
    Can also be set via $env:DFP_PATH.
.EXAMPLE
    .\build.ps1
    .\build.ps1 -Board picgenios
#>
param(
    [ValidateSet("emertxe", "picgenios")]
    [string]$Board = "emertxe",
    [string]$Xc8Path = $env:XC8_PATH,
    [string]$DfpPath = $env:DFP_PATH
)

$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "     PICK TO LIGHT - PIC18F4580 FIRMWARE BUILD SYSTEM     " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "[*] Target Board Layout: $Board" -ForegroundColor Cyan

# 1. Locate XC8 C Compiler (xc8-cc.exe)
function Find-Xc8Compiler {
    param([string]$ExplicitPath)

    if ($ExplicitPath -and (Test-Path $ExplicitPath)) {
        return (Resolve-Path $ExplicitPath).Path
    }

    $cmd = Get-Command xc8-cc -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $patterns = @(
        "C:\Program Files\Microchip\xc8\*\bin\xc8-cc.exe",
        "C:\Program Files (x86)\Microchip\xc8\*\bin\xc8-cc.exe",
        "C:\Program Files\Microchip\MPLABX\*\sys\xc8\bin\xc8-cc.exe"
    )

    # Also check alternate local filesystem drives for custom XC8 installations
    foreach ($drive in (Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Root -ne 'C:\' })) {
        $patterns += "$($drive.Root)bin\xc8-cc.exe"
        $patterns += "$($drive.Root)Microchip\xc8\*\bin\xc8-cc.exe"
        $patterns += "$($drive.Root)*\xc8\*\bin\xc8-cc.exe"
    }

    foreach ($pattern in $patterns) {
        $found = Get-Item $pattern -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return $found.FullName }
    }

    return $null
}

# 2. Locate PIC18Fxxxx_DFP Device Family Pack (required by XC8 v3.x / v4.x)
function Find-Pic18Dfp {
    param([string]$ExplicitPath)

    if ($ExplicitPath -and (Test-Path $ExplicitPath)) {
        $resolved = (Resolve-Path $ExplicitPath).Path
        if (Test-Path (Join-Path $resolved "xc8")) {
            return (Join-Path $resolved "xc8")
        }
        return $resolved
    }

    $patterns = @(
        "$env:USERPROFILE\.mchp_packs\Microchip\PIC18Fxxxx_DFP\*\xc8",
        "C:\Program Files\Microchip\MPLABX\*\packs\Microchip\PIC18Fxxxx_DFP\*\xc8",
        "C:\Program Files (x86)\Microchip\MPLABX\*\packs\Microchip\PIC18Fxxxx_DFP\*\xc8"
    )

    foreach ($drive in (Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Root -ne 'C:\' })) {
        $patterns += "$($drive.Root)*\packs\Microchip\PIC18Fxxxx_DFP\*\xc8"
        $patterns += "$($drive.Root)packs\Microchip\PIC18Fxxxx_DFP\*\xc8"
    }

    foreach ($pattern in $patterns) {
        $found = Get-Item $pattern -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return $found.FullName }
    }

    return $null
}

$compiler = Find-Xc8Compiler -ExplicitPath $Xc8Path
if (-not $compiler) {
    Write-Host "[ERROR] Microchip XC8 compiler (xc8-cc.exe) not found." -ForegroundColor Red
    Write-Host "        Install MPLAB XC8 or pass -Xc8Path / set XC8_PATH." -ForegroundColor Yellow
    Write-Host "        Download: https://www.microchip.com/en-us/tools-resources/develop/mplab-xc-compilers" -ForegroundColor Yellow
    exit 1
}
Write-Host "[+] Compiler : $compiler" -ForegroundColor Green

$dfp = Find-Pic18Dfp -ExplicitPath $DfpPath
if ($dfp) {
    Write-Host "[+] DFP Pack : $dfp" -ForegroundColor Green
} else {
    Write-Host "[!] PIC18Fxxxx_DFP not auto-detected; relying on compiler built-in device support." -ForegroundColor Yellow
}

$chip    = "18F4580"
$rootDir = $PSScriptRoot
$distDir = Join-Path $rootDir "dist"
New-Item -ItemType Directory -Path $distDir -Force | Out-Null

function Build-Module {
    param(
        [string]$ModuleName,
        [string]$SourceDir,
        [string]$OutputBaseName,
        [string[]]$ExtraDefines = @()
    )

    $buildDir = Join-Path $rootDir "build\$ModuleName"
    if (Test-Path $buildDir) { Remove-Item $buildDir -Recurse -Force }
    New-Item -ItemType Directory -Path $buildDir -Force | Out-Null

    $cFiles = Get-ChildItem -Path $SourceDir -Filter "*.c" | Sort-Object Name | Select-Object -ExpandProperty FullName
    $hexBuild = Join-Path $buildDir "$OutputBaseName.hex"
    $hexOut   = Join-Path $distDir "$OutputBaseName.hex"

    Write-Host "`n[*] Building $OutputBaseName..." -ForegroundColor Cyan
    Write-Host "    Sources : $((Get-ChildItem -Path $SourceDir -Filter '*.c' | Sort-Object Name | Select-Object -ExpandProperty Name) -join ', ')"

    $args = @(
        "-mcpu=$chip",
        "-std=c99",
        "-O0",
        "-mwarn=-3",
        "-I$SourceDir"
    )
    if ($dfp) {
        $args += "-mdfp=$dfp"
    }
    foreach ($def in $ExtraDefines) {
        $args += "-D$def"
    }
    $args += "-o"
    $args += $hexBuild
    $args += $cFiles

    Push-Location $buildDir
    try {
        & $compiler @args
        if ($LASTEXITCODE -ne 0) {
            throw "XC8 compilation failed for $OutputBaseName (exit code $LASTEXITCODE)."
        }
    }
    finally {
        Pop-Location
    }

    if (-not (Test-Path $hexBuild)) {
        throw "Compilation completed without generating $hexBuild."
    }
    Copy-Item -Path $hexBuild -Destination $hexOut -Force
    Write-Host "[SUCCESS] Built $hexOut" -ForegroundColor Green
}

# Build Server Firmware
Build-Module `
    -ModuleName "PickTOlightServer" `
    -SourceDir (Join-Path $rootDir "PickTOlightServer") `
    -OutputBaseName "PickTOlightServer"

# Build Client Firmware
$clientDefines = @()
$clientOutName = "Pick_to_Light_client"
if ($Board -eq "picgenios") {
    $clientDefines += "BOARD_PICGENIOS"
    $clientOutName = "Pick_to_Light_client_picgenios"
}

Build-Module `
    -ModuleName "Pick_to_Light_client" `
    -SourceDir (Join-Path $rootDir "Pick_to_Light_client") `
    -OutputBaseName $clientOutName `
    -ExtraDefines $clientDefines

Write-Host "`n==========================================================" -ForegroundColor Cyan
Write-Host " Build complete! Output binaries in: $distDir" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
