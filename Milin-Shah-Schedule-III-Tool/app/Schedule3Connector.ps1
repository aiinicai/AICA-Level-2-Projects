# Schedule III Automation - Tally connector (RDA & Associates)
# Windows PowerShell 5.1 / 7.x. Needs: TallyPrime with XML server (F1 > Settings > Connectivity: port 9000), Microsoft Excel.
# Read-only on Tally: it only sends "Export" requests. Nothing is written to Tally.
# Launch through "Schedule III Tool.exe" (installed by Setup) or "Start Schedule III Tool.bat".

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
trap {
    $msg = "Schedule III Tool stopped:`r`n`r`n" + $_.Exception.Message + "`r`n`r`nLine: " + $_.InvocationInfo.ScriptLineNumber
    try { Add-Content -Path (Join-Path $env:LOCALAPPDATA ('Schedule III Tool\logs\Schedule III Tool ' + (Get-Date).ToString('yyyy-MM-dd') + '.log')) -Value ((Get-Date).ToString('HH:mm:ss') + '  STOPPED: ' + ($msg -replace "`r`n", ' | ')) } catch {}
    [void][System.Windows.Forms.MessageBox]::Show($msg + "`r`n`r`nA log is kept in %LOCALAPPDATA%\Schedule III Tool\logs.", 'Schedule III Tool', 'OK', 'Error'); break
}
$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Template = Join-Path $Here 'Schedule III Template.xlsx'
$TemplateLarge = Join-Path $Here 'Schedule III Template - Large.xlsx'
$TemplateSmall = Join-Path $Here 'Schedule III Template - Small entities.xlsx'
$MemFile = Join-Path $Here 'mapping_memory.csv'
$script:Log = $null
$LogDir = Join-Path $env:LOCALAPPDATA 'Schedule III Tool\logs'
try { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null } catch {}
$LogFile = Join-Path $LogDir ('Schedule III Tool ' + (Get-Date).ToString('yyyy-MM-dd') + '.log')

function Write-Log([string]$m) {
    $t = (Get-Date).ToString('HH:mm:ss') + '  ' + $m
    try { Add-Content -Path $LogFile -Value $t -Encoding UTF8 } catch {}
    if ($script:Log) { $script:Log.AppendText($t + "`r`n"); [System.Windows.Forms.Application]::DoEvents() } else { Write-Host $t }
}

# ------------------------------------------------------------------ Tally XML
function Invoke-Tally([string]$Url, [string]$Xml, [int]$TimeoutSec = 120) {
    $req = [System.Net.HttpWebRequest]::Create($Url)
    $req.Method = 'POST'
    $req.ContentType = 'text/xml;charset=utf-8'
    $req.Timeout = $TimeoutSec * 1000
    $req.ReadWriteTimeout = $TimeoutSec * 1000
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Xml)
    $req.ContentLength = $bytes.Length
    $s = $req.GetRequestStream(); $s.Write($bytes, 0, $bytes.Length); $s.Close()
    $resp = $req.GetResponse()
    $ms = New-Object System.IO.MemoryStream
    $resp.GetResponseStream().CopyTo($ms); $resp.Close()
    $raw = $ms.ToArray()
    # Tally answers in UTF-8, older releases in UTF-16
    if ($raw.Length -gt 1 -and $raw[1] -eq 0) { $text = [System.Text.Encoding]::Unicode.GetString($raw) } else { $text = [System.Text.Encoding]::UTF8.GetString($raw) }
    # strip characters that are illegal in XML 1.0 (Tally sometimes sends &#4; etc.)
    $text = [regex]::Replace($text, '&#(x?[0-8]|x?1[0-9a-fA-F]|x?[bBcCeEfF]|1[1-9]|2[0-9]|3[01]);', '')
    $text = [regex]::Replace($text, '[\x00-\x08\x0B\x0C\x0E-\x1F]', '')
    return $text
}

function Esc([string]$s) { return [System.Security.SecurityElement]::Escape($s) }

function Get-TallyCompanies([string]$Url) {
    $x = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>CoList</ID></HEADER><BODY><DESC>' +
         '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE>' +
         '<COLLECTION NAME="CoList" ISMODIFY="No"><TYPE>Company</TYPE><FETCH>NAME,STARTINGFROM,ENDINGAT</FETCH></COLLECTION>' +
         '</TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
    [xml]$d = Invoke-Tally $Url $x 30
    $out = @()
    foreach ($c in $d.SelectNodes('//COMPANY')) {
        $n = $c.GetAttribute('NAME'); if (-not $n) { $n = $c.NAME.'#text' }
        if ($n) { $out += $n }
    }
    return $out
}

function Get-TallyMsme([string]$Url, [string]$Company) {
    # MSME registration from the ledger masters (TallyPrime: Provide MSME details). Returns name -> 'MSME' (micro / small) or 'Medium'
    $x = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>MsmeList</ID></HEADER><BODY><DESC>' +
         '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><SVCURRENTCOMPANY>' + (Esc $Company) + '</SVCURRENTCOMPANY></STATICVARIABLES>' +
         '<TDL><TDLMESSAGE><COLLECTION NAME="MsmeList" ISMODIFY="No"><TYPE>Ledger</TYPE><FETCH>NAME,MSMEREGNUMBER,MSMEREGISTRATIONDETAILS</FETCH></COLLECTION></TDLMESSAGE></TDL>' +
         '</DESC></BODY></ENVELOPE>'
    [xml]$d = Invoke-Tally $Url $x 120
    $h = @{}
    foreach ($n in $d.SelectNodes('//LEDGER')) {
        $name = ([string]$n.GetAttribute('NAME')).Trim()
        if (-not $name) { continue }
        $reg = ''; $r1 = $n.SelectSingleNode('MSMEREGNUMBER'); if ($r1) { $reg = $r1.InnerText.Trim() }
        $det = ''; foreach ($l in $n.SelectNodes('MSMEREGISTRATIONDETAILS.LIST')) { $det += ' ' + $l.InnerText }
        if (-not $reg -and $det -notmatch 'UDYAM|Micro|Small|Medium') { continue }
        if ($det -match 'Medium' -and $det -notmatch 'Micro|Small') { $h[$name] = 'Medium' } else { $h[$name] = 'MSME' }
    }
    return $h
}

function Get-TallyMasters([string]$Url, [string]$Company, [string]$Type) {
    # NAME and PARENT only - no balances (balance fetches on big collections can freeze Tally)
    $x = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>MList</ID></HEADER><BODY><DESC>' +
         '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><SVCURRENTCOMPANY>' + (Esc $Company) + '</SVCURRENTCOMPANY></STATICVARIABLES>' +
         '<TDL><TDLMESSAGE><COLLECTION NAME="MList" ISMODIFY="No"><TYPE>' + $Type + '</TYPE><FETCH>NAME,PARENT</FETCH></COLLECTION></TDLMESSAGE></TDL>' +
         '</DESC></BODY></ENVELOPE>'
    [xml]$d = Invoke-Tally $Url $x 120
    $h = @{}
    foreach ($n in $d.SelectNodes('//' + $Type.ToUpper())) {
        $name = $n.GetAttribute('NAME')
        $p = $n.SelectSingleNode('PARENT')
        $par = ''
        if ($p) { $par = $p.InnerText }
        if ($name) { $h[$name.Trim()] = $par.Trim() }   # Tally keeps trailing spaces in master names; the trial balance trims them
    }
    return $h
}

function Get-TallyTB([string]$Url, [string]$Company, [datetime]$From, [datetime]$To) {
    $x = '<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER><BODY><EXPORTDATA><REQUESTDESC><REPORTNAME>Trial Balance</REPORTNAME>' +
         '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><SVCURRENTCOMPANY>' + (Esc $Company) + '</SVCURRENTCOMPANY>' +
         '<SVFROMDATE>' + $From.ToString('yyyyMMdd') + '</SVFROMDATE><SVTODATE>' + $To.ToString('yyyyMMdd') + '</SVTODATE>' +
         '<EXPLODEFLAG>Yes</EXPLODEFLAG><ISLEDGERWISE>Yes</ISLEDGERWISE></STATICVARIABLES></REQUESTDESC></EXPORTDATA></BODY></ENVELOPE>'
    $text = Invoke-Tally $Url $x 300
    if (-not $text.Contains('<ENVELOPE')) { $text = '<ENVELOPE>' + $text + '</ENVELOPE>' }
    [xml]$d = $text
    $rows = New-Object System.Collections.ArrayList
    $name = $null
    foreach ($n in $d.DocumentElement.ChildNodes) {
        if ($n.Name -eq 'DSPACCNAME') {
            $dn = $n.SelectSingleNode('DSPDISPNAME'); if ($dn) { $name = $dn.InnerText.Trim() } else { $name = $n.InnerText.Trim() }
        } elseif ($n.Name -eq 'DSPACCINFO' -and $name) {
            $dr = 0.0; $cr = 0.0
            $a = $n.SelectSingleNode('.//DSPCLDRAMTA'); if ($a -and $a.InnerText.Trim()) { $dr = [double]::Parse($a.InnerText.Trim(), [Globalization.CultureInfo]::InvariantCulture) }
            $b = $n.SelectSingleNode('.//DSPCLCRAMTA'); if ($b -and $b.InnerText.Trim()) { $cr = [double]::Parse($b.InnerText.Trim(), [Globalization.CultureInfo]::InvariantCulture) }
            # Tally export: debit closing as a negative number in DSPCLDRAMTA, credit positive in DSPCLCRAMTA
            [void]$rows.Add([pscustomobject]@{ Name = $name; Amt = [math]::Round(-($dr + $cr), 2) })
            $name = $null
        }
    }
    return $rows
}

function Get-TallyStock([string]$Url, [string]$Company, [datetime]$From, [datetime]$To) {
    # Stock Summary closing value (beta)
    $x = '<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER><BODY><EXPORTDATA><REQUESTDESC><REPORTNAME>Stock Summary</REPORTNAME>' +
         '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><SVCURRENTCOMPANY>' + (Esc $Company) + '</SVCURRENTCOMPANY>' +
         '<SVFROMDATE>' + $From.ToString('yyyyMMdd') + '</SVFROMDATE><SVTODATE>' + $To.ToString('yyyyMMdd') + '</SVTODATE></STATICVARIABLES></REQUESTDESC></EXPORTDATA></BODY></ENVELOPE>'
    $text = Invoke-Tally $Url $x 300
    if (-not $text.Contains('<ENVELOPE')) { $text = '<ENVELOPE>' + $text + '</ENVELOPE>' }
    [xml]$d = $text
    $tot = 0.0
    foreach ($n in $d.DocumentElement.ChildNodes) {
        if ($n.Name -eq 'DSPSTKINFO') {
            $a = $n.SelectSingleNode('.//DSPCLAMTA')
            if ($a -and $a.InnerText.Trim()) { $tot += [math]::Abs([double]::Parse($a.InnerText.Trim(), [Globalization.CultureInfo]::InvariantCulture)) }
        }
    }
    return [math]::Round($tot, 2)
}

