using System.IdentityModel.Tokens.Jwt;
using System.Security.Claims;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authentication.Google;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.Options;
using RagAuth.Application.Dtos;
using RagAuth.Application.Services;

namespace RagAuth.Api.Controllers;

public record DevLoginRequest(string Email, string DisplayName);
public record TokenResponse(string AccessToken, UserDto User);

[ApiController]
[Route("api/auth")]
public class AuthController : ControllerBase
{
    private const string RefreshCookieName = "refresh_token";

    private readonly AuthService _authService;
    private readonly IWebHostEnvironment _env;
    private readonly FrontendOptions _frontend;

    public AuthController(AuthService authService, IWebHostEnvironment env, IOptions<FrontendOptions> frontend)
    {
        _authService = authService;
        _env = env;
        _frontend = frontend.Value;
    }

    /// <summary>Kicks off the real Google OAuth flow -- needs a real Client ID/Secret in
    /// configuration (see GoogleOptions) before this can complete; not exercised by this
    /// session's own verification pass, which used /dev-login instead (see its docstring).</summary>
    [HttpGet("login/google")]
    public IActionResult LoginGoogle()
    {
        var props = new AuthenticationProperties { RedirectUri = "/api/auth/google/complete" };
        return Challenge(props, GoogleDefaults.AuthenticationScheme);
    }

    /// <summary>Reached after Google's own callback (GoogleOptions.CallbackPath, handled
    /// entirely by the Google auth handler before this ever runs) completes the external
    /// handshake and signs the principal into the temporary Cookie scheme. Finishes the job:
    /// create-or-fetch the user, issue our own tokens, hand the access token to the frontend via
    /// a URL fragment (never sent to any server) and the refresh token via an HttpOnly cookie.</summary>
    [HttpGet("google/complete")]
    public async Task<IActionResult> GoogleComplete()
    {
        var result = await HttpContext.AuthenticateAsync(CookieAuthenticationDefaults.AuthenticationScheme);
        if (!result.Succeeded || result.Principal is null)
        {
            return Unauthorized();
        }

        var googleId = result.Principal.FindFirstValue(ClaimTypes.NameIdentifier) ?? string.Empty;
        var email = result.Principal.FindFirstValue(ClaimTypes.Email) ?? string.Empty;
        var name = result.Principal.FindFirstValue(ClaimTypes.Name) ?? email;
        var avatar = result.Principal.FindFirstValue("picture");

        await HttpContext.SignOutAsync(CookieAuthenticationDefaults.AuthenticationScheme);

        var login = await _authService.LoginWithGoogleAsync(googleId, email, name, avatar);
        SetRefreshCookie(login.RefreshToken, login.RefreshTokenExpiresAt);

        var redirectUrl = $"{_frontend.CallbackUrl.TrimEnd('/')}/#access_token={Uri.EscapeDataString(login.AccessToken)}";
        return Redirect(redirectUrl);
    }

    /// <summary>Development-only stand-in for the Google flow -- returns the access token
    /// directly in the JSON body (rather than the fragment-redirect dance) so it's easy to drive
    /// from curl/tests without real Google credentials. 404s outside Development; see
    /// AuthService.DevLoginAsync's docstring for why this exists.</summary>
    [HttpPost("dev-login")]
    public async Task<ActionResult<TokenResponse>> DevLogin([FromBody] DevLoginRequest request)
    {
        if (!_env.IsDevelopment())
        {
            return NotFound();
        }
        var login = await _authService.DevLoginAsync(request.Email, request.DisplayName);
        SetRefreshCookie(login.RefreshToken, login.RefreshTokenExpiresAt);
        return Ok(new TokenResponse(login.AccessToken, login.User));
    }

    [Authorize]
    [HttpGet("me")]
    public async Task<ActionResult<UserDto>> Me()
    {
        var userId = User.FindFirstValue(JwtRegisteredClaimNames.Sub);
        if (userId is null)
        {
            return Unauthorized();
        }
        var user = await _authService.GetUserAsync(userId);
        return user is null ? NotFound() : Ok(user);
    }

    [HttpPost("refresh")]
    public async Task<ActionResult<TokenResponse>> Refresh()
    {
        if (!Request.Cookies.TryGetValue(RefreshCookieName, out var raw) || string.IsNullOrEmpty(raw))
        {
            return Unauthorized();
        }
        var login = await _authService.RefreshAsync(raw);
        if (login is null)
        {
            return Unauthorized();
        }
        SetRefreshCookie(login.RefreshToken, login.RefreshTokenExpiresAt);
        return Ok(new TokenResponse(login.AccessToken, login.User));
    }

    /// <summary>Deliberately NOT [Authorize] -- see AuthService.LogoutAsync's docstring. This
    /// must succeed at clearing the cookie (and revoking the refresh token, if one is present)
    /// even when the caller's access token is expired or missing entirely, since that's exactly
    /// the situation logout needs to handle correctly.</summary>
    [HttpPost("logout")]
    public async Task<IActionResult> Logout()
    {
        if (Request.Cookies.TryGetValue(RefreshCookieName, out var raw) && !string.IsNullOrEmpty(raw))
        {
            await _authService.LogoutAsync(raw);
        }
        Response.Cookies.Delete(RefreshCookieName, new CookieOptions { Path = "/api/auth" });
        return NoContent();
    }

    private void SetRefreshCookie(string token, DateTime expiresAt)
    {
        Response.Cookies.Append(RefreshCookieName, token, new CookieOptions
        {
            HttpOnly = true,
            Secure = true,
            SameSite = SameSiteMode.Lax,
            Expires = expiresAt,
            Path = "/api/auth",
        });
    }
}
