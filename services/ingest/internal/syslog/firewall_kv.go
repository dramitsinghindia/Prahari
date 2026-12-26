package syslog

import (
	"regexp"
	"strconv"
	"strings"
	"time"
)

// ---- FortiGate ------------------------------------------------------------

// `logid` is ten digits on every FortiOS line and on nothing else we know of.
var (
	fortiMark = regexp.MustCompile(`(?:^|[\s>,])(?:logid|log_id)="?\d{10}"?(?:[\s,]|$)`)
	fortiFrom = regexp.MustCompile(`\(([0-9A-Fa-f.:]{3,45})\)`) // ui="ssh(192.0.2.10)"
)

func readFortiGate(msg *Message, zone *time.Location) *FirewallEvent {
	if !strings.Contains(msg.Raw, "type=") || !fortiMark.MatchString(msg.Raw) {
		return nil
	}
	kv := parseKV(msg.Raw)
	kind, subtype := strings.ToLower(kv["type"]), strings.ToLower(kv["subtype"])
	if kind == "" {
		return nil
	}
	e := &FirewallEvent{
		Vendor: "Fortinet", Product: "Fortinet FortiGate", EventCode: kv["logid"],
		SrcIP: first(kv, "srcip", "src", "remip"), DstIP: first(kv, "dstip", "dst", "locip"),
		SrcPort: first(kv, "srcport", "src_port"), DstPort: first(kv, "dstport", "dst_port"),
		Proto: protocolName(kv["proto"]), User: first(kv, "user", "unauthuser", "xauthuser"),
		Rule: first(kv, "policyname", "policyid"), URL: kv["url"], FileName: first(kv, "filename", "file"),
		SHA256: first(kv, "analyticscksum", "filehash", "checksum"), Hostname: first(kv, "devname", "devid"),
		Action: outcome(kv["action"]), Category: first(kv, "attackcat", "catdesc", "appcat"),
		Title: first(kv, "msg", "logdesc", "action"),
	}
	if host := kv["hostname"]; host != "" && strings.HasPrefix(e.URL, "/") {
		e.URL = host + e.URL
	}
	if e.SrcIP == "" {
		if m := fortiFrom.FindStringSubmatch(kv["ui"] + kv["userfrom"]); m != nil {
			e.SrcIP = m[1]
		}
	}
	e.Time = fortiTime(kv, zone)

	switch {
	case kind == "traffic":
		e.Kind, e.Title = kindTraffic, "Connection "+e.Action
		if service := kv["service"]; service != "" {
			e.Title += " (" + service + ")"
		}
	case kind == "utm" || kind == "ips" || kind == "virus" || kind == "anomaly":
		if kind != "utm" {
			subtype = kind
		}
		e.Kind = kindTraffic // web filter, application control, DNS, TLS: the browsing log
		botnet := first(kv, "botnetdomain", "botnetip") != "" || hasAny(kv["logdesc"]+kv["msg"], "botnet")
		switch {
		case subtype == "ips" || subtype == "anomaly":
			e.Kind, e.Title = kindThreat, first(kv, "attack", "attackname", "msg")
			e.Severity = severityWord(first(kv, "severity", "crlevel"))
		case subtype == "virus" && first(kv, "virus") != "":
			e.Kind, e.Title, e.Severity = kindThreat, "Malware: "+kv["virus"], "high"
		case subtype == "waf" && hasAny(kv["eventtype"], "signature"):
			e.Kind, e.Severity = kindThreat, severityWord(first(kv, "severity"))
		case botnet:
			e.Kind, e.Severity, e.Title = kindThreat, "high", "Botnet traffic: "+first(kv, "botnetdomain", "qname", "botnetip", "msg")
		}
		if e.Kind == kindThreat && e.Severity == "" {
			e.Severity = "medium"
		}
	case kind == "event":
		e.Kind = kindSystem
		text := kv["logdesc"] + " " + kv["msg"]
		login := kv["action"] == "login" || kv["action"] == "ssl-login-fail" || hasAny(kv["action"], "tunnel-up", "auth") || hasAny(kv["logdesc"], "login", "authentication")
		switch {
		case login && hasAny(kv["status"]+" "+kv["action"]+" "+kv["result"]+" "+text, "fail", "denied", "invalid", "locked"):
			e.Kind, e.Action = kindAuth, "failure"
		case login && hasAny(kv["status"]+" "+kv["action"]+" "+text, "success", "tunnel-up", "logged in"):
			e.Kind, e.Action = kindAuth, "success"
		case hasAny(kv["logdesc"], "configured", "config") && e.User != "":
			e.Kind = kindConfig
		}
	default:
		e.Kind = kindSystem
	}
	return e
}

