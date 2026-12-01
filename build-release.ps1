param(
    [string]$Python = 'python',
    [string]$PackageDirectory,
    [string]$MediaBuildDirectory = (Join-Path $PSScriptRoot '.build\ffmpeg-build')
)

$ErrorActionPreference = 'Stop'
$oldPythonPath = $env:PYTHONPATH
$media = (Resolve-Path -LiteralPath $MediaBuildDirectory).Path
if (Test-Path -LiteralPath $Python -PathType Leaf) { $Python = (Resolve-Path -LiteralPath $Python).Path }
if ($PackageDirectory) {
    $packagePath = (Resolve-Path -LiteralPath $PackageDirectory).Path
    $env:PYTHONPATH = if ($oldPythonPath) { "$packagePath;$oldPythonPath" } else { $packagePath }
}
Push-Location $PSScriptRoot
try {
    $base = & $Python -B -c "import platform, struct, sys; assert sys.platform == 'win32' and platform.machine().lower() in ('amd64', 'x86_64') and struct.calcsize('P') == 8; print(sys.base_prefix)"
    if ($LASTEXITCODE -ne 0) { throw 'Use an x64 Python interpreter on Windows.' }
    $release = (Get-Content -Raw -LiteralPath 'RELEASE_VERSION').Trim()
    if ($release -notmatch '^\d{4}\.\d{1,2}\.\d{1,4}$') { throw 'Invalid RELEASE_VERSION.' }
    $versionParts = ($release.Split('.') -join ', ') + ', 0'
    $build = Join-Path $PSScriptRoot '.build\release'
    $dist = Join-Path $PSScriptRoot 'dist'
    $notices = Join-Path $build 'notices'
    New-Item -ItemType Directory -Force -Path $build, $dist, $notices | Out-Null
    $ffmpegDir = Join-Path $media 'ffmpeg-9.1'
    $zlibDir = Join-Path $media 'zlib-1.4'
    $ffmpeg = Join-Path $ffmpegDir 'ffmpeg.exe'
    $ffprobe = Join-Path $ffmpegDir 'ffprobe.exe'
    $mediaSources = @((Join-Path $media 'ffmpeg-9.1.tar.xz'), (Join-Path $media 'zlib-1.4.tar.xz'),
        (Join-Path $PSScriptRoot 'build-ffmpeg.sh'), (Join-Path $PSScriptRoot 'FFMPEG_BUILD.md'))
    foreach ($file in @($ffmpeg, $ffprobe) + $mediaSources) {
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Required offline build file missing: $file" }
    }
    $sourceHashes = @{
        'ffmpeg-9.1.tar.xz' = '1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433'
        'zlib-1.4.tar.xz' = '4f11c512053d7bab8d9e9b89bde3575add3e4c50a383b42ef6cb837035fc5a7c'
    }
    foreach ($name in $sourceHashes.Keys) {
        $actual = (Get-FileHash -LiteralPath (Join-Path $media $name) -Algorithm SHA256).Hash
        if ($actual -ne $sourceHashes[$name]) { throw "Unexpected source checksum: $name" }
    }
    foreach ($tool in @($ffmpeg, $ffprobe)) {
        $versionInfo = & $tool -version
        if ($LASTEXITCODE -ne 0 -or -not ($versionInfo -match 'version 9\.1(\s|$)') -or
                -not ($versionInfo -match '--disable-gpl .*--disable-nonfree .*--disable-version3')) {
            throw "Unexpected media binary build: $tool"
        }
    }
    Copy-Item -LiteralPath (Join-Path $ffmpegDir 'COPYING.LGPLv2.1') -Destination (Join-Path $notices 'FFmpeg-LGPL-2.1.txt')
    Copy-Item -LiteralPath (Join-Path $zlibDir 'LICENSE') -Destination (Join-Path $notices 'zlib-LICENSE.txt')
    $sourceZip = Join-Path $dist 'FFmpeg-and-zlib-source.zip'
    Compress-Archive -LiteralPath $mediaSources -DestinationPath $sourceZip -Force
    Copy-Item -LiteralPath (Join-Path $base 'LICENSE.txt') -Destination (Join-Path $notices 'Python-LICENSE.txt')
    $tkLicense = Get-ChildItem -LiteralPath (Join-Path $base 'tcl') -Directory |
        Where-Object { $_.Name -match '^tk\d+\.\d+$' } |
        ForEach-Object { Join-Path $_.FullName 'license.terms' } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
    if (-not $tkLicense) { throw 'Tcl/Tk license not found in the selected Python installation.' }
    Copy-Item -LiteralPath $tkLicense -Destination (Join-Path $notices 'Tcl-Tk-license.terms')
    $versionFile = Join-Path $build 'windows-version.txt'
    @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($versionParts), prodvers=($versionParts), mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904b0', [
    StringStruct('FileDescription', 'GIF Converter AAA'),
    StringStruct('FileVersion', '$release'),
    StringStruct('ProductName', 'GIF Converter AAA'),
    StringStruct('ProductVersion', '$release'),
    StringStruct('InternalName', 'GIFConverterAAA'),
    StringStruct('OriginalFilename', 'GIFConverterAAA.exe'),
    StringStruct('LegalCopyright', 'Copyright (c) 2026 bartekmnemo')
  ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"@ | Set-Content -LiteralPath $versionFile -Encoding utf8
    $icon = Join-Path $build 'GIFConverterAAA.ico'
    & $Python -B 'windows_icon.py' $icon
    if ($LASTEXITCODE -ne 0) { throw 'Unable to build the Windows icon.' }
    $arguments = @(
        '--onefile', '--windowed', '--name', 'GIFConverterAAA', '--noupx', '--noconfirm',
        '--distpath', $dist, '--workpath', (Join-Path $build 'work'), '--specpath', $build,
        '--icon', $icon, '--version-file', $versionFile, '--add-data', "$($notices):notices",
        '--add-binary', "$($ffmpeg):ffmpeg-tools", '--add-binary', "$($ffprobe):ffmpeg-tools",
        '--add-data', "$($sourceZip):notices",
        '--add-data', "$(Join-Path $PSScriptRoot 'LICENSE'):.",
        '--add-data', "$(Join-Path $PSScriptRoot 'THIRD_PARTY_NOTICES.md'):.", 'gif_converter.py'
    )
    & $Python -B -m PyInstaller @arguments
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
    $exe = Join-Path $dist 'GIFConverterAAA.exe'
    $zip = Join-Path $dist 'GIFConverterAAA-Windows-x64.zip'
    $packageFiles = @($exe, 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'FFMPEG_BUILD.md',
        $notices, $sourceZip)
    Compress-Archive -LiteralPath $packageFiles -DestinationPath $zip -Force
    Get-FileHash -LiteralPath $exe, $zip, $sourceZip -Algorithm SHA256 |
        ForEach-Object { '{0}  {1}' -f $_.Hash.ToLowerInvariant(), (Split-Path -Leaf $_.Path) } |
        Set-Content -LiteralPath (Join-Path $dist 'SHA256SUMS.txt') -Encoding ascii
    Get-Item -LiteralPath $exe, $zip, $sourceZip, (Join-Path $dist 'SHA256SUMS.txt')
} finally {
    Pop-Location
    $env:PYTHONPATH = $oldPythonPath
}
