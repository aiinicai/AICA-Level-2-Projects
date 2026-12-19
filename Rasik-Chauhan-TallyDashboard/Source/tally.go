package main

// Tally connector: reads masters and vouchers from TallyPrime / Tally.ERP 9 through
// Tally's XML server (http://host:port) and writes the CSV tables the dashboard uses.

import (
	"bytes"
	"encoding/csv"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"math"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode/utf16"
	"unicode/utf8"
)

// ---------------------------------------------------------------- tiny XML DOM
type Node struct {
	Name string
	Attr map[string]string
	Kids []*Node
	text strings.Builder
}

func (n *Node) Children(name string) []*Node {
	var out []*Node
	for _, k := range n.Kids {
		if k.Name == name {
			out = append(out, k)
		}
	}
	return out
}
func (n *Node) Child(name string) *Node {
	for _, k := range n.Kids {
		if k.Name == name {
			return k
		}
	}
	return nil
}
func (n *Node) InnerText() string {
	var b strings.Builder
	var walk func(*Node)
	walk = func(x *Node) {
		b.WriteString(x.text.String())
		for _, k := range x.Kids {
			walk(k)
		}
	}
	walk(n)
	return b.String()
}

var wsRe = regexp.MustCompile(`\s+`)

// Txt returns the normalised inner text of the first element at path "A/B".
func (n *Node) Txt(path string) string {
	cur := n
	for _, p := range strings.Split(path, "/") {
		if cur == nil {
			return ""
		}
		cur = cur.Child(p)
	}
	if cur == nil {
		return ""
	}
	return strings.TrimSpace(wsRe.ReplaceAllString(cur.InnerText(), " "))
}
func (n *Node) FindAll(name string) []*Node {
	var out []*Node
	var walk func(*Node)
	walk = func(x *Node) {
		for _, k := range x.Kids {
			if k.Name == name {
				out = append(out, k)
			}
			walk(k)
		}
	}
	walk(n)
	return out
}

func decodeBytes(raw []byte) string {
	if len(raw) >= 2 && raw[0] == 0xFF && raw[1] == 0xFE {
		return utf16le(raw[2:])
	}
	if len(raw) >= 2 && raw[0] == 0xFE && raw[1] == 0xFF {
		u := make([]uint16, (len(raw)-2)/2)
		for i := range u {
			u[i] = uint16(raw[2+2*i])<<8 | uint16(raw[3+2*i])
		}
		return string(utf16.Decode(u))
	}
	if len(raw) >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF {
		raw = raw[3:]
	}
	if len(raw) > 4 && raw[1] == 0 && raw[3] == 0 {
		return utf16le(raw)
	}
	if utf8.Valid(raw) {
		return string(raw)
	}
	r := make([]rune, len(raw)) // Windows-1252 / Latin-1 fallback
	for i, b := range raw {
		r[i] = rune(b)
	}
	return string(r)
}
func utf16le(b []byte) string {
	u := make([]uint16, len(b)/2)
	for i := range u {
		u[i] = uint16(b[2*i]) | uint16(b[2*i+1])<<8
	}
	return string(utf16.Decode(u))
}

var (
	xmlDeclRe = regexp.MustCompile(`^\s*<\?xml[^>]*\?>`)
	charRefRe = regexp.MustCompile(`&#(x[0-9a-fA-F]+|[0-9]+);`)
	ctrlRe    = regexp.MustCompile("[\x00-\x08\x0B\x0C\x0E-\x1F]")
)

func parseXML(raw []byte) (*Node, error) {
	if len(raw) == 0 {
		return nil, errors.New("Tally returned an empty reply")
	}
	s := decodeBytes(raw)
	s = xmlDeclRe.ReplaceAllString(s, "")
	s = charRefRe.ReplaceAllStringFunc(s, func(m string) string {
		v := m[2 : len(m)-1]
		var code int64
		if v[0] == 'x' || v[0] == 'X' {
			code, _ = strconv.ParseInt(v[1:], 16, 64)
		} else {
			code, _ = strconv.ParseInt(v, 10, 64)
		}
		if code == 9 || code == 10 || code == 13 || code >= 32 {
			return m
		}
		return ""
	})
	s = strings.TrimSpace(ctrlRe.ReplaceAllString(s, ""))
	if s == "" {
		return nil, errors.New("Tally returned an empty reply")
	}
	d := xml.NewDecoder(strings.NewReader(s))
	d.Strict = false
	d.Entity = xml.HTMLEntity
	root := &Node{Name: "#root"}
	stack := []*Node{root}
	for {
		tok, err := d.Token()
		if err == io.EOF {
			break
		}
		if err != nil {
			head := s
			if len(head) > 300 {
				head = head[:300]
			}
			return nil, fmt.Errorf("could not read Tally's reply (%v). Start of reply: %s", err, head)
		}
		switch t := tok.(type) {
		case xml.StartElement:
			n := &Node{Name: t.Name.Local, Attr: map[string]string{}}
			for _, a := range t.Attr {
				n.Attr[a.Name.Local] = a.Value
			}
			p := stack[len(stack)-1]
			p.Kids = append(p.Kids, n)
			stack = append(stack, n)
		case xml.EndElement:
			if len(stack) > 1 {
				stack = stack[:len(stack)-1]
			}
		case xml.CharData:
			stack[len(stack)-1].text.Write(t)
		}
	}
	if len(root.Kids) == 0 {
		return nil, errors.New("Tally returned an empty reply")
	}
	top := root.Kids[0]
	if top.Name == "RESPONSE" {
		return nil, errors.New("Tally refused the request: " + strings.TrimSpace(top.InnerText()))
	}
	if e := root.FindAll("LINEERROR"); len(e) > 0 {
		return nil, errors.New("Tally reported an error: " + strings.TrimSpace(e[0].InnerText()))
	}
	return root, nil
}

