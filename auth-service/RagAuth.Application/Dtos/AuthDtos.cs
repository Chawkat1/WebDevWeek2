namespace RagAuth.Application.Dtos;

public record UserDto(string Id, string Email, string DisplayName, string? AvatarUrl, DateTime CreatedAt);

public record LoginResult(UserDto User, string AccessToken, string RefreshToken, DateTime RefreshTokenExpiresAt);
