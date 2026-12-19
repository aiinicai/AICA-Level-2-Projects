//go:build demo

package main

// Demo build: runs a built-in licence server inside the program so the full
// key flow can be shown without the Google Sheet. Any key starting DEMO- works
// for 30 days. Data is kept apart in %LOCALAPPDATA%\TallyDashboardDemo.


import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

func init() {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return
	}
	mux := http.NewServeMux()
	mux.HandleFunc("/", demoLic)
	go http.Serve(ln, mux)
	os.Setenv("TALLYDASH_LICURL", "http://"+ln.Addr().String()+"/exec")
	if os.Getenv("TALLYDASH_DATA") == "" {
		b := os.Getenv("LOCALAPPDATA")
		if b == "" {
			b, _ = os.UserConfigDir()
		}
		os.Setenv("TALLYDASH_DATA", filepath.Join(b, "TallyDashboardDemo"))
	}
}

func demoLic(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	key := strings.ToUpper(strings.TrimSpace(q.Get("key")))
	now := time.Now()
	rep := serverReply{Key: key, Machine: q.Get("machine"), Company: q.Get("company"), Nonce: q.Get("nonce"),
		ServerDate: now.Format("2006-01-02"), Customer: "Demo customer", Status: "Active"}
	if !strings.HasPrefix(key, "DEMO-") {
		rep.Code, rep.Message = "invalid", "This licence key does not exist. (Demo: use any key starting with DEMO-)"
	} else {
		rep.OK, rep.Code, rep.Days = true, "activated", 30
		if q.Get("action") != "activate" {
			rep.Code = "ok"
		}
		rep.Activated = now.Format("2006-01-02")
		rep.ValidTill = now.AddDate(0, 0, 29).Format("2006-01-02")
		rep.Message = "Demo licence: 30 days."
	}
	okS := "false"
	if rep.OK {
		okS = "true"
	}
	m := hmac.New(sha256.New, []byte(licSecret))
	m.Write([]byte(strings.Join([]string{okS, rep.Code, rep.Key, rep.Machine, rep.Company, rep.ValidTill, rep.Status, rep.ServerDate, rep.Nonce}, "|")))
	rep.Sig = hex.EncodeToString(m.Sum(nil))
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(rep)
}
const portBase = 8825
