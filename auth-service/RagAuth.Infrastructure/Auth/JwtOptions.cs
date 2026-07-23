namespace RagAuth.Infrastructure.Auth;

/// <summary>Bound from configuration key "Jwt" -- see appsettings.json and Program.cs.
/// `SigningSecret` MUST be byte-identical to FastAPI's JWT_SIGNING_SECRET env var (root
/// README's "JWT verification" section) -- this service issues, FastAPI only ever verifies.</summary>
public class JwtOptions
{
    public string SigningSecret { get; set; } = "dev-insecure-shared-secret-change-me-32bytes";
    public string Issuer { get; set; } = "rag-auth-service";
    public int AccessTokenMinutes { get; set; } = 15;
    public int RefreshTokenDays { get; set; } = 30;
}