function Get-TallyTBT([string]$Url, [string]$Company, [datetime]$From, [datetime]$To) {
    # Trial Balance with opening, period debit / credit and closing per ledger (verified on TallyPrime: DSPOPAMTA, DSPDRAMTA, DSPCRAMTA, DSPCLAMTA; debit = negative)
    $x = '<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER><BODY><EXPORTDATA><REQUESTDESC><REPORTNAME>Trial Balance</REPORTNAME>' +
         '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><SVCURRENTCOMPANY>' + (Esc $Company) + '</SVCURRENTCOMPANY>' +
         '<SVFROMDATE>' + $From.ToString('yyyyMMdd') + '</SVFROMDATE><SVTODATE>' + $To.ToString('yyyyMMdd') + '</SVTODATE>' +
         '<EXPLODEFLAG>Yes</EXPLODEFLAG><ISLEDGERWISE>Yes</ISLEDGERWISE><DSPSHOWOPENING>Yes</DSPSHOWOPENING><DSPSHOWTRANS>Yes</DSPSHOWTRANS>' +
         '</STATICVARIABLES></REQUESTDESC></EXPORTDATA></BODY></ENVELOPE>'
    $text = Invoke-Tally $Url $x 300
    if (-not $text.Contains('<ENVELOPE')) { $text = '<ENVELOPE>' + $text + '</ENVELOPE>' }
    [xml]$d = $text
    $h = @{}
    $name = $null
    $num = { param($n, $tag) $a = $n.SelectSingleNode('.//' + $tag); if ($a -and $a.InnerText.Trim()) { [double]::Parse($a.InnerText.Trim(), [Globalization.CultureInfo]::InvariantCulture) } else { 0.0 } }
    foreach ($n in $d.DocumentElement.ChildNodes) {
        if ($n.Name -eq 'DSPACCNAME') {
            $dn = $n.SelectSingleNode('DSPDISPNAME'); if ($dn) { $name = $dn.InnerText.Trim() } else { $name = $n.InnerText.Trim() }
        } elseif ($n.Name -eq 'DSPACCINFO' -and $name) {
            $h[$name] = @{ Dr = -(& $num $n 'DSPDRAMTA'); Cr = (& $num $n 'DSPCRAMTA'); Cl = -(& $num $n 'DSPCLAMTA') }
            $name = $null
        }
    }
    return $h
}

function ConvertFrom-TallyDate([string]$t) {
    $t = $t.Trim()
    if (-not $t) { return $null }
    $fmts = @('yyyyMMdd', 'd-MMM-yy', 'd-MMM-yyyy', 'dd-MMM-yy', 'dd-MMM-yyyy', 'd-MMM-yyyy HH:mm', 'yyyy-MM-dd')
    foreach ($f in $fmts) {
        $d = [datetime]::MinValue
        if ([datetime]::TryParseExact($t, $f, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$d)) { return $d }
    }
    return $null
}

function Get-TallyBills([string]$Url, [string]$Company, [datetime]$From, [datetime]$AsOn) {
    # Bill-wise outstanding (only ledgers kept bill-wise in Tally). Returns ledger -> list of @{Amt (Dr +); Date; Due}
    $x = '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>BillList</ID></HEADER><BODY><DESC>' +
         '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT><SVCURRENTCOMPANY>' + (Esc $Company) + '</SVCURRENTCOMPANY>' +
         '<SVFROMDATE>' + $From.ToString('yyyyMMdd') + '</SVFROMDATE><SVTODATE>' + $AsOn.ToString('yyyyMMdd') + '</SVTODATE></STATICVARIABLES>' +
         '<TDL><TDLMESSAGE><COLLECTION NAME="BillList" ISMODIFY="No"><TYPE>Bills</TYPE><FETCH>NAME,PARENT,CLOSINGBALANCE,BILLDATE,BILLCREDITPERIOD</FETCH></COLLECTION></TDLMESSAGE></TDL>' +
         '</DESC></BODY></ENVELOPE>'
    [xml]$d = Invoke-Tally $Url $x 180
    $h = @{}
    foreach ($n in $d.SelectNodes('//BILL')) {
        $p = $n.SelectSingleNode('PARENT'); if (-not $p) { continue }
        $led = $p.InnerText.Trim(); if (-not $led) { continue }
        $cb = $n.SelectSingleNode('CLOSINGBALANCE'); if (-not $cb -or -not $cb.InnerText.Trim()) { continue }
        $txt = ($cb.InnerText.Trim() -replace '[^0-9.\-]', '')
        $v = 0.0; if (-not [double]::TryParse($txt, [Globalization.NumberStyles]::Any, [Globalization.CultureInfo]::InvariantCulture, [ref]$v)) { continue }
        if ([math]::Abs($v) -lt 0.005) { continue }
        $bd = $null; $b1 = $n.SelectSingleNode('BILLDATE'); if ($b1) { $bd = ConvertFrom-TallyDate $b1.InnerText }
        $due = $null; $c1 = $n.SelectSingleNode('BILLCREDITPERIOD')
        if ($c1 -and $bd) {
            $ct = $c1.InnerText.Trim()
            if ($ct -match '^(\d+)\s*Day') { $due = $bd.AddDays([int]$matches[1]) } elseif ($ct) { $due = ConvertFrom-TallyDate $ct }
        }
        if (-not $h.ContainsKey($led)) { $h[$led] = New-Object System.Collections.ArrayList }
        [void]$h[$led].Add(@{ Amt = -$v; Date = $bd; Due = $due })   # Tally: debit negative
    }
    return $h
}

function Get-BillAges($bills, [double]$bal, [datetime]$AsOn) {
    # Bill-wise ageing of one ledger: 6 amounts (not due, <6m, 6m-1y, 1-2y, 2-3y, >3y) on the side of the balance, plus the last 15 / 45 days.
    # $null when the bills do not explain the balance (the workbook then uses FIFO for this ledger).
    if (-not $bills -or [math]::Abs($bal) -lt 0.5) { return $null }
    $sum = 0.0; foreach ($b in $bills) { $sum += $b.Amt }
    $k = 1.0; if ([math]::Abs($sum + $bal) -lt [math]::Abs($sum - $bal)) { $k = -1.0 }   # sign convention of this Tally release
    $side = [math]::Sign($bal)
    $res = ($bal - $k * $sum) * $side
    if ($res -gt 1) { return $null }   # part of the balance is not in any bill (e.g. opening balance not bill-wise)
    $age = New-Object 'double[]' 6
    $neg = -$res
    $r15 = 0.0; $r45 = 0.0
    foreach ($b in $bills) {
        $a = $k * $b.Amt * $side
        if ($a -lt 0) { $neg += -$a; continue }   # advances / on-account amounts: set off against the oldest dues (FIFO)
        $ref = $b.Due; if (-not $ref) { $ref = $b.Date }
        if (-not $ref) { $i = 5 }
        elseif ($ref -gt $AsOn) { $i = 0 }
        elseif ($ref -gt $AsOn.AddMonths(-6)) { $i = 1 }
        elseif ($ref -gt $AsOn.AddYears(-1)) { $i = 2 }
        elseif ($ref -gt $AsOn.AddYears(-2)) { $i = 3 }
        elseif ($ref -gt $AsOn.AddYears(-3)) { $i = 4 }
        else { $i = 5 }
        $age[$i] += $a
        if ($b.Date -and $b.Date -gt $AsOn.AddDays(-15)) { $r15 += $a }
        if ($b.Date -and $b.Date -gt $AsOn.AddDays(-45)) { $r45 += $a }
    }
    for ($i = 5; $i -ge 0 -and $neg -gt 0; $i--) { $t = [math]::Min($age[$i], $neg); $age[$i] -= $t; $neg -= $t }
    for ($i = 0; $i -lt 6; $i++) { $age[$i] = [math]::Round($age[$i], 2) }
    return @{ Age = $age; R15 = [math]::Round([math]::Min($r15, [math]::Abs($bal)), 2); R45 = [math]::Round([math]::Min($r45, [math]::Abs($bal)), 2) }
}

function Get-Chain($groups, [string]$parent) {
    $c = @(); $p = $parent; $i = 0
    while ($p -and $p -ne 'Primary' -and $groups.ContainsKey($p) -and $i -lt 12) { $c += $p; $p = $groups[$p]; $i++ }
    if ($p -and $p -ne 'Primary' -and -not $groups.ContainsKey($p) -and $i -lt 12) { $c += $p }
    return , $c
}

# ------------------------------------------------------------------ build the ledger table
function Build-LedgerTable($groups, $ledgers, $years, $windows, $w43 = $null, $msme = $null, $billsCY = $null, $billsPY = $null, $ends = $null) {
    # $years: @(cy, py, ppy) hashtables name -> @{Dr,Cr,Cl};  $windows: ordered hashtable key -> hashtable (turnover windows for FIFO ageing)
    $all = [ordered]@{}
    for ($y = 0; $y -lt 3; $y++) {
        if (-not $years[$y]) { continue }
        foreach ($k in $years[$y].Keys) {
            if ($groups.ContainsKey($k) -and -not $ledgers.ContainsKey($k)) { continue }   # a ledger may share its name with a group
            if (-not $all.Contains($k)) { $all[$k] = @(0.0, 0.0, 0.0) }
            $all[$k][$y] = $all[$k][$y] + $years[$y][$k].Cl
        }
    }
    $out = New-Object System.Collections.ArrayList
    foreach ($k in $all.Keys) {
        $v = $all[$k]
        if ([math]::Abs($v[0]) -lt 0.005 -and [math]::Abs($v[1]) -lt 0.005 -and [math]::Abs($v[2]) -lt 0.005) { continue }
        $par = 'Primary'
        if ($ledgers.ContainsKey($k)) { $par = $ledgers[$k] }
        $chain = Get-Chain $groups $par
        $prim = '(Primary)'
        if ($chain.Count -gt 0) { $prim = $chain[$chain.Count - 1] }
        $path = '/ ' + (($chain | ForEach-Object { $_.ToLower() }) -join ' / ')
        $turn = New-Object 'double[]' 24
        $i = 0
        foreach ($side in @('Dr', 'Cr')) {
            foreach ($w in $windows.Keys) {
                $t = $windows[$w]
                if ($t -and $t.ContainsKey($k)) { $turn[$i] = [math]::Round([math]::Abs($t[$k][$side]), 2) }
                $i++
            }
        }
        $t43 = New-Object 'double[]' 2
        if ($w43) { $j = 0; foreach ($w in @('CY15', 'CY45')) { $t = $w43[$w]; if ($t -and $t.ContainsKey($k)) { $t43[$j] = [math]::Round([math]::Abs($t[$k].Cr), 2) }; $j++ } }
        $cls = ''
        if ($msme -and $msme.ContainsKey($k)) { if ($msme[$k] -eq 'Medium') { $cls = 'Others' } else { $cls = 'MSME' } }
        $bill = New-Object 'object[]' 12
        $hasBill = $false
        if ($ends) {
            if ($billsCY -and $billsCY.ContainsKey($k)) {
                $g = Get-BillAges $billsCY[$k] $v[0] $ends[0]
                if ($g) { for ($j = 0; $j -lt 6; $j++) { $bill[$j] = $g.Age[$j] }; $hasBill = $true; $t43[0] = $g.R15; $t43[1] = $g.R45 }
            }
            if ($billsPY -and $billsPY.ContainsKey($k)) {
                $g = Get-BillAges $billsPY[$k] $v[1] $ends[1]
                if ($g) { for ($j = 0; $j -lt 6; $j++) { $bill[6 + $j] = $g.Age[$j] }; $hasBill = $true }
            }
        }
        if (-not $hasBill) { $bill = $null }
        [void]$out.Add([pscustomobject]@{ Ledger = $k; Parent = $par; Primary = $prim; Path = $path; CY = $v[0]; PY = $v[1]; PPY = $v[2]; Turn = $turn; T43 = $t43; AgeClass = $cls; Bill = $bill })
    }
    return $out
}