// ---------------------------------------------------------------- Tally client
type Tally struct {
	Host    string
	Port    int
	Timeout time.Duration
	client  *http.Client
}

type TallyError struct{ msg string }

func (e *TallyError) Error() string { return e.msg }

func NewTally(host string, port int) *Tally {
	if host == "" {
		host = "localhost"
	}
	if port == 0 {
		port = 9000
	}
	t := &Tally{Host: host, Port: port, Timeout: 300 * time.Second}
	t.client = &http.Client{Timeout: t.Timeout, Transport: &http.Transport{Proxy: nil, DisableKeepAlives: true}}
	return t
}

func (t *Tally) url() string { return fmt.Sprintf("http://%s:%d", t.Host, t.Port) }

func (t *Tally) post(body string, retries int) (*Node, error) {
	var lastErr error
	for attempt := 0; attempt <= retries; attempt++ {
		req, _ := http.NewRequest("POST", t.url(), strings.NewReader(body))
		req.Header.Set("Content-Type", "text/xml; charset=utf-8")
		resp, err := t.client.Do(req)
		if err != nil {
			lastErr = err
			if strings.Contains(err.Error(), "Timeout") || strings.Contains(err.Error(), "timeout") {
				continue
			}
			return nil, &TallyError{fmt.Sprintf("Cannot reach Tally at %s. Is TallyPrime open with your company loaded, and is its server switched on? (TallyPrime: F1 Help > Settings > Connectivity > Client/Server configuration: TallyPrime acts as = Both, Enable ODBC = Yes, Port = %d)", t.url(), t.Port)}
		}
		raw, err := io.ReadAll(resp.Body)
		resp.Body.Close()
		if err != nil {
			lastErr = err
			continue
		}
		doc, err := parseXML(raw)
		if err != nil {
			return nil, &TallyError{err.Error()}
		}
		return doc, nil
	}
	return nil, &TallyError{"Tally did not answer in time (" + fmt.Sprint(lastErr) + "). Very large data needs more time."}
}

func xmlEsc(s string) string {
	var b bytes.Buffer
	xml.EscapeText(&b, []byte(s))
	return b.String()
}

func collectionXML(id, typ string, fetch []string, company string, from, to *time.Time) string {
	sv := "<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>"
	if company != "" {
		sv += "<SVCURRENTCOMPANY>" + xmlEsc(company) + "</SVCURRENTCOMPANY>"
	}
	if from != nil {
		sv += `<SVFROMDATE TYPE="Date">` + from.Format("20060102") + "</SVFROMDATE>"
	}
	if to != nil {
		sv += `<SVTODATE TYPE="Date">` + to.Format("20060102") + "</SVTODATE>"
	}
	return "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>" +
		"<ID>" + id + "</ID></HEADER><BODY><DESC><STATICVARIABLES>" + sv + "</STATICVARIABLES>" +
		`<TDL><TDLMESSAGE><COLLECTION NAME="` + id + `" ISMODIFY="No"><TYPE>` + typ + "</TYPE>" +
		"<FETCH>" + strings.Join(fetch, ", ") + "</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
}

func objects(doc *Node, tag string) []*Node {
	var out []*Node
	for _, c := range doc.FindAll("COLLECTION") {
		out = append(out, c.Children(tag)...)
	}
	return out
}

func objName(n *Node) string {
	if v := strings.TrimSpace(n.Attr["NAME"]); v != "" {
		return v
	}
	if v := n.Txt("NAME"); v != "" {
		return v
	}
	return n.Txt("NAME.LIST/NAME")
}

// ---------------------------------------------------------------- value helpers
var numRe = regexp.MustCompile(`-?\d[\d,]*(?:\.\d+)?|-?\.\d+`)
var drRe = regexp.MustCompile(`\bDr\b`)
var crRe = regexp.MustCompile(`\bCr\b`)

// Num parses Tally numbers; returns Tally's sign convention (debit = negative).
func Num(s string) float64 {
	s = strings.TrimSpace(s)
	if s == "" {
		return 0
	}
	if i := strings.LastIndex(s, "="); i >= 0 {
		s = s[i+1:]
	}
	neg := false
	if strings.HasPrefix(s, "(-)") {
		neg = true
		s = s[3:]
	}
	m := numRe.FindString(s)
	if m == "" {
		return 0
	}
	v, _ := strconv.ParseFloat(strings.ReplaceAll(m, ",", ""), 64)
	if neg {
		v = -math.Abs(v)
	}
	if drRe.MatchString(s) {
		v = -math.Abs(v)
	} else if crRe.MatchString(s) {
		v = math.Abs(v)
	}
	return v
}
func r2(v float64) float64 { return math.Round(v*100)/100 + 0 }

var dateLayouts = []string{"20060102", "2-Jan-2006", "2-Jan-06", "2006-01-02", "02-01-2006", "2/1/2006"}

