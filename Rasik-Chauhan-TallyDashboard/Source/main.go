package main

import (
	"embed"
	"encoding/json"
	"fmt"
	"io"
	"io/fs"
	"log"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
)

const appVersion = "5.22.0"

//go:embed web
var webFS embed.FS

var (
	dataDir   string
	logger    *log.Logger
	lastPing  = time.Now()
	pingMu    sync.Mutex
	refreshMu sync.Mutex
	compMu    sync.Mutex
)

// Company is one linked Tally company. Each needs its own licence key.
type Company struct {
	ID        string `json:"id"`
	Name      string `json:"name"`
	Host      string `json:"host"`
	Port      int    `json:"port"`
	Connected string `json:"connectedOn"`
	LastSync  string `json:"lastSync"`
	LastInfo  string `json:"lastInfo"`
	Source    string `json:"source,omitempty"` // folder of Tally CSV files; when set, no Tally is needed
}

type companyFile struct {
	Current   string     `json:"current"`
	Companies []*Company `json:"companies"`
}

func compPath() string { return filepath.Join(dataDir, "companies.json") }

func loadCompanies() *companyFile {
	cf := &companyFile{}
	if b, err := os.ReadFile(compPath()); err == nil {
		json.Unmarshal(b, cf)
	}
	return cf
}
func saveCompanies(cf *companyFile) {
	sort.Slice(cf.Companies, func(i, j int) bool {
		return strings.ToLower(cf.Companies[i].Name) < strings.ToLower(cf.Companies[j].Name)
	})
	b, _ := json.MarshalIndent(cf, "", "  ")
	os.WriteFile(compPath()+".tmp", b, 0644)
	os.Rename(compPath()+".tmp", compPath())
}
func listCompanies() []*Company {
	compMu.Lock()
	defer compMu.Unlock()
	return loadCompanies().Companies
}

func currentCompany() *Company {
	compMu.Lock()
	defer compMu.Unlock()
	cf := loadCompanies()
	for _, c := range cf.Companies {
		if c.ID == cf.Current {
			return c
		}
	}
	if len(cf.Companies) > 0 {
		return cf.Companies[0]
	}
	return nil
}
func companyDir(id string) string { return filepath.Join(dataDir, "companies", id) }
func tallyDirOf(id string) string { return filepath.Join(companyDir(id), "TallyData") }

