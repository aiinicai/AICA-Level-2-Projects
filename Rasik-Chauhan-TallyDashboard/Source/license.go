package main

// Licence: a key issued from the vendor's Google Sheet (through a Google Apps Script web app).
// * Activation needs the internet once; it binds the key to this computer and starts a
//   365-day period from the installation (activation) date.
// * After that the software works offline until the end date, then stops.
// * Renewal: a new key from the sheet extends the period by another 365 days.
// * Replies from the sheet are signed (HMAC-SHA256) so they cannot be faked; the local
//   licence file is encrypted and tied to this computer; turning the PC clock back is detected.

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

// Shared with the Google Apps Script (LicenceServer.gs). Keep it private.
const licSecret = "REPLACE-WITH-YOUR-OWN-LONG-RANDOM-SECRET"

// The licence-server address is stored in this fixed slot so it can be set in a finished
// exe without rebuilding it:  TallyDashboard.exe --set-licence-url <url>
var licURLSlot = "@@LICURL@@                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    "

const licURLMarker = "@@LICURL@@"

func licenceURL() string {
	if v := os.Getenv("TALLYDASH_LICURL"); v != "" {
		return v
	}
	return strings.TrimSpace(licURLSlot[len(licURLMarker):])
}

type Licence struct {
	Key        string `json:"key"`
	Machine    string `json:"machine"`
	Company    string `json:"company"` // Tally company this key is linked to
	Customer   string `json:"customer"`
	Activated  string `json:"activated"` // installation / activation date
	ValidTill  string `json:"validTill"` // last day the software works for this company (inclusive)
	Days       int    `json:"days"`
	Status     string `json:"status"`   // Active / Blocked
	LastSeen   string `json:"lastSeen"` // latest date-time ever seen (clock-back guard)
	LastOnline string `json:"lastOnline"`
	V          int    `json:"v"`
}

type LicState struct {
	ID         string `json:"id"`
	Company    string `json:"company"`
	State      string `json:"state"` // none | valid | expired | blocked | clock | noserver
	Message    string `json:"message"`
	Customer   string `json:"customer"`
	Key        string `json:"key"`
	Machine    string `json:"machine"`
	Activated  string `json:"activated"`
	ValidTill  string `json:"validTill"`
	DaysLeft   int    `json:"daysLeft"`
	LastOnline string `json:"lastOnline"`
	Server     bool   `json:"server"`
}

// openEdition: no licence key is needed; every company opens directly.
const openEdition = true

var licMu sync.Mutex

// companyID: a short stable id for a Tally company name.
func companyID(name string) string {
	h := sha256.Sum256([]byte(normCompany(name)))
	return hex.EncodeToString(h[:6])
}
func normCompany(s string) string { return strings.ToUpper(strings.Join(strings.Fields(s), " ")) }

func licFile(id string) string { return filepath.Join(dataDir, "licences", id+".dat") }

func licAEAD(machine, id string) cipher.AEAD {
	k := sha256.Sum256([]byte(licSecret + "|" + machine + "|" + id + "|tallydash-local"))
	b, _ := aes.NewCipher(k[:])
	g, _ := cipher.NewGCM(b)
	return g
}

func sealLicence(l *Licence, id string) string {
	js, _ := json.Marshal(l)
	g := licAEAD(l.Machine, id)
	nonce := make([]byte, g.NonceSize())
	io.ReadFull(rand.Reader, nonce)
	return base64.StdEncoding.EncodeToString(g.Seal(nonce, nonce, js, nil))
}

func openLicence(s, machine, id string) *Licence {
	raw, err := base64.StdEncoding.DecodeString(strings.TrimSpace(s))
	if err != nil {
		return nil
	}
	g := licAEAD(machine, id)
	if len(raw) < g.NonceSize() {
		return nil
	}
	js, err := g.Open(nil, raw[:g.NonceSize()], raw[g.NonceSize():], nil)
	if err != nil {
		return nil
	}
	var l Licence
	if json.Unmarshal(js, &l) != nil || l.Machine != machine || companyID(l.Company) != id {
		return nil
	}
	return &l
}

func loadLicence(id string) *Licence {
	m := machineID()
	var best *Licence
	if b, err := os.ReadFile(licFile(id)); err == nil {
		best = openLicence(string(b), m, id)
	}
	if s := regGetLicence("L_" + id); s != "" {
		if l := openLicence(s, m, id); l != nil {
			if best == nil || l.LastOnline > best.LastOnline {
				if best != nil && best.LastSeen > l.LastSeen {
					l.LastSeen = best.LastSeen
				}
				best = l
			} else if l.LastSeen > best.LastSeen {
				best.LastSeen = l.LastSeen
			}
		}
	}
	return best
}

func saveLicence(l *Licence) {
	id := companyID(l.Company)
	s := sealLicence(l, id)
	os.MkdirAll(filepath.Join(dataDir, "licences"), 0755)
	os.WriteFile(licFile(id), []byte(s), 0644)
	regSetLicence("L_"+id, s)
}

