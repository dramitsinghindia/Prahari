package syslog

import (
	"fmt"
	"net/netip"
	"regexp"
	"strconv"
	"strings"
	"time"
	_ "time/tzdata" // the runtime image carries no zone database
)

// FormatFirewall is a line one of the firewall readers understood.
//
// Firewalls write their own formats inside syslog, and as plain text they reach
// an analyst with the attacker's address buried in a sentence. Each reader here
// recognises one vendor by a marker that vendor always writes, and returns nil
// for anything else, so a line nobody recognises stays the message it was.
const FormatFirewall Format = "firewall"

// What a firewall line is about. The template turns it into an OCSF class, and
// the class is what decides whether it can become an alert by itself: only a
// threat can. A firewall logs every connection it allows or refuses, and an
// alert for each would bury the ones that matter.
const (
	kindThreat  = "threat"
	kindTraffic = "traffic"
	kindAuth    = "auth"
	kindConfig  = "config"
	kindSystem  = "system"
)

// FirewallEvent is one line in terms every vendor shares. Empty means the line
// did not say.
type FirewallEvent struct {
	Vendor, Product  string
	Kind             string
	Title            string
	Severity         string // info, low, medium, high, critical
	Action           string // allowed, blocked, success, failure, or the vendor's word
	EventCode        string
	Rule             string
	Category         string
	SrcIP, DstIP     string
	SrcPort, DstPort string
	Proto            string
	User             string
	URL              string
	FileName         string
	SHA256, SHA1     string
	MD5              string
	Time             string
	Hostname         string
}

// parseFirewall tries each vendor. The order is from the most distinctive marker
// to the least.
func parseFirewall(msg *Message, zone *time.Location) *FirewallEvent {
	var event *FirewallEvent
	for _, read := range []func(*Message, *time.Location) *FirewallEvent{
		readCisco, readCheckPoint, readPANOS, readSophos, readFortiGate, readPF,
	} {
		if event = read(msg, zone); event != nil {
			break
		}
	}
	if event == nil {
		return nil
	}
	if event.Proto = strings.TrimSpace(event.Proto); len(event.Proto) > 9 {
		event.Proto = "" // Check Point's "no protocol" is 4294967295
	}
	event.SrcIP, event.DstIP = cleanIP(event.SrcIP), cleanIP(event.DstIP)
	event.User = cleanUser(event.User)
	if event.Kind == "" {
		event.Kind = kindSystem
	}
	if event.Severity == "" || event.Kind != kindThreat {
		// The syslog level of a routine line says how the device files it, not
		// how bad it is: FortiGate logs a normal admin login as "alert".
		event.Severity = "info"
		if event.Kind == kindAuth && event.Action == "failure" {
			event.Severity = "medium"
		}
	}
	if event.Title == "" {
		event.Title = strings.TrimSpace(msg.Message)
	}
	return event
}

func (e *FirewallEvent) addTo(out map[string]any) {
	for key, value := range map[string]string{
		"fw_vendor": e.Vendor, "fw_product": e.Product, "fw_kind": e.Kind, "fw_title": e.Title,
		"fw_severity": e.Severity, "fw_action": e.Action, "fw_code": e.EventCode, "fw_rule": e.Rule,
		"fw_category": e.Category, "fw_src_ip": e.SrcIP, "fw_dst_ip": e.DstIP, "fw_proto": strings.ToLower(e.Proto),
		"fw_user": e.User, "fw_url": e.URL, "fw_file": e.FileName, "fw_time": e.Time, "fw_host": e.Hostname,
		"fw_description": e.describe(),
	} {
		if value != "" {
			out[key] = value
		}
	}
	for key, value := range map[string]string{"fw_src_port": e.SrcPort, "fw_dst_port": e.DstPort} {
		if port, err := strconv.Atoi(value); err == nil && port > 0 && port < 65536 {
			out[key] = port
		}
	}
	var prints []map[string]any
	for _, h := range []struct {
		id    int
		name  string
		value string
		size  int
	}{{3, "SHA-256", e.SHA256, 64}, {2, "SHA-1", e.SHA1, 40}, {1, "MD5", e.MD5, 32}} {
		if value := strings.ToLower(h.value); len(value) == h.size && isHex(value) {
			prints = append(prints, map[string]any{"algorithm_id": h.id, "algorithm": h.name, "value": value})
		}
	}
	if prints != nil {
		out["fw_fingerprints"] = prints
	}
	if e.Kind == kindAuth {
		switch e.Action {
		case "success":
			out["fw_status_id"], out["fw_status"] = 1, "Success"
		case "failure":
			out["fw_status_id"], out["fw_status"] = 2, "Failure"
			// Fusion's brute-force and password-spray rules count these names.
			out["login_event"], out["login_outcome"] = "authentication", "failure"
			for key, value := range map[string]string{"login_user": e.User, "login_src_ip": e.SrcIP, "login_host": e.Hostname} {
				if value != "" {
					out[key] = value
				}
			}
		}
	}
}

