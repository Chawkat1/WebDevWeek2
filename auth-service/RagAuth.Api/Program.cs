using System.Text;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authentication.Google;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.Authentication.OAuth.Claims;
using Microsoft.IdentityModel.Tokens;
using MongoDB.Driver;
using RagAuth.Api;
using RagAuth.Application.Interfaces;
using RagAuth.Application.Services;
using RagAuth.Infrastructure.Auth;
using RagAuth.Infrastructure.Mongo;

var builder = WebApplication.CreateBuilder(args);

builder.Services.Configure<MongoDbOptions>(builder.Configuration.GetSection("Mongo"));
builder.Services.Configure<JwtOptions>(builder.Configuration.GetSection("Jwt"));
builder.Services.Configure<GoogleAuthOptions>(builder.Configuration.GetSection("Google"));
builder.Services.Configure<FrontendOptions>(builder.Configuration.GetSection("Frontend"));

// Single shared Mongo instance with FastAPI, this service scoped to the `users` collection only
// -- see MongoUserRepository's docstring and the root README's ownership rule.
builder.Services.AddSingleton<IMongoClient>(sp =>
{
    var options = sp.GetRequiredService<Microsoft.Extensions.Options.IOptions<MongoDbOptions>>().Value;
    return new MongoClient(options.ConnectionString);
});
builder.Services.AddSingleton(sp =>
{
    var client = sp.GetRequiredService<IMongoClient>();
    var options = sp.GetRequiredService<Microsoft.Extensions.Options.IOptions<MongoDbOptions>>().Value;
    return client.GetDatabase(options.DatabaseName);
});
builder.Services.AddSingleton<IUserRepository, MongoUserRepository>();
builder.Services.AddSingleton<IJwtTokenService, JwtTokenService>();
builder.Services.AddScoped<AuthService>();

builder.Services.AddControllers();
builder.Services.AddOpenApi();

builder.Services.AddCors(options =>
{
    // https, not http: the Vite dev server now runs over https (my-project/vite.config.ts) so
    // its scheme matches this service's -- required for the SameSite=Lax refresh cookie to be
    // sent back at all (schemeful same-site; see vite.config.ts's comment for the full story).
    options.AddDefaultPolicy(policy => policy
        .WithOrigins("https://localhost:5173")
        .AllowAnyHeader()
        .AllowAnyMethod()
        .AllowCredentials()); // required for the HttpOnly refresh-token cookie to round-trip
});

var jwtOptions = builder.Configuration.GetSection("Jwt").Get<JwtOptions>() ?? new JwtOptions();
var googleOptions = builder.Configuration.GetSection("Google").Get<GoogleAuthOptions>() ?? new GoogleAuthOptions();

builder.Services.AddAuthentication(options =>
{
    // JwtBearer validates our own issued access tokens on [Authorize] endpoints (/me, /logout).
    // Google is only ever reached via an explicit Challenge() call in AuthController, never as
    // an implicit default-challenge fallback for a plain 401 on the API surface.
    options.DefaultScheme = JwtBearerDefaults.AuthenticationScheme;
    options.DefaultChallengeScheme = GoogleDefaults.AuthenticationScheme;
    options.DefaultSignInScheme = CookieAuthenticationDefaults.AuthenticationScheme;
})
.AddCookie(CookieAuthenticationDefaults.AuthenticationScheme, options =>
{
    // Transient holding cookie for the external Google handshake only -- never issued to API
    // callers, never checked by [Authorize], gone as soon as AuthController.GoogleComplete
    // signs it out.
    options.Cookie.Name = "external_google_temp";
    options.ExpireTimeSpan = TimeSpan.FromMinutes(10);
})
.AddJwtBearer(options =>
{
    // Keep raw claim names ("sub", not ClaimTypes.NameIdentifier) so this side and FastAPI's
    // backend/core/auth.py agree on the exact same claim vocabulary.
    options.MapInboundClaims = false;
    options.TokenValidationParameters = new TokenValidationParameters
    {
        ValidateIssuer = true,
        ValidIssuer = jwtOptions.Issuer,
        ValidateAudience = false,
        ValidateLifetime = true,
        ValidateIssuerSigningKey = true,
        IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(jwtOptions.SigningSecret)),
    };
})
.AddGoogle(options =>
{
    options.ClientId = googleOptions.ClientId;
    options.ClientSecret = googleOptions.ClientSecret;
    options.CallbackPath = "/api/auth/google/callback";
    options.SaveTokens = false;
});

builder.Services.AddAuthorization();

var app = builder.Build();

// Fails loudly and logs exactly which Mongo instance was reached -- this project's local dev
// setup has a real, confirmed failure mode (root README's "MongoDB ownership" section) where a
// native Windows process and a WSL process can each resolve "localhost:<port>" to a *different*
// Mongo server with neither side ever raising an error. Logging the resolved server address and
// the users collection's current document count on every startup makes a future mismatch (e.g.
// this count reading 0 right after FastAPI just confirmed a login succeeded) visible immediately
// in the first log lines, on both services, instead of only surfacing after manually
// cross-referencing `docker ps`/`netstat` output the way this session had to.
using (var startupScope = app.Services.CreateScope())
{
    var mongoDatabase = startupScope.ServiceProvider.GetRequiredService<IMongoDatabase>();
    var mongoStartupOptions = startupScope.ServiceProvider
        .GetRequiredService<Microsoft.Extensions.Options.IOptions<MongoDbOptions>>().Value;
    try
    {
        var ping = mongoDatabase.RunCommand<MongoDB.Bson.BsonDocument>(new MongoDB.Bson.BsonDocument("ping", 1));
        var usersCount = mongoDatabase.GetCollection<MongoDB.Bson.BsonDocument>("users").EstimatedDocumentCount();
        app.Logger.LogInformation(
            "Mongo OK: {ConnectionString} -> db={Database} (users={UsersCount} docs [owned]). ping={Ping}",
            mongoStartupOptions.ConnectionString, mongoStartupOptions.DatabaseName, usersCount, ping);
    }
    catch (Exception ex)
    {
        app.Logger.LogCritical(ex,
            "Cannot reach MongoDB at {ConnectionString} -- refusing to start. If this URI ever " +
            "changes, confirm with FastAPI's MONGO_URI that both point at the exact same instance " +
            "(see root README's ownership section).", mongoStartupOptions.ConnectionString);
        throw;
    }
}

if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();
}

app.UseHttpsRedirection();
app.UseCors();
app.UseAuthentication();
app.UseAuthorization();

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
app.MapControllers();

app.Run();