func TDate(s string) *time.Time {
	s = strings.TrimSpace(s)
	if s == "" {
		return nil
	}
	for _, l := range dateLayouts {
		if d, err := time.ParseInLocation(l, s, time.Local); err == nil {
			return &d
		}
	}
	return nil
}
func iso(d *time.Time) string {
	if d == nil {
		return ""
	}
	return d.Format("2006-01-02")
}
func isYes(s string) bool { return strings.TrimSpace(s) == "Yes" }
func cleanParent(p string) string {
	p = strings.TrimSpace(p)
	if p == "" || p == "Primary" {
		return ""
	}
	return p
}

// ---------------------------------------------------------------- extraction
var reservedGroups = map[string]bool{}

func init() {
	for _, g := range []string{"Branch / Divisions", "Capital Account", "Current Assets", "Current Liabilities",
		"Direct Expenses", "Direct Incomes", "Fixed Assets", "Indirect Expenses", "Indirect Incomes",
		"Investments", "Loans (Liability)", "Misc. Expenses (ASSET)", "Purchase Accounts",
		"Sales Accounts", "Suspense A/c", "Bank Accounts", "Bank OD A/c", "Cash-in-Hand",
		"Deposits (Asset)", "Duties & Taxes", "Loans & Advances (Asset)", "Provisions",
		"Reserves & Surplus", "Secured Loans", "Stock-in-Hand", "Sundry Creditors",
		"Sundry Debtors", "Unsecured Loans"} {
		reservedGroups[g] = true
	}
}

var primaryNature = map[string]string{
	"Capital Account": "Liability", "Loans (Liability)": "Liability", "Current Liabilities": "Liability",
	"Suspense A/c": "Liability", "Branch / Divisions": "Liability",
	"Fixed Assets": "Asset", "Investments": "Asset", "Current Assets": "Asset", "Misc. Expenses (ASSET)": "Asset",
	"Sales Accounts": "Income", "Direct Incomes": "Income", "Indirect Incomes": "Income",
	"Purchase Accounts": "Expense", "Direct Expenses": "Expense", "Indirect Expenses": "Expense",
}

type Row map[string]any

var Columns = map[string][]string{
	"Company":         {"Company", "FromDate", "ToDate", "BooksFrom", "ExtractedAt", "Vouchers"},
	"Groups":          {"Company", "GroupName", "ParentGroup", "PrimaryGroup", "ReservedGroup", "Nature", "AffectsGrossProfit", "GroupPath", "Level"},
	"Stock":           {"Company", "Date", "Value", "Items"},
	"StockItems":      {"Company", "Date", "Item", "Parent", "Category", "Unit", "Qty", "Value"},
	"StockMoves":      {"Company", "Date", "BaseType", "Item", "Qty", "Amount"},
	"Ledgers":         {"Company", "LedgerKey", "LedgerName", "ParentGroup", "PrimaryGroup", "ReservedGroup", "Nature", "AffectsGrossProfit", "GroupPath", "GSTIN", "State", "OpeningBalance", "ClosingBalance", "MSME", "PAN"},
	"VoucherTypes":    {"Company", "VoucherType", "ParentType", "BaseType"},
	"Vouchers":        {"Company", "VoucherKey", "Date", "VoucherType", "BaseType", "VoucherNumber", "Reference", "PartyLedger", "Narration", "Amount"},
	"LedgerEntries":   {"Company", "VoucherKey", "Date", "VoucherType", "BaseType", "VoucherNumber", "PartyLedger", "LedgerKey", "LedgerName", "Debit", "Credit", "Amount", "LineNo"},
	"CostCentres":     {"Company", "CostCentre", "ParentCentre", "Category"},
	"CostAllocations": {"Company", "VoucherKey", "Date", "LineNo", "LedgerName", "CostCategory", "CostCentre", "Amount"},
	"BillAllocations": {"Company", "VoucherKey", "Date", "LineNo", "LedgerName", "BillName", "BillType", "Amount"},
}
var tableOrder = []string{"Company", "Groups", "Ledgers", "VoucherTypes", "Vouchers", "LedgerEntries", "CostCentres", "CostAllocations", "BillAllocations", "Stock", "StockItems", "StockMoves"}

type CompanyInfo struct {
	Name  string `json:"name"`
	Books string `json:"booksFrom"`
}

func (t *Tally) Companies() ([]CompanyInfo, error) {
	doc, err := t.post(collectionXML("TDCompanies", "Company", []string{"Name", "StartingFrom", "BooksFrom"}, "", nil, nil), 1)
	if err != nil {
		return nil, err
	}
	var out []CompanyInfo
	for _, c := range objects(doc, "COMPANY") {
		out = append(out, CompanyInfo{Name: objName(c), Books: iso(TDate(c.Txt("BOOKSFROM")))})
	}
	return out, nil
}

func walkUp(name string, parents map[string]string) []string {
	var chain []string
	seen := map[string]bool{}
	for name != "" && !seen[name] {
		chain = append(chain, name)
		seen[name] = true
		name = parents[name]
	}
	return chain
}

type groupInfo struct {
	parent, primary, reserved, nature, gp, path string
	level                                       int
}

