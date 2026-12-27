param([switch]$Offline)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$maven = Get-Command mvn.cmd -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
if (!$maven) {
    $maven = Get-ChildItem -Path 'D:\idea\*\plugins\maven\lib\maven3\bin\mvn.cmd' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName -First 1
}
if (!$maven) { throw 'Maven 3.9 required on PATH' }
if (!$env:JAVA_HOME) {
    $env:JAVA_HOME = Split-Path (Split-Path (Get-Command javac.exe).Source -Parent) -Parent
}
Get-ChildItem "$root\backend" -Directory -Filter 'rongedai-*' | ForEach-Object {
    $target = Join-Path $_.FullName 'target'
    if (Test-Path -LiteralPath $target) {
        Get-ChildItem -LiteralPath $target -Recurse -File | ForEach-Object {
            if ($_.IsReadOnly) { $_.IsReadOnly = $false }
        }
    }
}
$extra = @()
if ($Offline) { $extra += '-o' }
& $maven -B -ntp @extra -f "$root\backend\pom.xml" "-Dmaven.repo.local=$root\.local\m2" clean package
if ($LASTEXITCODE) { throw "Build failed with exit code $LASTEXITCODE" }
