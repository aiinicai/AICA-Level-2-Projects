package main

import (
	"encoding/csv"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

var csvTables = []string{"Company", "Groups", "Ledgers", "VoucherTypes", "Vouchers", "LedgerEntries", "CostCentres", "CostAllocations", "BillAllocations", "Stock", "StockItems", "StockMoves"}
var csvNeeded = []string{"Company", "Groups", "Ledgers", "Vouchers", "LedgerEntries"}

// findCSVDir returns the folder that holds Company.csv, either the folder itself or its TallyData sub-folder.
func findCSVDir(p string) string {
	p = strings.Trim(strings.TrimSpace(p), "\"")
	for _, d := range []string{p, filepath.Join(p, "TallyData")} {
		if _, err := os.Stat(filepath.Join(d, "Company.csv")); err == nil {
			return d
		}
	}
	return ""
}

func csvCompanyName(dir string) string {
	f, err := os.Open(filepath.Join(dir, "Company.csv"))
	if err != nil {
		return ""
	}
	defer f.Close()
	r := csv.NewReader(f)
	r.FieldsPerRecord = -1
	rows, _ := r.ReadAll()
	if len(rows) < 2 || len(rows[1]) == 0 {
		return ""
	}
	return strings.TrimSpace(rows[1][0])
}

func copyFolderData(src, dst string) (int, error) {
	for _, n := range csvNeeded {
		if _, err := os.Stat(filepath.Join(src, n+".csv")); err != nil {
			return 0, fmt.Errorf("%s.csv is missing in %s", n, src)
		}
	}
	n := 0
	for _, t := range csvTables {
		s := filepath.Join(src, t+".csv")
		if _, err := os.Stat(s); err != nil {
			continue
		}
		if err := copyFile(s, filepath.Join(dst, t+".csv")); err != nil {
			return n, err
		}
		n++
	}
	return n, nil
}

func refreshFromFolder(c *Company, t0 time.Time) map[string]any {
	dir := findCSVDir(c.Source)
	if dir == "" {
		return map[string]any{"ok": false, "message": "The data folder " + c.Source + " was not found or has no Company.csv. The last data read is still shown."}
	}
	if _, err := copyFolderData(dir, tallyDirOf(c.ID)); err != nil {
		return map[string]any{"ok": false, "message": err.Error()}
	}
	info := "data read from folder " + dir
	compMu.Lock()
	cf := loadCompanies()
	for _, x := range cf.Companies {
		if x.ID == c.ID {
			x.LastSync, x.LastInfo = nowStamp(), info
		}
	}
	saveCompanies(cf)
	compMu.Unlock()
	return map[string]any{"ok": true, "message": info, "at": nowStamp()}
}

func folderRoutes(h *http.ServeMux) {
	h.HandleFunc("/api/company/folder", func(w http.ResponseWriter, r *http.Request) {
		if !sameSite(r) {
			http.Error(w, "forbidden", 403)
			return
		}
		var in struct {
			Path        string `json:"path"`
			KeepCurrent bool   `json:"keepCurrent"`
		}
		readJSON(r, &in)
		dir := findCSVDir(in.Path)
		if dir == "" {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "No Company.csv was found in that folder (or in its TallyData sub-folder). Type the folder that holds the Tally CSV files, for example C:\\TallyToPowerBI\\TallyData."})
			return
		}
		name := csvCompanyName(dir)
		if name == "" {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "Company.csv in that folder is empty."})
			return
		}
		if in.KeepCurrent {
			// a previous-year folder often carries the same company name: never let it replace a company that is already linked
			for _, x := range listCompanies() {
				if companyID(name) == x.ID && x.Source != dir {
					name += " (previous year)"
					break
				}
			}
		}
		id := companyID(name)
		c := &Company{ID: id, Name: name, Host: "folder", Connected: nowStamp(), Source: dir}
		compMu.Lock()
		cf := loadCompanies()
		found := false
		for _, x := range cf.Companies {
			if x.ID == id {
				x.Source, x.Name = dir, name
				c, found = x, true
			}
		}
		if !found {
			cf.Companies = append(cf.Companies, c)
		}
		if !in.KeepCurrent || cf.Current == "" {
			cf.Current = id
		}
		saveCompanies(cf)
		compMu.Unlock()
		res := refreshFromFolder(c, time.Now())
		res["id"] = id
		res["name"] = name
		writeJSON(w, 200, res)
	})
}
