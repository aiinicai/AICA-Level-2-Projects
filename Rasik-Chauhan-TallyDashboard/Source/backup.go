package main

import (
	"archive/zip"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"time"
)

// Backup: a zip of the program's data folder (linked companies, saved Tally data, settings),
// written to a local folder and, if chosen, to a Google Drive folder. Google Drive for desktop
// keeps that folder in step with the cloud, so no Google sign-in is needed inside this program.

type BackupCfg struct {
	LocalDir string `json:"localDir"`
	DriveDir string `json:"driveDir"`
	Auto     bool   `json:"auto"`
	Keep     int    `json:"keep"`
	Last     string `json:"last"`
}

var bkMu sync.Mutex

func bkCfgPath() string { return filepath.Join(dataDir, "backup.json") }

func defaultBackupDir() string {
	h, _ := os.UserHomeDir()
	if h == "" {
		h = dataDir
	}
	d := filepath.Join(h, "Documents")
	if st, err := os.Stat(d); err != nil || !st.IsDir() {
		d = h
	}
	return filepath.Join(d, "TallyDashboard Backup")
}

func loadBackupCfg() BackupCfg {
	c := BackupCfg{Auto: true, Keep: 15}
	if b, err := os.ReadFile(bkCfgPath()); err == nil {
		json.Unmarshal(b, &c)
	}
	if c.LocalDir == "" {
		c.LocalDir = defaultBackupDir()
	}
	if c.Keep < 1 {
		c.Keep = 15
	}
	return c
}

func saveBackupCfg(c BackupCfg) {
	b, _ := json.MarshalIndent(c, "", " ")
	os.WriteFile(bkCfgPath(), b, 0644)
}

// detectDrive finds folders created by Google Drive for desktop.
func detectDrive() []string {
	out := []string{}
	add := func(p string) {
		if st, err := os.Stat(p); err == nil && st.IsDir() {
			out = append(out, p)
		}
	}
	h, _ := os.UserHomeDir()
	if h != "" {
		add(filepath.Join(h, "Google Drive"))
		add(filepath.Join(h, "Google Drive", "My Drive"))
		add(filepath.Join(h, "My Drive"))
	}
	if runtime.GOOS == "windows" {
		for l := 'D'; l <= 'Z'; l++ {
			add(fmt.Sprintf("%c:\\My Drive", l))
		}
	}
	return out
}

func bkName() string { return "TallyDashboard_Backup_" + time.Now().Format("20060102_150405") + ".zip" }

// makeZip writes the data folder into a zip, skipping backups and the log.
func makeZip(dst string) error {
	if err := os.MkdirAll(filepath.Dir(dst), 0755); err != nil {
		return err
	}
	tmp := dst + ".part"
	f, err := os.Create(tmp)
	if err != nil {
		return err
	}
	zw := zip.NewWriter(f)
	err = filepath.Walk(dataDir, func(p string, info os.FileInfo, e error) error {
		if e != nil {
			return nil
		}
		rel, _ := filepath.Rel(dataDir, p)
		if rel == "." || info.IsDir() {
			return nil
		}
		low := strings.ToLower(rel)
		if low == "log.txt" || low == "backup.json" || strings.HasSuffix(low, ".part") || strings.HasPrefix(low, "backups") {
			return nil
		}
		w, e := zw.Create(filepath.ToSlash(rel))
		if e != nil {
			return e
		}
		src, e := os.Open(p)
		if e != nil {
			return nil
		}
		defer src.Close()
		_, e = io.Copy(w, src)
		return e
	})
	if err == nil {
		err = zw.Close()
	}
	f.Close()
	if err != nil {
		os.Remove(tmp)
		return err
	}
	return os.Rename(tmp, dst)
}

func prune(dir string, keep int) {
	l := listBackups(dir)
	for i := keep; i < len(l); i++ {
		os.Remove(l[i].Path)
	}
}

type BkFile struct {
	Name string `json:"name"`
	Path string `json:"path"`
	Size int64  `json:"size"`
	Time string `json:"time"`
}

func listBackups(dir string) []BkFile {
	out := []BkFile{}
	es, _ := os.ReadDir(dir)
	for _, e := range es {
		n := e.Name()
		if e.IsDir() || !strings.HasPrefix(n, "TallyDashboard_Backup_") || !strings.HasSuffix(n, ".zip") {
			continue
		}
		if i, err := e.Info(); err == nil {
			out = append(out, BkFile{n, filepath.Join(dir, n), i.Size(), i.ModTime().Format("2006-01-02 15:04")})
		}
	}
	sort.Slice(out, func(a, b int) bool { return out[a].Name > out[b].Name })
	return out
}

type BkResult struct {
	Local string `json:"local"`
	Drive string `json:"drive"`
	Error string `json:"error"`
}

func runBackup() BkResult {
	bkMu.Lock()
	defer bkMu.Unlock()
	c := loadBackupCfg()
	name := bkName()
	var r BkResult
	p := filepath.Join(c.LocalDir, name)
	if err := makeZip(p); err != nil {
		r.Error = "Local backup failed: " + err.Error()
		return r
	}
	r.Local = p
	prune(c.LocalDir, c.Keep)
	if c.DriveDir != "" {
		d := filepath.Join(c.DriveDir, name)
		if err := copyFile(p, d); err != nil {
			r.Error = "Saved locally, but the Google Drive folder failed: " + err.Error()
		} else {
			r.Drive = d
			prune(c.DriveDir, c.Keep)
		}
	}
	c.Last = nowStamp()
	saveBackupCfg(c)
	logger.Printf("backup: %s drive=%s", r.Local, r.Drive)
	return r
}

