using MongoDB.Driver;
using RagAuth.Application.Interfaces;
using RagAuth.Domain.Entities;

namespace RagAuth.Infrastructure.Mongo;

/// <summary>The ONLY class in this service that writes to the `users` collection -- see the
/// root README's ownership rule. FastAPI has a strictly read-only view of this same collection
/// (backend/repositories/users_readonly.py, the only place on that side allowed to query it,
/// and only ever via find_one). Nothing in this class, or anywhere else in this service, ever
/// touches `chats` -- that collection belongs to FastAPI exclusively.</summary>
public class MongoUserRepository : IUserRepository
{
    private readonly IMongoCollection<User> _users;

    public MongoUserRepository(IMongoDatabase database)
    {
        _users = database.GetCollection<User>("users");
        _users.Indexes.CreateOne(new CreateIndexModel<User>(
            Builders<User>.IndexKeys.Ascending(u => u.GoogleId),
            new CreateIndexOptions { Unique = true }));
        _users.Indexes.CreateOne(new CreateIndexModel<User>(
            Builders<User>.IndexKeys.Ascending("refreshTokens.tokenHash")));
    }

    public async Task<User?> FindByGoogleIdAsync(string googleId) =>
        await _users.Find(u => u.GoogleId == googleId).FirstOrDefaultAsync();

    public async Task<User?> FindByIdAsync(string id) =>
        await _users.Find(u => u.Id == id).FirstOrDefaultAsync();

    public async Task<User?> FindByRefreshTokenHashAsync(string tokenHash) =>
        await _users
            .Find(Builders<User>.Filter.ElemMatch(u => u.RefreshTokens, t => t.TokenHash == tokenHash))
            .FirstOrDefaultAsync();

    public async Task<User> CreateAsync(User user)
    {
        await _users.InsertOneAsync(user);
        return user;
    }

    public async Task ReplaceAsync(User user) =>
        await _users.ReplaceOneAsync(u => u.Id == user.Id, user);
}
