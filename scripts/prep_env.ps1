# SimCL environment prep (PowerShell)
# Usage from repo root: .\scripts\prep_env.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SimCL = Join-Path $RepoRoot "SimCL"

Write-Host "== SimCL environment prep ==" -ForegroundColor Cyan

# 1) JAVA_HOME - edit JDK path if needed
$Jdk17 = "C:\Program Files\Java\jdk-17"
if (Test-Path -LiteralPath $Jdk17) {
    $env:JAVA_HOME = $Jdk17
    $env:Path = "$env:JAVA_HOME\bin;$env:Path"
    Write-Host "[OK] JAVA_HOME = $env:JAVA_HOME"
} else {
    Write-Host "[SKIP] JDK not found: $Jdk17 - install JDK 17+ or fix path" -ForegroundColor Yellow
}

# 2) Python packages
Write-Host ""
Write-Host "pip install -r requirements.txt ..."
py -3 -m pip install -r (Join-Path $RepoRoot "requirements.txt")

# 3) C# bridge DLL
Write-Host ""
Write-Host "dotnet build GetCSharp ..."
dotnet build (Join-Path $SimCL "CSharpToAST\Test.csproj") -c Debug

# 4) JavaToJson Maven
if ($null -ne $env:JAVA_HOME -and $env:JAVA_HOME -ne "") {
    Write-Host ""
    Write-Host "mvn package JavaToJson ..."
    mvn -f (Join-Path $SimCL "JavaToJson\pom.xml") package -DskipTests
} else {
    Write-Host ""
    Write-Host "[SKIP] JAVA_HOME unset; skip JavaToJson" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Done. Graphviz:" -ForegroundColor Green
dot -V

Write-Host ""
Write-Host "Note: JAVA_HOME in this terminal is temporary; set permanently in OS env vars if needed." -ForegroundColor DarkGray
