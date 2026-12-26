package syslog

import (
	"encoding/csv"
	"regexp"
	"strings"
	"time"
)

// Palo Alto PAN-OS writes comma-separated values whose fourth column names the
// log type. Column numbers are from Palo Alto's "Syslog Field Descriptions".
var (
	panStart  = regexp.MustCompile(`(?:^|[\s>])(\d*,\d{4}/\d\d/\d\d \d\d:\d\d:\d\d,[^,]*,(?:TRAFFIC|THREAT|SYSTEM|CONFIG|GLOBALPROTECT|AUTHENTICATION|AUTH|HIP-?MATCH|USERID|CORRELATION|DECRYPTION),)`)
	panThreat = regexp.MustCompile(`^(.*)\((\d+)\)$`)
	panUser   = regexp.MustCompile(`(?i)(?:for user|User|user)\s+'?([^'\s,.]+(?:\.[^'\s,.]+)*)'?`)
	panFrom   = regexp.MustCompile(`(?i)From:\s*([0-9A-Fa-f.:]+[0-9A-Fa-f])`)
)

const panClock = "2006/01/02 15:04:05"

func readPANOS(msg *Message, zone *time.Location) *FirewallEvent {
	if !strings.Contains(msg.Raw, ",") {
		return nil
	}
	at := panStart.FindStringSubmatchIndex(msg.Raw)
	if at == nil {
		return nil
	}
	reader := csv.NewReader(strings.NewReader(msg.Raw[at[2]:]))
	reader.FieldsPerRecord, reader.LazyQuotes = -1, true
	row, err := reader.Read()
	if err != nil {
		return nil
	}
	col := func(i int) string {
		if i < len(row) {
			return strings.TrimSpace(row[i])
		}
		return ""
	}
	e := &FirewallEvent{Vendor: "Palo Alto Networks", Product: "PAN-OS", EventCode: strings.ToLower(col(3)), Hostname: msg.Hostname}
	if e.Time = parseZoned(col(6), zone, panClock); e.Time == "" {
		e.Time = parseZoned(col(1), zone, panClock)
	}
	subtype := strings.ToLower(col(4))

	switch col(3) {
	case "TRAFFIC", "THREAT", "DECRYPTION":
		e.Kind, e.SrcIP, e.DstIP, e.Rule = kindTraffic, col(7), col(8), col(11)
		e.User, e.SrcPort, e.DstPort = col(12), col(24), col(25)
		e.Proto, e.Action = col(29), outcome(col(30))
		if col(3) != "THREAT" {
			e.Title = "Connection " + e.Action + " (" + col(14) + ")"
			break
		}
		e.EventCode, e.Severity, e.Category = "threat:"+subtype, severityWord(col(34)), col(33)
		name := col(32)
		if m := panThreat.FindStringSubmatch(name); m != nil && m[1] != "" {
			name = strings.TrimSpace(m[1])
		}
		if subtype == "url" {
			e.URL, e.Title = col(31), "Web request "+e.Action+": "+col(31)
		} else {
			e.FileName, e.Title = col(31), name
			e.SHA256 = col(43)
		}
		// URL, file and data lines are the browsing log until they say otherwise.
		browsing := subtype == "url" || subtype == "file" || subtype == "data"
		if e.Severity != "info" && e.Severity != "" && !(browsing && e.Severity == "low") {
			e.Kind = kindThreat
		}
	case "HIPMATCH", "HIP-MATCH":
		e.User, e.SrcIP, e.Title = col(7), col(11), "GlobalProtect host check: "+col(12)
	case "USERID":
		e.SrcIP, e.User, e.Title = col(8), col(9), "User mapping "+subtype
	case "GLOBALPROTECT":
		e.Kind, e.User, e.SrcIP = kindAuth, col(12), col(15)
		e.Title = "GlobalProtect " + strings.ReplaceAll(col(8), "-", " ")
		switch strings.ToLower(col(28)) {
		case "success":
			e.Action = "success"
		case "failure":
			e.Action = "failure"
		}
		if col(9) != "login" && e.Action == "success" {
			e.Kind = kindSystem // tunnel housekeeping, not a sign-in
		}
	case "AUTHENTICATION", "AUTH":
		e.Kind, e.SrcIP, e.User = kindAuth, col(8), col(9)
		e.Title = strings.TrimSpace("Authentication " + first(map[string]string{"a": col(18), "b": col(20)}, "a", "b"))
		switch text := col(18) + " " + col(20); {
		case hasAny(text, "success", "succeeded"):
			e.Action = "success"
		case hasAny(text, "fail", "denied", "timeout", "invalid", "no user activity"):
			e.Action = "failure"
		}
	case "CONFIG":
		e.Kind, e.SrcIP, e.User, e.Action = kindConfig, col(7), col(10), strings.ToLower(col(12))
		e.Title = strings.TrimSpace("Configuration " + col(9) + ": " + col(13))
	case "CORRELATION":
		// Palo Alto's own verdict that a host looks compromised.
		e.Kind, e.SrcIP, e.User, e.Category = kindThreat, col(7), col(8), col(9)
		if e.Severity = severityWord(col(10)); e.Severity == "" {
			e.Severity = "medium"
		}
		e.Title = first(map[string]string{"evidence": row[len(row)-1], "name": col(16)}, "name", "evidence")
	default:
		e.Title = col(14)
		if hasAny(col(8), "auth-fail", "auth-success") || (hasAny(e.Title, "authenticat") && hasAny(e.Title, "fail")) {
			e.Kind, e.Action = kindAuth, "success"
			if hasAny(col(8)+e.Title, "fail") {
				e.Action = "failure"
			}
			if m := panUser.FindStringSubmatch(e.Title); m != nil {
				e.User = m[1]
			}
			if m := panFrom.FindStringSubmatch(e.Title); m != nil {
				e.SrcIP = m[1]
			}
		}
		if col(3) != "SYSTEM" {
			e.Title = "PAN-OS " + strings.ToLower(col(3)) + " log"
		}
	}
	return e
}
