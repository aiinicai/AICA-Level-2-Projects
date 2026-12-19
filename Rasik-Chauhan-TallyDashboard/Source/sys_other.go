//go:build !windows

package main

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

// Non-Windows build, used only for testing.

func regGetLicence(name string) string {
	b, _ := os.ReadFile(filepath.Join(dataDir, "reg_"+name+".txt"))
	return string(b)
}
func regSetLicence(name, s string) {
	os.WriteFile(filepath.Join(dataDir, "reg_"+name+".txt"), []byte(s), 0644)
}
func msgYesNo(title, text string) bool { fmt.Fprintln(os.Stderr, title+": "+text); return true }

func machineID() string {
	if v := os.Getenv("TALLYDASH_MACHINE"); v != "" {
		return v
	}
	id, _ := os.ReadFile("/etc/machine-id")
	h := sha256.Sum256([]byte(strings.TrimSpace(string(id))))
	x := strings.ToUpper(hex.EncodeToString(h[:8]))
	return x[0:4] + "-" + x[4:8] + "-" + x[8:12] + "-" + x[12:16]
}

func hostName() string { h, _ := os.Hostname(); return h }

func appDataDir() string {
	d, _ := os.UserConfigDir()
	return filepath.Join(d, "TallyDashboard")
}

func msgBox(title, text string) { fmt.Fprintln(os.Stderr, title+": "+text) }
func hideWindow(cmd *exec.Cmd)  {}

func findBrowser() string {
	for _, n := range []string{"chromium", "chromium-browser", "google-chrome", "chrome"} {
		if p, err := exec.LookPath(n); err == nil {
			return p
		}
	}
	return os.Getenv("TALLYDASH_BROWSER")
}

func openWindow(url string) { fmt.Println("open", url) }

func isSetupRun() bool { return false }
func runSetup()        {}
func uninstall()       { fmt.Println("uninstall: windows only") }
