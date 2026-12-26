package inbox

import "testing"

// Falco, Suricata and Zeek push. The shapes are from each project's own source:
// Falco's formats.cpp, Suricata's etc/schema.json, Zeek's notice framework.
func applyBody(t *testing.T, template, body string) map[string]any {
	t.Helper()
	events, err := decodeJSONEvents([]byte(body))
	if err != nil || len(events) != 1 {
		t.Fatalf("decode: %v (%d events)", err, len(events))
	}
	r := NewRegistry()
	if err := r.LoadEmbedded(); err != nil {
		t.Fatal(err)
	}
	tmpl, err := r.Get(template)
	if err != nil {
		t.Fatal(err)
	}
	return tmpl.Apply(events[0], "tenant", "inbox:"+template, "2026-12-26T23:59:59Z")
}

func TestOpenSourceSensors(t *testing.T) {
	for _, tc := range []struct {
		name, template, body string
		class, severity      int
		want                 map[string]any
	}{
		{"falco rule hit", "falco",
			`{"uuid":"u1","hostname":"node1","output":"A shell was spawned","priority":"Critical","rule":"Terminal shell in container","source":"syscall","tags":["container","mitre_execution","T1059"],"time":"2026-12-26T10:00:00.123456789Z","output_fields":{"user.name":"root","proc.cmdline":"bash -i","proc.name":"bash","container.name":"web","k8s.ns.name":"prod","fd.cip":null}}`,
			2001, 5, map[string]any{"message": "Terminal shell in container", "finding.desc": "A shell was spawned", "device.name": "node1",
				"actor.user.name": "root", "process.cmd_line": "bash -i", "finding.evidence.namespace": "prod", "time": "2026-12-26T10:00:00.123456789Z"}},
		{"falco's placeholder for no value is not a user", "falco",
			`{"rule":"r","priority":"Notice","time":"2026-12-26T10:00:00Z","output_fields":{"user.name":"<NA>"}}`,
			2001, 1, map[string]any{"message": "r", "actor.user.name": nil}},
		{"suricata alert", "suricata",
			`{"timestamp":"2026-12-26T15:30:00.250000+0530","flow_id":1,"event_type":"alert","src_ip":"203.0.113.9","src_port":4444,"dest_ip":"10.0.0.5","dest_port":443,"proto":"TCP","host":"sensor1","alert":{"action":"allowed","signature_id":2400014,"signature":"ET EXPLOIT Something","category":"Attempted Admin","severity":1,"metadata":{"mitre_technique_id":["T1190"]}}}`,
			2001, 4, map[string]any{"message": "ET EXPLOIT Something", "src_endpoint.ip": "203.0.113.9", "dst_endpoint.ip": "10.0.0.5",
				"device.name": "sensor1", "time": "2026-12-26T10:00:00.25Z"}},
		{"suricata flow is stored, not raised", "suricata",
			`{"timestamp":"2026-12-26T10:00:00.000000+0000","event_type":"flow","src_ip":"10.0.0.5","dest_ip":"198.51.100.7","proto":"UDP"}`,
			4001, 0, map[string]any{"message": "flow", "src_endpoint.ip": "10.0.0.5"}},
		{"zeek notice", "zeek",
			`{"ts":1798279200.5,"note":"SSH::Password_Guessing","msg":"203.0.113.9 appears to be guessing SSH passwords","src":"203.0.113.9","peer_descr":"sensor1"}`,
			2001, 3, map[string]any{"message": "SSH::Password_Guessing", "src_endpoint.ip": "203.0.113.9", "device.name": "sensor1", "time": "2026-12-26T10:00:00.5Z"}},
		{"zeek notice of a kind not listed", "zeek",
			`{"ts":1798279200,"note":"SSL::Invalid_Server_Cert","msg":"m","id.orig_h":"10.0.0.5","id.resp_h":"198.51.100.7","id.resp_p":443}`,
			2001, 2, map[string]any{"src_endpoint.ip": "10.0.0.5", "dst_endpoint.ip": "198.51.100.7", "dst_endpoint.port": float64(443)}},
		{"zeek connection is stored, not raised", "zeek",
			`{"ts":1798279200,"_path":"conn","id.orig_h":"10.0.0.5","id.resp_h":"198.51.100.7","proto":"tcp"}`,
			4001, 0, map[string]any{"message": "conn", "src_endpoint.ip": "10.0.0.5"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			event := applyBody(t, tc.template, tc.body)
			if event["class_uid"] != tc.class || event["severity_id"] != tc.severity {
				t.Errorf("class %v severity %v, want %d and %d", event["class_uid"], event["severity_id"], tc.class, tc.severity)
			}
			for path, want := range tc.want {
				if got := getNested(event, path); got != want {
					t.Errorf("%s = %v, want %v", path, got, want)
				}
			}
			if (tc.name == "falco rule hit" || tc.name == "suricata alert") && event["mitre_attck"] == nil {
				t.Error("the ATT&CK technique was dropped")
			}
		})
	}
}
