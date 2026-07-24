namespace RagAuth.Application.Interfaces;

public interface IJwtTokenService
{
    /// <summary>Short-lived access token -- HS256, shared secret with FastAPI. Claims: `sub`
    /// (user id), `email`, `iss`, `iat`, `exp` -- see the root README's "JWT verification"
    /// section for the exact contract FastAPI's backend/core/auth.py decodes against.</summary>
    string CreateAccessToken(string userId, string email);

    /// <summary>Opaque random refresh token (the raw value, returned once to the caller for the
    /// HttpOnly cookie) plus its expiry -- callers persist HashToken(raw), never the raw value.</summary>
    (string RawToken, DateTime ExpiresAt) CreateRefreshToken();

    string HashToken(string rawToken);
}
