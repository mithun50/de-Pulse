# Share the de-Pulse console with testers through a Cloudflare quick tunnel.
#   powershell -ExecutionPolicy Bypass -File tools\share_console.ps1
# Prints the https link to send to testers. Ctrl+C (or closing the window) stops both.
# Dummy data only: anyone holding the link can see what was uploaded.
param([int]$Port = 8765, [string]$RunsDir = "runs/judges")

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { $cf = "C:\Program Files (x86)\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cf)) { Write-Host "cloudflared is not installed: winget install Cloudflare.cloudflared"; exit 1 }

$log = Join-Path $env:TEMP "depulse-tunnel.log"
Remove-Item $log -ErrorAction SilentlyContinue
$tunnel = Start-Process -FilePath $cf -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$Port" `
    -RedirectStandardError $log -WindowStyle Hidden -PassThru

Write-Host "Starting the tunnel..."
$tunnelHost = $null
for ($i = 0; $i -lt 60 -and -not $tunnelHost; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $log) {
        $m = Select-String -Path $log -Pattern "https://([a-z0-9-]+\.trycloudflare\.com)" | Select-Object -First 1
        if ($m) { $tunnelHost = $m.Matches[0].Groups[1].Value }
    }
}
if (-not $tunnelHost) { Write-Host "The tunnel did not start; see $log"; Stop-Process -Id $tunnel.Id -ErrorAction SilentlyContinue; exit 1 }

try {
    Write-Host "Send testers the https link below."
    & .venv\Scripts\python.exe -u -m depulse_web --port $Port --runs-dir $RunsDir --public-host $tunnelHost
}
finally {
    Stop-Process -Id $tunnel.Id -ErrorAction SilentlyContinue
    Write-Host "Tunnel stopped."
}