func (t *Tally) groups(comp string, fd, td *time.Time) (map[string]*groupInfo, error) {
	doc, err := t.post(collectionXML("TDGroups", "Group", []string{"Name", "Parent", "IsRevenue", "IsDeemedPositive", "AffectsGrossProfit"}, comp, fd, td), 1)
	if err != nil {
		return nil, err
	}
	type rawG struct{ parent, rev, pos, gp string }
	raw := map[string]rawG{}
	for _, g := range objects(doc, "GROUP") {
		raw[objName(g)] = rawG{cleanParent(g.Txt("PARENT")), g.Txt("ISREVENUE"), g.Txt("ISDEEMEDPOSITIVE"), g.Txt("AFFECTSGROSSPROFIT")}
	}
	parents := map[string]string{}
	for k, v := range raw {
		parents[k] = v.parent
	}
	info := map[string]*groupInfo{}
	for name, g := range raw {
		chain := walkUp(name, parents)
		primary := chain[len(chain)-1]
		reserved := primary
		for _, c := range chain {
			if reservedGroups[c] {
				reserved = c
				break
			}
		}
		p := g
		if pr, ok := raw[primary]; ok {
			p = pr
		}
		nature := primaryNature[primary]
		if nature == "" {
			if p.rev != "" {
				if isYes(p.rev) {
					nature = map[bool]string{true: "Expense", false: "Income"}[isYes(p.pos)]
				} else {
					nature = map[bool]string{true: "Asset", false: "Liability"}[isYes(p.pos)]
				}
			} else {
				nature = "Other"
			}
		}
		gp := p.gp
		if gp == "" {
			gp = g.gp
		}
		if gp == "" {
			switch primary {
			case "Sales Accounts", "Purchase Accounts", "Direct Incomes", "Direct Expenses":
				gp = "Yes"
			default:
				gp = "No"
			}
		}
		if isYes(gp) {
			gp = "Yes"
		} else {
			gp = "No"
		}
		rev := make([]string, len(chain))
		for i := range chain {
			rev[i] = chain[len(chain)-1-i]
		}
		info[name] = &groupInfo{g.parent, primary, reserved, nature, gp, strings.Join(rev, " > "), len(chain)}
	}
	return info, nil
}

type vchState struct {
	comp                          string
	base                          map[string]string
	vouchers, ledger, cost, bills []Row
	moves                         []Row
	seen                          map[string]bool
	skipped, unbalanced           int
}

func (t *Tally) addVoucher(v *Node, fd, td time.Time, S *vchState) bool {
	d := TDate(v.Txt("DATE"))
	if d == nil || d.Before(fd) || d.After(td) {
		return false
	}
	vtype := v.Txt("VOUCHERTYPENAME")
	if vtype == "" {
		vtype = v.Attr["VCHTYPE"]
	}
	vno := v.Txt("VOUCHERNUMBER")
	key := v.Txt("GUID")
	if key == "" {
		key = v.Attr["REMOTEID"]
	}
	if key == "" {
		key = v.Txt("MASTERID")
	}
	if key == "" {
		key = fmt.Sprintf("%s|%s|%s|%d", iso(d), vtype, vno, len(S.seen))
	}
	if S.seen[key] {
		return true
	}
	S.seen[key] = true
	if isYes(v.Txt("ISCANCELLED")) || isYes(v.Txt("ISOPTIONAL")) {
		S.skipped++
		return true
	}
	comp := S.comp
	base := S.base[vtype]
	if base == "" {
		base = vtype
	}
	party := v.Txt("PARTYLEDGERNAME")
	ds := iso(d)
	type ent struct {
		name string
		amt  float64
		node *Node
	}
	led := v.Children("ALLLEDGERENTRIES.LIST")
	if len(led) == 0 {
		led = v.Children("LEDGERENTRIES.LIST")
	}
	var entries []ent
	total := 0.0
	for _, e := range led {
		if n := e.Txt("LEDGERNAME"); n != "" {
			a := Num(e.Txt("AMOUNT"))
			entries = append(entries, ent{n, a, e})
			total += a
		}
	}
	inv := v.Children("ALLINVENTORYENTRIES.LIST")
	if len(inv) == 0 {
		inv = v.Children("INVENTORYENTRIES.LIST")
	}
	if math.Abs(total) > 0.01 {
		var alloc []ent
		asum := 0.0
		for _, i := range inv {
			for _, al := range i.Children("ACCOUNTINGALLOCATIONS.LIST") {
				if n := al.Txt("LEDGERNAME"); n != "" {
					a := Num(al.Txt("AMOUNT"))
					alloc = append(alloc, ent{n, a, al})
					asum += a
				}
			}
		}
		if len(alloc) > 0 && math.Abs(total+asum) < math.Abs(total) {
			entries = append(entries, alloc...)
			total += asum
		}
		if math.Abs(total) > 0.01 {
			S.unbalanced++
		}
	}
	debitTotal := 0.0
	for i, en := range entries {
		lineNo := i + 1
		dr, cr := 0.0, 0.0
		if en.amt < 0 {
			dr = -en.amt
		} else {
			cr = en.amt
		}
		debitTotal += dr
		S.ledger = append(S.ledger, Row{"Company": comp, "VoucherKey": key, "Date": ds, "VoucherType": vtype, "BaseType": base,
			"VoucherNumber": vno, "PartyLedger": party, "LedgerKey": comp + "|" + en.name, "LedgerName": en.name,
			"Debit": r2(dr), "Credit": r2(cr), "Amount": r2(-en.amt), "LineNo": lineNo})
		// cost centres
		cats := en.node.Children("CATEGORYALLOCATIONS.LIST")
		for _, c := range cats {
			cat := c.Txt("CATEGORY")
			for _, cc := range c.Children("COSTCENTREALLOCATIONS.LIST") {
				if n := cc.Txt("NAME"); n != "" {
					S.cost = append(S.cost, Row{"Company": comp, "VoucherKey": key, "Date": ds, "LineNo": lineNo, "LedgerName": en.name,
						"CostCategory": cat, "CostCentre": n, "Amount": r2(-Num(cc.Txt("AMOUNT")))})
				}
			}
		}
		if len(cats) == 0 {
			for _, cc := range en.node.Children("COSTCENTREALLOCATIONS.LIST") {
				if n := cc.Txt("NAME"); n != "" {
					S.cost = append(S.cost, Row{"Company": comp, "VoucherKey": key, "Date": ds, "LineNo": lineNo, "LedgerName": en.name,
						"CostCategory": "", "CostCentre": n, "Amount": r2(-Num(cc.Txt("AMOUNT")))})
				}
			}
		}
		for _, b := range en.node.Children("BILLALLOCATIONS.LIST") {
			bn, bt := b.Txt("NAME"), b.Txt("BILLTYPE")
			if bn == "" && bt == "" {
				continue
			}
			S.bills = append(S.bills, Row{"Company": comp, "VoucherKey": key, "Date": ds, "LineNo": lineNo, "LedgerName": en.name,
				"BillName": bn, "BillType": bt, "Amount": r2(-Num(b.Txt("AMOUNT")))})
		}
	}
	if base == "Sales" || base == "Purchase" {
		for _, i := range inv {
			it := strings.TrimSpace(i.Txt("STOCKITEMNAME"))
			if it == "" {
				continue
			}
			q := i.Txt("BILLEDQTY")
			if strings.TrimSpace(q) == "" {
				q = i.Txt("ACTUALQTY")
			}
			qty, amt := math.Abs(Num(q)), math.Abs(Num(i.Txt("AMOUNT")))
			if qty == 0 && amt == 0 {
				continue
			}
			S.moves = append(S.moves, Row{"Company": comp, "Date": ds, "BaseType": base, "Item": it, "Qty": r2(qty), "Amount": r2(amt)})
		}
	}
	nar := v.Txt("NARRATION")
	if len([]rune(nar)) > 500 {
		nar = string([]rune(nar)[:500])
	}
	S.vouchers = append(S.vouchers, Row{"Company": comp, "VoucherKey": key, "Date": ds, "VoucherType": vtype, "BaseType": base,
		"VoucherNumber": vno, "Reference": v.Txt("REFERENCE"), "PartyLedger": party, "Narration": nar, "Amount": r2(debitTotal)})
	return true
}

