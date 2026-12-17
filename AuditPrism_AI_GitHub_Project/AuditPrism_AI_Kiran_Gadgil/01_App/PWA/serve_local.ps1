# AuditPrism AI - serves this folder on http://localhost:8765 so the app can be installed (PWA).
# Uses only Windows' built-in PowerShell. Nothing is installed and nothing is reachable from other computers.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$port = 8765
$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:$port/")
$listener.Start()
Write-Host "AuditPrism AI is running at http://localhost:$port/  (close this window to stop)"
Start-Process "http://localhost:$port/"
$types = @{ ".html" = "text/html; charset=utf-8"; ".json" = "application/manifest+json"; ".js" = "text/javascript"; ".png" = "image/png" }
while ($listener.IsListening) {
  $ctx = $listener.GetContext()
  $path = $ctx.Request.Url.AbsolutePath.TrimStart("/")
  if ($path -eq "") { $path = "index.html" }
  $file = Join-Path $root $path
  if ((Test-Path $file -PathType Leaf) -and ((Resolve-Path $file).Path.StartsWith($root))) {
    $bytes = [System.IO.File]::ReadAllBytes($file)
    $ext = [System.IO.Path]::GetExtension($file).ToLower()
    $ctx.Response.ContentType = $(if ($types.ContainsKey($ext)) { $types[$ext] } else { "application/octet-stream" })
    $ctx.Response.OutputStream.Write($bytes, 0, $bytes.Length)
  } else { $ctx.Response.StatusCode = 404 }
  $ctx.Response.Close()
}