// describe is the sentence under the title: who, from where, to where, and what
// the firewall did about it.
func (e *FirewallEvent) describe() string {
	end := func(ip, port string) string {
		if ip == "" || port == "" || port == "0" {
			return ip
		}
		return netip.AddrPortFrom(mustAddr(ip), portNumber(port)).String()
	}
	parts := []string{e.Product}
	if e.Action != "" {
		parts = append(parts, e.Action)
	}
	if e.Proto != "" {
		parts = append(parts, strings.ToLower(e.Proto))
	}
	if src := end(e.SrcIP, e.SrcPort); src != "" {
		parts = append(parts, "from "+src)
	}
	if dst := end(e.DstIP, e.DstPort); dst != "" {
		parts = append(parts, "to "+dst)
	}
	text := strings.Join(parts, " ")
	for _, fact := range []struct{ label, value string }{
		{"User", e.User}, {"Category", e.Category}, {"File", e.FileName}, {"URL", e.URL}, {"Rule", e.Rule},
	} {
		if fact.value != "" {
			text += fmt.Sprintf(". %s: %s", fact.label, fact.value)
		}
	}
	return text
}

func mustAddr(s string) netip.Addr { a, _ := netip.ParseAddr(s); return a }

func portNumber(s string) uint16 { n, _ := strconv.ParseUint(s, 10, 16); return uint16(n) }

func cleanIP(s string) string {
	addr, err := netip.ParseAddr(strings.Trim(s, "[]() "))
	if err != nil || addr.IsUnspecified() {
		return ""
	}
	return addr.WithZone("").String()
}

// cleanUser drops the words vendors write when there was no user.
func cleanUser(s string) string {
	s = strings.TrimSpace(strings.Trim(strings.TrimSpace(s), `'"`))
	switch strings.ToLower(s) {
	case "", "-", "n/a", "not found", "****", "unknown", "*****", "no authentication required", "none", "<unknown>":
		return ""
	}
	return s
}

func isHex(s string) bool {
	return strings.Trim(s, "0123456789abcdef") == ""
}

// first returns the first non-empty value among the keys.
func first(kv map[string]string, keys ...string) string {
	for _, key := range keys {
		if value := strings.TrimSpace(kv[key]); value != "" && value != "N/A" {
			return value
		}
	}
	return ""
}

func hasAny(s string, words ...string) bool {
	s = strings.ToLower(s)
	for _, word := range words {
		if strings.Contains(s, word) {
			return true
		}
	}
	return false
}

// outcome reads the many words for "stopped it".
func outcome(word string) string {
	switch {
	case word == "":
		return ""
	case hasAny(word, "deny", "denied", "drop", "block", "reject", "reset", "prevent", "quarantin", "dropped", "clear_session", "sinkhole"):
		return "blocked"
	case hasAny(word, "allow", "accept", "pass", "permit", "detect", "monitor", "alert", "log-only", "close", "timeout", "start", "lookup", "trust", "exempt"):
		return "allowed"
	}
	return strings.ToLower(word)
}

// sentenceOutcome is outcome for a whole sentence, where no word means no answer.
func sentenceOutcome(text string) string {
	if word := outcome(text); word == "blocked" || word == "allowed" {
		return word
	}
	return ""
}

// zoneOffsets are the abbreviations firewalls write, in seconds. IST is India:
// Sophos's format came from Cyberoam. One not listed is read in the configured zone.
var zoneOffsets = map[string]int{
	"UTC": 0, "GMT": 0, "IST": 19800, "BST": 3600, "WEST": 3600, "CET": 3600, "CEST": 7200, "EST": -18000, "EDT": -14400,
	"CST": -21600, "CDT": -18000, "PST": -28800, "PDT": -25200, "JST": 32400, "AEST": 36000, "SGT": 28800, "GST": 14400,
}

var severityWords = map[string]string{
	"info": "info", "information": "info", "informational": "info", "notice": "info", "very low": "info",
	"low": "low", "medium": "medium", "moderate": "medium", "warning": "medium", "high": "high", "error": "high",
	"critical": "critical", "very high": "critical", "very-high": "critical", "alert": "critical", "emergency": "critical",
}

func severityWord(s string) string { return severityWords[strings.ToLower(strings.TrimSpace(s))] }

// snortPriority maps Snort and Suricata priorities, which run 1 (worst) to 4.
func snortPriority(s string) string {
	switch strings.TrimSpace(s) {
	case "1":
		return "high"
	case "2":
		return "medium"
	case "3":
		return "low"
	}
	return "info"
}

var kvKey = regexp.MustCompile(`(?:^|[\s,])([A-Za-z_][\w.-]*)=`)

// parseKV reads `key=value key="value with spaces"`. Sophos also writes values
// with spaces and no quotes, so an unquoted value runs to the next key.
func parseKV(text string) map[string]string {
	out := map[string]string{}
	for pos := 0; pos < len(text); {
		at := kvKey.FindStringSubmatchIndex(text[pos:])
		if at == nil {
			break
		}
		key, start := text[pos+at[2]:pos+at[3]], pos+at[1]
		var value string
		if start < len(text) && text[start] == '"' {
			end := start + 1
			for end < len(text) && (text[end] != '"' || text[end-1] == '\\') {
				end++
			}
			value, pos = text[start+1:end], min(end+1, len(text))
		} else {
			end := len(text)
			if next := kvKey.FindStringIndex(text[start:]); next != nil {
				end = start + next[0]
			}
			value, pos = strings.TrimSpace(text[start:end]), end
		}
		if _, seen := out[key]; !seen {
			out[key] = value
		}
	}
	return out
}

// parseZoned reads a timestamp that carries no zone, in the zone the firewalls
// are set to.
func parseZoned(value string, zone *time.Location, layouts ...string) string {
	for _, layout := range layouts {
		if t, err := time.ParseInLocation(layout, value, zone); err == nil {
			return t.UTC().Format(time.RFC3339Nano)
		}
	}
	return ""
}
