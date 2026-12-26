package syslog

import (
	"encoding/json"
	"regexp"
	"strings"
	"time"
)

// pfSense and OPNsense share a packet filter and its log: `filterlog` with the
// columns in https://docs.netgate.com/pfsense/en/latest/monitoring/logs/raw-filter-format.html.
// Their web console, VPN and intrusion detection log as separate programs.
var (
	idsLine = regexp.MustCompile(`\[\d+:(\d+):\d+\]\s+(.*?)\s+(?:\[Classification:\s*([^\]]*)\]\s*)?\[Priority:\s*(\d+)\](?:\s*:)?\s*\{([^}]+)\}\s*(\S+)\s*->\s*(\S+)`)

	pfLogin  = regexp.MustCompile(`(?i)(successful login|authentication error|authenticated successfully|could not authenticate|failed authentication)\s*(?:for\s+)?(?:user\s+)?'([^']+)'.*?from:?\s*([0-9A-Fa-f.:]+)`)
	pfConfig = regexp.MustCompile(`Configuration Change: ([^@\s]+)@([0-9A-Fa-f.:]+)[^:]*:\s*(.*)`)
	ovpnUser = regexp.MustCompile(`user '([^']+)' (authenticated|could not authenticate)`)
	guardHit = regexp.MustCompile(`(?:Attack from|Blocking) "([0-9A-Fa-f.:]+)(?:/\d+)?"`)
)

func readPF(msg *Message, _ *time.Location) *FirewallEvent {
	product := "pfSense"
	if hasAny(msg.Hostname, "opnsense") || strings.Contains(msg.Raw, `[meta sequenceId=`) {
		product = "OPNsense"
	}
	e := &FirewallEvent{Vendor: product, Product: product, Time: msg.Timestamp, Hostname: msg.Hostname}

	switch strings.ToLower(msg.AppName) {
	case "filterlog":
		if !readFilterlog(e, msg.Message) {
			return nil
		}
		return e
	case "snort", "suricata":
		// Both also run on ordinary servers, where neither firewall is involved.
		if product == "pfSense" && msg.Hostname != "" {
			e.Product = strings.ToUpper(msg.AppName[:1]) + strings.ToLower(msg.AppName[1:])
			e.Vendor = e.Product
		}
		return readIDS(e, msg)
	case "php-fpm", "audit", "opnsense", "configd.py":
		if m := pfLogin.FindStringSubmatch(msg.Message); m != nil {
			e.Kind, e.User, e.SrcIP, e.Action = kindAuth, m[2], m[3], "failure"
			if hasAny(m[1], "successful") {
				e.Action = "success"
			}
			e.Title = "Firewall console sign-in " + e.Action
			return e
		}
		if m := pfConfig.FindStringSubmatch(msg.Message); m != nil {
			e.Kind, e.User, e.SrcIP, e.Title = kindConfig, m[1], m[2], m[3]
			return e
		}
	case "openvpn":
		if m := ovpnUser.FindStringSubmatch(msg.Message); m != nil {
			e.Kind, e.User, e.Action = kindAuth, m[1], "success"
			if m[2] != "authenticated" {
				e.Action = "failure"
			}
			e.Title = "VPN sign-in " + e.Action
			return e
		}
	case "sshguard":
		if m := guardHit.FindStringSubmatch(msg.Message); m != nil {
			e.Kind, e.Severity, e.SrcIP, e.Action, e.Title = kindThreat, "medium", m[1], "blocked", "Repeated failed sign-ins to the firewall"
			return e
		}
	}
	return nil
}

func readFilterlog(e *FirewallEvent, text string) bool {
	col := strings.Split(text, ",")
	if len(col) < 9 {
		return false
	}
	var src, ports int
	switch col[8] {
	case "4":
		src, ports = 18, 20
		if len(col) <= 19 {
			return false
		}
		e.Proto = col[16]
	case "6":
		src, ports = 15, 17
		if len(col) <= 16 {
			return false
		}
		e.Proto = col[12]
	default:
		return false
	}
	e.Kind, e.Action, e.Rule = kindTraffic, outcome(col[6]), first(map[string]string{"tracker": col[3], "rule": col[0]}, "tracker", "rule")
	e.SrcIP, e.DstIP = col[src], col[src+1]
	if proto := strings.ToLower(e.Proto); (proto == "tcp" || proto == "udp") && len(col) > ports+1 {
		e.SrcPort, e.DstPort = col[ports], col[ports+1]
	}
	e.Title = "Connection " + e.Action + " on " + col[4]
	return true
}

// readIDS reads Snort's and Suricata's one-line alert, and Suricata's EVE JSON.
func readIDS(e *FirewallEvent, msg *Message) *FirewallEvent {
	e.Kind, e.EventCode = kindThreat, strings.ToLower(msg.AppName)
	if m := idsLine.FindStringSubmatch(msg.Message); m != nil {
		e.EventCode += ":" + m[1]
		e.Title, e.Category, e.Severity, e.Proto = m[2], m[3], snortPriority(m[4]), m[5]
		e.SrcIP, e.SrcPort = splitEnd(m[6])
		e.DstIP, e.DstPort = splitEnd(m[7])
		e.Action = "allowed"
		if hasAny(msg.Message, "[drop]", "[wdrop]", "[block]") {
			e.Action = "blocked"
		}
		return e
	}
	open := strings.IndexByte(msg.Message, '{')
	if open < 0 {
		return nil
	}
	var eve struct {
		Timestamp string      `json:"timestamp"`
		EventType string      `json:"event_type"`
		SrcIP     string      `json:"src_ip"`
		SrcPort   json.Number `json:"src_port"`
		DestIP    string      `json:"dest_ip"`
		DestPort  json.Number `json:"dest_port"`
		Proto     string      `json:"proto"`
		Alert     struct {
			Action, Signature, Category string
			SignatureID                 json.Number `json:"signature_id"`
			Severity                    json.Number `json:"severity"`
		} `json:"alert"`
	}
	if json.Unmarshal([]byte(msg.Message[open:]), &eve) != nil || eve.EventType != "alert" {
		return nil
	}
	if t, err := time.Parse("2006-01-02T15:04:05.999999-0700", eve.Timestamp); err == nil {
		e.Time = t.UTC().Format(time.RFC3339Nano)
	}
	e.EventCode += ":" + eve.Alert.SignatureID.String()
	e.Title, e.Category, e.Severity = eve.Alert.Signature, eve.Alert.Category, snortPriority(eve.Alert.Severity.String())
	e.SrcIP, e.SrcPort, e.DstIP, e.DstPort = eve.SrcIP, eve.SrcPort.String(), eve.DestIP, eve.DestPort.String()
	e.Proto, e.Action = eve.Proto, outcome(eve.Alert.Action)
	return e
}

// splitEnd separates `198.51.100.7:443`. An IPv6 end is written without brackets,
// so its last group is the port only when what precedes it is still an address.
func splitEnd(s string) (string, string) {
	if cleanIP(s) != "" && !strings.Contains(s, ".") {
		return s, ""
	}
	if i := strings.LastIndexByte(s, ':'); i > 0 && cleanIP(s[:i]) != "" {
		return s[:i], s[i+1:]
	}
	return s, ""
}
