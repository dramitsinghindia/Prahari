package prahari_test

import (
	"context"
	"testing"

	"github.com/dramitsinghindia/Prahari/packages/plugin-sdk-go/prahari"
)

// ── mock enricher ──────────────────────────────────────────────────────────

type mockEnricher struct {
	prahari.BasePlugin
}

func (m *mockEnricher) Manifest() prahari.PluginManifest {
	return prahari.PluginManifest{
		ID:         "test.mock-enricher",
		Name:       "Mock Enricher",
		Version:    "1.0.0",
		PluginType: prahari.PluginTypeEnricher,
	}
}

func (m *mockEnricher) Enrich(
	_ context.Context,
	req prahari.EnrichmentRequest,
	_ prahari.PluginContext,
) (prahari.EnrichmentResult, error) {
	malicious := false
	return prahari.EnrichmentResult{
		IndicatorType:  req.IndicatorType,
		IndicatorValue: req.IndicatorValue,
		Enrichments:    map[string]any{"source": "mock"},
		Malicious:      &malicious,
	}, nil
}

// ── mock action ────────────────────────────────────────────────────────────

type mockAction struct {
	prahari.BasePlugin
}

func (m *mockAction) Manifest() prahari.PluginManifest {
	return prahari.PluginManifest{
		ID:         "test.mock-action",
		Name:       "Mock Action",
		Version:    "1.0.0",
		PluginType: prahari.PluginTypeAction,
	}
}

func (m *mockAction) SupportedActions() []string { return []string{"mock_action"} }

func (m *mockAction) Execute(
	_ context.Context,
	req prahari.ActionRequest,
	_ prahari.PluginContext,
) (prahari.ActionResult, error) {
	return prahari.ActionResult{
		ActionID: req.ActionID,
		Success:  true,
		Summary:  "executed",
	}, nil
}

// ── tests ──────────────────────────────────────────────────────────────────

func TestRegistryRegisterAndLookup(t *testing.T) {
	reg := prahari.NewRegistry()
	if err := reg.Register(&mockEnricher{}); err != nil {
		t.Fatalf("register enricher: %v", err)
	}
	if err := reg.Register(&mockAction{}); err != nil {
		t.Fatalf("register action: %v", err)
	}
	if reg.Len() != 2 {
		t.Fatalf("expected 2 plugins, got %d", reg.Len())
	}
	if len(reg.Enrichers()) != 1 {
		t.Fatalf("expected 1 enricher")
	}
	if len(reg.Actions()) != 1 {
		t.Fatalf("expected 1 action")
	}
	if p := reg.Get("test.mock-enricher"); p == nil {
		t.Fatal("expected to find test.mock-enricher")
	}
}

func TestRegistryDuplicateReturnsError(t *testing.T) {
	reg := prahari.NewRegistry()
	_ = reg.Register(&mockEnricher{})
	if err := reg.Register(&mockEnricher{}); err == nil {
		t.Fatal("expected error on duplicate registration")
	}
}

func TestRegistryUnregister(t *testing.T) {
	reg := prahari.NewRegistry()
	_ = reg.Register(&mockEnricher{})
	reg.Unregister("test.mock-enricher")
	if reg.Len() != 0 {
		t.Fatal("expected 0 plugins after unregister")
	}
}

func TestEnricherInvoke(t *testing.T) {
	e := &mockEnricher{}
	ctx := context.Background()
	pctx := prahari.PluginContext{APIBaseURL: "http://localhost:8000", APIToken: "tok"}
	req := prahari.EnrichmentRequest{
		IndicatorType:  prahari.IndicatorIP,
		IndicatorValue: "1.2.3.4",
	}
	result, err := e.Enrich(ctx, req, pctx)
	if err != nil {
		t.Fatalf("enrich: %v", err)
	}
	if result.IndicatorValue != "1.2.3.4" {
		t.Fatalf("unexpected indicator value: %s", result.IndicatorValue)
	}
	if *result.Malicious != false {
		t.Fatal("expected malicious=false")
	}
}
