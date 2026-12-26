package normalizer

import (
	"testing"

	"github.com/dramitsinghindia/Prahari/services/ingest/internal/activity"
)

// An endpoint alert's program, command, file and far address reach the slots the
// promoter and the lake writer read, and its agent id does not make it an AI agent.
func TestEndpointObservablesReachTheEvent(t *testing.T) {
	payload := map[string]interface{}{
		"source": "wazuh", "title": "t", "severity": "high", "external_id": "x",
		"raw_event": map[string]interface{}{"rule": map[string]interface{}{"level": 12}},
		"agent_id":  "017", "username": "analyst", "dst_ip": "198.51.100.7",
		"process_name": "cmd.exe", "process_path": `C:\Windows\cmd.exe`, "command_line": "cmd /c x",
		"parent_process": "WINWORD.EXE", "file_path": `C:\x.bin`,
		"sha256": "1111111111111111111111111111111111111111111111111111111111111111",
	}
	for _, source := range []string{"wazuh", "huntress", "defsiem"} {
		event, err := newTestNormalizer().Normalize(&RawEvent{
			ConnectorID: "c", ConnectorType: source, TenantID: "11111111-1111-1111-1111-111111111111", Payload: payload,
		})
		if err != nil {
			t.Fatal(err)
		}
		for path, want := range map[string]string{
			"actor.user.name": "analyst", "dst_endpoint.ip": "198.51.100.7", "process.name": "cmd.exe",
			"process.cmd_line": "cmd /c x", "process.file.path": `C:\Windows\cmd.exe`,
			"process.parent_process.name": "WINWORD.EXE", "file.path": `C:\x.bin`,
		} {
			if got := getNestedField(event.OcsfEvent, path); got != want {
				t.Errorf("%s: %s = %v, want %q", source, path, got, want)
			}
		}
		if act, _ := event.OcsfEvent["activity"].(activity.Activity); act.Actor.Kind != activity.ActorUnknown {
			t.Errorf("%s: actor kind %q read from the id of an installed agent", source, act.Actor.Kind)
		}
		if file, _ := event.OcsfEvent["file"].(map[string]interface{}); file["fingerprints"] == nil {
			t.Errorf("%s: a file path displaced the file hash", source)
		}
	}
}