var vchFetch = []string{"GUID", "MasterID", "Date", "VoucherTypeName", "VoucherNumber", "Reference",
	"PartyLedgerName", "Narration", "IsCancelled", "IsOptional", "AllLedgerEntries", "AllInventoryEntries"}

func (t *Tally) vouchers(comp string, fd, td time.Time, base map[string]string, chunk bool, logf func(string, ...any)) (*vchState, error) {
	S := &vchState{comp: comp, base: base, seen: map[string]bool{}}
	type rng struct{ a, b time.Time }
	var chunks []rng
	if chunk {
		cur := fd
		for !cur.After(td) {
			nxt := time.Date(cur.Year(), cur.Month(), 1, 0, 0, 0, 0, time.Local).AddDate(0, 1, 0)
			end := nxt.AddDate(0, 0, -1)
			if end.After(td) {
				end = td
			}
			chunks = append(chunks, rng{cur, end})
			cur = nxt
		}
	} else {
		chunks = []rng{{fd, td}}
	}
	for idx, ch := range chunks {
		a, b := ch.a, ch.b
		doc, err := t.post(collectionXML("TDVouchers", "Voucher", vchFetch, comp, &a, &b), 2)
		if err != nil {
			return nil, err
		}
		got, outside := 0, 0
		for _, v := range objects(doc, "VOUCHER") {
			if t.addVoucher(v, a, b, S) {
				got++
			} else {
				outside++
			}
		}
		if chunk && idx == 0 && outside > got && outside > 50 {
			logf("Tally ignored the monthly range; reading the whole period in one go")
			return t.vouchers(comp, fd, td, base, false, logf)
		}
		logf("%s to %s: %d vouchers", iso(&a), iso(&b), got)
	}
	return S, nil
}