func fortiTime(kv map[string]string, zone *time.Location) string {
	// Seconds, milliseconds, microseconds or nanoseconds, by version.
	if n, err := strconv.ParseInt(kv["eventtime"], 10, 64); err == nil && n > 0 {
		for n < 1e18 {
			n *= 1000
		}
		return time.Unix(0, n).UTC().Format(time.RFC3339Nano)
	}
	stamp := kv["date"] + " " + kv["time"]
	if kv["tz"] != "" {
		if t, err := time.Parse("2006-01-02 15:04:05 -0700", stamp+" "+strings.ReplaceAll(kv["tz"], ":", "")); err == nil {
			return t.UTC().Format(time.RFC3339Nano)
		}
	}
	return parseZoned(stamp, zone, "2006-01-02 15:04:05")
}

func protocolName(s string) string {
	switch s {
	case "1":
		return "icmp"
	case "6":
		return "tcp"
	case "17":
		return "udp"
	case "58":
		return "icmpv6"
	}
	return s
}

// ---- Sophos Firewall (SFOS, XG, XGS) ----------------------------------------

// Every SFOS line names a type and a component beside a twelve-digit log_id.
var sophosMark = regexp.MustCompile(`(?:^|\s)log_id="?\d{12}"? log_type="[^"]+" log_component="`)

func readSophos(msg *Message, zone *time.Location) *FirewallEvent {
	if !strings.Contains(msg.Raw, "log_component=") || !sophosMark.MatchString(msg.Raw) {
		return nil
	}
	kv := parseKV(msg.Raw)
	logType, component, subtype := kv["log_type"], kv["log_component"], kv["log_subtype"]
	if logType == "" {
		return nil
	}
	e := &FirewallEvent{
		Vendor: "Sophos", Product: "Sophos Firewall", EventCode: kv["log_id"], Kind: kindTraffic,
		SrcIP: first(kv, "src_ip", "sourceip", "srcip", "ipaddress"), DstIP: first(kv, "dst_ip", "destinationip", "localip"),
		SrcPort: first(kv, "src_port"), DstPort: first(kv, "dst_port"), Proto: kv["protocol"],
		User: first(kv, "user_name", "user", "username", "usrname"), Rule: first(kv, "fw_rule_name", "fw_rule_id"),
		URL: first(kv, "url", "domain"), FileName: first(kv, "filename", "file_name"),
		SHA256: first(kv, "sha256sum", "sha256"), SHA1: first(kv, "sha1sum"), MD5: first(kv, "md5sum"),
		Category: first(kv, "classification", "category", "http_category"), Action: outcome(first(kv, "log_subtype", "status")),
		Hostname: first(kv, "device_name"), Title: strings.TrimSpace(logType + " " + strings.ToLower(subtype)),
	}
	if e.Hostname == "SFW" {
		e.Hostname = msg.Hostname
	}
	e.Time = sophosTime(kv, zone)
	severity := severityWord(first(kv, "severity", "priority"))

	switch logType {
	case "Firewall":
		e.Title = "Connection " + e.Action + " (" + component + ")"
	case "IDP":
		e.Kind, e.Title = kindThreat, first(kv, "signature_msg", "message")
		if e.Severity = snortPriority(kv["rule_priority"]); kv["rule_priority"] == "" {
			e.Severity = severity
		}
	case "Anti-Virus", "Anti Virus":
		if virus := first(kv, "virus"); virus != "" {
			e.Kind, e.Severity, e.Title, e.Action = kindThreat, "high", "Malware: "+virus, "blocked"
		}
	case "ATP": // a computer inside talking to a known command server
		e.Kind, e.Severity, e.Title = kindThreat, "high", "Command and control: "+first(kv, "threatname", "url")
	case "Sandbox", "Sandstorm", "Zero day protection", "Zero-Day Protection":
		if hasAny(kv["reason"]+kv["status"], "malicious", "infected") || strings.EqualFold(subtype, "Denied") {
			e.Kind, e.Severity, e.Title = kindThreat, "high", "Sandbox verdict: "+first(kv, "reason", "filename", "log_subtype")
		}
	case "WAF":
		e.Title = strings.TrimSpace("Web request " + kv["method"] + " " + kv["url"])
		e.URL, e.DstIP = strings.TrimPrefix(kv["server"], "-")+kv["url"], first(kv, "localip")
		if reason := first(kv, "reason"); reason != "" && reason != "-" {
			e.Kind, e.Severity, e.Title, e.Action = kindThreat, "medium", reason+": "+first(kv, "extra", "url"), "blocked"
		}
	case "Event":
		e.Kind, e.Title, e.Action = kindSystem, first(kv, "message", "log_component"), strings.ToLower(kv["status"])
		if hasAny(component, "authentication") || (component == "GUI" || component == "CLI") && hasAny(e.Title, "logged in", "failed to login", "login") {
			e.Kind = kindAuth
			switch {
			case hasAny(kv["status"]+subtype+" "+e.Title, "fail", "denied"):
				e.Action = "failure"
			case hasAny(kv["status"], "success"):
				e.Action = "success"
			}
		} else if component == "GUI" || component == "CLI" {
			e.Kind = kindConfig
		}
	case "Content Filtering", "Anti-Spam", "SSL":
	default:
		// System Health reports CPU as `user=7.60%`.
		e.Kind, e.User = kindSystem, first(kv, "user_name")
	}
	if e.Kind == kindThreat && e.Severity == "" {
		e.Severity = "medium"
	}
	return e
}