$StdGroups = @{
    'Capital Account' = 'Primary'; 'Reserves & Surplus' = 'Capital Account'; 'Loans (Liability)' = 'Primary'; 'Secured Loans' = 'Loans (Liability)';
    'Unsecured Loans' = 'Loans (Liability)'; 'Bank OD A/c' = 'Loans (Liability)'; 'Current Liabilities' = 'Primary'; 'Sundry Creditors' = 'Current Liabilities';
    'Duties & Taxes' = 'Current Liabilities'; 'Provisions' = 'Current Liabilities'; 'Fixed Assets' = 'Primary'; 'Investments' = 'Primary';
    'Current Assets' = 'Primary'; 'Sundry Debtors' = 'Current Assets'; 'Cash-in-Hand' = 'Current Assets'; 'Bank Accounts' = 'Current Assets';
    'Deposits (Asset)' = 'Current Assets'; 'Loans & Advances (Asset)' = 'Current Assets'; 'Stock-in-Hand' = 'Current Assets';
    'Misc. Expenses (ASSET)' = 'Primary'; 'Suspense A/c' = 'Primary'; 'Branch / Divisions' = 'Primary'; 'Sales Accounts' = 'Primary';
    'Purchase Accounts' = 'Primary'; 'Direct Expenses' = 'Primary'; 'Indirect Expenses' = 'Primary'; 'Direct Incomes' = 'Primary'; 'Indirect Incomes' = 'Primary'
}

# ------------------------------------------------------------------ Excel
function Open-Book($xl, [string]$File, [bool]$ReadOnly = $false) {
    # Excel refuses a workbook it wants to repair while alerts are off: try normally, then with repair (xlRepairFile), and log it
    $m = [Type]::Missing
    try { return $xl.Workbooks.Open($File, 0, $ReadOnly) }
    catch {
        Write-Log "  Excel could not open the file normally ($($_.Exception.Message)) - trying with repair"
        return $xl.Workbooks.Open($File, 0, $ReadOnly, $m, $m, $m, $true, $m, $m, $m, $false, $m, $false, $m, 1)
    }
}
function New-Excel { $xl = New-Object -ComObject Excel.Application; $xl.Visible = $false; $xl.DisplayAlerts = $false; $xl.ScreenUpdating = $false; return $xl }
function Close-Com($o) { if ($o) { try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($o) } catch {} } }
function Set-Name($wb, [string]$nm, $val) {
    try { $wb.Names.Item($nm).RefersToRange.Value2 = $val } catch { Write-Log "  (could not set $nm)" }
}

function Apply-Roll($new, [string]$PrevFile, $xl) {
    $old = Open-Book $xl $PrevFile $true
    try {
        $map = $new.Worksheets.Item('_Roll').UsedRange.Value2
        $n = $map.GetLength(0); $ok = 0; $bad = 0
        for ($i = 2; $i -le $n; $i++) {
            $mode = [string]$map[$i, 1]; $sh = [string]$map[$i, 2]; $src = [string]$map[$i, 3]; $tgt = [string]$map[$i, 4]
            try {
                switch ($mode) {
                    'F' { $new.Worksheets.Item($sh).Range($tgt).Formula = $old.Worksheets.Item($sh).Range($src).Formula }
                    'V' { $new.Worksheets.Item($sh).Range($tgt).Value2 = $old.Worksheets.Item($sh).Range($src).Value2 }
                    'N' { $new.Names.Item($tgt).RefersToRange.Value2 = $old.Names.Item($src).RefersToRange.Value2 }
                    'C' { $new.Names.Item($src).RefersToRange.ClearContents() | Out-Null }
                }
                $ok++
            } catch { $bad++ }
        }
        # ledger-wise overrides
        $ov = @{}
        $oc = 1500; try { $oc = [int]$old.Names.Item('tb_Cap').RefersToRange.Value2 } catch {}
        $ov0 = $old.Worksheets.Item('TB Mapping').Range("A5:H$(4 + $oc)").Value2
        for ($i = 1; $i -le $oc; $i++) { $l = [string]$ov0[$i, 1]; $h = [string]$ov0[$i, 8]; if ($l -and $h) { $ov[$l] = $h } }
        if ($ov.Count -gt 0) {
            $tb = $new.Worksheets.Item('TB Mapping')
            $nc = 1500; try { $nc = [int]$new.Names.Item('tb_Cap').RefersToRange.Value2 } catch {}
            $names = $tb.Range("A5:A$(4 + $nc)").Value2
            $hv = New-Object 'object[,]' $nc, 1
            for ($i = 1; $i -le $nc; $i++) { $l = [string]$names[$i, 1]; if ($l -and $ov.ContainsKey($l)) { $hv[($i - 1), 0] = $ov[$l] } }
            $tb.Range("H5:H$(4 + $nc)").Value2 = $hv
        }
        Write-Log "  rolled forward $ok settings / tables from last year ($bad skipped), $($ov.Count) ledger overrides"
    } finally { $old.Close($false) }
}

function Unprotect-All($wb) {
    $was = @()
    foreach ($w in $wb.Worksheets) { try { if ($w.ProtectContents) { $w.Unprotect(''); $was += [string]$w.Name } } catch { Write-Log "  (could not unprotect $($w.Name))" } }
    return , $was
}
function Protect-Sheets($wb, $names) {
    foreach ($nm in $names) {
        try { $wb.Worksheets.Item($nm).Protect('', $true, $true, $true, $false, $true, $true, $true) } catch {}
    }
}

function Fill-Workbook($rows, [string]$CoName, [datetime]$CYEnd, [string]$Biz, [string]$OutFile, [string]$Entity = 'Company', [string]$PrevFile = '', $Extras = $null, [bool]$Lite = $false, [bool]$Lock = $true) {
    $tpl = $Template
    if ($Lite) {
        if ($rows.Count -le 500 -and (Test-Path $TemplateSmall)) { $tpl = $TemplateSmall; Write-Log '  Small-entity (fast) template: no cash flow, CARO, IFC or filing sheets' }
        else { Write-Log '  Small-entity template skipped (more than 500 ledgers or file missing) - using the standard template' }
    }
    if ($rows.Count -gt 1500) {
        if (-not (Test-Path $TemplateLarge)) { throw "The trial balance has $($rows.Count) ledgers with balances; the standard template holds 1,500 and the large template is missing." }
        $tpl = $TemplateLarge
        Write-Log "  $($rows.Count) ledgers - using the large template"
    }
    if (-not (Test-Path $tpl)) { throw "Template not found: $tpl" }
    Copy-Item $tpl $OutFile -Force
    $xl = New-Excel
    try {
        $wb = Open-Book $xl $OutFile
        try { $xl.Calculation = -4135 } catch {}   # manual while writing (Excel allows this only once a workbook is open)
        $locked = Unprotect-All $wb
        $ws = $wb.Worksheets.Item('TB Mapping')
        $cap = 1500; try { $cap = [int]$wb.Names.Item('tb_Cap').RefersToRange.Value2 } catch {}
        if ($rows.Count -gt $cap) { throw "The trial balance has $($rows.Count) ledgers with balances; this template holds $cap." }
        $last = 4 + $cap
        $n = [math]::Max($rows.Count, 1)
        $arr = New-Object 'object[,]' $n, 7
        for ($i = 0; $i -lt $rows.Count; $i++) {
            $r = $rows[$i]
            $arr[$i, 0] = $r.Ledger; $arr[$i, 1] = $r.Parent; $arr[$i, 2] = $r.Primary; $arr[$i, 3] = $r.Path
            $arr[$i, 4] = [double]$r.CY; $arr[$i, 5] = [double]$r.PY; $arr[$i, 6] = [double]$r.PPY
        }
        $ws.Range("A5:G$last").ClearContents() | Out-Null
        $ws.Range('A5').Resize($n, 7).Value2 = $arr
        $ta = New-Object 'object[,]' $n, 24
        $hasT = $false
        for ($i = 0; $i -lt $rows.Count; $i++) {
            if ($rows[$i].Turn) { for ($j = 0; $j -lt 24; $j++) { $tv = $rows[$i].Turn[$j]; if ($tv -ne 0) { $ta[$i, $j] = $tv; $hasT = $true } } }
        }
        $ws.Range("AJ5:BG$last").ClearContents() | Out-Null
        if ($hasT) { $ws.Range('AJ5').Resize($n, 24).Value2 = $ta; Write-Log '  ledger turnover written - receivables / payables ageing by FIFO is automatic' }
        $t4 = New-Object 'object[,]' $n, 2
        $has4 = $false; $nm = 0
        for ($i = 0; $i -lt $rows.Count; $i++) {
            if ($rows[$i].T43) { for ($j = 0; $j -lt 2; $j++) { $tv = $rows[$i].T43[$j]; if ($tv -ne 0) { $t4[$i, $j] = $tv; $has4 = $true } } }
            if ($rows[$i].AgeClass) { $ws.Cells.Item($i + 5, 35).Value2 = $rows[$i].AgeClass; if ($rows[$i].AgeClass -eq 'MSME') { $nm++ } }
        }
        $ws.Range("BV5:BW$last").ClearContents() | Out-Null
        if ($has4) { $ws.Range('BV5').Resize($n, 2).Value2 = $t4 }
        $bw = New-Object 'object[,]' $n, 12
        $nb = 0
        for ($i = 0; $i -lt $rows.Count; $i++) {
            if ($rows[$i].PSObject.Properties['Bill'] -and $rows[$i].Bill) { for ($j = 0; $j -lt 12; $j++) { $bw[$i, $j] = $rows[$i].Bill[$j] }; $nb++ }
        }
        try {
            $ws.Range("CE5:CP$last").ClearContents() | Out-Null
            if ($nb -gt 0) { $ws.Range('CE5').Resize($n, 12).Value2 = $bw; Write-Log "  $nb ledger(s) aged bill by bill from Tally's bill-wise details (the rest by FIFO)" }
        } catch { Write-Log "  bill-wise ageing not written (older template?)" }
        if ($nm -gt 0) { Write-Log "  $nm ledger(s) marked MSME from Tally's MSME registration details" }
        if ($PrevFile -and (Test-Path $PrevFile)) { Apply-Roll $wb $PrevFile $xl }
        # control
        Set-Name $wb 'c_CoName' $CoName
        Set-Name $wb 'c_CYEnd' $CYEnd.ToOADate()
        Set-Name $wb 'c_PYEnd' $CYEnd.AddYears(-1).ToOADate()
        Set-Name $wb 'c_BizModel' $Biz
        Set-Name $wb 'c_Entity' $Entity
        if ($Entity -ne 'Company') {
            Set-Name $wb 'c_CFOpt' 'Auto (exempt if small company / not Level I)'
            Set-Name $wb 'c_MoveType' 'Transferred to partners / owner'
            Set-Name $wb 'c_MoveTypePY' 'Transferred to partners / owner'
        } elseif ($CoName -match 'Private Limited|Pvt') { Set-Name $wb 'c_CoType' 'Private Limited' } else { Set-Name $wb 'c_CoType' 'Public Limited (unlisted)' }
        if ($Extras) {
            if ($Extras.Stock -gt 0) { Set-Name $wb 'inv_TallyCY' $Extras.Stock; Write-Log "  closing stock (current year) from Tally: $($Extras.Stock)" }
            if ($Extras.StockPY -gt 0) { Set-Name $wb 'inv_TallyPY' $Extras.StockPY; Write-Log "  closing stock (previous year) from Tally: $($Extras.StockPY)" }
        }
        # default share numbers from capital ledgers (companies; face value Rs 10 - change on Control if different)
        $cap = 0.0
        if ($Entity -ne 'Company' -or $PrevFile) { $rows2 = @() } else { $rows2 = $rows }
        foreach ($r in $rows2) { if ($r.Primary -eq 'Capital Account' -and $r.Path -notmatch 'reserves' -and $r.Ledger -notmatch 'reserve|surplus|premium|profit') { $cap += -$r.CY } }
        if ($cap -gt 0) {
            $fv = 10; try { $fv = [double]$wb.Names.Item('c_FV').RefersToRange.Value2 } catch {}
            if ($fv -le 0) { $fv = 10 }
            Set-Name $wb 'c_ShOpen' ([math]::Round($cap / $fv)); Set-Name $wb 'c_ShOpenPY' ([math]::Round($cap / $fv))
            Set-Name $wb 'c_AuthSh' ([math]::Round($cap / $fv)); Set-Name $wb 'c_AuthShPY' ([math]::Round($cap / $fv))
        }
        # remembered mapping
        if (Test-Path $MemFile) {
            $mem = @(Import-Csv $MemFile)
            if ($mem.Count -gt 0) {
                $sm = $wb.Worksheets.Item('Saved Mapping')
                $m = New-Object 'object[,]' $mem.Count, 3
                for ($i = 0; $i -lt $mem.Count; $i++) { $m[$i, 0] = $mem[$i].Ledger; $m[$i, 1] = $mem[$i].Code; $m[$i, 2] = $mem[$i].From }
                $sm.Range('A5').Resize($mem.Count, 3).Value2 = $m
                Write-Log "  applied $($mem.Count) remembered ledger mappings"
            }
        }
        try { $xl.Calculation = -4105 } catch {}
        $xl.CalculateFull()
        if ($Lock) { Protect-Sheets $wb $locked } else { if ($locked.Count -gt 0) { Write-Log '  formula cells left unlocked (Tools and settings)' } }
        try { $wb.Worksheets.Item('Home').Activate() } catch { $wb.Worksheets.Item('Validation').Activate() }
        $wb.Save()
        $wb.Close($true)
    } finally { $xl.Quit(); Close-Com $xl; [GC]::Collect() }
}

