$ErrorActionPreference = "Stop"
$ProjectFolder = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectFolder

Start-Process -FilePath "$env:SystemRoot\System32\wscript.exe" `
    -ArgumentList "`"$ProjectFolder\run_background.vbs`"" `
    -WindowStyle Hidden
Start-Process -FilePath "$env:SystemRoot\System32\wscript.exe" `
    -ArgumentList "`"$ProjectFolder\run_public_tunnel.vbs`"" `
    -WindowStyle Hidden

$localUrl = "https://127.0.0.1:5000/login"
$localReady = $false
for ($i = 0; $i -lt 30; $i++) {
    $code = (& curl.exe -k -s -o $null -w "%{http_code}" $localUrl 2>$null)
    if ($code -eq "200") {
        $localReady = $true
        break
    }
    Start-Sleep -Seconds 1
}

if (-not $localReady) {
    Start-Process $localUrl
    exit 1
}

$linkFile = Join-Path $ProjectFolder "public_link.txt"
$publicUrl = $null
for ($i = 0; $i -lt 60; $i++) {
    if (Test-Path $linkFile) {
        $candidate = (Get-Content $linkFile -Raw).Trim()
        if ($candidate -match '^https://[a-z0-9-]+\.trycloudflare\.com/') {
            $code = (& curl.exe -k -L -s -o $null -w "%{http_code}" $candidate 2>$null)
            if ($code -eq "200" -or $code -eq "302") {
                $publicUrl = $candidate
                break
            }
        }
    }
    Start-Sleep -Seconds 1
}

if ($publicUrl) {
    Start-Process $publicUrl
} else {
    Start-Process $localUrl
}
