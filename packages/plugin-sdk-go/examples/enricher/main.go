// Example: a minimal enricher plugin written with the Prahari Go SDK.
package main

import (
	"context"
	"fmt"
	"log"

	"github.com/dramitsinghindia/Prahari/packages/plugin-sdk-go/prahari"
)

// IPReputationEnricher checks a fictional reputation API.
type IPReputationEnricher struct {
	prahari.BasePlugin
}

func (e *IPReputationEnricher) Manifest() prahari.PluginManifest {
	return prahari.PluginManifest{
		ID:          "example.ip-reputation",
		Name:        "IP Reputation Enricher",
		Version:     "1.0.0",
		Description: "Enriches IP addresses with reputation data",
		Author:      "Prahari Examples",
		Tags:        []string{"ip", "reputation", "threat-intel"},
		PluginType:  prahari.PluginTypeEnricher,
	}
}

func (e *IPReputationEnricher) OnLoad(_ context.Context, pctx prahari.PluginContext) error {
	log.Printf("IPReputationEnricher loaded, api=%s", pctx.APIBaseURL)
	return nil
}

func (e *IPReputationEnricher) Enrich(
	_ context.Context,
	req prahari.EnrichmentRequest,
	_ prahari.PluginContext,
) (prahari.EnrichmentResult, error) {
	// In a real plugin you'd call an external API here.
	malicious := req.IndicatorValue == "192.0.2.1"
	confidence := 0.85
	return prahari.EnrichmentResult{
		IndicatorType:  req.IndicatorType,
		IndicatorValue: req.IndicatorValue,
		Enrichments: map[string]any{
			"country": "US",
			"asn":     "AS64496",
		},
		Tags:       []string{"reputation-checked"},
		Malicious:  &malicious,
		Confidence: &confidence,
	}, nil
}

func main() {
	ctx := context.Background()
	pctx := prahari.PluginContext{
		APIBaseURL: "http://localhost:8000",
		APIToken:   "demo-token",
	}

	reg := prahari.NewRegistry()
	if err := reg.Register(&IPReputationEnricher{}); err != nil {
		log.Fatal(err)
	}
	if err := reg.LoadAll(ctx, pctx); err != nil {
		log.Fatal(err)
	}

	for _, e := range reg.Enrichers() {
		result, err := e.Enrich(ctx, prahari.EnrichmentRequest{
			IndicatorType:  prahari.IndicatorIP,
			IndicatorValue: "192.0.2.1",
		}, pctx)
		if err != nil {
			log.Fatal(err)
		}
		fmt.Printf("enricher=%s malicious=%v confidence=%.2f\n",
			e.Manifest().ID, *result.Malicious, *result.Confidence)
	}
}
