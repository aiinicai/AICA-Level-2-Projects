//go:build extracttest

package main

import (
	"fmt"
	"os"
	"path/filepath"
)

// Test build only: double-click writes CSVs next to the exe in GoTest\ (no licence, not shipped).
func init() {
	self, _ := os.Executable()
	dir := filepath.Join(filepath.Dir(self), "GoTest")
	os.MkdirAll(dir, 0755)
	lf, _ := os.Create(filepath.Join(dir, "extract_log.txt"))
	logf := func(f string, a ...any) { fmt.Fprintf(lf, f+"\n", a...) }
	n, err := NewTally("localhost", 9000).Extract("Second Works Pvt Ltd", dir, logf)
	logf("vouchers: %d err: %v", n, err)
	lf.Close()
	os.Exit(0)
}