func today() string    { return time.Now().Format("2006-01-02") }
func nowStamp() string { return time.Now().Format("2006-01-02 15:04:05") }

func daysBetween(a, b string) int {
	ta, e1 := time.ParseInLocation("2006-01-02", a, time.Local)
	tb, e2 := time.ParseInLocation("2006-01-02", b, time.Local)
	if e1 != nil || e2 != nil {
		return 0
	}
	return int(tb.Sub(ta).Hours()/24 + 0.5)
}

// licenceState works fully offline.
func licenceState(company string) LicState {
	if openEdition {
		return LicState{ID: companyID(company), Company: company, Machine: machineID(), State: "valid", ValidTill: "2099-12-31", DaysLeft: 99999}
	}
	licMu.Lock()
	defer licMu.Unlock()
	id := companyID(company)
	st := LicState{ID: id, Company: company, Machine: machineID(), Server: licenceURL() != ""}
	l := loadLicence(id)
	if l == nil {
		st.State = "none"
		st.Message = "No licence key has been activated for this company."
		if !st.Server {
			st.State = "noserver"
			st.Message = "The licence server address has not been set in this program. Contact your software provider."
		}
		return st
	}
	st.Company, st.Customer, st.Key, st.Activated, st.ValidTill, st.LastOnline = l.Company, l.Customer, maskKey(l.Key), l.Activated, l.ValidTill, l.LastOnline
	now := nowStamp()
	if l.LastSeen != "" && now < l.LastSeen {
		ls, _ := time.ParseInLocation("2006-01-02 15:04:05", l.LastSeen, time.Local)
		if time.Since(ls) < -26*time.Hour {
			st.State = "clock"
			st.Message = "The computer's date is earlier than the last time this software was used (" + l.LastSeen[:10] + "). Correct the date, or connect to the internet and click 'Verify online'."
			return st
		}
	}
	if now > l.LastSeen {
		l.LastSeen = now
		saveLicence(l)
	}
	eff := today()
	if l.LastSeen[:10] > eff {
		eff = l.LastSeen[:10]
	}
	if l.Status == "Blocked" {
		st.State = "blocked"
		st.Message = "The licence for this company has been blocked by the software provider."
		return st
	}
	st.DaysLeft = daysBetween(eff, l.ValidTill) + 1
	if eff > l.ValidTill {
		st.State = "expired"
		st.DaysLeft = 0
		st.Message = "The licence for this company ended on " + l.ValidTill + ". Enter a renewal key to continue."
		return st
	}
	st.State = "valid"
	return st
}

func maskKey(k string) string {
	r := []rune(k)
	if len(r) <= 6 {
		return k
	}
	return strings.Repeat("•", len(r)-6) + string(r[len(r)-6:])
}

// ---------------------------------------------------------------- online calls
type serverReply struct {
	OK         bool   `json:"ok"`
	Code       string `json:"code"`
	Message    string `json:"message"`
	Key        string `json:"key"`
	Machine    string `json:"machine"`
	Company    string `json:"company"`
	ValidTill  string `json:"validTill"`
	Activated  string `json:"activated"`
	Days       int    `json:"days"`
	Status     string `json:"status"`
	Customer   string `json:"customer"`
	ServerDate string `json:"serverDate"`
	Nonce      string `json:"nonce"`
	Sig        string `json:"sig"`
}