// Extract reads everything for one company and writes the CSV tables into dir.
func (t *Tally) Extract(company string, dir string, logf func(string, ...any)) (int, error) {
	comps, err := t.Companies()
	if err != nil {
		return 0, err
	}
	if len(comps) == 0 {
		return 0, &TallyError{"Tally answered, but no company is open. Open your company in Tally."}
	}
	var info *CompanyInfo
	if company == "" && len(comps) == 1 {
		info = &comps[0]
	}
	for i := range comps {
		if comps[i].Name == company {
			info = &comps[i]
		}
	}
	if info == nil {
		names := []string{}
		for _, c := range comps {
			names = append(names, c.Name)
		}
		return 0, &TallyError{"The company \"" + company + "\" is not open in Tally. Open in Tally now: " + strings.Join(names, " | ") + ". Open the company in Tally, or choose another company under Settings > Tally connection."}
	}
	comp := info.Name
	now := time.Now()
	td := time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, time.Local)
	fd := time.Date(td.Year()-1, 4, 1, 0, 0, 0, 0, time.Local)
	if b := TDate(info.Books); b != nil && b.Before(td) {
		fd = *b
	}
	logf("Company: %s  Period: %s to %s", comp, iso(&fd), iso(&td))
	T := map[string][]Row{}
	groups, err := t.groups(comp, &fd, &td)
	if err != nil {
		return 0, err
	}
	gnames := make([]string, 0, len(groups))
	for k := range groups {
		gnames = append(gnames, k)
	}
	sort.Strings(gnames)
	for _, name := range gnames {
		g := groups[name]
		pg := g.parent
		if pg == "" {
			pg = "Primary"
		}
		T["Groups"] = append(T["Groups"], Row{"Company": comp, "GroupName": name, "ParentGroup": pg, "PrimaryGroup": g.primary,
			"ReservedGroup": g.reserved, "Nature": g.nature, "AffectsGrossProfit": g.gp, "GroupPath": g.path, "Level": g.level})
	}
	// ledgers
	doc, err := t.post(collectionXML("TDLedgers", "Ledger", []string{"Name", "Parent", "OpeningBalance", "ClosingBalance", "PartyGSTIN", "LedStateName"}, comp, &fd, &td), 1)
	if err != nil {
		return 0, err
	}
	for _, l := range objects(doc, "LEDGER") {
		name := objName(l)
		parent := cleanParent(l.Txt("PARENT"))
		gc, ok := groups[parent]
		if !ok {
			p := parent
			if p == "" {
				p = "Primary"
			}
			gc = &groupInfo{primary: p, reserved: p, nature: "Other", gp: "No", path: p}
		}
		pg := parent
		if pg == "" {
			pg = "Primary"
		}
		T["Ledgers"] = append(T["Ledgers"], Row{"Company": comp, "LedgerKey": comp + "|" + name, "LedgerName": name, "ParentGroup": pg,
			"PrimaryGroup": gc.primary, "ReservedGroup": gc.reserved, "Nature": gc.nature, "AffectsGrossProfit": gc.gp, "GroupPath": gc.path,
			"GSTIN": l.Txt("PARTYGSTIN"), "State": l.Txt("LEDSTATENAME"),
			"OpeningBalance": r2(-Num(l.Txt("OPENINGBALANCE"))), "ClosingBalance": r2(-Num(l.Txt("CLOSINGBALANCE")))})
	}
	// MSME (Udyam) number and PAN of each ledger. Best effort: the tag names differ between Tally versions, so every tag that mentions MSME or UDYAM is read.
	if md, merr := t.post(collectionXML("TDLedMSME", "Ledger", []string{"Name", "MSMERegNumber", "MSMEUdyamNumber", "UdyamRegNo", "MSMEREGNO", "MSMEActivityType", "MSMEType", "IncomeTaxNumber", "PANITNo"}, comp, nil, nil), 1); merr == nil {
		mm, pp, nfound := map[string]string{}, map[string]string{}, 0
		for _, l := range objects(md, "LEDGER") {
			nm := objName(l)
			for _, k := range l.Kids {
				u := strings.ToUpper(k.Name)
				v := strings.TrimSpace(wsRe.ReplaceAllString(k.InnerText(), " "))
				if v == "" || v == "Not Applicable" {
					continue
				}
				if (strings.Contains(u, "MSME") || strings.Contains(u, "UDYAM")) && !strings.Contains(u, "TYPE") && !strings.Contains(u, "ACTIVITY") && mm[nm] == "" {
					mm[nm] = v
				}
				if (u == "INCOMETAXNUMBER" || u == "PANITNO") && pp[nm] == "" {
					pp[nm] = v
				}
			}
		}
		for _, r := range T["Ledgers"] {
			n, _ := r["LedgerName"].(string)
			if v := mm[n]; v != "" {
				r["MSME"] = v
				nfound++
			}
			if v := pp[n]; v != "" {
				r["PAN"] = v
			}
		}
		logf("MSME / Udyam numbers found in Tally: %d", nfound)
	} else {
		logf("Could not read MSME numbers from Tally (%v); they can be entered on the Input sheet", merr)
	}
	// voucher types
	doc, err = t.post(collectionXML("TDVchTypes", "Voucher Type", []string{"Name", "Parent"}, comp, nil, nil), 1)
	if err != nil {
		return 0, err
	}
	vp := map[string]string{}
	for _, v := range objects(doc, "VOUCHERTYPE") {
		vp[objName(v)] = cleanParent(v.Txt("PARENT"))
	}
	p2 := map[string]string{}
	for k, v := range vp {
		if v == k {
			p2[k] = ""
		} else {
			p2[k] = v
		}
	}
	base := map[string]string{}
	for name := range vp {
		ch := walkUp(name, p2)
		base[name] = ch[len(ch)-1]
		T["VoucherTypes"] = append(T["VoucherTypes"], Row{"Company": comp, "VoucherType": name, "ParentType": vp[name], "BaseType": base[name]})
	}
	// cost centres (optional)
	if doc, err := t.post(collectionXML("TDCostCentres", "Cost Centre", []string{"Name", "Parent", "Category"}, comp, nil, nil), 0); err == nil {
		for _, c := range objects(doc, "COSTCENTRE") {
			T["CostCentres"] = append(T["CostCentres"], Row{"Company": comp, "CostCentre": objName(c), "ParentCentre": cleanParent(c.Txt("PARENT")), "Category": c.Txt("CATEGORY")})
		}
	}
	// stock value from inventory (companies that keep items, with accounts integrated)
	// stock: balances of Stock-in-Hand ledgers (this is what Tally's P&L uses); if those are
	// all zero, the value of stock items
	T["Stock"] = t.ledgerStockValues(comp, fd, td, T["Ledgers"], logf)
	if stockZero(T["Stock"]) {
		T["Stock"] = t.stockValues(comp, fd, td, info.Books, logf)
	}
	logf("Reading vouchers month by month")
	S, err := t.vouchers(comp, fd, td, base, true, logf)
	if err != nil {
		return 0, err
	}
	T["Vouchers"], T["LedgerEntries"], T["CostAllocations"], T["BillAllocations"] = S.vouchers, S.ledger, S.cost, S.bills
	T["StockMoves"] = S.moves
	T["StockItems"] = t.stockItemRows(comp, fd, td, logf)
	T["Company"] = []Row{{"Company": comp, "FromDate": iso(&fd), "ToDate": iso(&td), "BooksFrom": info.Books,
		"ExtractedAt": time.Now().Format("2006-01-02 15:04"), "Vouchers": len(S.vouchers)}}
	if S.unbalanced > 0 {
		logf("Note: %d vouchers did not balance Dr=Cr", S.unbalanced)
	}
	// write atomically: into a temp folder, then swap
	tmp := dir + ".new"
	os.RemoveAll(tmp)
	if err := os.MkdirAll(tmp, 0755); err != nil {
		return 0, err
	}
	for _, name := range tableOrder {
		if err := writeCSV(filepath.Join(tmp, name+".csv"), Columns[name], T[name]); err != nil {
			return 0, err
		}
	}
	// replace file by file (a folder in use cannot be renamed on Windows)
	if err := os.MkdirAll(dir, 0755); err != nil {
		return 0, err
	}
	for _, name := range tableOrder {
		var err error
		for try := 0; try < 10; try++ {
			if err = os.Rename(filepath.Join(tmp, name+".csv"), filepath.Join(dir, name+".csv")); err == nil {
				break
			}
			time.Sleep(300 * time.Millisecond)
		}
		if err != nil {
			return 0, fmt.Errorf("could not save %s.csv (is it open in Excel?): %v", name, err)
		}
	}
	os.RemoveAll(tmp)
	return len(S.vouchers), nil
}

