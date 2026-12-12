# Builds docs/round-3/DukaanSaathi_Round_3_Technical_Revision_Guide.pdf from revision_guide.html with headless Chrome
# (or Edge). The guide uses the Windows "Nirmala UI" font, which covers English, Hindi
# (Devanagari), Telugu and the rupee sign; Chrome embeds the font subsets in the PDF.
#   powershell -ExecutionPolicy Bypass -File docs\round-3\source\build_guide.ps1
$ErrorActionPreference = "Stop"
$source = Join-Path $PSScriptRoot "revision_guide.html"
$output = Join-Path (Split-Path $PSScriptRoot -Parent) "DukaanSaathi_Round_3_Technical_Revision_Guide.pdf"
$browsers = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
)
$browser = $browsers | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $browser) { throw "Chrome or Edge is needed to build the PDF." }
$uri = ([System.Uri](Resolve-Path $source).Path).AbsoluteUri
$profile = Join-Path $env:TEMP "dukaansaathi-guide-profile"
if (Test-Path $output) { Remove-Item $output }
# Start-Process keeps the browser's harmless stderr chatter from failing the script.
$arguments = @("--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=`"$profile`"",
    "--no-pdf-header-footer", "--print-to-pdf=`"$output`"", $uri)
Start-Process -FilePath $browser -ArgumentList $arguments -Wait -WindowStyle Hidden
if (-not (Test-Path $output)) { throw "The PDF was not created." }
"Built $output ($((Get-Item $output).Length) bytes)"