$PrintSheets = @('BS', 'P&L', 'Cash Flow', 'Notes', 'Note Schedules', 'Ratios')
$SummarySheet = 'Client Summary'
$DocSheets = @("Independent Auditor's Report", 'Annexure A - CARO', 'Annexure B - IFC', "Board's Report", 'MRL', 'AGM Notice', 'Board Pack')
$CompanyOnly = @('Ratios', 'Annexure A - CARO', 'Annexure B - IFC', "Board's Report", 'AGM Notice', 'Board Pack')

function Export-Outputs([string]$File, [bool]$Pdf, [bool]$Word, [bool]$Summary = $false) {
    $dir = Join-Path (Split-Path -Parent $File) ([IO.Path]::GetFileNameWithoutExtension($File) + ' - outputs')
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $xl = New-Excel
    $docTexts = @{}
    try {
        $wb = Open-Book $xl $File $true
        $xl.CalculateFull()
        $isCo = $true; try { $isCo = [bool]$wb.Names.Item('c_IsCo').RefersToRange.Value2 } catch {}
        $cfOn = $true; try { $cfOn = [bool]$wb.Names.Item('c_CFOn').RefersToRange.Value2 } catch {}
        $skip = @(); if (-not $isCo) { $skip += $CompanyOnly }; if (-not $cfOn) { $skip += 'Cash Flow' }
        $have = @(); foreach ($w in $wb.Worksheets) { $have += [string]$w.Name }
        foreach ($s in ($PrintSheets + $DocSheets)) { if ($have -notcontains $s) { $skip += $s } }
        if ($Pdf) {
            $i = 1
            foreach ($s in ($PrintSheets + $DocSheets)) {
                if ($skip -contains $s) { continue }
                try {
                    $ws = $wb.Worksheets.Item($s)
                    if ($ws.Visible -ne -1) { continue }
                    $fn = Join-Path $dir (('{0:00} ' -f $i) + ($s -replace "[\\/:*?""<>|']", '') + '.pdf')
                    $ws.ExportAsFixedFormat(0, $fn)
                    Write-Log "  PDF: $fn"
                    $i++
                } catch { Write-Log "  PDF skipped for $s : $($_.Exception.Message)" }
            }
            try {
                $names = [object[]]($PrintSheets | Where-Object { ($skip -notcontains $_) -and $wb.Worksheets.Item($_).Visible -eq -1 })
                $wb.Worksheets.Item($names).Select()
                $xl.ActiveSheet.ExportAsFixedFormat(0, (Join-Path $dir '00 Financial Statements (combined).pdf'))
                Write-Log '  PDF: combined financial statements'
            } catch { Write-Log "  combined PDF not created: $($_.Exception.Message)" }
        }
        if ($Summary) {
            if ($have -contains $SummarySheet) {
                try { $wb.Worksheets.Item($SummarySheet).ExportAsFixedFormat(0, (Join-Path $dir 'Client Summary.pdf')); Write-Log '  PDF: Client Summary (one page)' }
                catch { Write-Log "  Client Summary PDF not created: $($_.Exception.Message)" }
            } else { Write-Log '  this workbook has no Client Summary sheet (made with an older version)' }
        }
        if ($Word) {
            foreach ($s in $DocSheets) {
                if ($skip -contains $s) { continue }
                try {
                    $ws = $wb.Worksheets.Item($s)
                    $last = $ws.UsedRange.Rows.Count + $ws.UsedRange.Row
                    $sb = New-Object System.Text.StringBuilder
                    [void]$sb.Append('<html><head><meta charset="utf-8"><style>body{font-family:Arial;font-size:10pt} p{margin:0 0 4pt 0;text-align:justify}</style></head><body>')
                    $para = ''
                    $inTable = $false
                    for ($r = 1; $r -le $last + 1; $r++) {
                        $c = $ws.Cells.Item($r, 1)
                        $t = [string]$c.Text
                        $k = [string]$ws.Cells.Item($r, 8).Text
                        if ($k -ne 'P' -and $para) { [void]$sb.Append('<p>' + [System.Net.WebUtility]::HtmlEncode($para) + '</p>'); $para = '' }
                        $isRow = @('LINE', 'COLHEAD', 'TOTAL', 'EPS', 'NUM', 'NUMT') -contains $k
                        if (-not $isRow -and $inTable) { [void]$sb.Append('</table>'); $inTable = $false }
                        if ($r -gt $last) { break }
                        $e = [System.Net.WebUtility]::HtmlEncode($t)
                        if ($k -eq 'P') { if ($para) { $para = $para + ' ' + $t.Trim() } else { $para = $t.Trim() }; continue }
                        if ($isRow) {
                            if (-not $inTable) { [void]$sb.Append('<table style="border-collapse:collapse;width:100%;font-family:Arial;font-size:9pt">'); $inTable = $true }
                            $b1 = [System.Net.WebUtility]::HtmlEncode([string]$ws.Cells.Item($r, 2).Text); $b2 = [System.Net.WebUtility]::HtmlEncode([string]$ws.Cells.Item($r, 3).Text)
                            $st = ''; if ($k -eq 'COLHEAD' -or $k -eq 'TOTAL') { $st = 'font-weight:bold;' }
                            [void]$sb.Append("<tr><td style='$st'>$e</td><td style='text-align:right;$st'>$b1</td><td style='text-align:right;$st'>$b2</td></tr>")
                            continue
                        }
                        if ($k -eq 'SPACER' -or $k -eq 'BLANK' -or -not $t.Trim()) { continue }
                        $al = ''; if ($c.HorizontalAlignment -eq -4108) { $al = ' style="text-align:center"' }
                        if ($k -eq 'H' -or $k -eq 'SIGNB' -or $c.DisplayFormat.Font.Bold) { $e = '<b>' + $e + '</b>' }
                        if ($k -eq 'HU') { $e = '<b><u>' + $e + '</u></b>' }
                        [void]$sb.Append("<p$al>$e</p>")
                    }
                    [void]$sb.Append('</body></html>')
                    $docTexts[$s] = $sb.ToString()
                } catch { Write-Log "  Word text skipped for $s : $($_.Exception.Message)" }
            }
        }
        $wb.Close($false)
    } finally { $xl.Quit(); Close-Com $xl; [GC]::Collect() }
    if ($Word -and $docTexts.Count -gt 0) {
        $wd = New-Object -ComObject Word.Application
        $wd.Visible = $false; $wd.DisplayAlerts = 0
        try {
            foreach ($k in $docTexts.Keys) {
                $safe = ($k -replace "[\\/:*?""<>|']", '')
                $html = Join-Path $env:TEMP ($safe + '.html')
                [IO.File]::WriteAllText($html, $docTexts[$k], [Text.Encoding]::UTF8)
                $doc = $wd.Documents.Open($html, $false, $false, $false)
                $out = Join-Path $dir ($safe + '.docx')
                $doc.SaveAs2($out, 16)
                $doc.Close($false)
                Write-Log "  Word: $out"
            }
        } finally { $wd.Quit(); Close-Com $wd; [GC]::Collect() }
    }
    return $dir
}

function Save-Overrides([string]$File) {
    $xl = New-Excel
    $added = 0
    try {
        $wb = Open-Book $xl $File $true
        $ws = $wb.Worksheets.Item('TB Mapping')
        $co = [string]$wb.Names.Item('c_CoName').RefersToRange.Value2
        $sc = 1500; try { $sc = [int]$wb.Names.Item('tb_Cap').RefersToRange.Value2 } catch {}
        $v = $ws.Range("A5:H$(4 + $sc)").Value2
        $mem = [ordered]@{}
        if (Test-Path $MemFile) { foreach ($m in (Import-Csv $MemFile)) { $mem[$m.Ledger] = $m } }
        for ($i = 1; $i -le $sc; $i++) {
            $led = [string]$v[$i, 1]; $ovr = [string]$v[$i, 8]
            if ($led -and $ovr) { $mem[$led] = [pscustomobject]@{ Ledger = $led; Code = $ovr; From = $co }; $added++ }
        }
        $wb.Close($false)
        $mem.Values | Export-Csv $MemFile -NoTypeInformation -Encoding UTF8
    } finally { $xl.Quit(); Close-Com $xl; [GC]::Collect() }
    return $added
}

