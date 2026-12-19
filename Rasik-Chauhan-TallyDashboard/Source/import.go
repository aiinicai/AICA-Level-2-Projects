package main

import (
	"archive/zip"
	"bytes"
	"encoding/csv"
	"encoding/xml"
	"io"
	"net/http"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// importRoutes: read the data of another (previous-year) company, and turn an Excel / CSV file into rows of text.
func importRoutes(h *http.ServeMux) {
	// /data2/<company id>/<Table>.csv  -  the saved Tally data of any linked company (used to compare with a previous year)
	h.HandleFunc("/data2/", func(w http.ResponseWriter, r *http.Request) {
		parts := strings.Split(strings.Trim(strings.TrimPrefix(r.URL.Path, "/data2/"), "/"), "/")
		if len(parts) != 2 || !strings.HasSuffix(parts[1], ".csv") {
			http.NotFound(w, r)
			return
		}
		ok := false
		for _, c := range listCompanies() {
			if c.ID == parts[0] {
				ok = true
			}
		}
		if !ok {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Content-Type", "text/csv; charset=utf-8")
		http.ServeFile(w, r, filepath.Join(tallyDirOf(parts[0]), filepath.Base(parts[1])))
	})
	h.HandleFunc("/api/import/parse", func(w http.ResponseWriter, r *http.Request) {
		if !sameSite(r) || r.Method != "POST" {
			http.Error(w, "forbidden", 403)
			return
		}
		name := strings.ToLower(r.URL.Query().Get("name"))
		raw, err := io.ReadAll(io.LimitReader(r.Body, 40<<20))
		if err != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": err.Error()})
			return
		}
		var rows [][]string
		switch {
		case strings.HasSuffix(name, ".xlsx") || strings.HasSuffix(name, ".xlsm"):
			rows, err = readXLSX(raw)
		case strings.HasSuffix(name, ".csv") || strings.HasSuffix(name, ".txt"):
			cr := csv.NewReader(bytes.NewReader(bytes.TrimPrefix(raw, []byte{0xEF, 0xBB, 0xBF})))
			cr.FieldsPerRecord = -1
			cr.LazyQuotes = true
			rows, err = cr.ReadAll()
		case strings.HasSuffix(name, ".xls"):
			writeJSON(w, 200, map[string]any{"ok": false, "message": "This is an old .xls file. Open it in Excel, choose Save As, pick \"Excel Workbook (.xlsx)\" and import that file."})
			return
		case strings.HasSuffix(name, ".pdf"):
			writeJSON(w, 200, map[string]any{"ok": false, "message": "A PDF cannot be read reliably without an internet service. Export the same report to Excel (in TallyPrime: Alt+E, then Excel) or link the previous year's Tally data instead."})
			return
		default:
			writeJSON(w, 200, map[string]any{"ok": false, "message": "Choose an Excel (.xlsx) or CSV file."})
			return
		}
		if err != nil {
			writeJSON(w, 200, map[string]any{"ok": false, "message": "The file could not be read: " + err.Error()})
			return
		}
		if len(rows) > 5000 {
			rows = rows[:5000]
		}
		writeJSON(w, 200, map[string]any{"ok": true, "rows": rows})
	})
}

type xSST struct {
	SI []struct {
		T []struct {
			V string `xml:",chardata"`
		} `xml:"t"`
		R []struct {
			T string `xml:"t"`
		} `xml:"r"`
	} `xml:"si"`
}
type xSheet struct {
	Rows []struct {
		Cells []struct {
			R  string `xml:"r,attr"`
			T  string `xml:"t,attr"`
			V  string `xml:"v"`
			IS struct {
				T string `xml:"t"`
			} `xml:"is"`
		} `xml:"c"`
	} `xml:"sheetData>row"`
}

var cellRe = regexp.MustCompile(`^([A-Z]+)`)

func colIdx(ref string) int {
	m := cellRe.FindString(ref)
	n := 0
	for _, ch := range m {
		n = n*26 + int(ch-'A'+1)
	}
	return n - 1
}

func readXLSX(raw []byte) ([][]string, error) {
	zr, err := zip.NewReader(bytes.NewReader(raw), int64(len(raw)))
	if err != nil {
		return nil, err
	}
	var sst []string
	files := map[string]*zip.File{}
	var sheets []string
	for _, f := range zr.File {
		files[f.Name] = f
		if strings.HasPrefix(f.Name, "xl/worksheets/sheet") && strings.HasSuffix(f.Name, ".xml") {
			sheets = append(sheets, f.Name)
		}
	}
	sort.Strings(sheets)
	if f := files["xl/sharedStrings.xml"]; f != nil {
		rc, _ := f.Open()
		var x xSST
		if err := xml.NewDecoder(rc).Decode(&x); err == nil {
			for _, si := range x.SI {
				t := ""
				for _, a := range si.T {
					t += a.V
				}
				for _, a := range si.R {
					t += a.T
				}
				sst = append(sst, t)
			}
		}
		rc.Close()
	}
	var out [][]string
	for _, name := range sheets {
		rc, err := files[name].Open()
		if err != nil {
			continue
		}
		var sh xSheet
		err = xml.NewDecoder(rc).Decode(&sh)
		rc.Close()
		if err != nil {
			continue
		}
		for _, r := range sh.Rows {
			var row []string
			for _, c := range r.Cells {
				i := colIdx(c.R)
				for len(row) <= i {
					row = append(row, "")
				}
				v := c.V
				switch c.T {
				case "s":
					if k, e := strconv.Atoi(strings.TrimSpace(v)); e == nil && k >= 0 && k < len(sst) {
						v = sst[k]
					}
				case "inlineStr":
					v = c.IS.T
				}
				row[i] = strings.TrimSpace(v)
			}
			out = append(out, row)
		}
		out = append(out, []string{}) // blank row between sheets
	}
	return out, nil
}
