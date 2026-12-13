package main

import (
	"bytes"
	"crypto/md5"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
	"sync"
	"time"

	"github.com/blackmoon87/hikvision-cams-skill/web"
)

var (
	ipRe       = regexp.MustCompile(`^\d{1,3}(?:\.\d{1,3}){3}$`)
	chRe       = regexp.MustCompile(`^\d{1,4}$`)
	stripCidr  = regexp.MustCompile(`(?:\.0)?/\d+$`)
	chBlockRe  = regexp.MustCompile(`(?s)<InputProxyChannel[^>]*>(.*?)</InputProxyChannel>`)
	digestKVRe = regexp.MustCompile(`(\w+)=(?:"([^"]*)"|([^,\s]*))`)
)

type Camera struct {
	Channel  string `json:"channel"`
	StreamID string `json:"stream_id"`
	IP       string `json:"ip"`
	Name     string `json:"name"`
	NVR      string `json:"nvr"`
}

type Network struct {
	Subnet  string   `json:"subnet"`
	Label   string   `json:"label"`
	NVR     string   `json:"nvr"`
	Cameras []Camera `json:"cameras"`
}

type App struct {
	mu       sync.RWMutex
	user     string
	pass     string
	subnets  []string
	networks []Network
	client   *http.Client
}

func loadDotEnv(path string) map[string]string {
	out := map[string]string{}
	data, err := os.ReadFile(path)
	if err != nil {
		return out
	}
	for _, raw := range strings.Split(string(data), "\n") {
		line := strings.TrimSpace(raw)
		if line == "" || strings.HasPrefix(line, "#") || !strings.Contains(line, "=") {
			continue
		}
		parts := strings.SplitN(line, "=", 2)
		k := strings.TrimSpace(parts[0])
		v := strings.Trim(strings.TrimSpace(parts[1]), `"'`)
		out[k] = v
	}
	return out
}

func parseSubnets(raw string) []string {
	var out []string
	for _, s := range strings.Split(raw, ",") {
		s = stripCidr.ReplaceAllString(strings.TrimSpace(s), "")
		if s != "" {
			out = append(out, s)
		}
	}
	return out
}

func md5Hex(s string) string {
	sum := md5.Sum([]byte(s))
	return hex.EncodeToString(sum[:])
}

