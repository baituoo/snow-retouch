param([switch]$TestApp,[switch]$SnapTest,[switch]$Preview,[switch]$Distribution,[switch]$Study,
      [ValidatePattern('^[0-9]{1,4}(\.[0-9]{1,4}){3}$')][string]$FileVersion)
if ((@($TestApp,$SnapTest,$Preview,$Distribution,$Study) | Where-Object {$_}).Count -gt 1) { throw "Choose one host type" }
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
node tools/icon.cjs
if ($LASTEXITCODE) { throw 'Icon build failed' }
npm.cmd run build
if ($LASTEXITCODE) { throw 'UI build failed' }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$version = if ($FileVersion) {$FileVersion} else {Get-Date -Format "yyyy.MM.dd.HHmm"}
[IO.Directory]::CreateDirectory((Join-Path $PWD "build")) | Out-Null
$releaseInfo = @"
using System.Reflection;
[assembly: AssemblyTitle("\u50CF\u7D20\u96EA\u7CD5")]
[assembly: AssemblyProduct("\u50CF\u7D20\u96EA\u7CD5")]
[assembly: AssemblyDescription("\u672C\u5730\u4EBA\u50CF\u7CBE\u4FEE\u4E0E\u8C03\u8272")]
[assembly: AssemblyFileVersion("$version")]
[assembly: AssemblyInformationalVersion("$version")]
"@
[IO.File]::WriteAllText((Join-Path $PWD "build\ReleaseInfo.cs"),$releaseInfo,[Text.UTF8Encoding]::new($false))
$flags = @('/nologo','/target:winexe','/platform:x64','/optimize+','/codepage:65001','/win32icon:app\snow.ico',
  '/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll','/reference:System.Web.Extensions.dll',
  '/reference:runtime\Microsoft.Web.WebView2.Core.dll','/reference:runtime\Microsoft.Web.WebView2.WinForms.dll')
if ($TestApp) { $flags += '/define:QA'; $targetName = 'SnowTest.exe' }
elseif ($SnapTest) { $flags += '/define:SNAP_TEST'; $targetName = 'SnowEdgeTest.exe' }
elseif ($Preview) { $flags += '/define:PREVIEW'; $targetName = '像素雪糕.exe' }
elseif ($Study) { $flags += '/define:STUDY'; $targetName = '像素雪糕.exe' }
elseif ($Distribution) { $flags += '/define:DISTRIBUTION'; $targetName = '像素雪糕.exe' }
else { $targetName = '像素雪糕.exe' }
# Compile first, then publish the complete executable in a single operation.
# A running host is left alone, and a failed build never truncates its launcher.
$stage = Join-Path $PWD 'build\host'
[IO.Directory]::CreateDirectory($stage) | Out-Null
$compiled = Join-Path $stage $targetName
$destination = Join-Path $PWD $targetName
$flags += '/out:' + $compiled
$sources = @('app\Desktop.cs','app\SnapFrame.cs','build\ReleaseInfo.cs')
if ($TestApp) { $sources += 'tests\FrameCheck.cs' }
& $compiler @flags @sources
if ($LASTEXITCODE) { throw 'Launcher build failed' }
if ([IO.File]::Exists($destination)) {
    $backup = Join-Path $stage ('previous-' + [DateTime]::Now.ToString('yyyyMMddHHmmssfff') + '-' + $targetName)
    [IO.File]::Replace($compiled, $destination, $backup)
} else {
    [IO.File]::Move($compiled, $destination)
}
Write-Output ("Built {0} ({1})" -f $targetName, $version)
