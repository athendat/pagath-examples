// Recorrido de sandbox: lista las pasarelas, crea una orden por 1.00 y la consulta.
package main

import (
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
	if order.Link != "" {
		fmt.Printf("URL de la pasarela: %s\n", order.Link)
	}
	if order.QRCode != "" {
		fmt.Printf("QR de pago: %s\n", order.QRCode)
	}

	current, err := client.Orders.Get(ctx, order.ID)
	if err != nil {
		return err
	}
	fmt.Printf("Orden %s: creación %s, pago %s\n", current.ID, current.CreationStatus, current.PaymentStatus)
	return nil
}
