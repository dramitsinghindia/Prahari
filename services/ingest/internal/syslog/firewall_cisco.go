package syslog

import (
	"regexp"
	"strings"
	"time"
)

// Cisco ASA and Firepower (FTD) write `%ASA-4-106023: text`. The six digits name
// the message, and Cisco documents the sentence that goes with each.
var (
	ciscoTag = regexp.MustCompile(`%(ASA|FTD|PIX|FWSM|NGIPS)-(?:[A-Za-z][\w-]*-)?([0-7])-(\d{6}):?\s*`)

	// One end of a connection: `outside:203.0.113.9/443(LOCAL\user)`, or
	// `inside/10.0.0.5(2011)` in access-list lines.
	ciscoEnd   = `(?:NP Identity Ifc:|[^\s/()]+?[:/])??\(?([0-9A-Fa-f.:]*[0-9A-Fa-f][.:][0-9A-Fa-f.:]*)\)?(?:/(\d+)|\((\d+)\))?`
	ciscoPairs = []*regexp.Regexp{
		regexp.MustCompile(`(?i)\bsrc\s+` + ciscoEnd + `.*?\bdst\s+` + ciscoEnd),
		regexp.MustCompile(`(?i)(?:denied|permitted|est-allowed)\s+\S+\s+` + ciscoEnd + `.*?->\s*` + ciscoEnd),
		regexp.MustCompile(`()()()(?:packet:\s*)?` + ciscoEnd + `\s*==>\s*` + ciscoEnd),
		regexp.MustCompile(`(?i)\bfaddr\s+` + ciscoEnd + `.*?\bladdr\s+` + ciscoEnd),
		regexp.MustCompile(`(?i)\bfrom\s+` + ciscoEnd + `.*?\bto\s+` + ciscoEnd),
		regexp.MustCompile(`(?i)\bfor\s+` + ciscoEnd + `.*?\bto\s+` + ciscoEnd),
	}
	ciscoSingle = regexp.MustCompile(`(?i)(?:user IP\s*=\s*|\bIP\s*[=<]\s*|IP address:\s*|\bfrom\s+|Remote:|\bHost\s+)` + ciscoEnd)
	// Most specific first: the word after "user" is as often "authentication".
	ciscoUsers = []*regexp.Regexp{
		regexp.MustCompile(`(?i)\buser\s*=\s*(.*?)\s*(?::|,|\)|$)`),
		regexp.MustCompile(`User <([^>]*)>`),
		regexp.MustCompile(`(?i)\bUname:\s*([^\s,]+)`),
		regexp.MustCompile(`(?i)\buser "([^"]*)"`),
		regexp.MustCompile(`(?i)\buser '([^']*)'`),
		regexp.MustCompile(`\bUsername:\s*(\S+)`),
		regexp.MustCompile(`\bUser (\S+) (?:IP|did NOT)\b`),
		regexp.MustCompile(`(?:/\d+|[0-9a-f])(?: \([^)]*\))?\((?:LOCAL|[\w.-]+)\\([^),]+)`), // the identity on a connection
	}
	ciscoIKE    = regexp.MustCompile(`Local:(\S+):(\d+) Remote:(\S+):(\d+)`)
	ciscoProto  = regexp.MustCompile(`(?i)\b(tcp|udp|icmp|icmpv6|igmp|gre|esp|sctp)\b`)
	ciscoRule   = regexp.MustCompile(`(?:access-group\s+"([^"]+)"|access-list\s+(\S+))`)
	ciscoList   = regexp.MustCompile(`threat-level:\s*([\w-]+)(?:,\s*category:\s*([^,]+))?`)
	ciscoDomain = regexp.MustCompile(`resolved from \S+ list:\s*([^\s,]+)`)
	ciscoField  = regexp.MustCompile(`(?:^|, )([A-Z][A-Za-z0-9_]+): `)

	// The device's own clock, in any of the shapes a relay leaves it in.
	ciscoClock = regexp.MustCompile(`([A-Z][a-z]{2}\s+\d{1,2}(?:\s+\d{4})?\s+\d\d:\d\d:\d\d)(?:\.\d+)?|(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\S*)`)
	ciscoZone  = regexp.MustCompile(`\d\d:\d\d:\d\d(?:\.\d+)? ([A-Z]{3,4})\b`)
	hostToken  = regexp.MustCompile(`^[A-Za-z0-9][\w.-]*$`)
)

