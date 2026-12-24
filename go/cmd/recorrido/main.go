// Recorrido de sandbox: lista las pasarelas, crea una orden por 1.00 y la consulta.
package main

import (
	"cmp"
	"context"
	"errors"
	"fmt"
	"log"
	"os"
	"os/signal"
	"strings"

	pagath "github.com/athendat/pagath-sdk-go"
)

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()

	if err := run(ctx); err != nil {
		log.Fatal(err)
	}
}

func required(name string) (string, error) {
	value := os.Getenv(name)
	if value == "" {
		return "", fmt.Errorf("falta %s", name)
	}
	return value, nil
}

func run(ctx context.Context) error {
	clientID, err := required("PAGATH_CLIENT_ID")
	if err != nil {
		return err
	}
	clientSecret, err := required("PAGATH_CLIENT_SECRET")
	if err != nil {
		return err
	}
	reference, err := required("PAGATH_REFERENCE")
	if err != nil {
		return err
	}

	client, err := pagath.NewClient(pagath.Config{
		Environment:  pagath.Sandbox,
		ClientID:     clientID,
		ClientSecret: clientSecret,
		Scopes:       []string{"payments:read", "payments:write"},
	})
	if err != nil {
		return err
	}

	gateways, err := client.Gateways.List(ctx)
	if err != nil {
		return err
	}
	for _, gateway := range gateways {
		fmt.Printf("Pasarela disponible: %s (%s), monedas: %s\n", gateway.Gateway, gateway.DisplayName, strings.Join(gateway.Currencies, ", "))
	}
	if len(gateways) == 0 {
		return errors.New("tu aplicación no tiene pasarelas disponibles")
	}

	// Por defecto se usa la primera pasarela disponible.
	name := os.Getenv("PAGATH_GATEWAY")
	if name == "" {
		name = gateways[0].Gateway
	}
	var selected *pagath.AvailableGateway
	for i := range gateways {
		if gateways[i].Gateway == name {
			selected = &gateways[i]
		}
	}
	if selected == nil {
		return errors.New("la pasarela no está disponible para esta aplicación")
	}

	request := pagath.CreateOrderRequest{
		Gateway:   selected.Gateway,
		Reference: reference,
		Amount:    pagath.MustParseAmount("1.00"), // Importe mínimo: el sandbox de Transfermóvil cobra de verdad.
		// With several currencies, choose one in PAGATH_CURRENCY; with one, it can be omitted.
		Currency: os.Getenv("PAGATH_CURRENCY"),
		// Optional, and only for gateways that send the payer back or for the payment page. When empty, it is not sent.
		ReturnURL: os.Getenv("PAGATH_RETURN_URL"),
	}
	// El teléfono solo se envía si la pasarela elegida lo declara en su GatewayData (EnZona no lo declara).
	for _, field := range selected.GatewayData {
		if field.Name == "phone" {
			phone, err := required("PAGATH_PHONE")
			if err != nil {
				return err
			}
			request.GatewayData = map[string]string{"phone": phone}
		}
	}

	created, err := client.Orders.Create(ctx, request)
	if err != nil {
		return err
	}
	order := created.Resource
	fmt.Printf("Creación: %s; id: %s\n", created.Outcome, order.ID)

	current, err := client.Orders.Get(ctx, order.ID)
	if err != nil {
		return err
	}
	fmt.Printf("Orden %s: creación %s, pago %s\n", current.ID, current.CreationStatus, current.PaymentStatus)
	showPaymentInstructions(current)
	return nil
}

// showPaymentInstructions says what to present to the payer: PaymentPageURL or else Link, and/or the QRCode.
func showPaymentInstructions(order *pagath.Order) {
	if order.CreationStatus == pagath.CreationStatusRejected {
		fmt.Println("La orden fue rechazada: no hay nada que presentar al pagador.")
		return
	}
	if order.PaymentStatus != "" && order.PaymentStatus != pagath.PaymentStatusPending {
		fmt.Printf("Estado del pago: %s. No hay nada que presentar al pagador.\n", order.PaymentStatus)
		return
	}
	payURL := cmp.Or(order.PaymentPageURL, order.Link)
	if payURL == "" && order.QRCode == "" {
		fmt.Println("Todavía no hay instrucciones de pago: consulta la orden otra vez al cabo de un momento. No crees otro cobro.")
		return
	}
	// PaymentPageURL carries a secret token of the order: only for this payer, never in persistent logs.
	if payURL != "" {
		fmt.Printf("Presenta al pagador esta URL: %s\n", payURL)
	}
	if order.QRCode != "" {
		fmt.Printf("Presenta al pagador este código QR: %s\n", order.QRCode)
	}
}
