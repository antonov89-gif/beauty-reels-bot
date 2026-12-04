package codespaces

import (
    "context"
    "errors"
    "net/http"
    "testing"

    "github.com/cli/cli/v2/internal/codespaces/api"
)

type noStartClient struct { starts int; cancel context.CancelFunc }
func (c *noStartClient) GetCodespace(context.Context, string, bool) (*api.Codespace, error) {
    if c.cancel != nil { c.cancel(); return &api.Codespace{State:"Shutdown"}, nil }
    return nil, errors.New("unexpected poll")
}
func (c *noStartClient) StartCodespace(context.Context, string) error { c.starts++; return nil }
func (c *noStartClient) HTTPClient() (*http.Client, error) { return nil, errors.New("unexpected network") }
type noStartProgress struct{}
func (noStartProgress) StartProgressIndicatorWithLabel(string) {}
func (noStartProgress) StopProgressIndicator() {}

func TestPassiveNoStart(t *testing.T) {
    c := &noStartClient{}
    for _, state := range []string{"Shutdown", "Stopping", "Starting", "Unavailable"} {
        cs := &api.Codespace{}
        cs.State = state
        if _, err := waitUntilCodespaceConnectionReady(context.Background(), noStartProgress{}, c, cs); err == nil {
            t.Fatalf("state %s did not fail", state)
        }
    }
    if c.starts != 0 { t.Fatalf("called StartCodespace %d times", c.starts) }
    if err := (&api.API{}).StartCodespace(context.Background(), "example"); err == nil {
        t.Fatal("underlying StartCodespace was not blocked")
    }
    ctx, cancel := context.WithCancel(context.Background())
    c.cancel = cancel
    if _, err := waitUntilCodespaceConnectionReady(ctx, noStartProgress{}, c, &api.Codespace{State:"Available"}); err == nil {
        t.Fatal("transition to shutdown did not fail")
    }
    if c.starts != 0 { t.Fatalf("started during state transition: %d", c.starts) }
}