func main() {
	if len(os.Args) >= 3 && (os.Args[1] == "--set-licence-url" || os.Args[1] == "--set-license-url") {
		target := ""
		if len(os.Args) >= 4 {
			target = os.Args[3]
		}
		if err := setLicenceURL(os.Args[2], target); err != nil {
			msgBox("Tally Dashboard", "Could not set the licence address:\n"+err.Error())
			os.Exit(1)
		}
		msgBox("Tally Dashboard", "Done. A ready copy ending in \"_ready.exe\" was written next to the file.\nGive that copy to your customers.")
		return
	}
	dataDir = appDataDir()
	if v := os.Getenv("TALLYDASH_DATA"); v != "" {
		dataDir = v
	}
	if len(os.Args) == 1 && isSetupRun() {
		runSetup()
		return
	}
	if len(os.Args) >= 2 && os.Args[1] == "--uninstall" {
		uninstall()
		return
	}
	os.MkdirAll(dataDir, 0755)
	lf, _ := os.OpenFile(filepath.Join(dataDir, "log.txt"), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0644)
	if lf != nil {
		if st, _ := lf.Stat(); st != nil && st.Size() > 2<<20 {
			lf.Truncate(0)
		}
	}
	logger = log.New(io.MultiWriter(lfOrDiscard(lf), os.Stderr), "", log.LstdFlags)
	logger.Printf("Tally Dashboard %s starting; data in %s", appVersion, dataDir)

	noBrowser := len(os.Args) > 1 && os.Args[1] == "--no-browser"
	for p := portBase; p < portBase+10; p++ {
		if v, ok := runningVersion(p); ok {
			if v != appVersion {
				// an older copy is running: ask it to close and start this version
				logger.Printf("version %s running on %d - replacing it", v, p)
				c := &http.Client{Timeout: 2 * time.Second}
				if r, err := c.Post(fmt.Sprintf("http://127.0.0.1:%d/api/quit", p), "text/plain", nil); err == nil {
					r.Body.Close()
				}
				time.Sleep(1200 * time.Millisecond)
				continue
			}
			if !noBrowser {
				openWindow(fmt.Sprintf("http://127.0.0.1:%d/", p))
			}
			return
		}
	}
	var ln net.Listener
	var err error
	port := 0
	for p := portBase; p < portBase+10; p++ {
		ln, err = net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", p))
		if err == nil {
			port = p
			break
		}
	}
	if ln == nil {
		msgBox("Tally Dashboard", "Could not start: ports 8765-8774 are all in use.")
		os.Exit(1)
	}
	mux := http.NewServeMux()
	routes(mux)
	srv := &http.Server{Handler: mux, ReadHeaderTimeout: 20 * time.Second}
	go licLoop()
	go backupLoop()
	go func() {
		for {
			time.Sleep(30 * time.Second)
			pingMu.Lock()
			idle := time.Since(lastPing)
			pingMu.Unlock()
			if idle > 3*time.Minute && !noBrowser {
				logger.Printf("window closed - exiting")
				os.Exit(0)
			}
		}
	}()
	url := fmt.Sprintf("http://127.0.0.1:%d/", port)
	logger.Printf("listening on %s", url)
	if !noBrowser {
		go func() { time.Sleep(300 * time.Millisecond); openWindow(url) }()
	}
	if err := srv.Serve(ln); err != nil {
		logger.Printf("server: %v", err)
	}
}

func lfOrDiscard(f *os.File) io.Writer {
	if f == nil {
		return io.Discard
	}
	return f
}

func runningVersion(port int) (string, bool) {
	c := &http.Client{Timeout: 700 * time.Millisecond}
	r, err := c.Get(fmt.Sprintf("http://127.0.0.1:%d/api/ping", port))
	if err != nil {
		return "", false
	}
	defer r.Body.Close()
	var x struct {
		App string `json:"app"`
		V   string `json:"v"`
	}
	b, _ := io.ReadAll(io.LimitReader(r.Body, 400))
	if json.Unmarshal(b, &x) != nil || x.App != "tallydashboard" {
		return "", false
	}
	return x.V, true
}

func writeJSON(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(code)
	json.NewEncoder(w).Encode(v)
}

func readJSON(r *http.Request, v any) error {
	return json.NewDecoder(io.LimitReader(r.Body, 50<<20)).Decode(v)
}

// localOnly blocks requests from web pages of other sites (DNS-rebinding / CSRF).
func localOnly(h http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		host := r.Host
		if i := strings.LastIndex(host, ":"); i >= 0 {
			host = host[:i]
		}
		if host != "127.0.0.1" && host != "localhost" {
			http.Error(w, "forbidden", 403)
			return
		}
		if o := r.Header.Get("Origin"); o != "" && !strings.HasPrefix(o, "http://127.0.0.1:") && !strings.HasPrefix(o, "http://localhost:") {
			http.Error(w, "forbidden", 403)
			return
		}
		h.ServeHTTP(w, r)
	})
}

// licensed: the current company must have a valid licence.
func licensed(h func(http.ResponseWriter, *http.Request, *Company)) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		c := currentCompany()
		if c == nil {
			writeJSON(w, 403, map[string]any{"ok": false, "needCompany": true, "message": "No company is linked yet."})
			return
		}
		if licenceState(c.Name).State != "valid" {
			writeJSON(w, 403, map[string]any{"ok": false, "licence": true, "message": "The licence for " + c.Name + " is not valid - see the Licence screen."})
			return
		}
		h(w, r, c)
	}
}

