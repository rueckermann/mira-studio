# SPDX-FileCopyrightText: 2026 Mira Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Turn a finished Windows build into Mira Studio:
#   - blender.exe -> mira-studio.exe, blender-launcher.exe -> "Mira Studio.exe"
#   - a portable .zip and an installer (Mira-Studio-<version>-Setup.exe)
param(
    [string]$BuildDir = "build",
    [string]$SourceDir = "src",
    [string]$OutDir = "dist"
)
$ErrorActionPreference = "Stop"

$exe = Get-ChildItem -Path $BuildDir -Recurse -Filter "blender.exe" |
    Where-Object { $_.DirectoryName -match "bin" } | Select-Object -First 1
if (-not $exe) { throw "blender.exe was not found under $BuildDir" }
$app = $exe.DirectoryName
Write-Host "Packaging $app"

$version = (Select-String -Path "$SourceDir/source/blender/blenkernel/BKE_mira.hh" `
    -Pattern 'MIRA_STUDIO_VERSION "([^"]+)"').Matches[0].Groups[1].Value

Rename-Item "$app/blender.exe" "mira-studio.exe"
if (Test-Path "$app/blender-launcher.exe") { Rename-Item "$app/blender-launcher.exe" "Mira Studio.exe" }
if (Test-Path "$app/blender.pdb") { Remove-Item "$app/blender.pdb" }

# Build tools that land in the same folder as the program; they are not part of Mira Studio.
foreach ($pattern in @("makesdna.*", "makesrna.*", "msgfmt.*", "datatoc.*", "shader_tool.*",
                       "zstd_compress.*", "*.lib", "*.exp", "*.pdb", "*.ilk")) {
    Get-ChildItem -Path $app -Filter $pattern -File | ForEach-Object {
        Write-Host "Removing build file $($_.Name)"
        Remove-Item $_.FullName
    }
}

# helper scripts that start the program by name ("%~dp0\blender" or blender.exe)
Get-ChildItem "$app" -Filter "*.cmd" | ForEach-Object {
    $text = Get-Content $_.FullName -Raw
    $text = $text -replace '(?<=\\)blender(\.exe)?(?=")', 'mira-studio.exe'
    $text = $text -replace "blender\.exe", "mira-studio.exe"
    $text = $text -replace "https://projects\.blender\.org", "https://github.com/rueckermann/mira-studio/issues"
    $text = $text -replace "(?i)(starting|close|closing|run) blender", '$1 Mira Studio'
    $newName = $_.Name -replace "^blender_", "mira_"
    Set-Content -Path (Join-Path $app $newName) -Value $text -NoNewline
    if ($newName -ne $_.Name) { Remove-Item $_.FullName }
}

Copy-Item "$SourceDir/mira/brand/mira-studio.ico" "$app/mira-studio.ico"
Copy-Item "$SourceDir/COPYING" "$app/COPYING.txt" -ErrorAction SilentlyContinue
Copy-Item "$SourceDir/mira/installer/README-Windows.txt" "$app/README.txt"

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$zip = Join-Path $OutDir "Mira-Studio-$version-Windows-portable.zip"
Compress-Archive -Path "$app/*" -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Portable zip: $zip"

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) {
    choco install innosetup -y --no-progress | Out-Null
}
& $iscc "/DAppVersion=$version" "/DAppSource=$((Resolve-Path $app).Path)" `
    "/DRepoRoot=$((Resolve-Path $SourceDir).Path)" "/O$((Resolve-Path $OutDir).Path)" `
    "$SourceDir/mira/installer/mira_studio.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
Get-ChildItem $OutDir