function Build-Dashboard([string]$Folder) {
    $files = Get-ChildItem -Path $Folder -Filter '*.xlsx' -Recurse | Where-Object { $_.Name -notlike '~$*' -and $_.Name -notlike 'Schedule III Template*' }
    $xl = New-Excel
    $rows = New-Object System.Collections.ArrayList
    try {
        foreach ($f in $files) {
            try {
                $wb = Open-Book $xl $f.FullName $true
                $g = { param($n) try { $wb.Names.Item($n).RefersToRange.Text } catch { '' } }
                $cal = $wb.Worksheets.Item('Compliance Calendar').Range('A5:E18').Value2
                $over = @(); $soon = @()
                for ($i = 2; $i -le 14; $i++) {
                    $st = [string]$cal[$i, 5]
                    if ($st -eq 'OVERDUE') { $over += [string]$cal[$i, 1] }
                    if ($st -eq 'Due soon') { $soon += [string]$cal[$i, 1] }
                }
                [void]$rows.Add([pscustomobject]@{ Client = (& $g 'c_CoName'); Entity = (& $g 'c_Entity'); YearEnd = (& $g 'c_CYEnd');
                    Status = (& $g 'v_Status'); Overdue = ($over -join '; '); DueSoon = ($soon -join '; '); File = $f.FullName })
                $wb.Close($false)
                Write-Log "  read $($f.Name)"
            } catch { Write-Log "  skipped $($f.Name): $($_.Exception.Message)" }
        }
    } finally { $xl.Quit(); Close-Com $xl; [GC]::Collect() }
    $csv = Join-Path $Folder 'Firm Dashboard.csv'
    $rows | Export-Csv $csv -NoTypeInformation -Encoding UTF8
    $h = New-Object System.Text.StringBuilder
    [void]$h.Append('<html><head><meta charset="utf-8"><title>Firm dashboard</title><style>body{font-family:Segoe UI,Arial;font-size:13px;margin:24px}' +
        'table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}th{background:#1F3864;color:#fff}' +
        '.r{background:#FFC7CE}.a{background:#FFEB9C}.g{background:#C6EFCE}</style></head><body><h2>Firm dashboard - Schedule III / financial statements</h2>')
    [void]$h.Append('<p>Generated ' + (Get-Date).ToString('dd-MMM-yyyy HH:mm') + ' from ' + [System.Net.WebUtility]::HtmlEncode($Folder) + '</p><table><tr><th>Client</th><th>Entity</th><th>Year end</th><th>Statements</th><th>Overdue</th><th>Due in 30 days</th></tr>')
    foreach ($r in ($rows | Sort-Object { $_.Overdue -eq '' }, Client)) {
        $c = 'g'; if ($r.Status -eq 'NOT READY') { $c = 'r' } elseif ($r.Status -eq 'INPUTS PENDING') { $c = 'a' }
        $e = { param($s) [System.Net.WebUtility]::HtmlEncode([string]$s) }
        [void]$h.Append("<tr><td>$(& $e $r.Client)</td><td>$(& $e $r.Entity)</td><td>$(& $e $r.YearEnd)</td><td class='$c'>$(& $e $r.Status)</td><td class='$(if ($r.Overdue) {'r'} else {''})'>$(& $e $r.Overdue)</td><td>$(& $e $r.DueSoon)</td></tr>")
    }
    [void]$h.Append('</table></body></html>')
    $html = Join-Path $Folder 'Firm Dashboard.html'
    [IO.File]::WriteAllText($html, $h.ToString(), [Text.Encoding]::UTF8)
    return $html
}

function Read-CsvTB([string]$File) {
    # columns: Ledger, Group, CY, PY, PPY  (Dr positive, Cr negative) - Group = Tally group name; optional 'Dr CY30'..'Cr PPPYFY' turnover
    $rows = New-Object System.Collections.ArrayList
    foreach ($r in (Import-Csv $File)) {
        $g = [string]$r.Group
        $chain = Get-Chain $StdGroups $g
        $prim = '(Primary)'; if ($chain.Count -gt 0) { $prim = $chain[$chain.Count - 1] }
        $path = '/ ' + (($chain | ForEach-Object { $_.ToLower() }) -join ' / ')
        $num = { param($x) if ([string]::IsNullOrWhiteSpace($x)) { 0.0 } else { [double]::Parse(($x -replace ',', ''), [Globalization.CultureInfo]::InvariantCulture) } }
        # optional turnover columns for FIFO ageing: 'Dr CY30' ... 'Cr PPPYFY' (same order as TB Mapping columns AJ:BG)
        $turn = New-Object 'double[]' 24; $i = 0
        foreach ($side in @('Dr', 'Cr')) {
            foreach ($w in @('CY30','CY60','CY90','CYH2','CYFY','PY30','PY60','PY90','PYH2','PYFY','PPYFY','PPPYFY')) {
                $p = $r.PSObject.Properties["$side $w"]
                if ($p) { $turn[$i] = [math]::Abs((& $num $p.Value)) }
                $i++
            }
        }
        $t43 = New-Object 'double[]' 2; $j = 0
        foreach ($w in @('Cr CY15', 'Cr CY45')) { $p = $r.PSObject.Properties[$w]; if ($p) { $t43[$j] = [math]::Abs((& $num $p.Value)) }; $j++ }
        $cls = ''; $p = $r.PSObject.Properties['MSME']; if ($p -and ([string]$p.Value) -match '^(y|yes|msme|micro|small)') { $cls = 'MSME' }
        # optional bill-wise ageing columns: 'Bill CY not due', 'Bill CY <6m', ... 'Bill PY >3y'
        $bill = New-Object 'object[]' 12; $hasB = $false; $j = 0
        foreach ($y in @('CY', 'PY')) { foreach ($a in @('not due', '<6m', '6m-1y', '1-2y', '2-3y', '>3y')) {
            $p = $r.PSObject.Properties["Bill $y $a"]; if ($p -and -not [string]::IsNullOrWhiteSpace([string]$p.Value)) { $bill[$j] = [math]::Abs((& $num $p.Value)); $hasB = $true }; $j++ } }
        if ($hasB) {
            foreach ($o in @(0, 6)) {   # a year with any bill column: blanks are zero; a year with none stays on FIFO
                $any = $false; for ($j = $o; $j -lt $o + 6; $j++) { if ($null -ne $bill[$j]) { $any = $true } }
                if ($any) { for ($j = $o; $j -lt $o + 6; $j++) { if ($null -eq $bill[$j]) { $bill[$j] = 0.0 } } }
            }
        } else { $bill = $null }
        [void]$rows.Add([pscustomobject]@{ Ledger = $r.Ledger; Parent = $g; Primary = $prim; Path = $path; CY = (& $num $r.CY); PY = (& $num $r.PY); PPY = (& $num $r.PPY); Turn = $turn; T43 = $t43; AgeClass = $cls; Bill = $bill })
    }
    return $rows
}

# ------------------------------------------------------------------ UI
[System.Windows.Forms.Application]::EnableVisualStyles()
$C_NAVY = [System.Drawing.Color]::FromArgb(31, 56, 100)
$C_ACC = [System.Drawing.Color]::FromArgb(0, 103, 192)
$C_BG = [System.Drawing.Color]::FromArgb(245, 247, 251)
$C_NAV = [System.Drawing.Color]::FromArgb(232, 237, 245)
$C_TXT = [System.Drawing.Color]::FromArgb(64, 64, 64)
$C_GREY = [System.Drawing.Color]::FromArgb(110, 110, 110)
$C_LINE = [System.Drawing.Color]::FromArgb(214, 220, 229)
function New-Font([single]$Size, [string]$Style = 'Regular') { return New-Object System.Drawing.Font('Segoe UI', $Size, [System.Drawing.FontStyle]$Style) }

# ---------- settings remembered between sessions
$SetDir = Join-Path $env:APPDATA 'Schedule III Tool'
$SetFile = Join-Path $SetDir 'settings.json'
$script:S = @{ Url = 'http://localhost:9000'; Out = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Schedule III Clients');
               Entity = 'Company'; Biz = 'Service'; Lite = $false; Stock = $false; Pdf = $true; Word = $true; Summary = $true; Lock = $true; Bills = $false }
if (Test-Path $SetFile) { try { $j = Get-Content $SetFile -Raw | ConvertFrom-Json; foreach ($pp in $j.PSObject.Properties) { $script:S[$pp.Name] = $pp.Value } } catch {} }
function Save-Settings {
    try {
        $script:S.Url = $tUrl.Text; $script:S.Out = $tOut.Text; $script:S.Entity = [string]$cEnt.SelectedItem; $script:S.Biz = [string]$cBiz.SelectedItem
        $script:S.Lite = $chkLite.Checked; $script:S.Stock = $chkStk.Checked; $script:S.Pdf = $chkPdf.Checked; $script:S.Word = $chkWord.Checked
        $script:S.Summary = $chkSum.Checked; $script:S.Lock = $chkLock.Checked; $script:S.Bills = $chkBills.Checked
        New-Item -ItemType Directory -Force -Path $SetDir | Out-Null
        ($script:S | ConvertTo-Json) | Set-Content -Path $SetFile -Encoding UTF8
    } catch {}
}

# ---------- small control helpers
function New-Label($parent, [string]$t, [int]$x, [int]$y, [single]$size = 9, [string]$style = 'Regular', $color = $null) {
    $l = New-Object System.Windows.Forms.Label; $l.Text = $t; $l.Location = New-Object System.Drawing.Point($x, $y); $l.AutoSize = $true
    $l.Font = New-Font $size $style; if ($color) { $l.ForeColor = $color } else { $l.ForeColor = $C_TXT }; $l.BackColor = [System.Drawing.Color]::Transparent
    $parent.Controls.Add($l); return $l
}
function New-Btn($parent, [string]$t, [int]$x, [int]$y, [int]$w, [int]$h = 32, [bool]$primary = $false) {
    $b = New-Object System.Windows.Forms.Button; $b.Text = $t; $b.Location = New-Object System.Drawing.Point($x, $y); $b.Size = New-Object System.Drawing.Size($w, $h)
    $b.FlatStyle = 'Flat'; $b.Cursor = [System.Windows.Forms.Cursors]::Hand
    if ($primary) { $b.BackColor = $C_ACC; $b.ForeColor = [System.Drawing.Color]::White; $b.FlatAppearance.BorderSize = 0; $b.Font = New-Font 10.5 'Bold' }
    else { $b.BackColor = [System.Drawing.Color]::White; $b.ForeColor = $C_ACC; $b.FlatAppearance.BorderColor = $C_ACC; $b.Font = New-Font 9 }
    $parent.Controls.Add($b); return $b
}
function New-Card($parent, [int]$x, [int]$y, [int]$w, [int]$h, [string]$title) {
    # white card with a thin light border (outer panel = border colour, inner panel = card)
    $o = New-Object System.Windows.Forms.Panel; $o.Location = New-Object System.Drawing.Point($x, $y); $o.Size = New-Object System.Drawing.Size($w, $h)
    $o.BackColor = $C_LINE; $o.Padding = New-Object System.Windows.Forms.Padding(1)
    $p = New-Object System.Windows.Forms.Panel; $p.Dock = 'Fill'; $p.BackColor = [System.Drawing.Color]::White
    $o.Controls.Add($p)
    if ($title) { [void](New-Label $p $title 14 10 9.5 'Bold' $C_NAVY) }
    $parent.Controls.Add($o); return $p
}
function New-Combo($parent, [int]$x, [int]$y, [int]$w, $items, $sel) {
    $c = New-Object System.Windows.Forms.ComboBox; $c.Location = New-Object System.Drawing.Point($x, $y); $c.Width = $w; $c.DropDownStyle = 'DropDownList'; $c.Font = New-Font 9.5
    foreach ($it in $items) { [void]$c.Items.Add($it) }
    if ($sel -and $c.Items.Contains($sel)) { $c.SelectedItem = $sel } elseif ($c.Items.Count -gt 0) { $c.SelectedIndex = 0 }
    $parent.Controls.Add($c); return $c
}
function New-Text($parent, [int]$x, [int]$y, [int]$w, [string]$t = '') {
    $tb = New-Object System.Windows.Forms.TextBox; $tb.Location = New-Object System.Drawing.Point($x, $y); $tb.Width = $w; $tb.Text = $t; $tb.Font = New-Font 9.5
    $parent.Controls.Add($tb); return $tb
}
function New-Check($parent, [string]$t, [int]$x, [int]$y, [bool]$v) {
    $c = New-Object System.Windows.Forms.CheckBox; $c.Text = $t; $c.Location = New-Object System.Drawing.Point($x, $y); $c.AutoSize = $true; $c.Checked = $v; $c.Font = New-Font 9; $c.ForeColor = $C_TXT
    $parent.Controls.Add($c); return $c
}
function Show-Msg([string]$m, [string]$icon = 'Information') { [void][System.Windows.Forms.MessageBox]::Show($form, $m, 'Schedule III Tool', 'OK', $icon) }

# ---------- window
$form = New-Object System.Windows.Forms.Form
$form.Text = 'Schedule III Tool'
$form.ClientSize = New-Object System.Drawing.Size(980, 680)
$form.MinimumSize = New-Object System.Drawing.Size(980, 700)
$form.StartPosition = 'CenterScreen'
$form.BackColor = $C_BG
$form.Font = New-Font 9
$ico = Join-Path $Here 'app.ico'
if (Test-Path $ico) { try { $form.Icon = New-Object System.Drawing.Icon($ico) } catch {} }

