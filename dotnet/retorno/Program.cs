using Pagath.Sdk;

// Recorrido con una pasarela que redirige: crea la orden, recibe al pagador cuando vuelve y la completa o la cancela.
// Guía: https://docs.pagath.cu/guias/completar-pago/
var builder = WebApplication.CreateBuilder(args);
string Required(string key) => builder.Configuration[key] ?? throw new InvalidOperationException($"Falta {key}");

using var client = new PagathClient(new PagathOptions
{
    Environment = PagathEnvironment.Sandbox,
    ClientId = Required("PAGATH_CLIENT_ID"),
    ClientSecret = Required("PAGATH_CLIENT_SECRET"),
    Scopes = ["payments:read", "payments:write"],
});
var address = $"http://localhost:{builder.Configuration["PORT"] ?? "8080"}";

var created = await client.Orders.CreateAsync(new CreateOrderRequest
{
    Gateway = "enzona-emulada", // En producción, "enzona".
    Reference = Required("PAGATH_REFERENCE"),
    Amount = 10.00m, // Terminado en .00, la pasarela emulada espera al pagador.
    ReturnUrl = $"{address}/pedidos/volver",
});
var order = created.Resource;

// De qué pedido es cada orden de Pagath. En producción es tu base de datos,
// y ahí compruebas también que el pedido es del cliente de la sesión.
var purchases = new Dictionary<string, string> { [order.Id] = order.Reference };

var app = builder.Build();

app.MapGet("/pedidos/volver", async (string? orderId, string? payerReturn) =>
{
    if (orderId is null || !purchases.TryGetValue(orderId, out var reference)) return Results.NotFound();

    try
    {
        if (payerReturn == "return")
        {
            var completed = await client.Orders.CompleteAsync(orderId);
            // Entrega solo si es `paid`, y una sola vez: el webhook también te avisará.
            app.Logger.LogInformation("Completar {Reference}: {PaymentStatus}", reference, completed.Resource.PaymentStatus);
        }
        else if (payerReturn == "cancel")
        {
            var canceled = await client.Orders.CancelAsync(orderId);
            app.Logger.LogInformation("Cancelar {Reference}: {PaymentStatus}", reference, canceled.Resource.PaymentStatus);
        }
    }
    catch (Exception error) when (error is PagathApiException or PagathOutcomeUnknownException or HttpRequestException or TaskCanceledException)
    {
        // El pedido sigue pendiente: lo resolverá tu repaso periódico.
        app.Logger.LogError(error, "Pagath no confirmó la operación de {Reference}", reference);
    }

    return Results.Redirect($"/pedidos/{reference}");
});

Console.WriteLine($"Orden {order.Id}. Abre esta dirección para pagar: {order.PaymentPageUrl ?? order.Link}");
app.Run(address);