func stateJSON() map[string]any {
	cs := listCompanies()
	cur := currentCompany()
	type item struct {
		*Company
		Licence LicState `json:"licence"`
		HasData bool     `json:"hasData"`
	}
	items := []item{}
	for _, c := range cs {
		_, err := os.Stat(filepath.Join(tallyDirOf(c.ID), "Vouchers.csv"))
		items = append(items, item{c, licenceState(c.Name), err == nil})
	}
	curID := ""
	if cur != nil {
		curID = cur.ID
	}
	return map[string]any{"ok": true, "version": appVersion, "machine": machineID(), "server": licenceURL() != "", "companies": items, "current": curID}
}

func routes(mux *http.ServeMux) {
	sub, _ := fs.Sub(webFS, "web")
	static := http.FileServer(http.FS(sub))
	h := http.NewServeMux()
	h.Handle("/", http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		static.ServeHTTP(w, r)
	}))
	h.HandleFunc("/data/", licensed(func(w http.ResponseWriter, r *http.Request, c *Company) {
		name := filepath.Base(r.URL.Path)
		if !strings.HasSuffix(name, ".csv") {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Content-Type", "text/csv; charset=utf-8")
		http.ServeFile(w, r, filepath.Join(tallyDirOf(c.ID), name))
	}))
	importRoutes(h)
	backupRoutes(h)
	tallyRoutes(h)
	folderRoutes(h)
	h.HandleFunc("/api/ping", func(w http.ResponseWriter, r *http.Request) {
		pingMu.Lock()
		lastPing = time.Now()
		pingMu.Unlock()
		writeJSON(w, 200, map[string]any{"app": "tallydashboard", "v": appVersion})
	})
	h.HandleFunc("/api/quit", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || !strings.HasPrefix(r.RemoteAddr, "127.0.0.1:") || r.Header.Get("Origin") != "" {
			writeJSON(w, 405, map[string]any{"ok": false})
			return
		}
		writeJSON(w, 200, map[string]any{"ok": true})
		go func() { time.Sleep(300 * time.Millisecond); os.Exit(0) }()
	})
	h.HandleFunc("/api/state", func(w http.ResponseWriter, r *http.Request) { writeJSON(w, 200, stateJSON()) })

	// Step 1 of linking: find Tally and list its open companies (no licence needed yet).
	h.HandleFunc("/api/tally/test", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Host string `json:"host"`
			Port int    `json:"port"`
		}
		readJSON(r, &in)
		if in.Host == "" {
			in.Host = "localhost"
		}
		if in.Port == 0 {
			in.Port = 9000
		}
		comps, err := NewTally(in.Host, in.Port).Companies()
		if err != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": err.Error()})
			return
		}
		if len(comps) == 0 {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "Tally answered, but no company is open. Open your company in TallyPrime and try again."})
			return
		}
		type ci struct {
			CompanyInfo
			Linked bool   `json:"linked"`
			State  string `json:"state"`
		}
		out := []ci{}
		have := map[string]bool{}
		for _, c := range listCompanies() {
			have[c.ID] = true
		}
		for _, c := range comps {
			out = append(out, ci{c, have[companyID(c.Name)], licenceState(c.Name).State})
		}
		writeJSON(w, 200, map[string]any{"ok": true, "companies": out})
	})

	// Finds every TallyPrime window on this computer (any port) and its open companies.
	h.HandleFunc("/api/tally/scan", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Host string `json:"host"`
			Port int    `json:"port"`
		}
		readJSON(r, &in)
		if tc := loadTallyCfg(); in.Port == 0 {
			in.Port = tc.Port
			if in.Host == "" || in.Host == "localhost" {
				in.Host = tc.Host
			}
		}
		found, live := scanTally(in.Host, in.Port)
		if found == nil {
			found = []FoundCompany{}
		}
		msg := ""
		if len(live) == 0 {
			msg = "No TallyPrime was found on this computer. Open TallyPrime with your company. (TallyPrime: F1 Help > Settings > Connectivity > Client/Server configuration: TallyPrime acts as Both.)"
		} else if len(found) == 0 {
			msg = "TallyPrime is running, but no company is open in it. Open your company (Alt+F3) and click Search again."
		}
		writeJSON(w, 200, map[string]any{"ok": len(found) > 0, "companies": found, "ports": live, "message": msg})
	})

	// Step 2: activate the company's own key (verified on the Google Sheet), then read its data once.
	h.HandleFunc("/api/company/link", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Host    string `json:"host"`
			Port    int    `json:"port"`
			Company string `json:"company"`
			Key     string `json:"key"`
		}
		readJSON(r, &in)
		if in.Host == "" {
			in.Host = "localhost"
		}
		if in.Port == 0 {
			in.Port = 9000
		}
		if in.Company == "" {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "Choose the company."})
			return
		}
		{
			tmp := &Company{Name: in.Company, Host: in.Host, Port: in.Port}
			h, p, ok := locate(tmp)
			if !ok {
				writeJSON(w, 200, map[string]any{"ok": false, "message": "\"" + in.Company + "\" is not open in TallyPrime on this computer. Open it in TallyPrime and click Search again."})
				return
			}
			in.Host, in.Port = h, p
		}
		st := licenceState(in.Company)
		if st.State != "valid" || strings.TrimSpace(in.Key) != "" {
			action := "activate"
			if st.State == "expired" || st.State == "valid" {
				action = "renew"
			}
			var err error
			st, err = licActivate(in.Key, action, in.Company)
			if err != nil {
				writeJSON(w, 200, map[string]any{"ok": false, "step": "key", "message": err.Error(), "licence": st})
				return
			}
		}
		if st.State != "valid" {
			writeJSON(w, 200, map[string]any{"ok": false, "step": "key", "message": st.Message, "licence": st})
			return
		}
		id := companyID(in.Company)
		c := &Company{ID: id, Name: in.Company, Host: in.Host, Port: in.Port, Connected: nowStamp()}
		compMu.Lock()
		cf := loadCompanies()
		found := false
		for _, x := range cf.Companies {
			if x.ID == id {
				x.Host, x.Port, x.Name = in.Host, in.Port, in.Company
				x.Source = ""
				c, found = x, true
			}
		}
		if !found {
			cf.Companies = append(cf.Companies, c)
		}
		cf.Current = id
		saveCompanies(cf)
		compMu.Unlock()
		res := doRefresh(c)
		res["licence"] = st
		res["linked"] = true
		writeJSON(w, 200, res)
	})
	h.HandleFunc("/api/company/select", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			ID string `json:"id"`
		}
		readJSON(r, &in)
		compMu.Lock()
		cf := loadCompanies()
		ok := false
		for _, c := range cf.Companies {
			if c.ID == in.ID {
				cf.Current, ok = in.ID, true
			}
		}
		if ok {
			saveCompanies(cf)
		}
		compMu.Unlock()
		writeJSON(w, 200, map[string]any{"ok": ok})
	})
	h.HandleFunc("/api/company/remove", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			ID         string `json:"id"`
			DeleteData bool   `json:"deleteData"`
		}
		readJSON(r, &in)
		compMu.Lock()
		cf := loadCompanies()
		if in.DeleteData && in.ID != "" && !strings.ContainsAny(in.ID, `/\.`) {
			os.RemoveAll(companyDir(in.ID)) // only the dashboard's own saved copy; the user's Tally data and folders are never touched
		}
		keep := []*Company{}
		for _, c := range cf.Companies {
			if c.ID != in.ID {
				keep = append(keep, c)
			}
		}
		cf.Companies = keep
		if cf.Current == in.ID {
			cf.Current = ""
		}
		saveCompanies(cf)
		compMu.Unlock()
		writeJSON(w, 200, map[string]any{"ok": true}) // licence and data stay, so linking again needs no new key
	})
	h.HandleFunc("/api/license/renew", func(w http.ResponseWriter, r *http.Request) {
		var in struct{ Key, Company string }
		readJSON(r, &in)
		if in.Company == "" {
			if c := currentCompany(); c != nil {
				in.Company = c.Name
			}
		}
		action := "renew"
		if licenceState(in.Company).State == "none" {
			action = "activate"
		}
		st, err := licActivate(in.Key, action, in.Company)
		if err != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": err.Error(), "licence": st})
			return
		}
		writeJSON(w, 200, map[string]any{"ok": true, "licence": st})
	})
	h.HandleFunc("/api/license/check", func(w http.ResponseWriter, r *http.Request) {
		var in struct{ Company string }
		readJSON(r, &in)
		if in.Company == "" {
			if c := currentCompany(); c != nil {
				in.Company = c.Name
			}
		}
		st, err := licCheckOnline(in.Company, 20*time.Second)
		if err != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": err.Error(), "licence": st})
			return
		}
		writeJSON(w, 200, map[string]any{"ok": true, "licence": st})
	})
	h.HandleFunc("/api/settings", func(w http.ResponseWriter, r *http.Request) {
		c := currentCompany()
		if c == nil {
			writeJSON(w, 200, map[string]any{})
			return
		}
		os.MkdirAll(companyDir(c.ID), 0755)
		p := filepath.Join(companyDir(c.ID), "dashboard_settings.json")
		if r.Method == "POST" {
			b, _ := io.ReadAll(io.LimitReader(r.Body, 20<<20))
			if !json.Valid(b) {
				writeJSON(w, 400, map[string]any{"ok": false})
				return
			}
			os.WriteFile(p, b, 0644)
			writeJSON(w, 200, map[string]any{"ok": true})
			return
		}
		b, err := os.ReadFile(p)
		if err != nil || !json.Valid(b) {
			b = []byte("{}")
		}
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store")
		w.Write(b)
	})
	h.HandleFunc("/api/refresh", licensed(func(w http.ResponseWriter, r *http.Request, c *Company) {
		writeJSON(w, 200, doRefresh(c))
	}))
	h.HandleFunc("/api/pdf", licensed(func(w http.ResponseWriter, r *http.Request, c *Company) { pdfHandler(w, r) }))
	mux.Handle("/", localOnly(h))
}

