# 在 Windows 上准备 R 环境（静默安装到项目目录，不需要管理员权限）------------
# 用法（PowerShell）：
#   .\setup_windows.ps1 -ProjectDir "D:\my-project"
# 作用：
#   1) 若已有 Rscript 则跳过安装
#   2) 否则下载 R 4.6.2 安装包并静默安装到 <ProjectDir>\tools\R
#   3) 写入 Rprofile.site（独立包库 + 国内镜像）
#   4) 调用 install_pkgs.R 安装依赖

param(
  [string]$ProjectDir = (Get-Location).Path,
  [string]$RVersion = "4.6.2"
)

$ErrorActionPreference = "Stop"
$tools = Join-Path $ProjectDir "tools"
$rDir = Join-Path $tools "R"
$rscript = Join-Path $rDir "bin\Rscript.exe"

function Find-Rscript {
  if (Test-Path $rscript) { return $rscript }
  $cmd = Get-Command Rscript.exe -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  return $null
}

$found = Find-Rscript
if ($found) {
  Write-Host "已找到 Rscript: $found" -ForegroundColor Green
} else {
  New-Item -ItemType Directory -Force -Path $tools | Out-Null
  $mirrors = @(
    "https://mirrors.tuna.tsinghua.edu.cn/CRAN/bin/windows/base",
    "https://mirrors.aliyun.com/CRAN/bin/windows/base",
    "https://cran.r-project.org/bin/windows/base"
  )
  $exe = Join-Path $tools "R-$RVersion-win.exe"
  foreach ($m in $mirrors) {
    try {
      Write-Host "下载 $m/R-$RVersion-win.exe ..."
      Invoke-WebRequest -Uri "$m/R-$RVersion-win.exe" -OutFile $exe -UseBasicParsing
      if ((Get-Item $exe).Length -gt 50MB) { break }
    } catch { Write-Host "  失败: $($_.Exception.Message)" }
  }
  if (-not (Test-Path $exe) -or (Get-Item $exe).Length -lt 50MB) {
    throw "R 安装包下载失败，请手动安装 R 后重试"
  }
  Write-Host "静默安装到 $rDir ..."
  $p = Start-Process -FilePath $exe -Wait -PassThru -ArgumentList `
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=$rDir"
  if ($p.ExitCode -ne 0 -or -not (Test-Path $rscript)) { throw "R 安装失败 (exit $($p.ExitCode))" }
  Write-Host "R 安装完成：$rscript" -ForegroundColor Green
}

# Rprofile.site：把包库和镜像固定下来
$siteDir = Join-Path $rDir "etc"
if (Test-Path $siteDir) {
  $lib = Join-Path $ProjectDir "rlib"
  $site = @"
local({
  lib <- "$($lib -replace '\\','/')"
  dir.create(lib, showWarnings = FALSE, recursive = TRUE)
  .libPaths(c(lib, .libPaths()))
})
options(
  repos = c(CRAN = "https://mirrors.tuna.tsinghua.edu.cn/CRAN/"),
  BioC_mirror = "https://mirrors.tuna.tsinghua.edu.cn/bioconductor",
  download.file.method = "libcurl"
)
"@
  Set-Content -Path (Join-Path $siteDir "Rprofile.site") -Value $site -Encoding UTF8
}

# 安装依赖
$installer = Join-Path $PSScriptRoot "install_pkgs.R"
if (Test-Path $installer) {
  Write-Host "安装 R 包（可能需要几分钟）..."
  & $rscript $installer
}

Write-Host ""
Write-Host "完成。演示：" -ForegroundColor Cyan
Write-Host "  & `"$rscript`" `"$(Join-Path $PSScriptRoot 'run_demo.R')`""
