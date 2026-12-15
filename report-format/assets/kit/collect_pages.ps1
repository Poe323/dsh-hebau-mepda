$ErrorActionPreference = "Stop"
$B = $PSScriptRoot
$full = Join-Path $B "_build_fmt.docx"
$app = New-Object -ComObject KWps.Application
$app.Visible = $false
$app.DisplayAlerts = 0
$doc = $app.Documents.Open($full)
try { $doc.TablesOfContents.Item(1).Update(); Write-Output "TOC updated" } catch { Write-Output ("TOC update failed: " + $_.Exception.Message) }
try { $doc.Repaginate() } catch {}
Write-Output ("total pages = " + $doc.ComputeStatistics(2))
$bodyStart = 0
$map = @{}
$n = $doc.Paragraphs.Count
for ($i = 1; $i -le $n; $i++) {
  $p = $doc.Paragraphs.Item($i)
  $txt = $p.Range.Text.Trim()
  if ($bodyStart -eq 0 -and $txt -match '^1\u3000材\u3000料$') { $bodyStart = $p.Range.Information(3) }
  if ($txt -match '^(表|图)(\d+)\u3000') {
    $kind = $matches[1]; $num = [int]$matches[2]
    try { $style = $p.Style.NameLocal } catch { $style = "" }
    if ($style -match '9') { $map["T$num"] = $p.Range.Information(3) }
    elseif ($style -match '8') { $map["F$num"] = $p.Range.Information(3) }
  }
}
Write-Output ("body start page = $bodyStart ; entries = " + $map.Count)
$doc.Save(); $doc.Close(0); $app.Quit()
Start-Sleep -Milliseconds 500
Get-Process wps -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
$lines = @("bodyStart=$bodyStart")
foreach ($k in ($map.Keys | Sort-Object)) { $lines += ("$k=" + ($map[$k] - $bodyStart + 1)) }
$lines | Set-Content -Path (Join-Path $B "_pages.txt") -Encoding UTF8
Write-Output ("wrote _pages.txt lines = " + $lines.Count)
