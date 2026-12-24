# prahari-plugin-sdk · Go

The official Go SDK for building Prahari plugins — custom enrichers, response
actions, and data-source connectors.

## Installation

```bash
go get github.com/dramitsinghindia/Prahari/packages/plugin-sdk-go
```

## Quick Start

### Enricher

```go
package main

import (
    "context"
    "github.com/dramitsinghindia/Prahari/packages/plugin-sdk-go/prahari"
)

type VTEnricher struct{ prahari.BasePlugin }

func (e *VTEnricher) Manifest() prahari.PluginManifest {
    return prahari.PluginManifest{
        ID:         "myorg.virustotal",
        Name:       "VirusTotal Enricher",
        Version:    "1.0.0",
        PluginType: prahari.PluginTypeEnricher,
    }
}

func (e *VTEnricher) Enrich(
    ctx context.Context,
    req prahari.EnrichmentRequest,
    pctx prahari.PluginContext,
) (prahari.EnrichmentResult, error) {
    // call VirusTotal API here …
    malicious := false
    confidence := 0.95
    return prahari.EnrichmentResult{
        IndicatorType:  req.IndicatorType,
        IndicatorValue: req.IndicatorValue,
        Enrichments:    map[string]any{"vt_score": 72},
        Malicious:      &malicious,
        Confidence:     &confidence,
    }, nil
}
```

### Response Action

```go
type BlockIPAction struct{ prahari.BasePlugin }

func (a *BlockIPAction) Manifest() prahari.PluginManifest {
    return prahari.PluginManifest{
        ID: "myorg.block-ip", Name: "Block IP",
        Version: "1.0.0", PluginType: prahari.PluginTypeAction,
    }
}

func (a *BlockIPAction) SupportedActions() []string { return []string{"block_ip"} }

func (a *BlockIPAction) Execute(
    ctx context.Context,
    req prahari.ActionRequest,
    pctx prahari.PluginContext,
) (prahari.ActionResult, error) {
    if req.DryRun {
        return prahari.ActionResult{ActionID: req.ActionID, Success: true, DryRun: true,
            Summary: "Would block " + req.Params["ip"].(string)}, nil
    }
    // … firewall API call …
    return prahari.ActionResult{ActionID: req.ActionID, Success: true, Summary: "Blocked"}, nil
}
```

### Plugin Registry

```go
reg := prahari.NewRegistry()
reg.Register(&VTEnricher{})
reg.Register(&BlockIPAction{})

pctx := prahari.PluginContext{APIBaseURL: "http://api:8000", APIToken: "…"}
if err := reg.LoadAll(ctx, pctx); err != nil {
    log.Fatal(err)
}

for _, e := range reg.Enrichers() {
    result, _ := e.Enrich(ctx, req, pctx)
    // …
}
```

## Running the Example

```bash
cd examples/enricher
go run main.go
```

## Development

```bash
go test ./...
go vet ./...
```

## License

AGPL-3.0 — see [LICENSE](../../LICENSE).
