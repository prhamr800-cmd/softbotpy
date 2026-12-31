package softbotpy

import (
	"io"
	"net/http"
)

type RawWebhook struct {
	Platform PlatformID
	Payload  []byte
}

// NewWebhookHandler creates an allocation-minimal ingress handler that pushes updates
// onto a bounded channel and returns 200 OK in microseconds to prevent retries.
func NewWebhookHandler(out chan<- RawWebhook, maxBodyBytes int64) http.Handler {
	if maxBodyBytes <= 0 {
		maxBodyBytes = 1 << 20 // 1 MiB
	}
	mux := http.NewServeMux()
	for _, p := range []PlatformID{Telegram, Bale, Soroush, Rubika} {
		platform := p
		mux.HandleFunc("POST /webhooks/"+string(platform), func(w http.ResponseWriter, r *http.Request) {
			defer r.Body.Close()
			data, err := io.ReadAll(io.LimitReader(r.Body, maxBodyBytes))
			if err != nil {
				http.Error(w, "invalid body", http.StatusBadRequest)
				return
			}
			select {
			case out <- RawWebhook{Platform: platform, Payload: data}:
				w.WriteHeader(http.StatusOK)
			default:
				http.Error(w, "backpressure", http.StatusTooManyRequests)
			}
		})
	}
	return mux
}
