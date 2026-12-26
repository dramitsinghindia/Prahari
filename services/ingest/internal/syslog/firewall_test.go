package syslog

import (
	"context"
	"fmt"
	"strings"
	"testing"
	"time"
)

// Lines in each vendor's documented layout, with documentation addresses. The
// readers were checked against about 2,900 lines recorded from real devices;
// each case here is a shape those lines had and a first version got wrong or
// could have.
var firewallLines = []struct {
	name, line string
	class      int
	want       map[string]string // OCSF path -> value
}{
	{"asa denied connection",
		`<164>Dec 26 2026 10:00:00 fw1 : %ASA-4-106023: Deny tcp src outside:203.0.113.9/51544 dst inside:10.0.0.5/22 by access-group "OUT" [0x0, 0x0]`,
		4001, map[string]string{"src_endpoint.ip": "203.0.113.9", "src_endpoint.port": "51544", "dst_endpoint.ip": "10.0.0.5",
			"dst_endpoint.port": "22", "activity_name": "blocked", "device.name": "fw1", "firewall_rule.name": "OUT",
			"metadata.product.name": "Cisco ASA", "time": "2026-12-26T10:00:00Z", "severity": "Informational"}},
	{"asa names the far end first when the connection is outbound",
		`<166>Dec 26 10:00:00 fw1 %ASA-6-302013: Built outbound TCP connection 7 for outside:198.51.100.7/443 (198.51.100.7/443) to inside:10.0.0.5/50000 (10.0.0.5/50000)`,
		4001, map[string]string{"src_endpoint.ip": "10.0.0.5", "dst_endpoint.ip": "198.51.100.7", "dst_endpoint.port": "443", "activity_name": "allowed"}},
	{"asa failed vpn sign-in, where the word after user is not the user",
		`<166>Dec 26 2026 10:00:00 fw1 : %ASA-6-113005: AAA user authentication Rejected : reason = Invalid password : server = 10.0.0.9 : user = asha : user IP = 203.0.113.9`,
		3002, map[string]string{"actor.user.name": "asha", "src_endpoint.ip": "203.0.113.9", "status": "Failure", "severity": "Medium",
			"event_type": "authentication", "outcome": "failure", "user": "asha", "src_ip": "203.0.113.9", "hostname": "fw1"}},
	{"asa connection carrying an identity with a space",
		`Dec 26 2026 10:00:00: %ASA-6-302014: Teardown TCP connection 9 for outside:203.0.113.9/6379(LOCAL\Asha Rao) to inside:10.0.0.5/53 duration 0:35:58 bytes 27451`,
		4001, map[string]string{"actor.user.name": "Asha Rao", "src_endpoint.ip": "203.0.113.9"}},
	{"asa botnet filter",
		`<164>fw1 %ASA-4-338002: Dynamic filter monitored blacklisted TCP traffic from inside:10.0.0.5/33340 (10.0.0.5/33340) to outside:198.51.100.7/80 (198.51.100.7/80), destination 198.51.100.7 resolved from dynamic list: bad.example.com, threat-level: very-high, category: Malware`,
		2001, map[string]string{"message": "Traffic with a listed address: bad.example.com", "severity": "Critical", "activity_name": "allowed", "src_endpoint.ip": "10.0.0.5"}},
	{"firepower intrusion",
		`2026-12-26T10:00:00Z ftd1  %FTD-1-430001: SrcIP: 203.0.113.9, DstIP: 10.0.0.5, SrcPort: 55644, DstPort: 80, Protocol: tcp, Priority: 1, GID: 1, SID: 17279, Revision: 12, Message: SERVER-WEBAPP directory traversal, second part, Classification: Attempted User Privilege Gain, User: No Authentication Required, InlineResult: Blocked`,
		2001, map[string]string{"severity": "High", "src_endpoint.ip": "203.0.113.9", "activity_name": "blocked", "device.name": "ftd1", "actor.user.name": "",
			"metadata.product.name": "Cisco Firepower"}},
	{"sophos intrusion, in Indian time",
		`<28>device="SFW" date=2026-12-26 time=15:30:00 timezone="IST" device_name="XGS" device_id=X1 log_id=020804407002 log_type="IDP" log_component="Signatures" log_subtype="Drop" priority=Warning fw_rule_id=23 user_name="" signature_msg="PROTOCOL-DNS version attempt" classification="Attempted Information Leak" rule_priority=1 src_ip=203.0.113.9 dst_ip=10.0.0.5 protocol="UDP" src_port=58914 dst_port=53`,
		2001, map[string]string{"message": "PROTOCOL-DNS version attempt", "severity": "High", "src_endpoint.ip": "203.0.113.9", "time": "2026-12-26T10:00:00Z",
			"finding.types": "Attempted Information Leak", "metadata.product.name": "Sophos Firewall", "device.name": "XGS"}},
	{"sophos newer layout, with an unquoted value that has spaces",
		`<30>device_name="fw1" timestamp="2026-12-26T15:30:00+0530" device_model="XGS4500" log_id="010202601001" log_type="Firewall" log_component="Invalid Traffic" log_subtype="Denied" app_category=Information Technology src_ip="203.0.113.9" dst_ip="10.0.0.5"`,
		4001, map[string]string{"activity_name": "blocked", "src_endpoint.ip": "203.0.113.9", "time": "2026-12-26T10:00:00Z"}},
	{"sophos malware carries its hash",
		`<26>device="SFW" date=2026-12-26 time=10:00:00 timezone="UTC" device_name="XGS" log_id=030906208001 log_type="Anti-Virus" log_component="HTTP" log_subtype="Virus" virus="EICAR-AV-Test" url="http://bad.example.com/x.exe" src_ip=198.51.100.7 dst_ip=10.0.0.5 user_name="asha" sha1sum="3395856ce81f2b7382dee72602f798b642f14140"`,
		2001, map[string]string{"message": "Malware: EICAR-AV-Test", "actor.user.name": "asha", "http_request.url.text": "http://bad.example.com/x.exe",
			"fingerprint": "3395856ce81f2b7382dee72602f798b642f14140"}},
	{"fortigate intrusion, whose syslog level says alert either way",
		`<185>date=2026-12-26 time=15:30:00 devname="FG" devid="FG1" eventtime=1798279200000000000 tz="+0530" logid="0419016384" type="utm" subtype="ips" level="alert" severity="critical" srcip=203.0.113.9 dstip=10.0.0.5 srcport=446 dstport=80 proto=6 action="dropped" attack="Apache.Log4j.Error.Log.Remote.Code.Execution"`,
		2001, map[string]string{"message": "Apache.Log4j.Error.Log.Remote.Code.Execution", "severity": "Critical", "activity_name": "blocked",
			"connection_info.protocol_name": "tcp", "time": "2026-12-26T10:00:00Z", "device.name": "FG"}},
	{"fortigate failed admin sign-in, address only in ui",
		`<185>date=2026-12-26 time=10:00:00 devname="FG" tz="+0000" logid="0100032002" type="event" subtype="system" level="alert" logdesc="Admin login failed" user="admin" ui="ssh(203.0.113.9)" action="login" status="failed" msg="Administrator admin login failed"`,
		3002, map[string]string{"src_endpoint.ip": "203.0.113.9", "actor.user.name": "admin", "status": "Failure"}},
	{"fortigate ordinary traffic is not an alert",
		`<189>date=2026-12-26 time=10:00:00 devname="FG" logid="0000000013" type="traffic" subtype="forward" level="notice" srcip=10.0.0.5 dstip=198.51.100.7 action="accept" service="HTTPS"`,
		4001, map[string]string{"severity": "Informational", "message": "Connection allowed (HTTPS)"}},
	{"pan-os threat",
		`<12>Dec 26 10:00:00 PA-1 1,2026/12/26 10:00:00,0128,THREAT,vulnerability,2049,2026/12/26 10:00:00,203.0.113.9,10.0.0.5,0.0.0.0,0.0.0.0,inbound,corp\asha,,web-browsing,vsys1,untrust,trust,e1,e2,fwd,2026/12/26 10:00:00,1,1,51000,443,0,0,0x0,tcp,reset-both,"a,b.php",Log4Shell(91991),any,critical,client-to-server,1,0x0`,
		2001, map[string]string{"message": "Log4Shell", "severity": "Critical", "src_endpoint.ip": "203.0.113.9", "dst_endpoint.port": "443",
			"activity_name": "blocked", "file.name": "a,b.php", "actor.user.name": `corp\asha`, "device.name": "PA-1", "firewall_rule.name": "inbound"}},
	{"pan-os browsing log is not an alert",
		`1,2026/12/26 10:00:00,0128,THREAT,url,2049,2026/12/26 10:00:00,10.0.0.5,198.51.100.7,,,out,,,ssl,vsys1,trust,untrust,e1,e2,fwd,2026/12/26 10:00:00,1,1,51000,443,0,0,0x0,tcp,alert,"example.com/",(9999),business,informational,client-to-server,1,0x0`,
		4001, map[string]string{"http_request.url.text": "example.com/"}},
	{"check point prevention",
		`<134>1 2026-12-26T10:00:00Z gw1 CheckPoint 10547 - [action:"Prevent"; flags:"1"; ifdir:"inbound"; origin:"10.0.0.1"; product:"New Anti Virus"; protection_name:"Trojan.Win32.Generic"; severity:"4"; src:"10.0.0.5"; dst:"198.51.100.7"; s_port:"51000"; service:"80"; proto:"6"; src_user_name:"Asha Rao (asha.rao@example.in)"]`,
		2001, map[string]string{"message": "Trojan.Win32.Generic", "severity": "Critical", "activity_name": "blocked", "actor.user.name": "asha.rao@example.in",
			"dst_endpoint.port": "80", "device.name": "gw1"}},
	{"opnsense blocked connection",
		`<134>1 2026-12-26T10:00:00+05:30 OPNsense.example.in filterlog 76404 - [meta sequenceId="1"] 124,,,fae559338f65e11c53669fc3642c93c2,igb0,match,block,in,4,0x0,,63,5687,0,DF,6,tcp,60,203.0.113.9,10.0.0.5,40370,22,0,S,3364871769,,65535,,mss`,
		4001, map[string]string{"metadata.product.name": "OPNsense", "src_endpoint.ip": "203.0.113.9", "dst_endpoint.port": "22", "activity_name": "blocked",
			"device.name": "OPNsense.example.in", "time": "2026-12-26T04:30:00Z"}},
	{"pfsense leaves its hostname out, and ipv6 columns differ",
		`<134>Dec 26 10:00:00 filterlog[72237]: 6,,,1000000105,igb1,match,block,in,6,0x00,0xf6279,1,udp,17,32,2001:db8::9,2001:db8::5,546,547,32`,
		4001, map[string]string{"metadata.product.name": "pfSense", "src_endpoint.ip": "2001:db8::9", "dst_endpoint.port": "547", "device.name": ""}},
	{"pfsense snort",
		`<190>Dec 26 10:00:00 snort[87537]: [1:2400014:4348] ET DROP Listed Traffic Inbound [Classification: Misc Attack] [Priority: 2] {TCP} 203.0.113.9:1302 -> 10.0.0.5:443`,
		2001, map[string]string{"message": "ET DROP Listed Traffic Inbound", "severity": "Medium", "src_endpoint.ip": "203.0.113.9", "dst_endpoint.port": "443"}},
	{"opnsense suricata as json",
		`<134>1 2026-12-26T10:00:00Z opnsense suricata 1 - - {"timestamp":"2026-12-26T15:30:00.000000+0530","event_type":"alert","src_ip":"203.0.113.9","src_port":1302,"dest_ip":"10.0.0.5","dest_port":443,"proto":"TCP","alert":{"action":"blocked","signature_id":2400014,"signature":"ET EXPLOIT Something","category":"Attempted Admin","severity":1}}`,
		2001, map[string]string{"message": "ET EXPLOIT Something", "severity": "High", "activity_name": "blocked", "time": "2026-12-26T10:00:00Z"}},
	{"suricata on a linux sensor is not called a firewall",
		`<134>Dec 26 10:00:00 sensor1 suricata[812]: {"timestamp":"2026-12-26T10:00:00.000000+0000","event_type":"alert","src_ip":"203.0.113.9","dest_ip":"10.0.0.5","alert":{"action":"allowed","signature":"ET SCAN Something","severity":3}}`,
		2001, map[string]string{"metadata.product.name": "Suricata", "device.name": "sensor1", "severity": "Low"}},
	{"pfsense console sign-in failure",
		`<134>Dec 26 10:00:00 php-fpm[99932]: /index.php: webConfigurator authentication error for user 'admin' from: 203.0.113.9`,
		3002, map[string]string{"actor.user.name": "admin", "src_endpoint.ip": "203.0.113.9", "status": "Failure"}},
}

