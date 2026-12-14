# Деплой Career Lab на боевой сервер одной командой (Windows, PowerShell).
#
# Зачем: обновление складывалось из четырёх ручных шагов — git push, ssh,
# git pull на сервере, sudo bash deploy/update.sh, а потом ещё проверка, что
# сайт жив. Каждый шаг легко забыть или выполнить не в том каталоге.
#
#   .\deploy\deploy.ps1                # push + pull + update.sh + smoke + https
#   .\deploy\deploy.ps1 -SkipPush      # код уже в origin (например, коммит с другого ПК)
#   .\deploy\deploy.ps1 -DryRun        # только показать команды, ничего не делать
#
# Ключ и адрес берутся из параметров, по умолчанию — боевые. SSH берётся из
# Git for Windows: в PATH Windows его обычно нет.
param(
    [string]$Server = "root@155.212.191.97",
    [string]$Key = "$HOME\.ssh\careerlab_vps",
    [string]$App = "/opt/careerlab",
    [string]$Site = "https://kariernayalab.ru",
    [switch]$SkipPush,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
# Git и ssh пишут рабочий вывод в stderr (см. «To https://github.com/...»,
# прогресс загрузки). PowerShell при ErrorAction=Stop считает любой вывод
# в stderr ошибкой и обрывает скрипт посреди шага, — поэтому режим ставим
# только на время одного вызова (см. Native ниже).
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Find-Ssh {
    $candidates = @(
        "C:\Program Files\Git\usr\bin\ssh.exe",
        "C:\Program Files (x86)\Git\usr\bin\ssh.exe"
    )
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }
    $cmd = Get-Command ssh -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "ssh.exe не найден: установите Git for Windows"
}

$ssh = Find-Ssh
# Явные опции вместо ~/.ssh/config: конфиг у всех разный, а ключ и
# known_hosts нужны предсказуемые.
$sshArgs = @(
    "-i", $Key,
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "UserKnownHostsFile=$HOME\.ssh\known_hosts",
    "-o", "BatchMode=yes",
    $Server
)

# Запуск внешней команды: stderr не превращается в ошибку.
# Параметр называется $argv: $args — автоматическая переменная PowerShell,
# и через неё аргументы до команды не доходили.
function Native([string]$exe, [string[]]$argv) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    # 2>&1: git и ssh пишут отчёт в stderr; если оставить его отдельным
    # потоком, PowerShell оформляет каждую строку как ошибку (красный шум
    # в конце, хотя шаг прошёл).
    try { & $exe @argv 2>&1 | Out-Host } finally { $ErrorActionPreference = $prev }
}

function Run([string]$what, [scriptblock]$action) {
    Write-Host "== $what ==" -ForegroundColor Cyan
    if ($DryRun) { Write-Host "   (dry-run)"; return }
    & $action
    if ($LASTEXITCODE -ne 0) { throw "шаг провален: $what (код $LASTEXITCODE)" }
}

function Remote([string]$what, [string]$command) {
    Run $what { Native $ssh ($sshArgs + $command) }
}

if (-not (Test-Path $Key)) { throw "нет ключа $Key" }

$branch = (& git rev-parse --abbrev-ref HEAD).Trim()
Run "локальные изменения закоммичены" {
    # git status в чистом репозитории ничего не печатает: без @() .Trim()
    # вызывался бы у NULL и ронял бы деплой до первого шага.
    $dirty = (Native git @("status", "--porcelain")) -join ""
    if ($dirty.Trim()) { throw "есть незакоммиченные правки — сначала commit" }
}

if (-not $SkipPush) {
    Run "push $branch -> origin" { Native git @("push", "origin", $branch) }
}

Remote "git pull на сервере" "cd $App && git pull --ff-only origin $branch"
# update.sh запускается из клона в $App: из другого каталога rsync копирует
# старый код сам в себя.
Remote "обновление службы и nginx" "cd $App && sudo bash deploy/update.sh"
Remote "smoke на сервере" "cd $App && python3 tools/smoke.py --skip-suites"

Run "проверка сайта" {
    $resp = Invoke-WebRequest -Uri $Site -UseBasicParsing -TimeoutSec 20
    Write-Host "   $Site -> $($resp.StatusCode)"
    if ($resp.StatusCode -ne 200) { throw "сайт ответил $($resp.StatusCode)" }
    $me = Invoke-WebRequest -Uri "$Site/api/auth/me" -UseBasicParsing -TimeoutSec 20
    Write-Host "   /api/auth/me -> $($me.StatusCode)"
}

Write-Host "`nГотово: $Site обновлён." -ForegroundColor Green