func fmtNum(v float64) string {
	v = r2(v)
	if v == 0 {
		return "0"
	}
	return strconv.FormatFloat(v, 'f', -1, 64)
}

func writeCSV(path string, cols []string, rows []Row) error {
	var buf bytes.Buffer
	buf.Write([]byte{0xEF, 0xBB, 0xBF})
	w := csv.NewWriter(&buf)
	w.UseCRLF = true
	w.Write(cols)
	rec := make([]string, len(cols))
	for _, r := range rows {
		for i, c := range cols {
			switch x := r[c].(type) {
			case nil:
				rec[i] = ""
			case float64:
				rec[i] = fmtNum(x)
			case int:
				rec[i] = strconv.Itoa(x)
			case string:
				rec[i] = x
			default:
				rec[i] = fmt.Sprint(x)
			}
		}
		w.Write(rec)
	}
	w.Flush()
	return os.WriteFile(path, buf.Bytes(), 0644)
}

// stockSum returns the total stock value (debit positive) of all stock items for a period.
func (t *Tally) stockSum(comp string, from, to time.Time, field string) (float64, int, error) {
	doc, err := t.post(collectionXML("TDStock", "Stock Item", []string{"Name", field}, comp, &from, &to), 0)
	if err != nil {
		return 0, 0, err
	}
	tot, n := 0.0, 0
	tag := strings.ToUpper(field)
	for _, it := range objects(doc, "STOCKITEM") {
		v := it.Txt(tag)
		if strings.TrimSpace(v) == "" {
			continue
		}
		tot += Num(v)
		n++
	}
	if tot < 0 {
		tot = -tot
	}
	return r2(tot), n, nil
}

