package main

import (
	"encoding/json"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

// TallyCfg is where the program looks for TallyPrime. Everything is optional: with nothing set the
// program finds TallyPrime on this computer by itself.
type TallyCfg struct {
	Host string `json:"host"` // computer running Tally (default localhost)
	Port int    `json:"port"` // Tally port (0 = find it)
	Path string `json:"path"` // folder (or full file name) of TallyPrime on this computer
}

func tallyCfgPath() string { return filepath.Join(dataDir, "tally.json") }

func loadTallyCfg() TallyCfg {
	var c TallyCfg
	if b, err := os.ReadFile(tallyCfgPath()); err == nil {
		json.Unmarshal(b, &c)
	}
	if c.Host == "" {
		c.Host = "localhost"
	}
	return c
}

func saveTallyCfg(c TallyCfg) {
	b, _ := json.MarshalIndent(c, "", " ")
	os.WriteFile(tallyCfgPath(), b, 0644)
}

// tallyExe finds the TallyPrime program from a folder or file name the user typed.
func tallyExe(p string) string {
	p = strings.Trim(strings.TrimSpace(p), "\"")
	if p == "" {
		return ""
	}
	if st, err := os.Stat(p); err == nil && !st.IsDir() {
		return p
	}
	for _, n := range []string{"tallyprime.exe", "tally.exe", "TallyPrime.exe", "Tally.exe"} {
		f := filepath.Join(p, n)
		if _, err := os.Stat(f); err == nil {
			return f
		}
	}
	return ""
}

func tallyRoutes(h *http.ServeMux) {
	h.HandleFunc("/api/tally/config", func(w http.ResponseWriter, r *http.Request) {
		if !sameSite(r) {
			http.Error(w, "forbidden", 403)
			return
		}
		if r.Method == "POST" {
			var in TallyCfg
			readJSON(r, &in)
			in.Host = strings.TrimSpace(in.Host)
			in.Path = strings.Trim(strings.TrimSpace(in.Path), "\"")
			if in.Port < 0 || in.Port > 65535 {
				in.Port = 0
			}
			saveTallyCfg(in)
		}
		c := loadTallyCfg()
		exe := tallyExe(c.Path)
		kind := ""
		if c.Path != "" {
			if exe != "" {
				kind = "program"
			} else if st, err := os.Stat(strings.Trim(c.Path, "\"")); err == nil && st.IsDir() {
				kind = "data"
			} else {
				kind = "missing"
			}
		}
		writeJSON(w, 200, map[string]any{"ok": true, "host": c.Host, "port": c.Port, "path": c.Path, "exe": exe, "kind": kind, "pathOk": kind != "missing"})
	})
	h.HandleFunc("/api/tally/start", func(w http.ResponseWriter, r *http.Request) {
		if !sameSite(r) {
			http.Error(w, "forbidden", 403)
			return
		}
		c := loadTallyCfg()
		exe := tallyExe(c.Path)
		if exe == "" {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "TallyPrime was not found in the folder you typed. Type the folder that contains TallyPrime.exe, for example C:\\Program Files\\TallyPrime."})
			return
		}
		cmd := exec.Command(exe)
		cmd.Dir = filepath.Dir(exe)
		if err := cmd.Start(); err != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": err.Error()})
			return
		}
		go cmd.Wait()
		writeJSON(w, 200, map[string]any{"ok": true, "message": "TallyPrime is starting. Open your company in it, then click Search."})
	})
}