var (
	ciscoFailedAuth  = codes("113005 113006 113015 113016 113017 113021 109006 109025 308001 605004 611102 716039 722056 737035 750011 751020")
	ciscoGoodAuth    = codes("109005 113004 113008 113012 605005 611101 716038 716001 722051 113039")
	ciscoConfig      = codes("111001 111002 111003 111004 111005 111007 111008 111010 502101 502102 502103 502111 502112")
	ciscoAttack      = codes("106016 106017 106020 106021 106022 733101 733102 733103 733104 733105")
	ciscoSessionOpen = codes("302013 302015 302017 302020 302303")
)

func codes(list string) map[string]bool {
	out := map[string]bool{}
	for _, code := range strings.Fields(list) {
		out[code] = true
	}
	return out
}

func readCisco(msg *Message, zone *time.Location) *FirewallEvent {
	line := msg.Raw
	at := ciscoTag.FindStringSubmatchIndex(line)
	if at == nil {
		return nil
	}
	family, code, text := line[at[2]:at[3]], line[at[6]:at[7]], strings.TrimSpace(line[at[1]:])
	e := &FirewallEvent{Vendor: "Cisco", Product: "Cisco ASA", EventCode: code, Title: text}
	if family == "FTD" || family == "NGIPS" {
		e.Product = "Cisco Firepower"
	}
	ciscoHeader(e, line[:at[0]], zone)

	if strings.HasPrefix(code, "43000") {
		readFirepower(e, code, text)
		return e
	}

	if m := ciscoIKE.FindStringSubmatch(text); m != nil {
		e.DstIP, e.DstPort, e.SrcIP, e.SrcPort = m[1], m[2], m[3], m[4]
	}
	for _, pair := range ciscoPairs {
		if e.SrcIP != "" {
			break
		}
		if m := pair.FindStringSubmatch(text); m != nil {
			m = m[len(m)-6:]
			e.SrcIP, e.SrcPort, e.DstIP, e.DstPort = m[0], m[1]+m[2], m[3], m[4]+m[5]
		}
	}
	if e.SrcIP == "" {
		if m := ciscoSingle.FindStringSubmatch(text); m != nil {
			e.SrcIP, e.SrcPort = m[1], m[2]+m[3]
		}
	}
	// "Built outbound" names the far end first, so the first address is where it went.
	// An ICMP teardown gives no direction and names the far end first as well.
	if ciscoSessionOpen[code] && hasAny(text, " outbound ") || code == "302021" {
		e.SrcIP, e.SrcPort, e.DstIP, e.DstPort = e.DstIP, e.DstPort, e.SrcIP, e.SrcPort
	}
	if m := ciscoProto.FindString(text); m != "" {
		e.Proto = m
	}
	if m := ciscoRule.FindStringSubmatch(text); m != nil {
		e.Rule = m[1] + m[2]
	}
	for _, user := range ciscoUsers {
		if m := user.FindStringSubmatch(text); m != nil {
			if cleanIP(m[1]) == "" { // site-to-site VPN peers are "users" too
				e.User = m[1]
			}
			break
		}
	}

	switch {
	case ciscoFailedAuth[code] || (code == "315011" && hasAny(text, "authentication fail", "rejected")):
		e.Kind, e.Action = kindAuth, "failure"
	case ciscoGoodAuth[code]:
		e.Kind, e.Action = kindAuth, "success"
	case ciscoConfig[code]:
		e.Kind = kindConfig
	case ciscoAttack[code]:
		e.Kind, e.Severity, e.Action = kindThreat, "medium", sentenceOutcome(text)
	case code == "733100" && hasAny(text, "scanning"): // the other rates count the device's own load
		e.Kind, e.Severity, e.Title = kindThreat, "low", "Scanning rate exceeded"
	case strings.HasPrefix(code, "400"): // the built-in signature set
		e.Kind, e.Severity = kindThreat, "low"
	case strings.HasPrefix(code, "338"): // traffic with a listed botnet address or domain
		e.Kind, e.Severity, e.Action = kindThreat, "high", sentenceOutcome(text)
		if m := ciscoList.FindStringSubmatch(text); m != nil {
			e.Category = strings.TrimSpace(m[2])
			if s := severityWord(m[1]); s != "" {
				e.Severity = s
			}
		}
		if m := ciscoDomain.FindStringSubmatch(text); m != nil {
			e.URL, _, _ = strings.Cut(m[1], "/")
		}
		e.Title = "Traffic with a listed address: " + first(map[string]string{"name": e.URL, "ip": e.DstIP}, "name", "ip")
		if hasAny(text, "whitelisted") {
			e.Kind = kindTraffic
		}
	case strings.HasPrefix(code, "7331"), strings.HasPrefix(code, "746"):
	case hasAny(text, "deny", "denied", "discarded", "dropped", "blocked", "shunned"):
		e.Kind, e.Action = kindTraffic, "blocked"
	case e.DstIP != "":
		e.Kind, e.Action = kindTraffic, "allowed"
	}
	return e
}

