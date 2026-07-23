using RagAuth.Domain.Entities;

namespace RagAuth.Application.Interfaces;

/// <summary>Every implementation must touch only the `users` collection -- see
/// RagAuth.Infrastructure/Mongo/MongoUserRepository.cs, the sole implementation.</summary>
public interface IUserRepository
{
    Task<User?> FindByGoogleIdAsync(string googleId);
    Task<User?> FindByIdAsync(string id);
    Task<User?> FindByRefreshTokenHashAsync(string tokenHash);
    Task<User> CreateAsync(User user);
    Task ReplaceAsync(User user);
}