func callServer(action, key, company string, timeout time.Duration) (*serverReply, error) {
	u := licenceURL()
	if u == "" {
		return nil, errors.New("licence server address not set in this program")
	}
	nb := make([]byte, 12)
	io.ReadFull(rand.Reader, nb)
	nonce := hex.EncodeToString(nb)
	company = strings.TrimSpace(company)
	q := url.Values{"action": {action}, "key": {strings.ToUpper(strings.TrimSpace(key))}, "machine": {machineID()}, "company": {company}, "nonce": {nonce}, "v": {appVersion}, "pc": {hostName()}}
	sep := "?"
	if strings.Contains(u, "?") {
		sep = "&"
	}
	c := &http.Client{Timeout: timeout}
	resp, err := c.Get(u + sep + q.Encode())
	if err != nil {
		return nil, errors.New("could not reach the licence server - check the internet connection")
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	var r serverReply
	if err := json.Unmarshal(body, &r); err != nil {
		return nil, errors.New("the licence server gave an unexpected reply (is the Apps Script deployed as a Web app for 'Anyone'?)")
	}
	okS := "false"
	if r.OK {
		okS = "true"
	}
	msg := strings.Join([]string{okS, r.Code, r.Key, r.Machine, r.Company, r.ValidTill, r.Status, r.ServerDate, r.Nonce}, "|")
	mac := hmac.New(sha256.New, []byte(licSecret))
	mac.Write([]byte(msg))
	if !hmac.Equal([]byte(hex.EncodeToString(mac.Sum(nil))), []byte(strings.ToLower(r.Sig))) || r.Nonce != nonce {
		return nil, errors.New("the licence server reply could not be verified")
	}
	if r.OK && (r.Machine != machineID() || normCompany(r.Company) != normCompany(company)) {
		return nil, errors.New("the licence server reply was for another computer or company")
	}
	return &r, nil
}

// applyReply stores a verified successful reply for one company.
func applyReply(r *serverReply, key, company string) {
	id := companyID(company)
	l := loadLicence(id)
	if l == nil {
		l = &Licence{Machine: machineID(), Company: company, V: 2}
	}
	l.Company = company
	l.Key = strings.ToUpper(strings.TrimSpace(key))
	if r.Customer != "" {
		l.Customer = r.Customer
	}
	if r.Activated != "" && (l.Activated == "" || r.Activated < l.Activated) {
		l.Activated = r.Activated
	}
	if l.Activated == "" {
		l.Activated = today()
	}
	if r.Days > 0 {
		l.Days = r.Days
	}
	l.ValidTill = r.ValidTill
	l.Status = r.Status
	if l.Status == "" {
		l.Status = "Active"
	}
	l.LastOnline = nowStamp()
	if r.ServerDate != "" {
		l.LastSeen = r.ServerDate + " 00:00:00"
		if nowStamp() > l.LastSeen && nowStamp()[:10] <= r.ServerDate {
			l.LastSeen = nowStamp()
		}
	}
	saveLicence(l)
}

// licActivate: action "activate" (first key of a company) or "renew".
func licActivate(key, action, company string) (LicState, error) {
	key = strings.TrimSpace(key)
	if key == "" {
		return licenceState(company), errors.New("enter the licence key")
	}
	if strings.TrimSpace(company) == "" {
		return licenceState(company), errors.New("choose the Tally company first")
	}
	r, err := callServer(action, key, company, 25*time.Second)
	if err != nil {
		return licenceState(company), err
	}
	if !r.OK {
		m := r.Message
		if m == "" {
			m = "The key was not accepted (" + r.Code + ")."
		}
		return licenceState(company), errors.New(m)
	}
	licMu.Lock()
	applyReply(r, key, company)
	licMu.Unlock()
	return licenceState(company), nil
}

// licCheckOnline refreshes one company's licence from the sheet when the internet is available.
// It never stops a valid copy because of a network problem.
func licCheckOnline(company string, timeout time.Duration) (LicState, error) {
	l := loadLicence(companyID(company))
	if l == nil {
		return licenceState(company), errors.New("not activated")
	}
	r, err := callServer("check", l.Key, l.Company, timeout)
	if err != nil {
		return licenceState(company), err
	}
	licMu.Lock()
	if r.OK {
		applyReply(r, l.Key, l.Company)
	} else if r.Code == "blocked" || r.Code == "invalid" || r.Code == "other_machine" || r.Code == "other_company" {
		l.Status = "Blocked"
		l.LastOnline = nowStamp()
		saveLicence(l)
	}
	licMu.Unlock()
	st := licenceState(company)
	if !r.OK && r.Message != "" {
		return st, errors.New(r.Message)
	}
	return st, nil
}

func licLoop() {
	if openEdition {
		return
	}
	time.Sleep(3 * time.Second)
	for {
		for _, c := range listCompanies() {
			licCheckOnline(c.Name, 15*time.Second)
		}
		time.Sleep(6 * time.Hour)
	}
}

// ---------------------------------------------------------------- vendor tool
// --set-licence-url <url>: writes a copy of this exe with the licence server address filled in.
func setLicenceURL(u, target string) error {
	u = strings.TrimSpace(u)
	if !strings.HasPrefix(u, "https://") {
		return errors.New("the address must start with https://")
	}
	if len(u) > len(licURLSlot)-len(licURLMarker) {
		return errors.New("address too long")
	}
	self, err := os.Executable()
	if err != nil {
		return err
	}
	if target != "" {
		self, _ = filepath.Abs(target)
	}
	b, err := os.ReadFile(self)
	if err != nil {
		return err
	}
	needle := []byte(licURLSlot)
	idx := indexAll(b, needle)
	if len(idx) == 0 {
		// already set: find marker followed by an address
		idx = indexAll(b, []byte(licURLMarker+"https://"))
		if len(idx) != 1 {
			return fmt.Errorf("licence slot not found (%d)", len(idx))
		}
	}
	if len(idx) != 1 {
		return fmt.Errorf("licence slot found %d times", len(idx))
	}
	slot := []byte(licURLMarker + u + strings.Repeat(" ", len(licURLSlot)-len(licURLMarker)-len(u)))
	copy(b[idx[0]:], slot)
	ext := filepath.Ext(self)
	out := strings.TrimSuffix(self, ext) + "_ready" + ext
	return os.WriteFile(out, b, 0755)
}

func indexAll(b, n []byte) []int {
	var out []int
	for i := 0; ; {
		j := strings.Index(string(b[i:]), string(n))
		if j < 0 {
			return out
		}
		out = append(out, i+j)
		i += j + 1
	}
}