$content = New-Object System.Windows.Forms.Panel; $content.Dock = 'Fill'; $content.BackColor = $C_BG; $content.Padding = New-Object System.Windows.Forms.Padding(26, 18, 26, 10)
$form.Controls.Add($content)

$logPanel = New-Object System.Windows.Forms.Panel; $logPanel.Dock = 'Bottom'; $logPanel.Height = 150; $logPanel.BackColor = [System.Drawing.Color]::White
$form.Controls.Add($logPanel)
$logTitle = New-Label $logPanel 'ACTIVITY' 14 8 8 'Bold' $C_GREY
$script:Log = New-Object System.Windows.Forms.TextBox
$script:Log.Multiline = $true; $script:Log.ScrollBars = 'Vertical'; $script:Log.ReadOnly = $true; $script:Log.BorderStyle = 'None'
$script:Log.BackColor = [System.Drawing.Color]::White; $script:Log.Font = New-Object System.Drawing.Font('Consolas', 9)
$script:Log.Location = New-Object System.Drawing.Point(14, 28); $script:Log.Size = New-Object System.Drawing.Size(740, 112); $script:Log.Anchor = 'Top, Left, Right, Bottom'
$logPanel.Controls.Add($script:Log)

$nav = New-Object System.Windows.Forms.Panel; $nav.Dock = 'Left'; $nav.Width = 210; $nav.BackColor = $C_NAV
$form.Controls.Add($nav)

$hdr = New-Object System.Windows.Forms.Panel; $hdr.Dock = 'Top'; $hdr.Height = 70; $hdr.BackColor = $C_NAVY
$form.Controls.Add($hdr)
[void](New-Label $hdr 'Schedule III Tool' 22 10 17 'Bold' ([System.Drawing.Color]::White))
[void](New-Label $hdr 'Tally  >  Schedule III / ICAI financial statements, notes, audit report and working papers' 24 44 9 'Regular' ([System.Drawing.Color]::FromArgb(200, 214, 235)))
$pill = New-Object System.Windows.Forms.Label; $pill.AutoSize = $false; $pill.Size = New-Object System.Drawing.Size(250, 28); $pill.Location = New-Object System.Drawing.Point(710, 21)
$pill.Anchor = 'Top, Right'; $pill.TextAlign = 'MiddleCenter'; $pill.Font = New-Font 9 'Bold'; $pill.ForeColor = [System.Drawing.Color]::White
$pill.BackColor = [System.Drawing.Color]::FromArgb(90, 105, 130); $pill.Text = 'Tally: checking...'
$hdr.Controls.Add($pill)
function Set-Pill([bool]$ok, [string]$t) {
    $pill.Text = $t
    if ($ok) { $pill.BackColor = [System.Drawing.Color]::FromArgb(46, 125, 50) } else { $pill.BackColor = [System.Drawing.Color]::FromArgb(191, 110, 0) }
}

# ---------- pages
$pages = @{}
function New-Page([string]$key, [string]$title, [string]$sub) {
    $p = New-Object System.Windows.Forms.Panel; $p.Dock = 'Fill'; $p.BackColor = $C_BG; $p.Visible = $false; $p.AutoScroll = $true
    [void](New-Label $p $title 0 0 15 'Bold' $C_NAVY)
    [void](New-Label $p $sub 2 32 9 'Regular' $C_GREY)
    $content.Controls.Add($p); $pages[$key] = $p; return $p
}
$pgTally = New-Page 'tally' 'Create a workbook from Tally' 'Read-only: the tool only reads from Tally. Nothing is changed or posted.'
$pgCsv = New-Page 'csv' 'Create a workbook from a CSV trial balance' 'For books not in Tally. Columns: Ledger, Group, CY, PY, PPY (debit positive, credit negative).'
$pgExp = New-Page 'exp' 'Export PDF and Word' 'Print-ready statements, notes and reports from a finished workbook.'
$pgTools = New-Page 'tools' 'Tools and settings' 'Folders, Tally connection, mapping memory and the firm dashboard.'
$pgHelp = New-Page 'help' 'How it works' 'Four steps for every client.'

# ---- shared card: workbook settings (moves between the Tally and CSV pages)
$cardOpts = New-Card $pgTally 0 150 690 200 '2   About the entity'
[void](New-Label $cardOpts 'Financial year ending' 16 44)
$dEnd = New-Object System.Windows.Forms.DateTimePicker; $dEnd.Format = 'Custom'; $dEnd.CustomFormat = 'dd-MMM-yyyy'; $dEnd.Location = New-Object System.Drawing.Point(180, 40); $dEnd.Width = 130; $dEnd.Font = New-Font 9.5
$today = Get-Date; $fy = $today.Year; if ($today.Month -le 6) { $fy = $fy - 1 }
$dEnd.Value = Get-Date -Year $fy -Month 3 -Day 31
$cardOpts.Controls.Add($dEnd)
[void](New-Label $cardOpts '(the three earlier years are read automatically)' 320 44 8.5 'Regular' $C_GREY)
[void](New-Label $cardOpts 'Entity type' 16 80)
$cEnt = New-Combo $cardOpts 180 76 170 @('Company', 'LLP', 'Partnership firm', 'Proprietorship') $script:S.Entity
[void](New-Label $cardOpts 'Business' 370 80)
$cBiz = New-Combo $cardOpts 440 76 230 @('Service', 'Trading', 'Manufacturing', 'Manufacturing + Trading', 'Trading + Service', 'Manufacturing + Service', 'Manufacturing + Trading + Service') $script:S.Biz
$chkLite = New-Check $cardOpts 'Small company / small entity  -  fast template (no cash flow, CARO, IFC)' 180 112 ([bool]$script:S.Lite)
[void](New-Label $cardOpts "Last year's workbook" 16 150)
$tPrev = New-Text $cardOpts 180 146 390
$bPrev = New-Btn $cardOpts 'Browse' 580 144 90 28
[void](New-Label $cardOpts '(optional - carries forward your settings, schedules and inputs)' 180 172 8.5 'Regular' $C_GREY)

# ---- Tally page
$card1 = New-Card $pgTally 0 62 690 78 '1   Company'
$cCo = New-Combo $card1 180 38 390 @() $null
[void](New-Label $card1 'Open in Tally' 16 42)
$bConn = New-Btn $card1 'Refresh' 580 36 90 28
$bBatch = New-Btn $card1 'Several...' 580 36 90 28
$bConn.Location = New-Object System.Drawing.Point(484, 36)
$cCo.Width = 290
$bPull = New-Btn $pgTally 'Create workbook' 0 366 230 44 $true
$lnkDemo = New-Object System.Windows.Forms.LinkLabel; $lnkDemo.Text = 'No Tally at hand? Try the demo company'; $lnkDemo.Location = New-Object System.Drawing.Point(0, 420); $lnkDemo.AutoSize = $true; $lnkDemo.Font = New-Font 9
$pgTally.Controls.Add($lnkDemo)
$prog = New-Object System.Windows.Forms.ProgressBar; $prog.Location = New-Object System.Drawing.Point(250, 372); $prog.Size = New-Object System.Drawing.Size(440, 10); $prog.Style = 'Continuous'
$pgTally.Controls.Add($prog)
$stat = New-Label $pgTally 'Ready.' 250 388 9 'Regular' $C_GREY

# ---- CSV page
$cardCsv = New-Card $pgCsv 0 62 690 78 '1   Trial balance file'
[void](New-Label $cardCsv 'CSV file' 16 42)
$tCsv = New-Text $cardCsv 180 38 390
$bCsvBrowse = New-Btn $cardCsv 'Browse' 580 36 90 28
$bCsv = New-Btn $pgCsv 'Create workbook' 0 366 230 44 $true
[void](New-Label $pgCsv "Optional columns: 'Dr CY30' ... 'Cr PPPYFY' for FIFO ageing, 'Cr CY15' / 'Cr CY45' and 'MSME' for Sec 43B(h)." 250 380 8.5 'Regular' $C_GREY)

# ---- Export page
$cardExp = New-Card $pgExp 0 62 690 174 '1   Finished workbook'
[void](New-Label $cardExp 'Workbook' 16 42)
$tExp = New-Text $cardExp 180 38 390
$bExpBrowse = New-Btn $cardExp 'Browse' 580 36 90 28
$chkPdf = New-Check $cardExp 'PDF  (statements, notes and reports)' 180 76 ([bool]$script:S.Pdf)
$chkWord = New-Check $cardExp 'Word  (audit report, Board''s report, letters)' 180 100 ([bool]$script:S.Word)
$chkSum = New-Check $cardExp 'Client summary  (one page for the client: key figures, ratios, open points)' 180 124 ([bool]$script:S.Summary)
[void](New-Label $cardExp 'Close the workbook in Excel before exporting.' 180 150 8.5 'Regular' $C_GREY)
$bExp = New-Btn $pgExp 'Export' 0 252 230 44 $true

# ---- Tools page
$cardT1 = New-Card $pgTools 0 62 690 120 'Folders and connection'
[void](New-Label $cardT1 'Client workbooks' 16 42)
$tOut = New-Text $cardT1 180 38 300 ([string]$script:S.Out)
$bBrowse = New-Btn $cardT1 'Browse' 490 36 85 28
$bOpenOut = New-Btn $cardT1 'Open' 585 36 85 28
[void](New-Label $cardT1 'Tally address' 16 80)
$tUrl = New-Text $cardT1 180 76 300 ([string]$script:S.Url)
$bTest = New-Btn $cardT1 'Test connection' 490 74 180 28
$cardT2 = New-Card $pgTools 0 196 690 210 'More'
$chkStk = New-Check $cardT2 'Also read closing stock from Tally Stock Summary (integrated inventory only - beta)' 16 40 ([bool]$script:S.Stock)
$chkBills = New-Check $cardT2 'Age debtors / creditors bill by bill where Tally keeps bill-wise details (beta - else FIFO)' 16 64 ([bool]$script:S.Bills)
$chkLock = New-Check $cardT2 'Lock formula cells - only the yellow / blue input cells can be typed in (Review > Unprotect Sheet to undo)' 16 88 ([bool]$script:S.Lock)
$bMem = New-Btn $cardT2 'Remember my mapping overrides' 16 124 320 32
$bDash = New-Btn $cardT2 'Firm dashboard (all client workbooks)' 350 124 320 32
[void](New-Label $cardT2 'Overrides typed in column H of TB Mapping are applied automatically to future clients.' 16 168 8.5 'Regular' $C_GREY)

# ---- Help page
$help = @(
    @('1', 'Open the company in Tally', 'TallyPrime / ERP 9 with the XML server on (F1 > Settings > Connectivity, port 9000). Multi-user Gold is fine.'),
    @('2', 'Create the workbook', 'Pick the company and year, entity type and business, then Create workbook. Four years and ageing data are read.'),
    @('3', 'Work through the Home sheet', 'Validation shows what to fix (CHECK), fill (INPUT) or confirm (REVIEW). Audit Working Papers lists client queries.'),
    @('4', 'Print', 'Use Export PDF / Word, or print the green sheets straight from Excel.')
)
$yy = 66
foreach ($h in $help) {
    $c = New-Card $pgHelp 0 $yy 690 62 ''
    $n = New-Label $c $h[0] 16 14 18 'Bold' $C_ACC
    [void](New-Label $c $h[1] 56 10 10 'Bold' $C_NAVY)
    [void](New-Label $c $h[2] 56 32 8.5 'Regular' $C_GREY)
    $yy += 72
}
$bCheck = New-Btn $pgHelp 'Check my setup' 0 ($yy + 4) 200 34 $true
$bDemo = New-Btn $pgHelp 'Try the demo company' 214 ($yy + 4) 200 34
$bLogs = New-Btn $pgHelp 'Open the log folder' 428 ($yy + 4) 200 34
$lnk = New-Object System.Windows.Forms.LinkLabel; $lnk.Text = 'Open the full guide (START HERE)'; $lnk.Location = New-Object System.Drawing.Point(0, ($yy + 52)); $lnk.AutoSize = $true; $lnk.Font = New-Font 9.5
$pgHelp.Controls.Add($lnk)
$lnk.Add_LinkClicked({ $g = Get-ChildItem -Path $Here -Filter 'START HERE*.pdf' -ErrorAction SilentlyContinue | Select-Object -First 1; if ($g) { Start-Process $g.FullName } })

