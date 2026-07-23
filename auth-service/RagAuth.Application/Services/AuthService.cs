using RagAuth.Application.Dtos;
using RagAuth.Application.Interfaces;
using RagAuth.Domain.Entities;

namespace RagAuth.Application.Services;

/// <summary>Orchestrates login (Google or the dev-only stand-in), token refresh, and logout.
/// Never touches Mongo directly -- goes through IUserRepository so this class stays testable
/// and the `users`-collection-only boundary lives in exactly one place (the repository impl).</summary>
public class AuthService
{
    private readonly IUserRepository _users;
    private readonly IJwtTokenService _tokens;

    public AuthService(IUserRepository users, IJwtTokenService tokens)
    {
        _users = users;
        _tokens = tokens;
    }

    public async Task<LoginResult> LoginWithGoogleAsync(string googleId, string email, string displayName, string? avatarUrl)
    {
        var user = await _users.FindByGoogleIdAsync(googleId);
        if (user is null)
        {
            user = new User { GoogleId = googleId, Email = email, DisplayName = displayName, AvatarUrl = avatarUrl };
            user = await _users.CreateAsync(user);
        }
        return await IssueTokensAsync(user);
    }

    /// <summary>Stand-in for the Google flow so the JWT issuance -> Mongo -> FastAPI verification
    /// chain can be exercised end-to-end before real Google OAuth credentials exist. The
    /// controller only wires this up when the host environment is Development -- see
    /// AuthController's constructor guard, not a check here, so this class has no idea it's
    /// "the dev path" at all (it's just another way to arrive at a Google-shaped identity).</summary>
    public Task<LoginResult> DevLoginAsync(string email, string displayName)
        => LoginWithGoogleAsync(googleId: $"dev:{email}", email, displayName, avatarUrl: null);

    public async Task<LoginResult?> RefreshAsync(string rawRefreshToken)
    {
        var hash = _tokens.HashToken(rawRefreshToken);
        var user = await _users.FindByRefreshTokenHashAsync(hash);
        if (user is null) return null;

        var entry = user.RefreshTokens.FirstOrDefault(t => t.TokenHash == hash);
        if (entry is null || entry.Revoked || entry.ExpiresAt < DateTime.UtcNow) return null;

        // Rotate: revoke the presented token, issue a brand new pair -- a stolen refresh token
        // that gets used once by an attacker and once by the real user both land here, and the
        // second use of the (now-revoked) token can be treated as a signal that would warrant
        // revoking the whole session in a fuller implementation than this phase needs.
        entry.Revoked = true;
        return await IssueTokensAsync(user);
    }

    /// <summary>Looks the user up by the refresh token itself, not a caller-supplied userId --
    /// deliberately NOT gated behind a valid access token (the controller doesn't [Authorize]
    /// this). The access token is short-lived (15 min) and memory-only; if logout required one,
    /// a user whose token had already expired (or who never re-authenticated after reopening a
    /// tab) would get a 401 before this ever ran, leaving the refresh token unrevoked and the
    /// cookie uncleared -- logout would silently fail to end the session. The refresh cookie
    /// alone is sufficient to identify and revoke the right session.</summary>
    public async Task LogoutAsync(string rawRefreshToken)
    {
        var hash = _tokens.HashToken(rawRefreshToken);
        var user = await _users.FindByRefreshTokenHashAsync(hash);
        if (user is null) return;
        var entry = user.RefreshTokens.FirstOrDefault(t => t.TokenHash == hash);
        if (entry is not null) entry.Revoked = true;
        await _users.ReplaceAsync(user);
    }

    public async Task<UserDto?> GetUserAsync(string userId)
    {
        var user = await _users.FindByIdAsync(userId);
        return user is null ? null : ToDto(user);
    }

    private async Task<LoginResult> IssueTokensAsync(User user)
    {
        var accessToken = _tokens.CreateAccessToken(user.Id, user.Email);
        var (rawRefresh, expiresAt) = _tokens.CreateRefreshToken();

        user.RefreshTokens.Add(new RefreshTokenEntry
        {
            TokenHash = _tokens.HashToken(rawRefresh),
            ExpiresAt = expiresAt,
        });
        // Prune long-dead entries so this array doesn't grow forever for a long-lived account.
        user.RefreshTokens.RemoveAll(t => t.Revoked && t.ExpiresAt < DateTime.UtcNow.AddDays(-7));
        await _users.ReplaceAsync(user);

        return new LoginResult(ToDto(user), accessToken, rawRefresh, expiresAt);
    }

    private static UserDto ToDto(User user) => new(user.Id, user.Email, user.DisplayName, user.AvatarUrl, user.CreatedAt);
}