func copyFile(src, dst string) error {
	if err := os.MkdirAll(filepath.Dir(dst), 0755); err != nil {
		return err
	}
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.Create(dst)
	if err != nil {
		return err
	}
	if _, err = io.Copy(out, in); err != nil {
		out.Close()
		return err
	}
	return out.Close()
}

// restoreZip unpacks a backup over the data folder (after a safety backup of the current data).
func restoreZip(p string) error {
	if !strings.HasSuffix(strings.ToLower(p), ".zip") {
		return errors.New("choose a backup file ending in .zip")
	}
	zr, err := zip.OpenReader(p)
	if err != nil {
		return errors.New("this is not a valid backup file")
	}
	defer zr.Close()
	ok := false
	for _, f := range zr.File {
		if f.Name == "companies.json" || strings.HasPrefix(f.Name, "companies/") {
			ok = true
		}
	}
	if !ok {
		return errors.New("this zip does not look like a Tally Dashboard backup")
	}
	c := loadBackupCfg()
	if err := makeZip(filepath.Join(c.LocalDir, "TallyDashboard_Backup_before_restore_"+time.Now().Format("20060102_150405")+".zip")); err != nil {
		return errors.New("could not save the current data first: " + err.Error())
	}
	root := filepath.Clean(dataDir) + string(os.PathSeparator)
	for _, f := range zr.File {
		if f.FileInfo().IsDir() {
			continue
		}
		if f.Name == "backup.json" {
			continue
		}
		dst := filepath.Join(dataDir, filepath.FromSlash(f.Name))
		if !strings.HasPrefix(filepath.Clean(dst)+"", root) {
			continue
		}
		if err := os.MkdirAll(filepath.Dir(dst), 0755); err != nil {
			return err
		}
		rc, err := f.Open()
		if err != nil {
			return err
		}
		out, err := os.Create(dst)
		if err != nil {
			rc.Close()
			return err
		}
		_, err = io.Copy(out, rc)
		out.Close()
		rc.Close()
		if err != nil {
			return err
		}
	}
	return nil
}

// sameSite refuses requests that come from another web page.
func sameSite(r *http.Request) bool {
	o := r.Header.Get("Origin")
	if o == "" {
		return true
	}
	u, err := url.Parse(o)
	return err == nil && u.Host == r.Host
}

func backupLoop() {
	time.Sleep(20 * time.Second)
	for {
		c := loadBackupCfg()
		if c.Auto && len(listCompanies()) > 0 {
			due := true
			if t, err := time.ParseInLocation("2006-01-02 15:04:05", c.Last, time.Local); err == nil && time.Since(t) < 24*time.Hour {
				due = false
			}
			if due {
				runBackup()
			}
		}
		time.Sleep(2 * time.Hour)
	}
}

func backupRoutes(h *http.ServeMux) {
	h.HandleFunc("/api/backup/info", func(w http.ResponseWriter, r *http.Request) {
		c := loadBackupCfg()
		writeJSON(w, 200, map[string]any{"ok": true, "cfg": c, "detected": detectDrive(),
			"local": listBackups(c.LocalDir), "drive": listBackups(c.DriveDir), "dataDir": dataDir})
	})
	h.HandleFunc("/api/backup/settings", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || !sameSite(r) {
			http.Error(w, "no", 403)
			return
		}
		var in BackupCfg
		if readJSON(r, &in) != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "bad request"})
			return
		}
		c := loadBackupCfg()
		c.LocalDir, c.DriveDir, c.Auto = strings.TrimSpace(in.LocalDir), strings.TrimSpace(in.DriveDir), in.Auto
		if in.Keep > 0 {
			c.Keep = in.Keep
		}
		if c.LocalDir == "" {
			c.LocalDir = defaultBackupDir()
		}
		for _, d := range []string{c.LocalDir, c.DriveDir} {
			if d == "" {
				continue
			}
			if err := os.MkdirAll(d, 0755); err != nil {
				writeJSON(w, 200, map[string]any{"ok": false, "message": "Cannot use the folder " + d + ": " + err.Error()})
				return
			}
		}
		saveBackupCfg(c)
		writeJSON(w, 200, map[string]any{"ok": true})
	})
	h.HandleFunc("/api/backup/run", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || !sameSite(r) {
			http.Error(w, "no", 403)
			return
		}
		res := runBackup()
		writeJSON(w, 200, map[string]any{"ok": res.Error == "" || res.Local != "", "result": res, "message": res.Error})
	})
	h.HandleFunc("/api/backup/restore", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || !sameSite(r) {
			http.Error(w, "no", 403)
			return
		}
		var in struct {
			Path string `json:"path"`
		}
		if readJSON(r, &in) != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "bad request"})
			return
		}
		if err := restoreZip(strings.Trim(strings.TrimSpace(in.Path), "\"")); err != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "Restore failed: " + err.Error()})
			return
		}
		writeJSON(w, 200, map[string]any{"ok": true})
	})
	// download: a fresh backup straight to the browser (to keep anywhere, for example upload to Drive by hand)
	h.HandleFunc("/api/backup/download", func(w http.ResponseWriter, r *http.Request) {
		tmp := filepath.Join(os.TempDir(), bkName())
		if err := makeZip(tmp); err != nil {
			http.Error(w, err.Error(), 500)
			return
		}
		defer os.Remove(tmp)
		w.Header().Set("Content-Type", "application/zip")
		w.Header().Set("Content-Disposition", "attachment; filename=\""+filepath.Base(tmp)+"\"")
		http.ServeFile(w, r, tmp)
	})
}
