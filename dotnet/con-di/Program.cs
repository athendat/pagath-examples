using System.Text;
using Pagath.Sdk;

// Con inyección de dependencias: AddPagath registra IPagathClient y AddPagathWebhooks registra el verificador.
var builder = WebApplication.CreateBuilder(args);
string Required(string key) => builder.Configuration[key] ?? throw new InvalidOperationException($"Falta {key}");

builder.Services.AddPagath(options =>
{
    options.Environment = PagathEnvironment.Sandbox;
    options.ClientId = Required("PAGATH_CLIENT_ID");
    options.ClientSecret = Required("PAGATH_CLIENT_SECRET");
    options.Scopes = ["payments:read", "payments:write"];
});
// Un secreto ausente o mal formado hace fallar el arranque.
builder.Services.AddPagathWebhooks(options => options.Secret = Required("PAGATH_WEBHOOK_SECRET"));

var app = builder.Build();

// Demostración para un solo proceso. En producción, guarda el eventId y el cambio de negocio en la misma transacción.
var processed = new HashSet<string>(StringComparer.Ordinal);

app.MapPost("/webhooks/pagath", async Task<IResult> (HttpRequest request, PagathWebhookVerifier verifier, CancellationToken ct) =>
{
    PagathWebhookEvent message;
    try
    {
        // Se verifica el cuerpo en crudo: reserializar el JSON rompería la firma.
        using var reader = new StreamReader(request.Body, new UTF8Encoding(false, true), false, leaveOpen: true);
        var rawBody = await reader.ReadToEndAsync(ct);
        var headers = request.Headers.ToDictionary(h => h.Key, h => h.Value.ToString(), StringComparer.OrdinalIgnoreCase);
        message = verifier.Verify(rawBody, headers);
    }
    catch (Exception error) when (error is PagathWebhookVerificationException or PagathUnsupportedSchemaVersionException or DecoderFallbackException)
    {
        return Results.BadRequest();
    }

    lock (processed)
    {
        // Un reintento llega con el mismo eventId: se confirma sin repetir el efecto.
        if (processed.Add(message.EventId))
        {
            switch (message)
            {
                case PaymentWebhookEvent payment:
                    app.Logger.LogInformation("Orden {OrderId}: {PaymentStatus}", payment.Data.OrderId, payment.Data.PaymentStatus);
                    break;
                case RefundWebhookEvent refund:
                    app.Logger.LogInformation("Devolución {RefundId}: {RefundStatus}", refund.Data.RefundId, refund.Data.RefundStatus);
                    break;
                case UnknownWebhookEvent unknown:
                    app.Logger.LogInformation("Tipo de webhook no reconocido: {EventType}", unknown.EventType);
                    break;
            }
        }
    }
    return Results.NoContent();
});

await app.StartAsync();

var client = app.Services.GetRequiredService<IPagathClient>();
var gateways = await client.Gateways.ListAsync();
var gateway = builder.Configuration["PAGATH_GATEWAY"] ?? gateways.FirstOrDefault()?.Gateway;
if (gateway is null || !gateways.Any(item => item.Gateway == gateway))
    throw new InvalidOperationException("La pasarela no está disponible para esta aplicación.");

// Currencies lists the currencies the application can charge in with this gateway.
// With several, choose one in PAGATH_CURRENCY; with one, Pagath uses it and it can be omitted.
Console.WriteLine($"Monedas de {gateway}: {string.Join(", ", gateways.First(item => item.Gateway == gateway).Currencies)}");

// El teléfono solo se envía si la pasarela elegida lo declara en su gatewayData (EnZona no lo declara).
// Con GatewayData nulo, el SDK omite el campo.
var declaresPhone = gateways.First(item => item.Gateway == gateway).GatewayData.Any(field => field.Name == "phone");
var created = await client.Orders.CreateAsync(new CreateOrderRequest<PhoneData>
{
    Gateway = gateway,
    Reference = Required("PAGATH_REFERENCE"),
    Amount = 1.00m, // Importe mínimo: el sandbox de Transfermóvil cobra de verdad.
    Currency = builder.Configuration["PAGATH_CURRENCY"],
    GatewayData = declaresPhone ? new PhoneData(Required("PAGATH_PHONE")) : null,
});
Console.WriteLine($"Creación: {created.Outcome}; id: {created.Resource.Id}");
if (created.Resource.Link is not null) Console.WriteLine($"URL de la pasarela: {created.Resource.Link}");
if (created.Resource.QrCode is not null) Console.WriteLine($"QR de pago: {created.Resource.QrCode}");
var current = (await client.Orders.GetAsync(created.Resource.Id)).Resource;
Console.WriteLine($"Orden {current.Id}: creación {current.CreationStatus}, pago {current.PaymentStatus}");

await app.WaitForShutdownAsync();

public sealed record PhoneData(string Phone);
