# 一键把「团购雷达」部署到 GitHub：建仓库 -> 推代码 -> 开 Pages -> 配 secrets
#
# 用法：
#   $env:GH_TOKEN = "ghp_xxx"
#   .\deploy_github.ps1
# 或：
#   .\deploy_github.ps1 -Token ghp_xxx
#
# token 需要 classic PAT，勾选 repo + workflow。用完请到
# https://github.com/settings/tokens 撤销。
param(
    [string]$Token = $env:GH_TOKEN,
    [string]$Owner = "Wat-sons",
    [string]$Repo = "deal-radar",
    [string]$WebhookUrl = "",
    [string]$WebhookType = "wecom",
    [switch]$SkipSecrets
)

$ErrorActionPreference = "Stop"
$Git = "D:\Git\cmd\git.exe"
$Api = "https://api.github.com"
$Root = $PSScriptRoot

if (-not $Token) { throw "缺少 token：设置 `$env:GH_TOKEN 或传 -Token" }

$H = @{
    Authorization          = "token $Token"
    "User-Agent"           = "deal-radar-deploy"
    Accept                 = "application/vnd.github+json"
    "X-GitHub-Api-Version" = "2022-11-28"
}

function Api-ErrorCode($err) {
    if ($err.Exception.Response) { return [int]$err.Exception.Response.StatusCode }
    return 0
}

# ---------------------------------------------------------------- 1. 验身份
Write-Host "[1/5] 校验 token…"
$me = Invoke-RestMethod "$Api/user" -Headers $H -TimeoutSec 25
$Owner = $me.login
Write-Host "      token 属于 $Owner"

# ---------------------------------------------------------------- 2. 建仓库
Write-Host "[2/5] 检查仓库 $Owner/$Repo …"
$exists = $true
try {
    Invoke-RestMethod "$Api/repos/$Owner/$Repo" -Headers $H -TimeoutSec 25 | Out-Null
    Write-Host "      已存在，直接用"
} catch {
    if ((Api-ErrorCode $_) -eq 404) { $exists = $false } else { throw }
}

if (-not $exists) {
    $body = @{
        name        = $Repo
        description = "麦当劳/肯德基/塔斯汀 团购白菜价监控（GitHub Actions 定时抓取）"
        private     = $false
        auto_init   = $false
    } | ConvertTo-Json
    Invoke-RestMethod "$Api/user/repos" -Method Post -Headers $H -Body $body -ContentType "application/json" -TimeoutSec 30 | Out-Null
    Write-Host "      已创建 public 仓库"
}

# ---------------------------------------------------------------- 3. 推代码
Write-Host "[3/5] 推送代码…"
Push-Location $Root
try {
    $env:GIT_SSH_COMMAND = "C:/Windows/System32/OpenSSH/ssh.exe"
    $remotes = & $Git remote
    if ($remotes -notcontains "origin") {
        & $Git remote add origin "git@github.com:$Owner/$Repo.git"
    } else {
        & $Git remote set-url origin "git@github.com:$Owner/$Repo.git"
    }
    & $Git push -u origin main 2>&1 | ForEach-Object { "      $_" }
    if ($LASTEXITCODE -ne 0) { throw "git push 失败（退出码 $LASTEXITCODE）" }
} finally {
    Pop-Location
}

# ---------------------------------------------------------------- 4. 开 Pages
Write-Host "[4/5] 开启 GitHub Pages（Source = GitHub Actions）…"
$pagesBody = @{ build_type = "workflow" } | ConvertTo-Json
try {
    Invoke-RestMethod "$Api/repos/$Owner/$Repo/pages" -Method Post -Headers $H -Body $pagesBody -ContentType "application/json" -TimeoutSec 30 | Out-Null
    Write-Host "      已开启"
} catch {
    if ((Api-ErrorCode $_) -eq 409) {
        Invoke-RestMethod "$Api/repos/$Owner/$Repo/pages" -Method Put -Headers $H -Body $pagesBody -ContentType "application/json" -TimeoutSec 30 | Out-Null
        Write-Host "      Pages 已存在，已切到 GitHub Actions"
    } else {
        Write-Warning "      开启 Pages 失败：$($_.Exception.Message)。可手动去 Settings -> Pages 选 GitHub Actions"
    }
}

# ---------------------------------------------------------------- 5. secrets
if (-not $SkipSecrets -and $WebhookUrl) {
    Write-Host "[5/5] 写入 webhook secret…"
    $py = @"
import base64, json, os, sys, urllib.request
from nacl import encoding, public

token, owner, repo, url, typ = sys.argv[1:6]
api = "https://api.github.com"
h = {"Authorization": f"token {token}", "Accept": "application/vnd.github+json",
     "User-Agent": "deal-radar-deploy", "X-GitHub-Api-Version": "2022-11-28"}

def call(path, method="GET", data=None):
    req = urllib.request.Request(api + path, method=method, headers=h,
                                 data=json.dumps(data).encode() if data else None)
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode() or "{}")

pk = call(f"/repos/{owner}/{repo}/actions/secrets/public-key")
key = public.PublicKey(pk["key"].encode(), encoding.Base64Encoder())
box = public.SealedBox(key)

for name, value in (("RADAR_WEBHOOK_URL", url), ("RADAR_WEBHOOK_TYPE", typ)):
    enc = base64.b64encode(box.encrypt(value.encode())).decode()
    call(f"/repos/{owner}/{repo}/actions/secrets/{name}", "PUT",
         {"encrypted_value": enc, "key_id": pk["key_id"]})
    print("      set", name)
"@
    $tmp = Join-Path $env:TEMP "set_secrets.py"
    Set-Content -Path $tmp -Value $py -Encoding UTF8
    python $tmp $Token $Owner $Repo $WebhookUrl $WebhookType
} else {
    Write-Host "[5/5] 跳过 secrets（没给 webhook 地址）"
}

Write-Host ""
Write-Host "完成："
Write-Host "  仓库   https://github.com/$Owner/$Repo"
Write-Host "  Actions https://github.com/$Owner/$Repo/actions"
Write-Host "  报告   https://$($Owner.ToLower()).github.io/$Repo/"
Write-Host ""
Write-Host "注意：Pages 第一次部署要 1~2 分钟；Actions 里点 Run workflow 可立即跑一次。"
