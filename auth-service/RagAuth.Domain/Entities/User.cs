using MongoDB.Bson;
using MongoDB.Bson.Serialization.Attributes;

namespace RagAuth.Domain.Entities;

/// <summary>
/// The sole document shape for the `users` collection -- owned exclusively by this service.
/// FastAPI has read-only access to a subset of these fields (see the root README's ownership
/// rule and the RAG backend's repositories/users_readonly.py, which is the only place on that
/// side allowed to query this collection, and only ever with find_one).
/// </summary>
public class User
{
    [BsonId]
    [BsonRepresentation(BsonType.ObjectId)]
    public string Id { get; set; } = string.Empty;

    /// <summary>Google's stable "sub" claim -- the actual external identity key, not the email
    /// (which a user could change on Google's side).</summary>
    [BsonElement("googleId")]
    public string GoogleId { get; set; } = string.Empty;

    [BsonElement("email")]
    public string Email { get; set; } = string.Empty;

    [BsonElement("displayName")]
    public string DisplayName { get; set; } = string.Empty;

    [BsonElement("avatarUrl")]
    public string? AvatarUrl { get; set; }

    [BsonElement("createdAt")]
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    /// <summary>Embedded, not a separate collection -- refresh tokens only ever belong to and
    /// are looked up by their owning user, so there's no reason to give them a third collection
    /// (which would also mean a third thing to document an ownership rule for).</summary>
    [BsonElement("refreshTokens")]
    public List<RefreshTokenEntry> RefreshTokens { get; set; } = new();
}

public class RefreshTokenEntry
{
    /// <summary>SHA-256 hash of the actual refresh token -- the raw token only ever lives in the
    /// HttpOnly cookie sent to the browser, never stored server-side in plain form.</summary>
    [BsonElement("tokenHash")]
    public string TokenHash { get; set; } = string.Empty;

    [BsonElement("expiresAt")]
    public DateTime ExpiresAt { get; set; }

    [BsonElement("revoked")]
    public bool Revoked { get; set; }

    [BsonElement("createdAt")]
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
}