# ---------- navigation
$navItems = @(@('tally', 'Create from Tally'), @('csv', 'Create from CSV'), @('exp', 'Export PDF / Word'), @('tools', 'Tools and settings'), @('help', 'Help'))
$navBtns = @{}
$ny = 18
foreach ($it in $navItems) {
    $b = New-Object System.Windows.Forms.Button; $b.Text = '   ' + $it[1]; $b.Tag = $it[0]
    $b.Location = New-Object System.Drawing.Point(0, $ny); $b.Size = New-Object System.Drawing.Size(210, 44); $b.TextAlign = 'MiddleLeft'
    $b.FlatStyle = 'Flat'; $b.FlatAppearance.BorderSize = 0; $b.Font = New-Font 10; $b.ForeColor = $C_NAVY; $b.BackColor = $C_NAV; $b.Cursor = [System.Windows.Forms.Cursors]::Hand
    $nav.Controls.Add($b); $navBtns[$it[0]] = $b; $ny += 46
    $b.Add_Click({ param($sender, $e) Show-Page ([string]$sender.Tag) })
}
$ro = New-Label $nav 'Read-only: nothing is posted' 18 572 8 'Regular' $C_GREY; $ro.Anchor = 'Bottom, Left'
function Show-Page([string]$key) {
    foreach ($k in $pages.Keys) { $pages[$k].Visible = ($k -eq $key) }
    foreach ($k in $navBtns.Keys) {
        if ($k -eq $key) { $navBtns[$k].BackColor = [System.Drawing.Color]::White; $navBtns[$k].Font = New-Font 10 'Bold' }
        else { $navBtns[$k].BackColor = $C_NAV; $navBtns[$k].Font = New-Font 10 }
    }
    if ($key -eq 'tally') { $pgTally.Controls.Add($cardOpts.Parent) }
    if ($key -eq 'csv') { $pgCsv.Controls.Add($cardOpts.Parent) }
}

# ---------- status and progress
$script:Stat = $stat
function Set-Status([string]$m) { $stat.Text = $m; [System.Windows.Forms.Application]::DoEvents() }
function Step-Progress { if ($prog.Value -lt $prog.Maximum) { $prog.Value = $prog.Value + 1 }; [System.Windows.Forms.Application]::DoEvents() }
function Set-Busy([bool]$busy) {
    if ($busy) { $form.Cursor = [System.Windows.Forms.Cursors]::WaitCursor } else { $form.Cursor = [System.Windows.Forms.Cursors]::Default }
    foreach ($b in @($bPull, $bCsv, $bExp, $bMem, $bDash, $bConn, $bBatch, $bCheck, $bDemo)) { $b.Enabled = -not $busy }
}

function Connect-Tally([bool]$quiet = $false) {
    $cCo.Items.Clear()
    try {
        $cos = Get-TallyCompanies $tUrl.Text
        foreach ($c in $cos) { [void]$cCo.Items.Add($c) }
        if ($cCo.Items.Count -gt 0) { $cCo.SelectedIndex = 0; Set-Pill $true ("Tally connected  -  " + $cCo.Items.Count + " company(ies)") }
        else { Set-Pill $false 'Tally open - no company loaded' }
        Write-Log "Tally: $($cos.Count) company(ies) open."
    } catch {
        Set-Pill $false 'Tally not found'
        Write-Log "Tally not reachable at $($tUrl.Text). Open Tally with the company, then click Refresh."
        if (-not $quiet) { Show-Msg ("Tally could not be reached at " + $tUrl.Text + ".`r`n`r`nOpen TallyPrime with the company loaded and check F1 > Settings > Connectivity (TallyPrime acts as Both, port 9000).") 'Warning' }
    }
}

$bConn.Add_Click({ Connect-Tally $false })
$bTest.Add_Click({ Connect-Tally $false })
$bBrowse.Add_Click({ $f = New-Object System.Windows.Forms.FolderBrowserDialog; if ($f.ShowDialog() -eq 'OK') { $tOut.Text = $f.SelectedPath } })
$bOpenOut.Add_Click({ New-Item -ItemType Directory -Force -Path $tOut.Text | Out-Null; Start-Process $tOut.Text })
$bPrev.Add_Click({ $o = New-Object System.Windows.Forms.OpenFileDialog; $o.Filter = 'Excel (*.xlsx)|*.xlsx'; $o.InitialDirectory = $tOut.Text; if ($o.ShowDialog() -eq 'OK') { $tPrev.Text = $o.FileName } })
$bCsvBrowse.Add_Click({ $o = New-Object System.Windows.Forms.OpenFileDialog; $o.Filter = 'CSV (*.csv)|*.csv'; if ($o.ShowDialog() -eq 'OK') { $tCsv.Text = $o.FileName } })
$bExpBrowse.Add_Click({ $o = New-Object System.Windows.Forms.OpenFileDialog; $o.Filter = 'Excel (*.xlsx)|*.xlsx'; $o.InitialDirectory = $tOut.Text; if ($o.ShowDialog() -eq 'OK') { $tExp.Text = $o.FileName } })
$bDash.Add_Click({
    Set-Busy $true
    try { Write-Log "Building firm dashboard from $($tOut.Text) ..."; $h = Build-Dashboard $tOut.Text; Write-Log "Dashboard: $h"; Start-Process $h }
    catch { Write-Log "ERROR: $($_.Exception.Message)"; Show-Msg $_.Exception.Message 'Warning' } finally { Set-Busy $false }
})

function Get-OutName([string]$co, [datetime]$end) {
    New-Item -ItemType Directory -Force -Path $tOut.Text | Out-Null
    $safe = ($co -replace "[\\/:*?""<>|'&]", ' ') -replace '\s+', ' '
    return (Join-Path $tOut.Text ("$($safe.Trim()) - Schedule III FY " + $end.AddYears(-1).Year + '-' + $end.ToString('yy') + '.xlsx'))
}

function New-FromTally([string]$co, [datetime]$end, [string]$ent, [string]$biz, [string]$prev, [bool]$lite) {
    # Reads one company from Tally (read-only, one request at a time) and creates its workbook. Returns the file name.
    $url = $tUrl.Text
    Set-Status "Reading groups and ledgers of $co ..."; Write-Log "Reading groups and ledgers of $co ..."
    $groups = Get-TallyMasters $url $co 'Group'; Step-Progress
    $ledgers = Get-TallyMasters $url $co 'Ledger'; Step-Progress
    Write-Log "  $($groups.Count) groups, $($ledgers.Count) ledgers"
    $years = @($null, $null, $null)
    $windows = [ordered]@{}
    $wk = @('CY30', 'CY60', 'CY90', 'CYH2', 'CYFY', 'PY30', 'PY60', 'PY90', 'PYH2', 'PYFY', 'PPYFY', 'PPPYFY')
    foreach ($k in $wk) { $windows[$k] = $null }
    for ($y = 0; $y -lt 4; $y++) {
        $to = $end.AddYears(-$y); $from = $to.AddYears(-1).AddDays(1)
        $tag = @('CY', 'PY', 'PPY', 'PPPY')[$y]
        Set-Status ("Reading trial balance " + $from.ToString('dd-MMM-yyyy') + ' to ' + $to.ToString('dd-MMM-yyyy') + ' ...')
        Write-Log ("  trial balance " + $from.ToString('dd-MMM-yyyy') + ' to ' + $to.ToString('dd-MMM-yyyy'))
        try {
            $t = Get-TallyTBT $url $co $from $to; Step-Progress
            if ($y -lt 3) { $years[$y] = $t }
            $windows[$tag + 'FY'] = $t
            if ($y -lt 2) {
                foreach ($pair in @(@('30', 29), @('60', 59), @('90', 89))) { $windows[$tag + $pair[0]] = Get-TallyTBT $url $co $to.AddDays(-$pair[1]) $to; Step-Progress }
                $windows[$tag + 'H2'] = Get-TallyTBT $url $co $to.AddMonths(-6).AddDays(1) $to; Step-Progress
            }
        } catch { Write-Log "    not available: $($_.Exception.Message)" }
    }
    if (-not $years[0]) { throw "The trial balance for the year ending $($end.ToString('dd-MMM-yyyy')) could not be read from Tally. Check the year and that the company is open." }
    Set-Status 'Reading MSME details and the last 15 / 45 days ...'
    $w43 = @{ CY15 = $null; CY45 = $null }
    try {
        $w43.CY15 = Get-TallyTBT $url $co $end.AddDays(-14) $end; Step-Progress
        $w43.CY45 = Get-TallyTBT $url $co $end.AddDays(-44) $end; Step-Progress
    } catch { Write-Log "  last 15 / 45 days not read (Sec 43B(h) will need input): $($_.Exception.Message)" }
    $msme = @{}
    try { $msme = Get-TallyMsme $url $co } catch { Write-Log "  MSME details not read: $($_.Exception.Message)" }
    $bCY = $null; $bPY = $null
    if ($chkBills.Checked) {
        Set-Status 'Reading bill-wise outstanding ...'
        try { $bCY = Get-TallyBills $url $co $end.AddYears(-1).AddDays(1) $end; Step-Progress; Write-Log "  bill-wise details: $($bCY.Count) ledger(s) at $($end.ToString('dd-MMM-yyyy'))" }
        catch { Write-Log "  bill-wise details not read (FIFO ageing used): $($_.Exception.Message)" }
        if ($bCY -and $bCY.Count -gt 0) {
            try { $bPY = Get-TallyBills $url $co $end.AddYears(-2).AddDays(1) $end.AddYears(-1); Step-Progress } catch { Write-Log "  previous-year bill-wise details not read (FIFO used)" }
        }
    }
    $rows = Build-LedgerTable $groups $ledgers $years $windows $w43 $msme $bCY $bPY @($end, $end.AddYears(-1))
    $extras = @{ Stock = 0; StockPY = 0 }
    if ($chkStk.Checked) {
        try { $extras.Stock = Get-TallyStock $url $co $end.AddYears(-1).AddDays(1) $end } catch { Write-Log "  closing stock (CY) not read: $($_.Exception.Message)" }
        try { $extras.StockPY = Get-TallyStock $url $co $end.AddYears(-2).AddDays(1) $end.AddYears(-1) } catch { Write-Log "  closing stock (PY) not read: $($_.Exception.Message)" }
    }
    $tot = 0.0; foreach ($r in $rows) { $tot += $r.CY }
    Write-Log ("  $($rows.Count) ledgers with balances; current year TB total = " + [math]::Round($tot, 2) + ' (should be 0)')
    $out = Get-OutName $co $end
    Set-Status 'Creating the workbook in Excel ...'; Write-Log "Creating $out ..."
    Fill-Workbook $rows $co $end $biz $out $ent $prev $extras $lite $chkLock.Checked
    return $out
}

