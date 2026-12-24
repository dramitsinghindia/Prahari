---
sidebar_position: 3
---

# Go Plugin SDK

## Installation

```bash
go get github.com/dramitsinghindia/Prahari/packages/plugin-sdk-go
```

## Quick Start: Enricher

```go
package main

import (
    "context"
    "github.com/dramitsinghindia/Prahari/packages/plugin-sdk-go/prahari"
)

type IPReputationEnricher struct {
    prahari.BasePlugin
}

func (e *IPReputationEnricher) Manifest() prahari.PluginManifest {
    return prahari.PluginManifest{
        ID:          "myorg.ip-reputation",
        Name:        "IP Reputation",
        Version:     "1.0.0",
        PluginType:  prahari.PluginTypeEnricher,
    }
}

func (e *IPReputationEnricher) Enrich(
    ctx context.Context,
    req prahari.EnrichmentRequest,
    pluginCtx prahari.PluginContext,
) (prahari.EnrichmentResult, error) {
    return prahari.EnrichmentResult{
        IndicatorType:  req.IndicatorType,
        IndicatorValue: req.IndicatorValue,
        Enrichments:    map[string]any{"score": 42},
        Malicious:      true,
        Confidence:     0.87,
    }, nil
}

func main() {
    registry := prahari.NewRegistry()
    plugin := &IPReputationEnricher{}
    registry.Register(plugin)
    ctx := prahari.PluginContext{APIBaseURL: "http://localhost:8000"}
    registry.LoadAll(context.Background(), ctx)
}
```

## Quick Start: Action

```go
type BlockIPAction struct {
    prahari.BasePlugin
}

func (a *BlockIPAction) Manifest() prahari.PluginManifest {
    return prahari.PluginManifest{
        ID:         "myorg.block-ip",
        Name:       "Block IP",
        Version:    "1.0.0",
        PluginType: prahari.PluginTypeAction,
    }
}

func (a *BlockIPAction) SupportedActions() []string {
    return []string{"block_ip"}
}

func (a *BlockIPAction) Execute(
    ctx context.Context,
    req prahari.ActionRequest,
    pluginCtx prahari.PluginContext,
) (prahari.ActionResult, error) {
    if req.DryRun {
        return prahari.ActionResult{
            ActionID: req.ActionID, Success: true, DryRun: true,
        }, nil
    }
    return prahari.ActionResult{ActionID: req.ActionID, Success: true}, nil
}
```

## Development

```bash
cd packages/plugin-sdk-go
go test ./...
go vet ./...
```
