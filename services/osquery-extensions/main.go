// Command prahari-extension is an osquery extension that exposes five virtual
// tables backed by the Prahari API and local OS introspection.
//
//	prahari_pending_actions       – HITL response actions queued for this host
//	prahari_alert_cache           – alerts fired against this host (last 24h)
//	prahari_attck_persistence     – approved persistence baseline (MITRE T1547)
//	prahari_kernel_modules_verified – live kernel modules with signing status
//	prahari_browser_extensions    – installed browser extensions per profile
package main

import (
	"flag"
	"log"
	"time"

	"github.com/dramitsinghindia/Prahari/osquery-extensions/internal/config"
	"github.com/dramitsinghindia/Prahari/osquery-extensions/internal/prahariapi"
	"github.com/dramitsinghindia/Prahari/osquery-extensions/tables"
	osquery "github.com/osquery/osquery-go"
	"github.com/osquery/osquery-go/plugin/table"
)

func main() {
	socket := flag.String("socket", "", "Path to the osquery socket")
	timeout := flag.Int("timeout", 30, "Seconds to wait for osquery socket")
	flag.Parse()

	if *socket == "" {
		log.Fatal("--socket is required")
	}

	cfg := config.Load()
	client := prahariapi.New(cfg)

	server, err := osquery.NewExtensionManagerServer(
		"prahari",
		*socket,
		osquery.ServerTimeout(time.Duration(*timeout)*time.Second),
	)
	if err != nil {
		log.Fatalf("failed to create extension manager: %v", err)
	}

	server.RegisterPlugin(table.NewPlugin(
		"prahari_pending_actions",
		tables.PendingActionsColumns(),
		tables.PendingActionsGenerate(client),
	))

	server.RegisterPlugin(table.NewPlugin(
		"prahari_alert_cache",
		tables.AlertCacheColumns(),
		tables.AlertCacheGenerate(client),
	))

	server.RegisterPlugin(table.NewPlugin(
		"prahari_attck_persistence",
		tables.ATTCKPersistenceColumns(),
		tables.ATTCKPersistenceGenerate(client),
	))

	server.RegisterPlugin(table.NewPlugin(
		"prahari_kernel_modules_verified",
		tables.KernelModulesVerifiedColumns(),
		tables.KernelModulesVerifiedGenerate(nil),
	))

	server.RegisterPlugin(table.NewPlugin(
		"prahari_browser_extensions",
		tables.BrowserExtensionsColumns(),
		tables.BrowserExtensionsGenerate(nil),
	))

	log.Println("prahari-extension: starting, waiting for osquery…")
	if err := server.Run(); err != nil {
		log.Fatalf("extension exited with error: %v", err)
	}
}