$bPull.Add_Click({
    if (-not $cCo.SelectedItem) { Show-Msg 'Open the company in Tally and click Refresh first.' 'Warning'; return }
    Set-Busy $true
    $prog.Value = 0; $prog.Maximum = 22
    try {
        $out = New-FromTally ([string]$cCo.SelectedItem) $dEnd.Value.Date ([string]$cEnt.SelectedItem) ([string]$cBiz.SelectedItem) $tPrev.Text $chkLite.Checked
        $prog.Value = $prog.Maximum
        Set-Status ('Done - ' + [IO.Path]::GetFileName($out)); Write-Log 'Workbook ready. Start on its Home sheet.'
        Start-Process $out
    } catch { Write-Log "ERROR: $($_.Exception.Message)"; Set-Status 'Stopped - see Activity below.'; Show-Msg ("The workbook could not be created:`r`n`r`n" + $_.Exception.Message) 'Warning' }
    finally { Set-Busy $false }
})

function Get-EntityGuess([string]$name, [string]$dflt) {
    if ($name -match '(?i)\bLLP\b|limited liability partnership') { return 'LLP' }
    if ($name -match '(?i)\b(private limited|pvt\.? ?ltd|limited|ltd)\b') { return 'Company' }
    return $dflt
}

$bBatch.Add_Click({
    if ($cCo.Items.Count -eq 0) { Show-Msg 'No company is open in Tally. Open the companies in Tally and click Refresh.' 'Warning'; return }
    $dlg = New-Object System.Windows.Forms.Form
    $dlg.Text = 'Create workbooks for several companies'; $dlg.StartPosition = 'CenterParent'; $dlg.ClientSize = New-Object System.Drawing.Size(520, 420)
    $dlg.FormBorderStyle = 'FixedDialog'; $dlg.MaximizeBox = $false; $dlg.MinimizeBox = $false; $dlg.BackColor = [System.Drawing.Color]::White; $dlg.Font = New-Font 9
    [void](New-Label $dlg 'Tick the companies. Each gets its own workbook for the year ending' 16 14 9.5)
    [void](New-Label $dlg ($dEnd.Value.ToString('dd-MMM-yyyy') + '. Entity type is taken from the name (Ltd / Pvt Ltd = Company, LLP = LLP; others: ' + [string]$cEnt.SelectedItem + ').') 16 36 8.5 'Regular' $C_GREY)
    [void](New-Label $dlg ('Business: ' + [string]$cBiz.SelectedItem + ' for all - change it on each Control sheet if needed.') 16 56 8.5 'Regular' $C_GREY)
    $lst = New-Object System.Windows.Forms.CheckedListBox; $lst.Location = New-Object System.Drawing.Point(16, 84); $lst.Size = New-Object System.Drawing.Size(488, 270); $lst.CheckOnClick = $true
    foreach ($c in $cCo.Items) { [void]$lst.Items.Add($c, $true) }
    $dlg.Controls.Add($lst)
    $ok = New-Btn $dlg 'Create workbooks' 300 370 204 36 $true; $ok.DialogResult = 'OK'; $dlg.AcceptButton = $ok
    $cn = New-Btn $dlg 'Cancel' 186 370 100 36; $cn.DialogResult = 'Cancel'; $dlg.CancelButton = $cn
    if ($dlg.ShowDialog($form) -ne 'OK' -or $lst.CheckedItems.Count -eq 0) { return }
    $todo = @(); foreach ($c in $lst.CheckedItems) { $todo += [string]$c }
    Set-Busy $true
    $done = @(); $failed = @()
    try {
        $k = 0
        foreach ($co in $todo) {
            $k++
            $prog.Value = 0; $prog.Maximum = 22
            Write-Log "=== $k of $($todo.Count): $co"
            try {
                $ent = Get-EntityGuess $co ([string]$cEnt.SelectedItem)
                $out = New-FromTally $co $dEnd.Value.Date $ent ([string]$cBiz.SelectedItem) '' $chkLite.Checked
                $done += [IO.Path]::GetFileName($out)
            } catch { Write-Log "  ERROR for $co : $($_.Exception.Message)"; $failed += "$co ($($_.Exception.Message))" }
        }
        $prog.Value = $prog.Maximum
        Set-Status "Done - $($done.Count) workbook(s) created."
        $m = "$($done.Count) workbook(s) created in $($tOut.Text)."
        if ($failed.Count -gt 0) { $m += "`r`n`r`nNot created:`r`n" + ($failed -join "`r`n") }
        Show-Msg $m
        Start-Process $tOut.Text
    } finally { Set-Busy $false }
})

function New-FromCsv([string]$csv, [string]$co, [datetime]$end, [string]$ent, [string]$biz, [string]$prev, [bool]$lite) {
    $rows = Read-CsvTB $csv
    $out = Get-OutName $co $end
    Write-Log "Creating $out from the CSV ..."
    Fill-Workbook $rows $co $end $biz $out $ent $prev $null $lite $chkLock.Checked
    return $out
}

function Start-Demo {
    $csv = Join-Path $Here 'Demo company - Mehta Traders Private Limited.csv'
    if (-not (Test-Path $csv)) { Show-Msg 'The demo file is missing from the program folder. Reinstall the tool.' 'Warning'; return }
    Set-Busy $true
    try {
        Write-Log 'Demo: Mehta Traders Private Limited (a made-up trading company, year ended 31 March 2026) ...'
        $out = New-FromCsv $csv 'Mehta Traders Private Limited (demo)' (Get-Date -Year 2026 -Month 3 -Day 31).Date 'Company' 'Trading' '' $false
        Write-Log "Demo workbook ready: $out"
        Start-Process $out
    } catch { Write-Log "ERROR: $($_.Exception.Message)"; Show-Msg $_.Exception.Message 'Warning' } finally { Set-Busy $false }
}

function Test-Setup {
    $lines = New-Object System.Collections.ArrayList
    $add = { param($ok, $t) [void]$lines.Add(@('[ok]  ', '[!!]  ', '[--]  ')[$ok] + $t) }
    & $add 0 ("Windows: " + [Environment]::OSVersion.VersionString + "; PowerShell " + $PSVersionTable.PSVersion.ToString() + "; .NET " + [Environment]::Version.ToString())
    foreach ($f in @($Template, $TemplateLarge, $TemplateSmall)) { if (Test-Path $f) { & $add 0 ("Template found: " + [IO.Path]::GetFileName($f)) } else { & $add 1 ("Template MISSING: " + [IO.Path]::GetFileName($f) + " - reinstall the tool") } }
    $xl = $null
    try { $xl = New-Object -ComObject Excel.Application; & $add 0 ("Microsoft Excel " + $xl.Version + " (16.0 = Excel 2016 / 2019 / 2021 / 365)") }
    catch { & $add 1 'Microsoft Excel NOT found - it is needed to create the workbooks' }
    finally { if ($xl) { $xl.Quit(); Close-Com $xl } }
    $wd = $null
    try { $wd = New-Object -ComObject Word.Application; & $add 0 ("Microsoft Word " + $wd.Version + " (for Word export)") }
    catch { & $add 2 'Microsoft Word not found - only Word export is affected' }
    finally { if ($wd) { $wd.Quit(); Close-Com $wd } }
    try {
        New-Item -ItemType Directory -Force -Path $tOut.Text | Out-Null
        $tf = Join-Path $tOut.Text ('~test ' + [guid]::NewGuid().ToString('N') + '.tmp'); Set-Content -Path $tf -Value 'x'; Remove-Item $tf -Force
        & $add 0 ("Clients folder can be written: " + $tOut.Text)
    } catch { & $add 1 ("Clients folder cannot be written: " + $tOut.Text + " - choose another on Tools and settings") }
    try {
        $cos = Get-TallyCompanies $tUrl.Text
        if ($cos.Count -gt 0) { & $add 0 ("Tally answers at " + $tUrl.Text + ": " + ($cos -join ', ')) } else { & $add 1 ("Tally answers at " + $tUrl.Text + " but no company is open") }
    } catch { & $add 1 ("Tally not reachable at " + $tUrl.Text + " - open TallyPrime; F1 > Settings > Connectivity: TallyPrime acts as Both, port 9000") }
    & $add 0 ("Program folder: " + $Here)
    & $add 0 ("Log folder: " + $LogDir)
    $txt = ($lines -join "`r`n")
    try { Set-Content -Path (Join-Path $LogDir 'Setup check.txt') -Value ("Setup check " + (Get-Date).ToString('dd-MMM-yyyy HH:mm') + "`r`n" + $txt) -Encoding UTF8 } catch {}
    foreach ($l in $lines) { Write-Log $l }
    $bad = @($lines | Where-Object { $_ -like '`[!!`]*' }).Count
    if ($bad -eq 0) { Show-Msg ("All set.`r`n`r`n" + $txt) } else { Show-Msg ("$bad item(s) need attention:`r`n`r`n" + $txt) 'Warning' }
}

$lnkDemo.Add_LinkClicked({ Start-Demo })
$bDemo.Add_Click({ Start-Demo })
$bCheck.Add_Click({ Set-Busy $true; try { Write-Log 'Checking the setup ...'; Test-Setup } catch { Write-Log "ERROR: $($_.Exception.Message)" } finally { Set-Busy $false } })
$bLogs.Add_Click({ New-Item -ItemType Directory -Force -Path $LogDir | Out-Null; Start-Process $LogDir })

$bCsv.Add_Click({
    if (-not $tCsv.Text -or -not (Test-Path $tCsv.Text)) { Show-Msg 'Choose the CSV trial balance first.' 'Warning'; return }
    Set-Busy $true
    try {
        $co = [IO.Path]::GetFileNameWithoutExtension($tCsv.Text)
        $out = New-FromCsv $tCsv.Text $co $dEnd.Value.Date ([string]$cEnt.SelectedItem) ([string]$cBiz.SelectedItem) $tPrev.Text $chkLite.Checked
        Write-Log "Workbook ready: $out"
        Start-Process $out
    } catch { Write-Log "ERROR: $($_.Exception.Message)"; Show-Msg $_.Exception.Message 'Warning' } finally { Set-Busy $false }
})

$bExp.Add_Click({
    if (-not $tExp.Text -or -not (Test-Path $tExp.Text)) { Show-Msg 'Choose the finished workbook first.' 'Warning'; return }
    if (-not $chkPdf.Checked -and -not $chkWord.Checked -and -not $chkSum.Checked) { Show-Msg 'Tick PDF, Word or the client summary.' 'Warning'; return }
    Set-Busy $true
    try {
        Write-Log "Exporting from $($tExp.Text) ..."
        $d = Export-Outputs $tExp.Text $chkPdf.Checked $chkWord.Checked $chkSum.Checked
        Write-Log "Done: $d"
        Start-Process $d
    } catch { Write-Log "ERROR: $($_.Exception.Message)"; Show-Msg $_.Exception.Message 'Warning' } finally { Set-Busy $false }
})

$bMem.Add_Click({
    $o = New-Object System.Windows.Forms.OpenFileDialog; $o.Filter = 'Excel (*.xlsx)|*.xlsx'; $o.InitialDirectory = $tOut.Text
    if ($o.ShowDialog() -ne 'OK') { return }
    try { $n = Save-Overrides $o.FileName; Write-Log "Remembered $n override(s) - applied automatically to future workbooks."; Show-Msg "Remembered $n mapping override(s)." }
    catch { Write-Log "ERROR: $($_.Exception.Message)"; Show-Msg $_.Exception.Message 'Warning' }
})

$form.Add_Shown({ Show-Page 'tally'; Write-Log 'Welcome. Open the company in Tally; the list fills itself.'; Connect-Tally $true })
$form.Add_FormClosing({ Save-Settings })
[void]$form.ShowDialog()
