//go:build windows

package main

import (
	"strconv"
	"crypto/sha256"
	"encoding/hex"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

var (
	advapi32  = syscall.NewLazyDLL("advapi32.dll")
	user32    = syscall.NewLazyDLL("user32.dll")
	kernel32  = syscall.NewLazyDLL("kernel32.dll")
	pRegOpen  = advapi32.NewProc("RegOpenKeyExW")
	pRegCreat = advapi32.NewProc("RegCreateKeyExW")
	pRegQuery = advapi32.NewProc("RegQueryValueExW")
	pRegSet   = advapi32.NewProc("RegSetValueExW")
	pRegClose = advapi32.NewProc("RegCloseKey")
	pMsgBox   = user32.NewProc("MessageBoxW")
	pVolInfo  = kernel32.NewProc("GetVolumeInformationW")
)

const (
	hkeyCU         = 0x80000001
	hkeyLM         = 0x80000002
	keyRead        = 0x20019
	keyWrite       = 0x20006
	keyWow64_64    = 0x0100
	regSZ          = 1
	createNoWindow = 0x08000000
)

func u16(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }

func regRead(root uintptr, path, name string, flags uint32) string {
	var h syscall.Handle
	if r, _, _ := pRegOpen.Call(root, uintptr(unsafe.Pointer(u16(path))), 0, uintptr(keyRead|flags), uintptr(unsafe.Pointer(&h))); r != 0 {
		return ""
	}
	defer pRegClose.Call(uintptr(h))
	var typ, n uint32
	if r, _, _ := pRegQuery.Call(uintptr(h), uintptr(unsafe.Pointer(u16(name))), 0, uintptr(unsafe.Pointer(&typ)), 0, uintptr(unsafe.Pointer(&n))); r != 0 || n == 0 {
		return ""
	}
	buf := make([]uint16, n/2+1)
	if r, _, _ := pRegQuery.Call(uintptr(h), uintptr(unsafe.Pointer(u16(name))), 0, uintptr(unsafe.Pointer(&typ)), uintptr(unsafe.Pointer(&buf[0])), uintptr(unsafe.Pointer(&n))); r != 0 {
		return ""
	}
	return syscall.UTF16ToString(buf)
}

func regWrite(path, name, val string) {
	var h syscall.Handle
	var disp uint32
	if r, _, _ := pRegCreat.Call(hkeyCU, uintptr(unsafe.Pointer(u16(path))), 0, 0, 0, keyWrite, 0, uintptr(unsafe.Pointer(&h)), uintptr(unsafe.Pointer(&disp))); r != 0 {
		return
	}
	defer pRegClose.Call(uintptr(h))
	d, _ := syscall.UTF16FromString(val)
	pRegSet.Call(uintptr(h), uintptr(unsafe.Pointer(u16(name))), 0, regSZ, uintptr(unsafe.Pointer(&d[0])), uintptr(len(d)*2))
}

const regPath = `Software\TallyBusinessDashboard`

func regGetLicence(name string) string { return regRead(hkeyCU, regPath, name, 0) }
func regSetLicence(name, s string)     { regWrite(regPath, name, s) }

var machineCache string

// machineID identifies this computer (Windows installation id + system drive serial).
func machineID() string {
	if machineCache != "" {
		return machineCache
	}
	guid := regRead(hkeyLM, `SOFTWARE\Microsoft\Cryptography`, "MachineGuid", keyWow64_64)
	var serial uint32
	pVolInfo.Call(uintptr(unsafe.Pointer(u16(`C:\`))), 0, 0, uintptr(unsafe.Pointer(&serial)), 0, 0, 0, 0)
	if guid == "" {
		guid = hostName()
	}
	h := sha256.Sum256([]byte(strings.ToLower(guid) + "|" + hex.EncodeToString([]byte{byte(serial >> 24), byte(serial >> 16), byte(serial >> 8), byte(serial)})))
	x := strings.ToUpper(hex.EncodeToString(h[:8]))
	machineCache = x[0:4] + "-" + x[4:8] + "-" + x[8:12] + "-" + x[12:16]
	return machineCache
}

func hostName() string { h, _ := os.Hostname(); return h }

func appDataDir() string {
	b := os.Getenv("LOCALAPPDATA")
	if b == "" {
		b, _ = os.UserConfigDir()
	}
	return filepath.Join(b, "TallyDashboard")
}

func msgBox(title, text string) {
	pMsgBox.Call(0, uintptr(unsafe.Pointer(u16(text))), uintptr(unsafe.Pointer(u16(title))), 0x40)
}

func msgYesNo(title, text string) bool {
	r, _, _ := pMsgBox.Call(0, uintptr(unsafe.Pointer(u16(text))), uintptr(unsafe.Pointer(u16(title))), 0x24)
	return r == 6
}

func hideWindow(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
}

func findBrowser() string {
	var c []string
	for _, base := range []string{os.Getenv("ProgramFiles"), os.Getenv("ProgramFiles(x86)"), os.Getenv("LOCALAPPDATA")} {
		if base != "" {
			c = append(c, filepath.Join(base, `Google\Chrome\Application\chrome.exe`))
		}
	}
	for _, base := range []string{os.Getenv("ProgramFiles(x86)"), os.Getenv("ProgramFiles"), os.Getenv("LOCALAPPDATA")} {
		if base != "" {
			c = append(c, filepath.Join(base, `Microsoft\Edge\Application\msedge.exe`))
		}
	}
	for _, p := range c {
		if st, err := os.Stat(p); err == nil && !st.IsDir() {
			return p
		}
	}
	return ""
}

// openWindow shows the dashboard in its own app window (Chrome first: Edge may use IE mode for local pages).
func openWindow(url string) {
	if b := findBrowser(); b != "" {
		prof := filepath.Join(dataDir, "window")
		cmd := exec.Command(b, "--app="+url, "--start-maximized", "--user-data-dir="+prof, "--no-first-run", "--no-default-browser-check")
		if cmd.Start() == nil {
			return
		}
	}
	exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
}

// ---------------------------------------------------------------- install / uninstall
var pRegDelete = advapi32.NewProc("RegDeleteKeyW")

const appName = "Tally Business Dashboard"
const uninstKey = `Software\Microsoft\Windows\CurrentVersion\Uninstall\TallyBusinessDashboard`

func installDir() string {
	return filepath.Join(os.Getenv("LOCALAPPDATA"), "Programs", "TallyBusinessDashboard")
}

func expandWin(s string) string {
	for {
		i := strings.Index(s, "%")
		if i < 0 {
			return s
		}
		j := strings.Index(s[i+1:], "%")
		if j < 0 {
			return s
		}
		s = s[:i] + os.Getenv(s[i+1:i+1+j]) + s[i+2+j:]
	}
}

func desktopDir() string {
	if d := regRead(hkeyCU, `Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders`, "Desktop", 0); d != "" {
		return expandWin(d)
	}
	h, _ := os.UserHomeDir()
	return filepath.Join(h, "Desktop")
}
func startMenuDir() string {
	return filepath.Join(os.Getenv("APPDATA"), `Microsoft\Windows\Start Menu\Programs`)
}

func makeShortcut(lnk, target, args, desc string) {
	ps := "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('" + strings.ReplaceAll(lnk, "'", "''") + "');" +
		"$s.TargetPath='" + strings.ReplaceAll(target, "'", "''") + "';$s.Arguments='" + args + "';" +
		"$s.WorkingDirectory='" + strings.ReplaceAll(filepath.Dir(target), "'", "''") + "';$s.IconLocation='" + strings.ReplaceAll(target, "'", "''") + ",0';" +
		"$s.Description='" + desc + "';$s.Save()"
	cmd := exec.Command("powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps)
	hideWindow(cmd)
	if cmd.Run() == nil {
		if _, err := os.Stat(lnk); err == nil {
			return
		}
	}
	// fallback without PowerShell: an Internet shortcut to the local program
	u := strings.TrimSuffix(lnk, ".lnk") + ".url"
	os.WriteFile(u, []byte("[InternetShortcut]\r\nURL=file:///"+filepath.ToSlash(target)+"\r\nIconFile="+target+"\r\nIconIndex=0\r\n"), 0644)
}

func regSetIn(path, name, val string) { regWrite(path, name, val) }

// isSetupRun: the file is named like "...Setup....exe" and is not the installed copy.
func isSetupRun() bool {
	self, _ := os.Executable()
	n := strings.ToLower(filepath.Base(self))
	return strings.Contains(n, "setup") && !strings.EqualFold(filepath.Dir(self), installDir())
}

func runSetup() {
	self, _ := os.Executable()
	if !msgYesNo(appName+" - Setup", "Install "+appName+" "+appVersion+" on this computer?\n\nIt will be installed for this Windows user in:\n"+installDir()+"\n\nShortcuts are added on the Desktop and in the Start menu.\nNo licence key is needed. It works with TallyPrime open, or from a folder of Tally CSV files.") {
		return
	}
	k := exec.Command("taskkill", "/FI", "PID ne "+strconv.Itoa(os.Getpid()), "/IM", "TallyDashboard.exe", "/F") // not this uninstaller itself
	hideWindow(k)
	k.Run()
	time.Sleep(700 * time.Millisecond)
	dir := installDir()
	if err := os.MkdirAll(dir, 0755); err != nil {
		msgBox(appName, "Setup could not create the folder:\n"+err.Error())
		return
	}
	b, err := os.ReadFile(self)
	if err != nil {
		msgBox(appName, "Setup could not read itself:\n"+err.Error())
		return
	}
	target := filepath.Join(dir, "TallyDashboard.exe")
	tmp := target + ".new"
	if err := os.WriteFile(tmp, b, 0755); err != nil {
		msgBox(appName, "Setup could not write the program:\n"+err.Error())
		return
	}
	// a running program cannot be deleted but can be renamed: move it aside, then put the new one in place
	old := target + ".old"
	os.Remove(old)
	os.Rename(target, old)
	os.Remove(target)
	if err := os.Rename(tmp, target); err != nil {
		msgBox(appName, "Setup could not replace the program (is it still open?):\n"+err.Error())
		return
	}
	makeShortcut(filepath.Join(desktopDir(), appName+".lnk"), target, "", appName)
	makeShortcut(filepath.Join(startMenuDir(), appName+".lnk"), target, "", appName)
	makeShortcut(filepath.Join(startMenuDir(), "Uninstall "+appName+".lnk"), target, "--uninstall", "Remove "+appName)
	regSetIn(uninstKey, "DisplayName", appName)
	regSetIn(uninstKey, "DisplayVersion", appVersion)
	regSetIn(uninstKey, "Publisher", appName)
	regSetIn(uninstKey, "DisplayIcon", target)
	regSetIn(uninstKey, "InstallLocation", dir)
	regSetIn(uninstKey, "UninstallString", "\""+target+"\" --uninstall")
	regSetIn(uninstKey, "InstallDate", time.Now().Format("20060102"))
	exec.Command(target).Start()
}

func uninstall() {
	if !msgYesNo(appName, "Remove "+appName+" from this computer?") {
		return
	}
	keepData := msgYesNo(appName, "Keep your licences and company data?\n\nYes = keep (recommended: reinstalling later needs no new key)\nNo = delete everything")
	k := exec.Command("taskkill", "/FI", "PID ne "+strconv.Itoa(os.Getpid()), "/IM", "TallyDashboard.exe", "/F") // not this uninstaller itself
	hideWindow(k)
	k.Run()
	for _, p := range []string{filepath.Join(desktopDir(), appName+".lnk"), filepath.Join(desktopDir(), appName+".url"),
		filepath.Join(startMenuDir(), appName+".lnk"), filepath.Join(startMenuDir(), appName+".url"), filepath.Join(startMenuDir(), "Uninstall "+appName+".lnk")} {
		os.Remove(p)
	}
	pRegDelete.Call(hkeyCU, uintptr(unsafe.Pointer(u16(uninstKey))))
	if !keepData {
		os.RemoveAll(dataDir)
		pRegDelete.Call(hkeyCU, uintptr(unsafe.Pointer(u16(regPath))))
	}
	c := exec.Command("cmd", "/c", "ping 127.0.0.1 -n 3 >nul & rmdir /s /q \""+installDir()+"\"")
	hideWindow(c)
	c.Start()
	msgBox(appName, appName+" has been removed.")
}