func sophosTime(kv map[string]string, zone *time.Location) string {
	for _, layout := range []string{"2006-01-02T15:04:05-0700", time.RFC3339} {
		if t, err := time.Parse(layout, kv["timestamp"]); err == nil {
			return t.UTC().Format(time.RFC3339Nano)
		}
	}
	if offset, ok := zoneOffsets[kv["timezone"]]; ok {
		zone = time.FixedZone(kv["timezone"], offset)
	}
	return parseZoned(kv["date"]+" "+kv["time"], zone, "2006-01-02 15:04:05")
}

// ---- Check Point (Log Exporter) ---------------------------------------------

var (
	// Log Exporter's two syslog layouts; 2620 is Check Point's enterprise number.
	checkPointMark = regexp.MustCompile(`\bCheckPoint \S+ \S+ \[|\[Fields@1\.3\.6\.1\.4\.1\.2620 `)
	checkPointPair = regexp.MustCompile(`([A-Za-z0-9_]+)[:=]"((?:[^"\\]|\\.)*)"`)
)

func readCheckPoint(msg *Message, _ *time.Location) *FirewallEvent {
	if !strings.Contains(msg.Raw, "CheckPoint ") && !strings.Contains(msg.Raw, ".2620 ") {
		return nil
	}
	at := checkPointMark.FindStringIndex(msg.Raw)
	if at == nil {
		return nil
	}
	kv := map[string]string{}
	for _, m := range checkPointPair.FindAllStringSubmatch(msg.Raw[at[1]:], -1) {
		if _, seen := kv[m[1]]; !seen {
			kv[m[1]] = strings.NewReplacer(`\]`, "]", `\"`, `"`, `\\`, `\`).Replace(m[2])
		}
	}
	product := kv["product"]
	e := &FirewallEvent{
		Vendor: "Check Point", Product: "Check Point", EventCode: product, Kind: kindTraffic,
		SrcIP: first(kv, "src", "client_ip"), DstIP: first(kv, "dst"),
		SrcPort: kv["s_port"], DstPort: first(kv, "service", "service_id"), Proto: protocolName(kv["proto"]),
		User: first(kv, "src_user_name", "user", "administrator"), Rule: first(kv, "rule_name", "layer_name"),
		URL: first(kv, "resource"), FileName: kv["file_name"], SHA256: kv["file_sha256"], SHA1: kv["file_sha1"], MD5: kv["file_md5"],
		Category: first(kv, "attack", "malware_family", "appi_name"), Action: outcome(kv["action"]),
		Hostname: msg.Hostname, Time: msg.Timestamp,
	}
	// `Asha Rao (asha.rao@example.in)`: the account is the part in brackets.
	if i := strings.LastIndexByte(e.User, '('); i > 0 && strings.HasSuffix(e.User, ")") {
		e.User = e.User[i+1 : len(e.User)-1]
	}
	e.Title = strings.TrimSpace("Connection " + e.Action)

	threat := first(kv, "protection_name", "attack_info", "attack", "malware_action", "threat_prevention_policy")
	switch {
	case hasAny(kv["action"], "log in", "log out") || kv["operation"] == "Log In" || kv["operation"] == "Log Out":
		e.Kind, e.Action = kindAuth, "success"
		text := kv["action"] + " " + kv["audit_status"] + " " + kv["additional_info"] + " " + kv["status"]
		if hasAny(text, "fail") {
			e.Action = "failure"
		}
		if hasAny(kv["action"]+kv["operation"], "log out") {
			e.Kind = kindSystem
		}
		e.Title = strings.TrimSpace(first(kv, "additional_info", "action") + " (" + product + ")")
	case kv["operation"] != "" || kv["administrator"] != "" && kv["audit_status"] != "":
		e.Kind, e.Title = kindConfig, strings.TrimSpace(kv["operation"]+" "+kv["objectname"])
	case threat != "" && (kv["severity"] != "" || hasAny(product, "smartdefense", "ips", "anti", "threat")):
		e.Kind, e.Title = kindThreat, threat
		e.Severity = checkPointSeverity(kv["severity"])
	case hasAny(kv["action"], "failed log in"):
		e.Kind, e.Action = kindAuth, "failure"
	}
	return e
}

// checkPointSeverity reads the word, or the 0-4 code older exporters send.
func checkPointSeverity(s string) string {
	switch s {
	case "0":
		return "info"
	case "1":
		return "low"
	case "2":
		return "medium"
	case "3":
		return "high"
	case "4":
		return "critical"
	}
	if word := severityWord(s); word != "" {
		return word
	}
	return "medium"
}
