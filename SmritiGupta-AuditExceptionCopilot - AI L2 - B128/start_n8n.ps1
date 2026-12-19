# Starts n8n using the Node 24 copy in C:\node24 (your normal Node 26 is not touched).
# Before running this, start the audit service in another window:
#   cd C:\audit-copilot ; python -m uvicorn app:app --port 8000
param([int]$Port = 5678, [string]$Home_ = "C:\n8n-tool\home")

$env:Path = "C:\node24\node-v24.24.0-win-x64;" + $env:Path
$env:N8N_RESTRICT_FILE_ACCESS_TO = "C:\audit-copilot"
$env:N8N_DIAGNOSTICS_ENABLED = "false"
$env:N8N_USER_FOLDER = $Home_
$env:N8N_PORT = "$Port"
$env:N8N_RUNNERS_BROKER_PORT = "$($Port + 1)"   # n8n's internal helper port (default 5679 when Port is 5678)

# Lets you open n8n at http://smritigupta-capstone.localhost:5678 instead of localhost:5678.
# n8n only accepts its secure login cookie on plain "localhost", so this turns that check off.
# Safe for a personal PC where n8n is not reachable from the internet. To undo, delete this line:
$env:N8N_SECURE_COOKIE = "false"

# Browser tab title: drop the "- n8n[DEV]" ending so the tab reads e.g. "Capstone - Smriti Gupta".
# To undo, delete the next 3 lines.
$js = "setInterval(()=>{document.title=document.title.replace(/\s*-\s*n8n.*$/i,'')},300)"
$env:EXTERNAL_FRONTEND_HOOKS_URLS = "data:text/javascript," + [uri]::EscapeDataString($js)

Set-Location C:\n8n-tool
.\node_modules\.bin\n8n.cmd start
