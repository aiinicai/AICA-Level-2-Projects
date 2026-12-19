package main

import (
	"context"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"time"
)

// pdfHandler receives the finished report page (HTML) and prints it to PDF with the
// Chrome or Edge already on the computer (headless, no window). Nothing to install.
func pdfHandler(w http.ResponseWriter, r *http.Request) {
	if r.Method != "POST" {
		http.Error(w, "POST only", 405)
		return
	}
	html, _ := io.ReadAll(io.LimitReader(r.Body, 80<<20))
	browser := findBrowser()
	if browser == "" {
		writeJSON(w, 200, map[string]any{"ok": false, "message": "Chrome or Edge not found"})
		return
	}
	tmp, err := os.MkdirTemp("", "tdpdf")
	if err != nil {
		writeJSON(w, 200, map[string]any{"ok": false, "message": err.Error()})
		return
	}
	defer os.RemoveAll(tmp)
	in := filepath.Join(tmp, "report.html")
	out := filepath.Join(tmp, "report.pdf")
	os.WriteFile(in, html, 0644)
	ctx, cancel := context.WithTimeout(context.Background(), 120*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, browser, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
		"--disable-extensions", "--no-pdf-header-footer", "--print-to-pdf-no-header",
		"--user-data-dir="+filepath.Join(tmp, "prof"), "--print-to-pdf="+out, fileURL(in))
	hideWindow(cmd)
	err = cmd.Run()
	b, e2 := os.ReadFile(out)
	if e2 != nil || len(b) < 100 {
		msg := "PDF could not be made"
		if err != nil {
			msg += ": " + err.Error()
		}
		logger.Print(msg)
		writeJSON(w, 200, map[string]any{"ok": false, "message": msg})
		return
	}
	w.Header().Set("Content-Type", "application/pdf")
	w.Header().Set("Cache-Control", "no-store")
	w.Write(b)
}

func fileURL(p string) string {
	p = filepath.ToSlash(p)
	if len(p) > 1 && p[1] == ':' {
		return "file:///" + p
	}
	return "file://" + p
}