func ocsfOf(t *testing.T, line string) map[string]any {
	t.Helper()
	msg, err := Parse(line)
	if err != nil {
		t.Fatal(err)
	}
	pub := &capturingPublisher{}
	sink, err := NewPublishingSink(&fakeTokens{token: tenantToken(RequiredTemplateID)}, realTemplates(t), pub, "tok_abc")
	if err != nil {
		t.Fatal(err)
	}
	if err := sink.Deliver(context.Background(), []*Message{msg}); err != nil {
		t.Fatal(err)
	}
	return pub.batches[0][0].OcsfEvent
}

func at(event map[string]any, path string) string {
	if path == "fingerprint" {
		file, _ := event["file"].(map[string]any)
		prints, _ := file["fingerprints"].([]map[string]any)
		if len(prints) == 0 {
			return ""
		}
		return fmt.Sprint(prints[0]["value"])
	}
	var node any = event
	for _, key := range strings.Split(path, ".") {
		m, ok := node.(map[string]any)
		if !ok {
			return ""
		}
		node = m[key]
	}
	if node == nil {
		return ""
	}
	return fmt.Sprint(node)
}

func TestFirewallLinesReachTheirOCSFSlots(t *testing.T) {
	for _, tc := range firewallLines {
		t.Run(tc.name, func(t *testing.T) {
			event := ocsfOf(t, tc.line)
			if event["class_uid"] != tc.class {
				t.Errorf("class_uid = %v, want %d", event["class_uid"], tc.class)
			}
			for path, want := range tc.want {
				if got := at(event, path); got != want {
					t.Errorf("%s = %q, want %q", path, got, want)
				}
			}
			if raw := at(event, "raw_data"); raw != tc.line {
				t.Errorf("the original line was not kept: %q", raw)
			}
		})
	}
}