// stockValues: opening value at the start, then closing value at every month end and today.
func (t *Tally) stockValues(comp string, fd, td time.Time, books string, logf func(string, ...any)) []Row {
	var out []Row
	open := fd.AddDate(0, 0, -1)
	var ov float64
	var n int
	var err error
	if b := TDate(books); b != nil && !fd.After(*b) {
		ov, n, err = t.stockSum(comp, fd, fd, "OpeningValue")
	} else {
		ov, n, err = t.stockSum(comp, fd, open, "ClosingValue")
		if err == nil && n == 0 {
			ov, n, err = t.stockSum(comp, fd, fd, "OpeningValue")
		}
	}
	if err != nil {
		logf("Stock items could not be read (%v) - stock taken from Stock-in-Hand ledgers", err)
		return nil
	}
	cnt, _ := t.stockCount(comp)
	if cnt == 0 {
		return nil
	}
	out = append(out, Row{"Company": comp, "Date": iso(&open), "Value": ov, "Items": n})
	logf("Reading stock values (%d items)", cnt)
	for m := time.Date(fd.Year(), fd.Month()+1, 1, 0, 0, 0, 0, time.Local).AddDate(0, 0, -1); ; m = time.Date(m.Year(), m.Month()+2, 1, 0, 0, 0, 0, time.Local).AddDate(0, 0, -1) {
		d := m
		if d.After(td) {
			d = td
		}
		v, k, err := t.stockSum(comp, fd, d, "ClosingValue")
		if err == nil {
			out = append(out, Row{"Company": comp, "Date": iso(&d), "Value": v, "Items": k})
		}
		if !d.Before(td) {
			break
		}
	}
	return out
}

func (t *Tally) stockCount(comp string) (int, error) {
	doc, err := t.post(collectionXML("TDStockN", "Stock Item", []string{"Name"}, comp, nil, nil), 0)
	if err != nil {
		return 0, err
	}
	return len(objects(doc, "STOCKITEM")), nil
}

func stockZero(rows []Row) bool {
	for _, r := range rows {
		if v, ok := r["Value"].(float64); ok && math.Abs(v) > 0.5 {
			return false
		}
	}
	return true
}

// ledgerStockValues: opening and month-end closing balances of ledgers under Stock-in-Hand.
func (t *Tally) ledgerStockValues(comp string, fd, td time.Time, ledgers []Row, logf func(string, ...any)) []Row {
	names := map[string]bool{}
	open := 0.0
	for _, l := range ledgers {
		path := strings.ToLower(fmt.Sprint(l["GroupPath"]) + ">" + fmt.Sprint(l["ParentGroup"]) + ">" + fmt.Sprint(l["ReservedGroup"]))
		if strings.Contains(path, "stock-in-hand") || strings.Contains(path, "stock in hand") {
			names[fmt.Sprint(l["LedgerName"])] = true
			if v, ok := l["OpeningBalance"].(float64); ok {
				open += v
			}
		}
	}
	if len(names) == 0 {
		return nil
	}
	logf("Reading closing stock of %d Stock-in-Hand ledgers", len(names))
	od := fd.AddDate(0, 0, -1)
	out := []Row{{"Company": comp, "Date": iso(&od), "Value": r2(open), "Items": len(names)}}
	for m := time.Date(fd.Year(), fd.Month()+1, 1, 0, 0, 0, 0, time.Local).AddDate(0, 0, -1); ; m = time.Date(m.Year(), m.Month()+2, 1, 0, 0, 0, 0, time.Local).AddDate(0, 0, -1) {
		d := m
		if d.After(td) {
			d = td
		}
		doc, err := t.post(collectionXML("TDStockL", "Ledger", []string{"Name", "Parent", "ClosingBalance"}, comp, &fd, &d), 0)
		if err == nil {
			v, k := 0.0, 0
			for _, l := range objects(doc, "LEDGER") {
				if names[objName(l)] {
					v += -Num(l.Txt("CLOSINGBALANCE"))
					k++
				}
			}
			out = append(out, Row{"Company": comp, "Date": iso(&d), "Value": r2(v), "Items": k})
		}
		if !d.Before(td) {
			break
		}
	}
	return out
}

// stockItemRows reads item-wise closing quantity and value at every month end (the last three when there are very many items).
func (t *Tally) stockItemRows(comp string, fd, td time.Time, logf func(string, ...any)) []Row {
	var out []Row
	cnt, _ := t.stockCount(comp)
	if cnt == 0 {
		return nil
	}
	var dates []time.Time
	for m := time.Date(fd.Year(), fd.Month()+1, 1, 0, 0, 0, 0, time.Local).AddDate(0, 0, -1); ; m = time.Date(m.Year(), m.Month()+2, 1, 0, 0, 0, 0, time.Local).AddDate(0, 0, -1) {
		d := m
		if d.After(td) {
			d = td
		}
		dates = append(dates, d)
		if !d.Before(td) {
			break
		}
	}
	if cnt > 1500 && len(dates) > 3 {
		dates = dates[len(dates)-3:]
	}
	logf("Reading item-wise stock (%d items, %d dates)", cnt, len(dates))
	for _, d := range dates {
		d := d
		doc, err := t.post(collectionXML("TDStockI", "Stock Item", []string{"Name", "Parent", "Category", "BaseUnits", "ClosingBalance", "ClosingValue"}, comp, &fd, &d), 0)
		if err != nil {
			logf("Item-wise stock could not be read (%v)", err)
			return out
		}
		for _, it := range objects(doc, "STOCKITEM") {
			q, v := math.Abs(Num(it.Txt("CLOSINGBALANCE"))), math.Abs(Num(it.Txt("CLOSINGVALUE")))
			if q == 0 && v == 0 {
				continue
			}
			out = append(out, Row{"Company": comp, "Date": iso(&d), "Item": objName(it), "Parent": cleanParent(it.Txt("PARENT")), "Category": it.Txt("CATEGORY"),
				"Unit": strings.TrimSpace(it.Txt("BASEUNITS")), "Qty": r2(q), "Value": r2(v)})
		}
	}
	return out
}
