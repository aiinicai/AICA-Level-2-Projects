# Sales & Purchase Invoice Manager - local web server
# Uses only built-in Windows PowerShell features. Serves this folder on
# http://localhost:<port>/ and accepts requests from this computer only.
# Nothing is sent to the internet - with ONE exception approved by the user (Phase 23, 11-12-2026):
# the GST portal name check, started by the user for one GSTIN at a time (see Handle-GstPortal).
# Close this window to stop the tool.

param([switch]$NoBrowser, [string]$DataDir = '', [int]$StartPort = 8765)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$rootFull = [System.IO.Path]::GetFullPath($root)

# The only files the helper hands to the screen (everything else in the folder is refused)
$TopFiles = @('index.html', 'User Guide - One Page.html')
$AllowDirs = @('app/', 'libs/', 'templates/', 'samples/')

$mime = @{
  '.html' = 'text/html; charset=utf-8'
  '.htm'  = 'text/html; charset=utf-8'
  '.js'   = 'text/javascript; charset=utf-8'
  '.mjs'  = 'text/javascript; charset=utf-8'
  '.css'  = 'text/css; charset=utf-8'
  '.json' = 'application/json; charset=utf-8'
  '.wasm' = 'application/wasm'
  '.onnx' = 'application/octet-stream'
  '.gz'   = 'application/octet-stream'
  '.png'  = 'image/png'
  '.jpg'  = 'image/jpeg'
  '.jpeg' = 'image/jpeg'
  '.svg'  = 'image/svg+xml'
  '.ico'  = 'image/x-icon'
  '.pdf'  = 'application/pdf'
  '.txt'  = 'text/plain; charset=utf-8'
  '.xlsx' = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
}

