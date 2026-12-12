// Receptor de webhooks de Pagath con net/http: verifica la firma sobre el cuerpo crudo
// y distingue el tipo de evento.
package main

import (
	"errors"
	"io"
	"log"
	"net/http"
	"os"
	"sync"

	pagath "github.com/athendat/pagath-sdk-go"
)

// processed es una demostración para un solo proceso. En producción, guarda el EventID y
// el cambio de negocio en la misma transacción.
type processed struct {
	mu   sync.Mutex
	seen map[string]bool
}

// firstTime devuelve true solo la primera vez que ve el eventID.
func (p *processed) firstTime(eventID string) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.seen[eventID] {
		return false
	}
	p.seen[eventID] = true
	return true
}

func newHandler(verifier *pagath.WebhookVerifier) http.Handler {
	events := &processed{seen: map[string]bool{}}
	mux := http.NewServeMux()
	mux.HandleFunc("POST /webhooks/pagath", func(w http.ResponseWriter, r *http.Request) {
		// Los bytes originales son lo que se firma: no reserialices el JSON.
		body, err := io.ReadAll(r.Body)
		if err != nil {
			http.Error(w, "", http.StatusBadRequest)
			return
		}
		event, err := verifier.Verify(body, r.Header)
		if err != nil {
			if errors.Is(err, pagath.ErrWebhookVerification) || errors.Is(err, pagath.ErrUnsupportedSchemaVersion) {
				http.Error(w, "", http.StatusBadRequest) // Firma inválida o cuerpo mal formado: no lo proceses.
				return
			}
			http.Error(w, "", http.StatusInternalServerError)
			return
		}

		envelope := event.Envelope()
		log.Printf("Webhook verificado %s: %s", envelope.EventID, envelope.EventType)
		// Un reintento llega con el mismo EventID: se confirma sin repetir el efecto.
		if events.firstTime(envelope.EventID) {
			switch e := event.(type) {
			case *pagath.PaymentEvent:
				log.Printf("Orden %s: %s", e.Data.OrderID, e.Data.PaymentStatus)
			case *pagath.RefundEvent:
				log.Printf("Devolución %s de la orden %s: %s", e.Data.RefundID, e.Data.OrderID, e.Data.RefundStatus)
			case *pagath.UnknownEvent:
				log.Printf("Tipo que este SDK no conoce: %s", string(e.Data))
			}
		}
		w.WriteHeader(http.StatusNoContent) // Responde 2xx solo después de guardar el evento.
	})
	return mux
}

func main() {
	secret := os.Getenv("PAGATH_WEBHOOK_SECRET")
	if secret == "" {
		log.Fatal("falta PAGATH_WEBHOOK_SECRET")
	}
	verifier, err := pagath.NewWebhookVerifier(secret)
	if err != nil {
		log.Fatal(err)
	}

	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}
	address := "127.0.0.1:" + port
	log.Printf("Receptor: http://%s/webhooks/pagath", address)
	log.Fatal(http.ListenAndServe(address, newHandler(verifier)))
}
