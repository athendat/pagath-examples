// Recorrido con una pasarela que redirige: crea la orden, recibe al pagador cuando vuelve
// y la completa o la cancela. Guía: https://docs.pagath.cu/guias/completar-pago/
package main

import (
	"cmp"
	"context"
	"log"
	"net/http"
	"os"

	pagath "github.com/athendat/pagath-sdk-go"
)

func required(name string) string {
	value := os.Getenv(name)
	if value == "" {
		log.Fatalf("falta %s", name)
	}
	return value
}

func main() {
	client, err := pagath.NewClient(pagath.Config{
		Environment:  pagath.Sandbox,
		ClientID:     required("PAGATH_CLIENT_ID"),
		ClientSecret: required("PAGATH_CLIENT_SECRET"),
		Scopes:       []string{"payments:read", "payments:write"},
	})
	if err != nil {
		log.Fatal(err)
	}
	address := "localhost:" + cmp.Or(os.Getenv("PORT"), "8080")

	created, err := client.Orders.Create(context.Background(), pagath.CreateOrderRequest{
		Gateway:   "enzona-emulada", // En producción, "enzona".
		Reference: required("PAGATH_REFERENCE"),
		Amount:    pagath.MustParseAmount("10.00"), // Terminado en .00, la pasarela emulada espera al pagador.
		ReturnURL: "http://" + address + "/pedidos/volver",
	})
	if err != nil {
		log.Fatal(err)
	}
	order := created.Resource

	// De qué pedido es cada orden de Pagath. En producción es tu base de datos,
	// y ahí compruebas también que el pedido es del cliente de la sesión.
	purchases := map[string]string{order.ID: order.Reference}

	http.HandleFunc("GET /pedidos/volver", func(w http.ResponseWriter, r *http.Request) {
		orderID := r.URL.Query().Get("orderId")
		reference, found := purchases[orderID]
		if !found {
			http.NotFound(w, r)
			return
		}

		// La llamada a Pagath no se corta si el pagador cierra el navegador.
		ctx := context.WithoutCancel(r.Context())
		var err error
		switch r.URL.Query().Get("payerReturn") {
		case "return":
			var completed *pagath.Result[pagath.Order]
			if completed, err = client.Orders.Complete(ctx, orderID); err == nil {
				// Entrega solo si es `paid`, y una sola vez: el webhook también te avisará.
				log.Printf("Completar %s: %s", reference, completed.Resource.PaymentStatus)
			}
		case "cancel":
			var canceled *pagath.Result[pagath.Order]
			if canceled, err = client.Orders.Cancel(ctx, orderID); err == nil {
				log.Printf("Cancelar %s: %s", reference, canceled.Resource.PaymentStatus)
			}
		}
		if err != nil {
			// El pedido sigue pendiente: lo resolverá tu repaso periódico.
			log.Printf("Pagath no confirmó la operación de %s: %v", reference, err)
		}

		http.Redirect(w, r, "/pedidos/"+reference, http.StatusFound)
	})

	log.Printf("Orden %s. Abre esta dirección para pagar: %s", order.ID, cmp.Or(order.PaymentPageURL, order.Link))
	log.Fatal(http.ListenAndServe(address, nil))
}
