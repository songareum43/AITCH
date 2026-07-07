# pptx -> pdf 변환 (설치된 PowerPoint COM 사용)
param(
    [string]$SrcDir = "$PSScriptRoot\slides",
    [string]$OutDir = "$PSScriptRoot\slides_pdf"
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }

$ppSaveAsPDF = 32
$ppt = New-Object -ComObject PowerPoint.Application
try {
    $files = Get-ChildItem -Path $SrcDir -Filter *.pptx
    foreach ($f in $files) {
        $pdf = Join-Path $OutDir ($f.BaseName + ".pdf")
        Write-Host "변환: $($f.Name) -> $($f.BaseName).pdf"
        $pres = $ppt.Presentations.Open($f.FullName, $true, $false, $false)  # ReadOnly, Untitled, WithWindow=false
        $pres.SaveAs($pdf, $ppSaveAsPDF)
        $pres.Close()
    }
} finally {
    $ppt.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($ppt) | Out-Null
}
Write-Host "완료. 출력: $OutDir"
Get-ChildItem $OutDir -Filter *.pdf | Select-Object Name, Length