// ciscoHeader finds the clock and the device name in whatever precedes the tag.
func ciscoHeader(e *FirewallEvent, header string, zone *time.Location) {
	if i := strings.IndexByte(header, '>'); i >= 0 && strings.HasPrefix(header, "<") {
		header = header[i+1:]
	}
	if clocks := ciscoClock.FindAllStringSubmatch(header, -1); clocks != nil {
		last := clocks[len(clocks)-1] // a relay puts its own first
		if names := ciscoZone.FindAllStringSubmatch(header, -1); names != nil {
			if offset, ok := zoneOffsets[names[len(names)-1][1]]; ok {
				zone = time.FixedZone("", offset)
			}
		}
		if last[2] != "" {
			e.Time = normaliseTimestamp(strings.TrimRight(last[2], "]: "), zone)
		} else {
			e.Time = normaliseTimestamp(strings.Join(strings.Fields(last[1]), " "), zone)
		}
	}
	for _, token := range strings.Fields(ciscoClock.ReplaceAllString(header, " ")) {
		token = strings.TrimRight(token, ":")
		if hostToken.MatchString(token) && token != "1" && zoneOffsets[token] == 0 && token != "UTC" && token != "GMT" && !strings.HasPrefix(token, "CiscoASA") {
			e.Hostname = token
			return
		}
	}
}

// readFirepower reads the `Key: value, Key: value` security events of FTD.
func readFirepower(e *FirewallEvent, code, text string) {
	kv := map[string]string{}
	keys := ciscoField.FindAllStringSubmatchIndex(text, -1)
	for i, at := range keys {
		end := len(text)
		if i+1 < len(keys) {
			end = keys[i+1][0]
		}
		if key := text[at[2]:at[3]]; kv[key] == "" {
			kv[key] = strings.TrimSpace(text[at[1]:end])
		}
	}
	e.SrcIP, e.DstIP = first(kv, "SrcIP", "InitiatorIP"), first(kv, "DstIP", "ResponderIP")
	e.SrcPort, e.DstPort = first(kv, "SrcPort", "InitiatorPort"), first(kv, "DstPort", "ResponderPort")
	e.Proto, e.User = kv["Protocol"], kv["User"]
	e.Rule = first(kv, "AccessControlRuleName", "ACPolicy")
	e.URL, e.FileName, e.SHA256 = first(kv, "URL", "URI"), kv["FileName"], kv["FileSHA256"]
	e.Action = outcome(first(kv, "InlineResult", "FileAction", "AccessControlRuleAction"))
	e.Kind = kindTraffic
	switch code {
	case "430001":
		e.Kind, e.Title, e.Category = kindThreat, kv["Message"], kv["Classification"]
		e.Severity = snortPriority(kv["Priority"])
		if e.Action == "" {
			e.Action = "allowed" // no inline result means it was only seen
		}
	case "430004", "430005":
		verdict := first(kv, "SHA_Disposition", "ThreatName", "FileSandboxStatus")
		name := first(kv, "ThreatName", "FileName")
		e.Title, e.Category = "File seen: "+name, verdict
		if named := first(kv, "ThreatName"); kv["SHA_Disposition"] == "Malware" || named != "" && !hasAny(named, "unknown", "invalid id") {
			e.Kind, e.Severity, e.Title = kindThreat, "high", "Malware: "+name
		}
	default:
		e.Title = "Connection " + e.Action
		if reason := first(kv, "AccessControlRuleReason"); hasAny(reason, "intrusion block", "file block", "ip block", "url block", "dns block") {
			e.Title += ": " + reason
		}
	}
}
