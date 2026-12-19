package main

// Automatic Tally discovery: every TallyPrime window that has its XML server on
// is found on any usual port, so the user never has to type or change a port.

import (
	"net"
	"net/http"
	"sort"
	"strconv"
	"sync"
	"time"
)

type FoundCompany struct {
	Name   string `json:"name"`
	Books  string `json:"booksFrom"`
	Host   string `json:"host"`
	Port   int    `json:"port"`
	Linked bool   `json:"linked"`
	State  string `json:"state"`
	ID     string `json:"id"`
}

// scanPorts lists the ports to try: the usual Tally ports, every port a linked
// company used before, and any extra ports given.
func scanPorts(extra ...int) []int {
	seen := map[int]bool{}
	var ps []int
	add := func(p int) {
		if p > 0 && p < 65536 && !seen[p] {
			seen[p] = true
			ps = append(ps, p)
		}
	}
	for _, c := range listCompanies() {
		add(c.Port)
	}
	for _, p := range extra {
		add(p)
	}
	for p := 9000; p <= 9020; p++ {
		add(p)
	}
	for _, p := range []int{9050, 9100, 9200, 9500, 9900, 9999, 10000} {
		add(p)
	}
	return ps
}

// scanTally asks every listening port on host for its open companies (in parallel).
func scanTally(host string, extra ...int) ([]FoundCompany, []int) {
	if host == "" {
		host = "localhost"
	}
	ports := scanPorts(extra...)
	var mu sync.Mutex
	var found []FoundCompany
	var live []int
	var wg sync.WaitGroup
	for _, p := range ports {
		wg.Add(1)
		go func(p int) {
			defer wg.Done()
			conn, err := net.DialTimeout("tcp", net.JoinHostPort(host, strconv.Itoa(p)), 400*time.Millisecond)
			if err != nil {
				return
			}
			conn.Close()
			t := NewTally(host, p)
			t.client = &http.Client{Timeout: 12 * time.Second, Transport: &http.Transport{Proxy: nil, DisableKeepAlives: true}}
			cs, err := t.Companies()
			if err != nil {
				return
			}
			mu.Lock()
			live = append(live, p)
			for _, c := range cs {
				found = append(found, FoundCompany{Name: c.Name, Books: c.Books, Host: host, Port: p})
			}
			mu.Unlock()
		}(p)
	}
	wg.Wait()
	have := map[string]bool{}
	for _, c := range listCompanies() {
		have[c.ID] = true
	}
	for i := range found {
		found[i].ID = companyID(found[i].Name)
		found[i].Linked = have[found[i].ID]
		found[i].State = licenceState(found[i].Name).State
	}
	sort.Slice(found, func(i, j int) bool {
		if found[i].Port != found[j].Port {
			return found[i].Port < found[j].Port
		}
		return found[i].Name < found[j].Name
	})
	sort.Ints(live)
	return found, live
}

// locate finds the Tally window (host and port) that has this company open now.
// The saved port is tried first, so the usual case costs one request.
func locate(c *Company) (string, int, bool) {
	host := c.Host
	if host == "" {
		host = "localhost"
	}
	if c.Port > 0 {
		t := NewTally(host, c.Port)
		t.client = &http.Client{Timeout: 12 * time.Second, Transport: &http.Transport{Proxy: nil, DisableKeepAlives: true}}
		if cs, err := t.Companies(); err == nil {
			for _, x := range cs {
				if normCompany(x.Name) == normCompany(c.Name) {
					return host, c.Port, true
				}
			}
		}
	}
	found, _ := scanTally(host)
	for _, f := range found {
		if normCompany(f.Name) == normCompany(c.Name) {
			return f.Host, f.Port, true
		}
	}
	if host != "localhost" {
		found, _ = scanTally("localhost")
		for _, f := range found {
			if normCompany(f.Name) == normCompany(c.Name) {
				return f.Host, f.Port, true
			}
		}
	}
	return host, c.Port, false
}