# ---------- data folder (clients, invoices, uploaded files) ----------
# The data is kept OUTSIDE OneDrive, in C:\InvoiceManagerData, so it is not copied to the cloud.
# Another location can be written on the first line of "data-location.txt" in the tool folder.
$oldDir = Join-Path $rootFull 'data'
if (-not $DataDir) {
  $locFile = Join-Path $rootFull 'data-location.txt'
  if (Test-Path -LiteralPath $locFile) { $DataDir = (Get-Content -LiteralPath $locFile -TotalCount 1).Trim() }
  if (-not $DataDir) { $DataDir = 'C:\InvoiceManagerData' }
}
$dataDir = [System.IO.Path]::GetFullPath($DataDir).TrimEnd('\')
$isNewDir = -not (Test-Path -LiteralPath $dataDir)
if ($isNewDir) {
  New-Item -ItemType Directory -Path $dataDir | Out-Null
  # Only this Windows user (plus Windows itself and administrators) may open the folder
  try { & icacls.exe $dataDir /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(OI)(CI)F" '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null } catch { Write-Host 'Note: could not limit folder access to this Windows user.' -ForegroundColor Yellow }
}
# One-time move: copy the old data folder (inside the tool folder) to the new place.
# The old copy is kept until you delete it from the tool, after your data has been protected.
$newHasData = (Test-Path -LiteralPath (Join-Path $dataDir 'clients.json')) -or (Test-Path -LiteralPath (Join-Path $dataDir 'vault.json'))
if (($dataDir -ne $oldDir) -and -not $newHasData -and (Test-Path -LiteralPath (Join-Path $oldDir 'clients.json'))) {
  Write-Host "Moving your data to $dataDir ..." -ForegroundColor Cyan
  Get-ChildItem -LiteralPath $oldDir -Force | Copy-Item -Destination $dataDir -Recurse -Force
  $a = @(Get-ChildItem -LiteralPath $oldDir -Recurse -File | Where-Object { $_.Extension -ne '.tmp' }).Count
  $b = @(Get-ChildItem -LiteralPath $dataDir -Recurse -File | Where-Object { $_.Extension -ne '.tmp' }).Count
  if ($b -lt $a) { Write-Host "PROBLEM: only $b of $a files were copied. Your data is still safe in $oldDir." -ForegroundColor Red; Read-Host 'Press Enter to close'; exit 1 }
  Set-Content -LiteralPath (Join-Path $dataDir 'moved-from.txt') -Value $oldDir -Encoding UTF8
  Write-Host "Copied $b files." -ForegroundColor Cyan
}
$invDir = Join-Path $dataDir 'invoices'
$fileDir = Join-Path $dataDir 'files'
foreach ($d in @($invDir, $fileDir)) { if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Path $d | Out-Null } }
$logFile = Join-Path $dataDir 'security-log.txt'
$ENC = '{"enc":"v1"'
function Test-Plain([string]$path) {
  $fs = [System.IO.File]::OpenRead($path)
  try { $buf = New-Object byte[] 11; $n = $fs.Read($buf, 0, 11) } finally { $fs.Close() }
  return ([System.Text.Encoding]::ASCII.GetString($buf, 0, $n) -ne $ENC)
}
function Test-PathSafe([string]$name) { return -not ($name -match '(^[\\/])|(\.\.)|(:)') }
$idRe = '^[A-Za-z0-9_-]{1,64}$'
# Remove half-written files left behind if the computer was switched off while saving
Get-ChildItem -LiteralPath $dataDir -Filter '*.tmp' -File -Recurse -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

function Send-Bytes($res, [byte[]]$bytes, $ct, $status = 200) {
  $res.StatusCode = $status
  $res.ContentType = $ct
  $res.Headers.Add('Cache-Control', 'no-store')
  $res.ContentLength64 = $bytes.Length
  $res.OutputStream.Write($bytes, 0, $bytes.Length)
  $res.Close()
}
function Send-Json($res, [string]$text, $status = 200) {
  Send-Bytes $res ([System.Text.Encoding]::UTF8.GetBytes($text)) 'application/json; charset=utf-8' $status
}
function Read-Body($req) {
  $ms = New-Object System.IO.MemoryStream
  $req.InputStream.CopyTo($ms)
  return ,$ms.ToArray()
}
# Write to a temporary file first, then replace, so a crash never leaves half a file
function Save-Safely([string]$path, [byte[]]$bytes) {
  $tmp = $path + '.tmp'
  [System.IO.File]::WriteAllBytes($tmp, $bytes)
  if (Test-Path -LiteralPath $path) { [System.IO.File]::Replace($tmp, $path, [NullString]::Value) } else { [System.IO.File]::Move($tmp, $path) }
}

# ---------- Phase 23: GST portal name check ----------
# The ONLY place where this helper uses the internet, approved by the user in writing (11-12-2026).
# - It runs only when the user clicks "Check on GST portal" and types the captcha.
# - It can reach ONE fixed site (https://services.gst.gov.in) and only three fixed addresses there:
#   the search page (for its cookies), the captcha picture, and the taxpayer search.
# - It sends ONLY the GSTIN being checked and the 6-digit captcha typed by the user.
# - It passes back ONLY the legal name and the trade name. Redirects to other addresses are refused.
$GST_HOST = 'services.gst.gov.in'
$GST_PAGE = 'https://services.gst.gov.in/services/searchtp'
$GST_CAPTCHA = 'https://services.gst.gov.in/services/captcha'
$GST_SEARCH = 'https://services.gst.gov.in/services/api/search/taxpayerDetails'
$GST_ALLOWED = @($GST_PAGE, $GST_CAPTCHA, $GST_SEARCH)
$script:gstJar = $null; $script:gstJarAt = [datetime]::MinValue; $script:gstLast = [datetime]::MinValue
function Test-GstinOk([string]$g) {
  if ($g -cnotmatch '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$') { return $false }
  $ch = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'; $s = 0
  for ($i = 0; $i -lt 14; $i++) { $v = $ch.IndexOf($g[$i]) * $(if ($i % 2) { 2 } else { 1 }); $s += [math]::Floor($v / 36) + ($v % 36) }
  return $g[14] -eq $ch[(36 - ($s % 36)) % 36]
}
function New-GstRequest([string]$url, [string]$method) {
  $u = [Uri]$url
  $base = $u.GetLeftPart([UriPartial]::Path)
  if ($u.Scheme -ne 'https' -or $u.Host -ne $GST_HOST -or $GST_ALLOWED -notcontains $base) { throw 'This address is not allowed.' }
  $r = [System.Net.HttpWebRequest]::Create($u)
  $r.Method = $method; $r.AllowAutoRedirect = $false; $r.Timeout = 20000; $r.ReadWriteTimeout = 20000
  $r.CookieContainer = $script:gstJar
  $r.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
  $r.Referer = $GST_PAGE; $r.Accept = 'application/json, text/plain, image/*, */*'
  return $r
}
function Read-GstResponse($r) {
  $resp = $null
  try { $resp = $r.GetResponse() } catch [System.Net.WebException] { $resp = $_.Exception.Response; if (-not $resp) { throw } }
  try {
    $code = [int]$resp.StatusCode
    if ($code -ge 300 -and $code -lt 400) { throw 'The GST portal tried to send the tool to another address. This is not allowed, so the check was stopped.' }
    $ms = New-Object System.IO.MemoryStream; $st = $resp.GetResponseStream(); $buf = New-Object byte[] 65536; $tot = 0
    while (($n = $st.Read($buf, 0, $buf.Length)) -gt 0) { $tot += $n; if ($tot -gt 2MB) { throw 'The answer from the GST portal was too large.' }; $ms.Write($buf, 0, $n) }
    return @{ status = $code; type = [string]$resp.ContentType; bytes = $ms.ToArray() }
  } finally { $resp.Close() }
}
function Handle-GstPortal($req, $res, $parts, [string]$method) {
  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
  $sub = ''; if ($parts.Length -ge 2) { $sub = $parts[1] }
  try {
    # 1. a new captcha picture (nothing about the client is sent)
    if ($sub -eq 'captcha' -and $method -eq 'POST') {
      $script:gstJar = New-Object System.Net.CookieContainer; $script:gstJarAt = Get-Date
      $null = Read-GstResponse (New-GstRequest $GST_PAGE 'GET')
      $c = Read-GstResponse (New-GstRequest ($GST_CAPTCHA + '?rnd=' + (Get-Random)) 'GET')
      if ($c.status -ne 200 -or $c.type -notmatch '^image/') { throw 'The GST portal did not send a captcha picture. It may be busy; try again later.' }
      Add-Content -LiteralPath $logFile -Value ((Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + "`tGST portal: captcha picture loaded (nothing sent)") -Encoding UTF8
      Send-Bytes $res $c.bytes $c.type; return
    }
    # 2. the search: only the GSTIN and the captcha go out; only the names come back
    if ($sub -eq 'search' -and $method -eq 'POST') {
      $txt = [System.Text.Encoding]::UTF8.GetString((Read-Body $req))
      if ($txt.Length -gt 200) { Send-Json $res '{"error":"bad request"}' 400; return }
      $o = $txt | ConvertFrom-Json
      $g = ([string]$o.gstin).Trim().ToUpper(); $cap = ([string]$o.captcha).Trim()
      if (-not (Test-GstinOk $g)) { Send-Json $res '{"error":"The GSTIN is not valid, so it was not sent."}' 400; return }
      if ($cap -notmatch '^[0-9]{6}$') { Send-Json $res '{"error":"Type the 6 digits shown in the captcha picture."}' 400; return }
      if (-not $script:gstJar -or ((Get-Date) - $script:gstJarAt).TotalMinutes -gt 10) { Send-Json $res '{"error":"The captcha has expired. Click New captcha."}' 400; return }
      if (((Get-Date) - $script:gstLast).TotalSeconds -lt 3) { Send-Json $res '{"error":"Please wait a few seconds between checks."}' 429; return }
      $script:gstLast = Get-Date
      $payload = [System.Text.Encoding]::UTF8.GetBytes('{"gstin":"' + $g + '","captcha":"' + $cap + '"}')
      $r = New-GstRequest $GST_SEARCH 'POST'
      $r.ContentType = 'application/json;charset=UTF-8'; $r.Headers.Add('Origin', 'https://services.gst.gov.in'); $r.ContentLength = $payload.Length
      $os = $r.GetRequestStream(); $os.Write($payload, 0, $payload.Length); $os.Close()
      $a = Read-GstResponse $r
      $script:gstJar = $null   # a captcha is used only once
      Add-Content -LiteralPath $logFile -Value ((Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + "`tGST portal: name check (only one GSTIN sent)") -Encoding UTF8
      $j = $null; try { $j = [System.Text.Encoding]::UTF8.GetString($a.bytes) | ConvertFrom-Json } catch { }
      if (-not $j) { throw 'The GST portal answered in an unexpected way. It may be busy; try again later.' }
      $ec = [string]$j.errorCode; if (-not $ec -and $j.error) { $ec = [string]$j.error.error_cd }
      if ($ec -eq 'SWEB_9000') { Send-Json $res '{"error":"captcha","message":"The captcha was not typed correctly. A new captcha is shown; please type it again."}' 200; return }
      if ($ec -eq 'SWEB_9032' -or $ec -eq 'SWEB_9035') { Send-Json $res '{"error":"notfound","message":"The GST portal has no taxpayer with this GSTIN."}' 200; return }
      $d = $j; if (-not $j.lgnm -and $j.data) { $d = $j.data }
      if (-not $d.lgnm -and -not $d.tradeNam) { $m = 'The GST portal did not return a name.'; if ($ec) { $m += ' (Portal code ' + ($ec -replace '[^A-Z0-9_]', '') + ')' }; Send-Json $res ('{"error":"other","message":' + (ConvertTo-Json $m) + '}') 200; return }
      Send-Json $res ('{"ok":true,"legalName":' + (ConvertTo-Json ([string]$d.lgnm)) + ',"tradeName":' + (ConvertTo-Json ([string]$d.tradeNam)) + '}'); return
    }
  } catch {
    $ex = $_.Exception; while ($ex.InnerException) { $ex = $ex.InnerException }
    $script:gstJar = $null
    Send-Json $res ('{"error":"other","message":' + (ConvertTo-Json ('The GST portal could not be reached. Check the internet connection and try again. Reason: ' + $ex.Message)) + '}') 502; return
  }
  Send-Json $res '{"error":"unknown request"}' 404
}

function Handle-Api($req, $res, [string]$rel) {
  $method = $req.HttpMethod
  # Only this tool's own page may change data (blocks other websites)
  $origin = $req.Headers['Origin']
  if ($origin -and $origin -ne "http://localhost:$port") { Send-Json $res '{"error":"forbidden"}' 403; return }
  if ($method -ne 'GET' -and $req.Headers['X-Invoice-Manager'] -ne '1') { Send-Json $res '{"error":"forbidden"}' 403; return }
  $parts = $rel.Substring(4).Split('/')   # after "api/"
  $kind = $parts[0]

  if ($kind -eq 'ping') {
    $hasVault = Test-Path -LiteralPath (Join-Path $dataDir 'vault.json')
    Send-Json $res ('{"ok":true,"dataDir":' + (ConvertTo-Json $dataDir) + ',"hasVault":' + $hasVault.ToString().ToLower() + '}'); return
  }

  # File Health Check: which original files exist, and their size (names are random ids, no client data)
  if ($kind -eq 'fileinfo' -and $method -eq 'GET') {
    $items = @(Get-ChildItem -LiteralPath $fileDir -File | Where-Object { $_.Extension -ne '.tmp' } | ForEach-Object { '{"id":' + (ConvertTo-Json $_.BaseName) + ',"size":' + $_.Length + '}' })
    Send-Json $res ('[' + ($items -join ',') + ']'); return
  }

  # List everything that is still stored without protection (used to encrypt old data)
  if ($kind -eq 'scan' -and $method -eq 'GET') {
    $kv = @(); $invs = @(); $fls = @()
    foreach ($k in 'clients', 'settings') { $f = Join-Path $dataDir "$k.json"; if ((Test-Path -LiteralPath $f) -and (Test-Plain $f)) { $kv += $k } }
    foreach ($d in Get-ChildItem -LiteralPath $invDir -Directory) {
      foreach ($f in Get-ChildItem -LiteralPath $d.FullName -Filter '*.json' -File) { if (Test-Plain $f.FullName) { $invs += [pscustomobject]@{ cid = $d.Name; id = $f.BaseName } } }
    }
    foreach ($f in Get-ChildItem -LiteralPath $fileDir -File) { if ($f.Extension -ne '.enc' -and $f.Extension -ne '.tmp') { $fls += [pscustomobject]@{ id = $f.BaseName; ext = $f.Extension.TrimStart('.') } } }
    $out = [pscustomobject]@{ kv = @($kv); invoices = @($invs); files = @($fls); total = ($kv.Count + $invs.Count + $fls.Count) }
    Send-Json $res (ConvertTo-Json $out -Depth 4 -Compress); return
  }

  # Security log: one line per event (logins, backups ...). It holds no client data.
  if ($kind -eq 'log') {
    if ($method -eq 'POST') {
      $txt = [System.Text.Encoding]::UTF8.GetString((Read-Body $req)) -replace '[\r\n\t]+', ' '
      if ($txt.Length -gt 300) { $txt = $txt.Substring(0, 300) }
      Add-Content -LiteralPath $logFile -Value ((Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + "`t" + $txt) -Encoding UTF8
      Send-Json $res '{"ok":true}'; return
    }
    if ($method -eq 'GET') {
      [string[]]$lines = @(); if (Test-Path -LiteralPath $logFile) { $all = [System.IO.File]::ReadAllLines($logFile, [System.Text.Encoding]::UTF8); $lines = $all[([Math]::Max(0, $all.Length - 400))..($all.Length - 1)] }
      if ($lines.Length -eq 0) { Send-Json $res '[]'; return }; Send-Json $res (ConvertTo-Json @($lines) -Compress); return
    }
  }

  # The old, unprotected copy of the data inside the tool folder (OneDrive)
  if ($kind -eq 'olddata') {
    $exists = ($dataDir -ne $oldDir) -and (Test-Path -LiteralPath $oldDir)
    if ($method -eq 'GET') { Send-Json $res ('{"exists":' + $exists.ToString().ToLower() + ',"path":' + (ConvertTo-Json $oldDir) + '}'); return }
    if ($method -eq 'DELETE') {
      if (-not $exists) { Send-Json $res '{"ok":true}'; return }
      if (-not (Test-Path -LiteralPath (Join-Path $dataDir 'vault.json'))) { Send-Json $res '{"error":"Your data is not protected yet."}' 409; return }
      $plainLeft = @(Get-ChildItem -LiteralPath $fileDir -File | Where-Object { $_.Extension -ne '.enc' }).Count
      if ($plainLeft -gt 0) { Send-Json $res '{"error":"Some files are not protected yet."}' 409; return }
      Remove-Item -LiteralPath $oldDir -Recurse -Force
      Send-Json $res '{"ok":true}'; return
    }
  }

  # Encrypted backup: a zip of the (already encrypted) data folder
  if ($kind -eq 'backup' -and $method -eq 'GET') {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $tmpZip = Join-Path $env:TEMP ('imbk-' + [guid]::NewGuid().ToString('N') + '.zip')
    $z = [System.IO.Compression.ZipFile]::Open($tmpZip, 'Create')
    try {
      foreach ($f in Get-ChildItem -LiteralPath $dataDir -Recurse -File) {
        if ($f.Extension -eq '.tmp' -or $f.Name -eq 'moved-from.txt') { continue }
        $rel = $f.FullName.Substring($dataDir.Length).TrimStart('\').Replace('\', '/')
        [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, $f.FullName, $rel, 'Optimal')
      }
    } finally { $z.Dispose() }
    $bytes = [System.IO.File]::ReadAllBytes($tmpZip); Remove-Item -LiteralPath $tmpZip -Force
    Send-Bytes $res $bytes 'application/zip'; return
  }

  # Restore a backup: the current data is kept aside first, never deleted
  if ($kind -eq 'restore' -and $method -eq 'POST') {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $tmpZip = Join-Path $env:TEMP ('imrs-' + [guid]::NewGuid().ToString('N') + '.zip')
    [System.IO.File]::WriteAllBytes($tmpZip, (Read-Body $req))
    try {
      $z = $null
      try { $z = [System.IO.Compression.ZipFile]::OpenRead($tmpZip) } catch { Send-Json $res '{"error":"This file is damaged or is not a backup made by this tool."}' 400; return }
      try {
        $names = @($z.Entries | ForEach-Object { $_.FullName })
        if (-not ($names -contains 'vault.json') -or -not ($names -contains 'clients.json')) { Send-Json $res '{"error":"This is not an encrypted backup made by this tool."}' 400; return }
        if (@($names | Where-Object { -not (Test-PathSafe $_) }).Count) { Send-Json $res '{"error":"This backup file is damaged or unsafe."}' 400; return }
        $aside = $dataDir + '-before-restore-' + (Get-Date).ToString('yyyyMMdd-HHmmss')
        Move-Item -LiteralPath $dataDir -Destination $aside
        New-Item -ItemType Directory -Path $dataDir | Out-Null
        foreach ($e in $z.Entries) {
          if (-not $e.Name) { continue }
          $dest = [System.IO.Path]::GetFullPath((Join-Path $dataDir $e.FullName.Replace('/', '\')))
          if (-not $dest.StartsWith($dataDir + '\', [System.StringComparison]::OrdinalIgnoreCase)) { continue }
          $dd = Split-Path -Parent $dest; if (-not (Test-Path -LiteralPath $dd)) { New-Item -ItemType Directory -Path $dd -Force | Out-Null }
          [System.IO.Compression.ZipFileExtensions]::ExtractToFile($e, $dest, $true)
        }
        foreach ($d in @($invDir, $fileDir)) { if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Path $d | Out-Null } }
        Send-Json $res ('{"ok":true,"aside":' + (ConvertTo-Json $aside) + '}'); return
      } finally { $z.Dispose() }
    } finally { Remove-Item -LiteralPath $tmpZip -Force -ErrorAction SilentlyContinue }
  }

  # Phase 23: GST portal name check (the only internet use, see Handle-GstPortal above)
  if ($kind -eq 'gstportal') { Handle-GstPortal $req $res $parts $method; return }

  # Relay to TallyPrime on THIS computer only (127.0.0.1). Browsers cannot talk to Tally directly.
  # The page sends Tally's own XML request; the answer is passed back unchanged (as UTF-8 text).
  if ($kind -eq 'tally' -and $method -eq 'POST') {
    $tp = 9000
    $q = $req.QueryString['port']
    if ($q) { if ($q -match '^\d{2,5}$' -and [int]$q -ge 1024 -and [int]$q -le 65535) { $tp = [int]$q } else { Send-Json $res '{"error":"The Tally port must be a number between 1024 and 65535."}' 400; return } }
    $body = Read-Body $req
    try {
      $tr = [System.Net.HttpWebRequest]::Create("http://127.0.0.1:$tp/")
      $tr.Method = 'POST'; $tr.ContentType = 'text/xml; charset=utf-8'; $tr.Timeout = 120000; $tr.ReadWriteTimeout = 120000
      $tr.Proxy = $null; $tr.ContentLength = $body.Length
      $os = $tr.GetRequestStream(); $os.Write($body, 0, $body.Length); $os.Close()
      $resp = $tr.GetResponse(); $ms = New-Object System.IO.MemoryStream
      $resp.GetResponseStream().CopyTo($ms); $resp.Close(); $b = $ms.ToArray()
      # Tally may answer in UTF-16 or UTF-8
      if ($b.Length -ge 2 -and $b[0] -eq 0xFF -and $b[1] -eq 0xFE) { $txt = [System.Text.Encoding]::Unicode.GetString($b, 2, $b.Length - 2) }
      elseif ($b.Length -ge 4 -and $b[1] -eq 0 -and $b[3] -eq 0) { $txt = [System.Text.Encoding]::Unicode.GetString($b) }
      else { $txt = [System.Text.Encoding]::UTF8.GetString($b) }
      Send-Bytes $res ([System.Text.Encoding]::UTF8.GetBytes($txt)) 'text/xml; charset=utf-8'; return
    } catch {
      $ex = $_.Exception; while ($ex.InnerException) { $ex = $ex.InnerException }
      Send-Json $res ('{"error":' + (ConvertTo-Json ("TallyPrime did not answer on this computer (port $tp). Check that TallyPrime is open, the company is loaded, and Connectivity is switched on (see How to use). Reason: " + $ex.Message)) + '}') 502; return
    }
  }

  if ($kind -eq 'kv' -and $parts.Length -eq 2 -and $parts[1] -match '^(clients|settings|vault|drafts|tally)$') {
    $path = Join-Path $dataDir ($parts[1] + '.json')
    if ($method -eq 'GET') {
      if (Test-Path -LiteralPath $path) { Send-Bytes $res ([System.IO.File]::ReadAllBytes($path)) 'application/json; charset=utf-8' } else { Send-Json $res 'null' }
      return
    }
    if ($method -eq 'PUT') { Save-Safely $path (Read-Body $req); Send-Json $res '{"ok":true}'; return }
  }

  if ($kind -eq 'invoices' -and $parts.Length -eq 2 -and $parts[1] -match $idRe -and $method -eq 'GET') {
    $dir = Join-Path $invDir $parts[1]
    $items = @()
    if (Test-Path -LiteralPath $dir) {
      foreach ($f in Get-ChildItem -LiteralPath $dir -Filter '*.json' -File) { $items += [System.IO.File]::ReadAllText($f.FullName, [System.Text.Encoding]::UTF8) }
    }
    Send-Json $res ('[' + ($items -join ',') + ']'); return
  }

  if ($kind -eq 'invoice' -and $parts.Length -eq 3 -and $parts[1] -match $idRe -and $parts[2] -match $idRe) {
    $dir = Join-Path $invDir $parts[1]
    $path = Join-Path $dir ($parts[2] + '.json')
    if ($method -eq 'GET') { if (Test-Path -LiteralPath $path) { Send-Bytes $res ([System.IO.File]::ReadAllBytes($path)) 'application/json; charset=utf-8' } else { Send-Json $res 'null' }; return }
    if ($method -eq 'PUT') {
      if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
      Save-Safely $path (Read-Body $req); Send-Json $res '{"ok":true}'; return
    }
    if ($method -eq 'DELETE') {
      if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force }
      Get-ChildItem -LiteralPath $fileDir -Filter ($parts[2] + '.*') -File | Remove-Item -Force
      if ((Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force)) { Remove-Item -LiteralPath $dir -Force }
      Send-Json $res '{"ok":true}'; return
    }
  }

  if ($kind -eq 'file' -and $parts.Length -eq 2 -and $parts[1] -match $idRe) {
    $id = $parts[1]
    if ($method -eq 'GET') {
      $f = Get-ChildItem -LiteralPath $fileDir -Filter ($id + '.*') -File | Select-Object -First 1
      if (-not $f) { Send-Json $res '{"error":"not found"}' 404; return }
      $ct = $mime[$f.Extension.ToLower()]; if (-not $ct) { $ct = 'application/octet-stream' }
      Send-Bytes $res ([System.IO.File]::ReadAllBytes($f.FullName)) $ct; return
    }
    if ($method -eq 'PUT') {
      $ext = ($req.QueryString['ext'] + '').ToLower()
      if ($ext -notmatch '^(pdf|jpg|jpeg|png|enc)$') { $ext = 'bin' }
      Save-Safely (Join-Path $fileDir ($id + '.' + $ext)) (Read-Body $req)
      # remove an older copy of the same file with another extension (for example the unprotected one)
      Get-ChildItem -LiteralPath $fileDir -Filter ($id + '.*') -File | Where-Object { $_.Extension -ne ('.' + $ext) -and $_.Extension -ne '.tmp' } | Remove-Item -Force
      Send-Json $res '{"ok":true}'; return
    }
  }
  Send-Json $res '{"error":"unknown request"}' 404
}

$listener = $null
$port = 0
foreach ($p in $StartPort..($StartPort + 10)) {
  try {
    $l = New-Object System.Net.HttpListener
    $l.Prefixes.Add("http://localhost:$p/")
    $l.Start()
    $listener = $l
    $port = $p
    break
  } catch {
    Write-Host "Port $p is busy, trying the next one..."
  }
}

if (-not $listener) {
  Write-Host ""
  Write-Host "PROBLEM: Could not start the tool. Ports $StartPort to $($StartPort + 10) are all in use." -ForegroundColor Red
  Write-Host "Please close other copies of this tool, or restart the computer, and try again."
  Read-Host "Press Enter to close"
  exit 1
}

$url = "http://localhost:$port/index.html"
Write-Host ""
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  Sales & Purchase Invoice Manager is running." -ForegroundColor Cyan
Write-Host "  Address: $url"
Write-Host "  OFFLINE MODE - no data leaves this PC. Only this PC can open the tool."
Write-Host "  (Only exception: the GST portal name check you start yourself - it sends one GSTIN"
Write-Host "   to services.gst.gov.in and brings back only the name.)"
Write-Host "  Data folder: $dataDir"
Write-Host "  KEEP THIS WINDOW OPEN while you use the tool."
Write-Host "  Close this window to stop the tool."
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""

if (-not $NoBrowser) { Start-Process $url }

while ($listener.IsListening) {
  try {
    $ctx = $listener.GetContext()
  } catch { break }
  $req = $ctx.Request
  $res = $ctx.Response
  try {
    # Only accept requests from this computer, through its internal (loopback) address 127.0.0.1 / ::1
    if (-not $req.IsLocal -or -not [System.Net.IPAddress]::IsLoopback($req.RemoteEndPoint.Address)) {
      $res.StatusCode = 403
      $res.Close()
      continue
    }
    # Block requests that do not use this tool's own address (protects against DNS rebinding)
    if ($req.Headers['Host'] -ne "localhost:$port") {
      $res.StatusCode = 403
      $res.Close()
      continue
    }
    $rel = [System.Uri]::UnescapeDataString($req.Url.AbsolutePath).TrimStart('/')
    if ($rel -eq '') { $rel = 'index.html' }
    if ($rel.StartsWith('api/')) { Handle-Api $req $res $rel; continue }
    # The data folder is only reachable through the api above
    if ($rel -like 'data/*' -or $rel -like 'data\*') { $res.StatusCode = 404; $res.Close(); continue }
    # Clean-up phase (16-12-2026): only the tool's own program files are handed out (allow-list).
    # Anything else in the folder (recovery key, Word files, server.ps1, notes…) is refused.
    $relN = $rel.Replace('\', '/')
    if (-not ($TopFiles -contains $relN -or ($AllowDirs | Where-Object { $relN.StartsWith($_, [System.StringComparison]::OrdinalIgnoreCase) }))) {
      $res.StatusCode = 404; $res.Close(); continue
    }
    $full = [System.IO.Path]::GetFullPath((Join-Path $rootFull $rel))
    # Block paths outside the tool folder
    if (-not $full.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase) -or -not (Test-Path -LiteralPath $full -PathType Leaf)) {
      $res.StatusCode = 404
      $bytes = [System.Text.Encoding]::UTF8.GetBytes('Not found')
      $res.OutputStream.Write($bytes, 0, $bytes.Length)
      $res.Close()
      continue
    }
    # Second check on the final, resolved path (so tricks like "app/../" cannot reach other files)
    $relF = $full.Substring($rootFull.TrimEnd('\').Length).TrimStart('\').Replace('\', '/')
    if (-not ($TopFiles -contains $relF -or ($AllowDirs | Where-Object { $relF.StartsWith($_, [System.StringComparison]::OrdinalIgnoreCase) }))) {
      $res.StatusCode = 404; $res.Close(); continue
    }
    $ext = [System.IO.Path]::GetExtension($full).ToLower()
    $ct = $mime[$ext]
    if (-not $ct) { $ct = 'application/octet-stream' }
    $res.ContentType = $ct
    $res.Headers.Add('Cache-Control', 'no-cache')
    $res.Headers.Add('X-Content-Type-Options', 'nosniff')
    $res.Headers.Add('X-Frame-Options', 'DENY')
    $res.Headers.Add('Referrer-Policy', 'no-referrer')
    # The page may only talk to this helper: nothing can be sent to any other address
    # Clean-up phase (16-12-2026): the rule is sent with EVERY file, so background workers (PDF reader, OCR) obey it too
    $res.Headers.Add('Content-Security-Policy', "default-src 'self' blob: data:; script-src 'self' blob: 'wasm-unsafe-eval'; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self' blob: data:; font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    # Large files (the handwriting model) are sent in pieces, not loaded into memory at once
    $fs = [System.IO.File]::Open($full, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
    try {
      $res.ContentLength64 = $fs.Length
      $fs.CopyTo($res.OutputStream, 1048576)
    } finally { $fs.Dispose() }
    $res.Close()
  } catch {
    Write-Host ("Problem: " + $_.Exception.Message) -ForegroundColor Yellow
    try { Send-Json $res '{"error":"server problem"}' 500 } catch { try { $res.Close() } catch {} }
  }
}