// Only a threat may become an alert by itself: a firewall logs every connection.
func TestOnlyThreatsArePromotable(t *testing.T) {
	for _, tc := range firewallLines {
		event := ocsfOf(t, tc.line)
		id, _ := event["severity_id"].(int)
		if promotable := tc.class/1000 == 2 || id >= 4; promotable != (tc.class == 2001) {
			t.Errorf("%s: class %d at severity %d", tc.name, tc.class, id)
		}
	}
}

func TestLinesThatAreNotFirewallsAreLeftAlone(t *testing.T) {
	for _, line := range []string{
		`<38>Dec 26 10:00:00 web1 sshd[811]: Failed password for root from 203.0.113.9 port 4000 ssh2`,
		`<13>Dec 26 10:00:00 app1 myapp: type=order logid=17 src=web`,
		`<13>Dec 26 10:00:00 app1 myapp: progress 100%ASAP`,
		`<190>Dec 26 10:00:00 dhcpd[64305]: DHCPACK on 10.0.0.56 to 4c:55:41:a0:fa:99 via eth0`,
		`<134>Dec 26 10:00:00 fw filterlog[1]: 1,2,3`,
		`<134>CEF:0|Fortinet|Fortigate|v7|1|utm:ips|7|src=203.0.113.9 logid="0419016384" type=utm`,
		`%ASA-`, `1,2026/12/26 10:00:00,x,THREAT`, `=`, `[1:1:1]`,
	} {
		msg, err := Parse(line)
		if err != nil {
			t.Fatal(err)
		}
		if msg.Firewall != nil {
			t.Errorf("read as %s: %s", msg.Firewall.Product, line)
		}
	}
}

