param([Parameter(Mandatory=$true)][string]$Path)
$ErrorActionPreference = "Stop"
$full = (Resolve-Path $Path).Path
$word = $null; $doc = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.AutomationSecurity = 3
    $word.DisplayAlerts = 0
    $word.Options.SaveNormalPrompt = $false
    $word.Options.UpdateFieldsAtPrint = $true
    $doc = $word.Documents.Open($full, $false, $false, $false)
    $nToc = $doc.TablesOfContents.Count
    for ($i = 1; $i -le $nToc; $i++) { $doc.TablesOfContents.Item($i).Update() }
    $doc.Fields.Update() | Out-Null
    foreach ($sec in $doc.Sections) {
        foreach ($f in $sec.Footers) { if ($f.Range.Fields.Count -gt 0) { $f.Range.Fields.Update() | Out-Null } }
    }
    $doc.Repaginate()
    $pages = $doc.ComputeStatistics(2)
    $doc.Save()
    Write-Output ("OK toc=$nToc pages=$pages")
} finally {
    if ($doc) { try { $doc.Close(0) } catch {} }
    if ($word) { try { $word.Quit() } catch {} }
    Start-Sleep -Milliseconds 300
    Get-Process WINWORD -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}