// doRefresh reads Tally once for one company and replaces its stored tables (old data stays if it fails).
func doRefresh(c *Company) map[string]any {
	refreshMu.Lock()
	defer refreshMu.Unlock()
	t0 := time.Now()
	logf := func(f string, a ...any) { logger.Printf(f, a...) }
	if c.Source != "" {
		return refreshFromFolder(c, t0)
	}
	host, port, ok := locate(c)
	if !ok {
		return map[string]any{"ok": false, "notOpen": true, "message": "\"" + c.Name + "\" is not open in TallyPrime on this computer. Open it in TallyPrime (Alt+F3 - Select Company) and click Refresh again. The last data read is still shown."}
	}
	if host != c.Host || port != c.Port {
		c.Host, c.Port = host, port
		compMu.Lock()
		cf := loadCompanies()
		for _, x := range cf.Companies {
			if x.ID == c.ID {
				x.Host, x.Port = host, port
			}
		}
		saveCompanies(cf)
		compMu.Unlock()
	}
	n, err := NewTally(c.Host, c.Port).Extract(c.Name, tallyDirOf(c.ID), logf)
	if err != nil {
		logger.Printf("refresh failed: %v", err)
		return map[string]any{"ok": false, "message": err.Error()}
	}
	info := fmt.Sprintf("%d vouchers read in %.0f s", n, time.Since(t0).Seconds())
	compMu.Lock()
	cf := loadCompanies()
	for _, x := range cf.Companies {
		if x.ID == c.ID {
			x.LastSync, x.LastInfo = nowStamp(), info
		}
	}
	saveCompanies(cf)
	compMu.Unlock()
	return map[string]any{"ok": true, "vouchers": n, "message": info, "at": nowStamp()}
}