func TestTimesWithoutAZoneAreReadInTheConfiguredOne(t *testing.T) {
	kolkata, err := time.LoadLocation("Asia/Kolkata")
	if err != nil {
		t.Fatal(err)
	}
	for _, line := range []string{
		`<164>Dec 26 2026 15:30:00 fw1 : %ASA-4-106023: Deny tcp src outside:203.0.113.9/1 dst inside:10.0.0.5/22`,
		`1,2026/12/26 15:30:00,0128,TRAFFIC,end,2049,2026/12/26 15:30:00,10.0.0.5,198.51.100.7`,
		`date=2026-12-26 time=15:30:00 logid="0000000013" type="traffic" srcip=10.0.0.5`,
	} {
		msg, err := ParseIn(line, kolkata)
		if err != nil || msg.Firewall == nil {
			t.Fatalf("%v %s", err, line)
		}
		if msg.Firewall.Time != "2026-12-26T10:00:00Z" {
			t.Errorf("time = %s for %s", msg.Firewall.Time, line)
		}
	}
	// A zone on the line wins.
	msg, _ := ParseIn(`<166>Dec 26 2026 10:00:00 UTC: %ASA-6-106015: Deny TCP (no connection) from 203.0.113.9/1 to 10.0.0.5/2 flags ACK`, kolkata)
	if msg.Firewall.Time != "2026-12-26T10:00:00Z" {
		t.Errorf("time = %s, want the zone on the line", msg.Firewall.Time)
	}
}

// Anyone who reaches the port chooses these bytes.
func FuzzParse(f *testing.F) {
	for _, tc := range firewallLines {
		f.Add(tc.line)
	}
	f.Fuzz(func(t *testing.T, line string) {
		if msg, err := Parse(line); err == nil {
			msg.Fields()
		}
	})
}

func BenchmarkParseFirewall(b *testing.B) {
	for i := 0; i < b.N; i++ {
		if _, err := Parse(firewallLines[i%len(firewallLines)].line); err != nil {
			b.Fatal(err)
		}
	}
}