func randomHex(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

func extractTag(body, tag string) string {
	re := regexp.MustCompile(`<` + tag + `>(.*?)</` + tag + `>`)
	if m := re.FindStringSubmatch(body); len(m) > 1 {
		return strings.TrimSpace(m[1])
	}
	return ""
}

func (a *App) digestGet(rawURL string) (int, []byte, error) {
	a.mu.RLock()
	user, pass := a.user, a.pass
	a.mu.RUnlock()

	req, err := http.NewRequest("GET", rawURL, nil)
	if err != nil {
		return 0, nil, err
	}
	resp, err := a.client.Do(req)
	if err != nil {
		return 0, nil, err
	}
	body, _ := io.ReadAll(resp.Body)
	resp.Body.Close()

	if resp.StatusCode != http.StatusUnauthorized {
		return resp.StatusCode, body, nil
	}

	www := resp.Header.Get("WWW-Authenticate")
	if !strings.HasPrefix(strings.ToLower(www), "digest ") {
		return resp.StatusCode, body, nil
	}

	params := map[string]string{}
	for _, m := range digestKVRe.FindAllStringSubmatch(www[7:], -1) {
		val := m[2]
		if val == "" {
			val = m[3]
		}
		params[m[1]] = val
	}

	uri := req.URL.RequestURI()
	ha1 := md5Hex(fmt.Sprintf("%s:%s:%s", user, params["realm"], pass))
	ha2 := md5Hex(fmt.Sprintf("GET:%s", uri))

	var authHeader string
	if strings.Contains(params["qop"], "auth") {
		nc := "00000001"
		cnonce := randomHex(8)
		response := md5Hex(fmt.Sprintf("%s:%s:%s:%s:auth:%s", ha1, params["nonce"], nc, cnonce, ha2))
		authHeader = fmt.Sprintf(
			`Digest username="%s", realm="%s", nonce="%s", uri="%s", qop=auth, nc=%s, cnonce="%s", response="%s"`,
			user, params["realm"], params["nonce"], uri, nc, cnonce, response,
		)
	} else {
		response := md5Hex(fmt.Sprintf("%s:%s:%s", ha1, params["nonce"], ha2))
		authHeader = fmt.Sprintf(
			`Digest username="%s", realm="%s", nonce="%s", uri="%s", response="%s"`,
			user, params["realm"], params["nonce"], uri, response,
		)
	}

	req2, err := http.NewRequest("GET", rawURL, nil)
	if err != nil {
		return 0, nil, err
	}
	req2.Header.Set("Authorization", authHeader)
	resp2, err := a.client.Do(req2)
	if err != nil {
		return 0, nil, err
	}
	body2, _ := io.ReadAll(resp2.Body)
	resp2.Body.Close()
	return resp2.StatusCode, body2, nil
}

func detectLocalSubnet() string {
	conn, err := net.Dial("udp", "8.8.8.8:80")
	if err != nil {
		return ""
	}
	defer conn.Close()
	ip := conn.LocalAddr().(*net.UDPAddr).IP.String()
	parts := strings.Split(ip, ".")
	if len(parts) == 4 {
		return strings.Join(parts[:3], ".")
	}
	return ""
}

func tcpOpen(ip string, port int, timeout time.Duration) bool {
	conn, err := net.DialTimeout("tcp", fmt.Sprintf("%s:%d", ip, port), timeout)
	if err != nil {
		return false
	}
	conn.Close()
	return true
}

func probeRoutedSubnets(localPrefix string) []string {
	var cands []string
	for x := 0; x <= 100; x++ {
		cands = append(cands, fmt.Sprintf("192.168.%d", x))
	}
	for _, x := range []int{110, 120, 150, 168, 200, 254} {
		cands = append(cands, fmt.Sprintf("192.168.%d", x))
	}
	for _, x := range []int{0, 1, 10, 20, 50, 100} {
		cands = append(cands, fmt.Sprintf("172.16.%d", x))
	}
	var out []string
	var mu sync.Mutex
	var wg sync.WaitGroup
	sem := make(chan struct{}, 96)
	for _, p := range cands {
		if p == localPrefix {
			continue
		}
		wg.Add(1)
		go func(prefix string) {
			defer wg.Done()
			sem <- struct{}{}
			defer func() { <-sem }()
			gw := prefix + ".1"
			if tcpOpen(gw, 80, 300*time.Millisecond) || tcpOpen(gw, 443, 300*time.Millisecond) || tcpOpen(gw, 22, 300*time.Millisecond) {
				mu.Lock()
				out = append(out, prefix)
				mu.Unlock()
			}
		}(p)
	}
	wg.Wait()
	return out
}

func scanSubnetCamHosts(prefix string) []string {
	var hosts []string
	var mu sync.Mutex
	var wg sync.WaitGroup
	sem := make(chan struct{}, 128)
	for i := 1; i <= 254; i++ {
		wg.Add(1)
		go func(oct int) {
			defer wg.Done()
			sem <- struct{}{}
			defer func() { <-sem }()
			ip := fmt.Sprintf("%s.%d", prefix, oct)
			if tcpOpen(ip, 8000, 220*time.Millisecond) || tcpOpen(ip, 554, 220*time.Millisecond) {
				mu.Lock()
				hosts = append(hosts, ip)
				mu.Unlock()
			}
		}(i)
	}
	wg.Wait()
	return hosts
}

func (a *App) discoverAll() []Network {
	a.mu.RLock()
	configured := append([]string(nil), a.subnets...)
	a.mu.RUnlock()

	local := detectLocalSubnet()
	prefixes := configured
	if len(prefixes) == 0 {
		if local != "" {
			prefixes = append(prefixes, local)
		}
		prefixes = append(prefixes, probeRoutedSubnets(local)...)
	}

	seen := map[string]bool{}
	var nets []Network
	for _, p := range prefixes {
		if p == "" || seen[p] {
			continue
		}
		seen[p] = true
		hosts := scanSubnetCamHosts(p)
		if len(hosts) == 0 {
			continue
		}
		netEntry := a.buildNetwork(p, hosts)
		if len(netEntry.Cameras) > 0 {
			nets = append(nets, netEntry)
		}
	}
	return nets
}

func (a *App) buildNetwork(prefix string, hosts []string) Network {
	subnet := prefix + ".0/24"
	var nvrIP string
	type devInfo struct {
		ip, dtype, name string
		ok              bool
	}
	infos := make([]devInfo, len(hosts))
	var wg sync.WaitGroup
	sem := make(chan struct{}, 16)
	for i, h := range hosts {
		wg.Add(1)
		go func(idx int, ip string) {
			defer wg.Done()
			sem <- struct{}{}
			defer func() { <-sem }()
			code, body, err := a.digestGet(fmt.Sprintf("http://%s/ISAPI/System/deviceInfo", ip))
			if err == nil && code == 200 {
				s := string(body)
				infos[idx] = devInfo{ip: ip, dtype: extractTag(s, "deviceType"), name: extractTag(s, "deviceName"), ok: true}
			}
		}(i, h)
	}
	wg.Wait()

	var cams []Camera
	for _, inf := range infos {
		if inf.ok && strings.Contains(strings.ToUpper(inf.dtype), "NVR") {
			nvrIP = inf.ip
			code, body, err := a.digestGet(fmt.Sprintf("http://%s/ISAPI/ContentMgmt/InputProxy/channels", nvrIP))
			if err == nil && code == 200 {
				for _, m := range chBlockRe.FindAllStringSubmatch(string(body), -1) {
					blk := m[1]
					cid := extractTag(blk, "id")
					cip := extractTag(blk, "ipAddress")
					cnm := extractTag(blk, "name")
					if cnm == "" {
						cnm = "Camera " + cid
					}
					cams = append(cams, Camera{Channel: cid, StreamID: cid + "01", IP: cip, Name: cnm, NVR: nvrIP})
				}
			}
			break
		}
	}

	if len(cams) == 0 {
		idx := 1
		for _, inf := range infos {
			if inf.ok {
				nm := inf.name
				if nm == "" {
					nm = fmt.Sprintf("Camera %d", idx)
				}
				cams = append(cams, Camera{Channel: fmt.Sprintf("%d", idx), StreamID: "101", IP: inf.ip, Name: nm})
				idx++
			}
		}
	}

	return Network{Subnet: subnet, Label: "Network " + subnet, NVR: nvrIP, Cameras: cams}
}

func (a *App) fetchSnapshot(ip, streamID, nvr string) []byte {
	urls := []string{fmt.Sprintf("http://%s/ISAPI/Streaming/channels/101/picture", ip)}
	if nvr != "" {
		urls = append(urls,
			fmt.Sprintf("http://%s/ISAPI/Streaming/channels/%s/picture", nvr, streamID),
			fmt.Sprintf("http://%s/ISAPI/ContentMgmt/StreamingProxy/channels/%s/picture", nvr, streamID),
		)
	}
	for _, u := range urls {
		code, body, err := a.digestGet(u)
		if err == nil && code == 200 && len(body) > 1000 && bytes.HasPrefix(body, []byte{0xff, 0xd8}) {
			return body
		}
	}
	return nil
}

func openBrowser(url string) {
	switch runtime.GOOS {
	case "darwin":
		_ = exec.Command("open", url).Start()
	case "windows":
		_ = exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
	default:
		_ = exec.Command("xdg-open", url).Start()
	}
}

func firstNonEmpty(vals ...string) string {
	for _, v := range vals {
		if strings.TrimSpace(v) != "" {
			return strings.TrimSpace(v)
		}
	}
	return ""
}

func main() {
	exeDir := "."
	if exe, err := os.Executable(); err == nil {
		exeDir = filepath.Dir(exe)
	}
	envCwd := loadDotEnv(".env")
	envExe := loadDotEnv(filepath.Join(exeDir, ".env"))

	host := flag.String("host", "127.0.0.1", "Bind host")
	port := flag.Int("port", 8765, "Bind port")
	user := flag.String("user", firstNonEmpty(os.Getenv("HIK_USER"), envCwd["HIK_USER"], envExe["HIK_USER"]), "Hikvision username")
	pass := flag.String("pass", firstNonEmpty(os.Getenv("HIK_PASS"), envCwd["HIK_PASS"], envExe["HIK_PASS"]), "Hikvision password")
	subnetsFlag := flag.String("subnets", firstNonEmpty(os.Getenv("HIK_SUBNETS"), envCwd["HIK_SUBNETS"], envExe["HIK_SUBNETS"]), "Optional comma-separated /24 prefixes")
	noOpen := flag.Bool("no-open", false, "Do not auto-open browser")
	flag.Parse()

	app := &App{
		user:    *user,
		pass:    *pass,
		subnets: parseSubnets(*subnetsFlag),
		client:  &http.Client{Timeout: 4 * time.Second},
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write(web.IndexHTML)
	})
	mux.HandleFunc("/api/status", func(w http.ResponseWriter, r *http.Request) {
		app.mu.RLock()
		authed := app.user != "" && app.pass != ""
		curSubnets := strings.Join(app.subnets, ",")
		app.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"authenticated": authed, "subnets": curSubnets})
	})
	mux.HandleFunc("/api/login", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
			return
		}
		var req struct {
			User    string `json:"user"`
			Pass    string `json:"pass"`
			Subnets string `json:"subnets"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil || strings.TrimSpace(req.User) == "" || req.Pass == "" {
			http.Error(w, "username and password required", http.StatusBadRequest)
			return
		}
		app.mu.Lock()
		app.user = strings.TrimSpace(req.User)
		app.pass = req.Pass
		app.subnets = parseSubnets(req.Subnets)
		app.networks = nil
		app.mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]bool{"ok": true})
	})
	mux.HandleFunc("/api/networks", func(w http.ResponseWriter, r *http.Request) {
		app.mu.RLock()
		authed := app.user != "" && app.pass != ""
		cached := app.networks
		app.mu.RUnlock()
		if !authed {
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]any{"networks": []Network{}, "auth_required": true})
			return
		}
		if len(cached) == 0 {
			cached = app.discoverAll()
			app.mu.Lock()
			app.networks = cached
			app.mu.Unlock()
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"networks": cached})
	})
	mux.HandleFunc("/api/refresh", func(w http.ResponseWriter, r *http.Request) {
		app.mu.RLock()
		authed := app.user != "" && app.pass != ""
		app.mu.RUnlock()
		if !authed {
			http.Error(w, "login required", http.StatusUnauthorized)
			return
		}
		nets := app.discoverAll()
		app.mu.Lock()
		app.networks = nets
		app.mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"networks": nets})
	})
	mux.HandleFunc("/api/snapshot", func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query()
		ip := strings.TrimSpace(q.Get("ip"))
		ch := strings.TrimSpace(q.Get("ch"))
		if ch == "" {
			ch = "101"
		}
		nvr := strings.TrimSpace(q.Get("nvr"))
		if !ipRe.MatchString(ip) || !chRe.MatchString(ch) || (nvr != "" && !ipRe.MatchString(nvr)) {
			http.Error(w, "invalid params", http.StatusBadRequest)
			return
		}
		jpg := app.fetchSnapshot(ip, ch, nvr)
		if jpg == nil {
			http.Error(w, "snapshot failed", http.StatusBadGateway)
			return
		}
		w.Header().Set("Content-Type", "image/jpeg")
		w.Header().Set("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
		_, _ = w.Write(jpg)
	})

	addr := fmt.Sprintf("%s:%d", *host, *port)
	url := fmt.Sprintf("http://%s", addr)
	fmt.Printf("Hikvision Frame Viewer running at %s (low-frame JPEG: 5s / 10s / 30s)\n", url)
	if !*noOpen {
		go func() {
			time.Sleep(400 * time.Millisecond)
			openBrowser(url)
		}()
	}
	if err := http.ListenAndServe(addr, mux); err != nil {
		fmt.Fprintf(os.Stderr, "Error: %v\n", err)
		os.Exit(1)
	}
}
