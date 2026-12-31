package softbotpy

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

type PlatformID string

const (
	Telegram PlatformID = "telegram"
	Bale     PlatformID = "bale"
	Soroush  PlatformID = "soroush"
	Rubika   PlatformID = "rubika"
)

var defaultHosts = map[PlatformID]string{
	Telegram: "https://api.telegram.org",
	Bale:     "https://tapi.bale.ai",
	Soroush:  "https://bot.splus.ir",
	Rubika:   "https://botapi.rubika.ir",
}

type BreakerState int32

const (
	StateClosed BreakerState = iota
	StateOpen
	StateHalfOpen
)

type CircuitBreaker struct {
	state            atomic.Int32
	failures         atomic.Int64
	openedAtUnixNano atomic.Int64
	threshold        int64
	recoveryTimeout  time.Duration
}

func NewCircuitBreaker(threshold int64, recovery time.Duration) *CircuitBreaker {
	return &CircuitBreaker{threshold: threshold, recoveryTimeout: recovery}
}

func (cb *CircuitBreaker) CanExecute() bool {
	s := BreakerState(cb.state.Load())
	if s == StateClosed {
		return true
	}
	if s == StateOpen && time.Since(time.Unix(0, cb.openedAtUnixNano.Load())) >= cb.recoveryTimeout {
		return cb.state.CompareAndSwap(int32(StateOpen), int32(StateHalfOpen))
	}
	return s == StateHalfOpen
}

func (cb *CircuitBreaker) RecordSuccess() {
	cb.failures.Store(0)
	cb.state.Store(int32(StateClosed))
}

func (cb *CircuitBreaker) RecordFailure() {
	n := cb.failures.Add(1)
	if BreakerState(cb.state.Load()) == StateHalfOpen || n >= cb.threshold {
		cb.openedAtUnixNano.Store(time.Now().UnixNano())
		cb.state.Store(int32(StateOpen))
	}
}

type Client struct {
	Platform PlatformID
	prefix   string
	http     *http.Client
	Breaker  *CircuitBreaker
}

func NewClient(platform PlatformID, token string, customBase string) *Client {
	base := defaultHosts[platform]
	if customBase != "" {
		base = strings.TrimRight(customBase, "/")
	}
	var prefix string
	switch platform {
	case Telegram, Bale:
		prefix = base + "/bot" + token + "/"
	case Soroush:
		prefix = base + "/" + token + "/"
	case Rubika:
		prefix = base + "/v3/" + token + "/"
	}
	tr := &http.Transport{
		MaxIdleConns:        512,
		MaxIdleConnsPerHost: 256,
		IdleConnTimeout:     90 * time.Second,
		ForceAttemptHTTP2:   true,
	}
	return &Client{
		Platform: platform,
		prefix:   prefix,
		http:     &http.Client{Transport: tr, Timeout: 10 * time.Second},
		Breaker:  NewCircuitBreaker(3, 15*time.Second),
	}
}

type BulkMessage struct {
	ChatID string `json:"chat_id"`
	Text   string `json:"text"`
}

// SendBulk fans out thousands of messages concurrently using a bounded goroutine pool.
func (c *Client) SendBulk(ctx context.Context, messages []BulkMessage, workers int) (sent int64, failed int64) {
	if workers <= 0 {
		workers = 64
	}
	jobs := make(chan BulkMessage, workers*2)
	var wg sync.WaitGroup
	var okCount, errCount atomic.Int64

	for range workers {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for msg := range jobs {
				if !c.Breaker.CanExecute() {
					errCount.Add(1)
					continue
				}
				body, _ := json.Marshal(msg)
				req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.prefix+"sendMessage", bytes.NewReader(body))
				if err != nil {
					errCount.Add(1)
					continue
				}
				req.Header.Set("Content-Type", "application/json")
				resp, err := c.http.Do(req)
				if err != nil || resp.StatusCode >= 500 {
					c.Breaker.RecordFailure()
					errCount.Add(1)
					if resp != nil {
						resp.Body.Close()
					}
					continue
				}
				resp.Body.Close()
				c.Breaker.RecordSuccess()
				okCount.Add(1)
			}
		}()
	}

	for _, m := range messages {
		select {
		case <-ctx.Done():
			close(jobs)
			wg.Wait()
			return okCount.Load(), errCount.Load()
		case jobs <- m:
		}
	}
	close(jobs)
	wg.Wait()
	return okCount.Load(), errCount.Load()
}

func SelectHealthy(order []PlatformID, clients map[PlatformID]*Client) (*Client, error) {
	for _, pid := range order {
		if cl, ok := clients[pid]; ok && cl.Breaker.CanExecute() {
			return cl, nil
		}
	}
	return nil, errors.New("softbotpy: all platform breakers are OPEN")
}

func (c *Client) Endpoint(method string) string {
	return fmt.Sprintf("%s%s", c.prefix, method)
}
